"""Ограничения программы игрока.

Это защита от случайностей, а не песочница для недоверенного кода: опытный
человек может обойти проверки внутри интерпретатора. См. docs/PYTHON_RUNTIME.md.
"""

import builtins
import os
import sys

from texts import t

ALLOWED_MODULES = frozenset(
    {
        "abc",
        "bisect",
        "collections",
        "copy",
        "dataclasses",
        "datetime",
        "decimal",
        "enum",
        "fractions",
        "functools",
        "heapq",
        "itertools",
        "json",
        "math",
        "operator",
        "random",
        "re",
        "statistics",
        "string",
        "textwrap",
        "time",
        "typing",
    }
)

#: Начала названий событий аудита, которые программе игрока запрещены.
DENIED_EVENTS = (
    "socket.",
    "subprocess.",
    "ctypes.",
    "winreg.",
    "_winapi.",
    "msvcrt.",
    "shutil.",
    "tempfile.",
    "ftplib.",
    "urllib.",
    "http.",
    "smtplib.",
    "webbrowser.",
    "signal.",
    "syslog.",
    "pty.",
    "os.system",
    "os.exec",
    "os.fork",
    "os.posix_spawn",
    "os.spawn",
    "os.startfile",
    "os.kill",
    "os.remove",
    "os.rename",
    "os.mkdir",
    "os.rmdir",
    "os.link",
    "os.symlink",
    "os.truncate",
    "os.chmod",
    "os.chown",
    "os.utime",
    "os.putenv",
    "os.unsetenv",
    "sys.addaudithook",
    "sys.remote_exec",
)
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def player_builtins(own_module=None):
    """Встроенные функции для программы игрока.

    ``own_module`` возвращает модуль из соседнего файла игрока или None.
    """
    available = dict(vars(builtins))
    real_import = builtins.__import__

    def limited_import(name, globals=None, locals=None, fromlist=(), level=0):
        own = own_module(name) if own_module is not None else None
        if own is not None:
            return own
        if name.partition(".")[0] not in ALLOWED_MODULES:
            raise ImportError(
                t(
                    f"модуль «{name}» в программах робота недоступен",
                    f"module «{name}» is not available in robot programs",
                ),
                name=name,
            )
        return real_import(name, globals, locals, fromlist, level)

    def no_open(*args, **kwargs):
        raise PermissionError(
            t("программа робота не может открывать файлы", "a robot program cannot open files")
        )

    def no_input(prompt=""):
        raise RuntimeError(
            t(
                "input() здесь не работает: робот получает данные от датчиков",
                "input() does not work here: the robot gets data from its sensors",
            )
        )

    available["__import__"] = limited_import
    available["open"] = no_open
    available["input"] = no_input
    available.pop("breakpoint", None)
    return available


def arm():
    """Включить проверку действий интерпретатора. Отключить её уже нельзя."""
    roots = tuple(
        {
            os.path.normcase(os.path.realpath(path)) + os.sep
            for path in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))
        }
    )
    real, norm, sep = os.path.realpath, os.path.normcase, os.sep
    write_flags = _WRITE_FLAGS
    no_write = t("программа робота не может изменять файлы", "a robot program cannot change files")
    no_read = t("программа робота не может читать файлы", "a robot program cannot read files")
    denied = t("программе робота запрещено действие", "a robot program may not do this")

    def hook(event, args):
        if event == "open":
            path, _, flags = args
            if (flags or 0) & write_flags or not isinstance(path, str):
                raise PermissionError(no_write)
            # Чтение разрешено только из библиотеки самого Python: оно нужно для import.
            if not (norm(real(path)) + sep).startswith(roots):
                raise PermissionError(no_read)
        elif event.startswith(DENIED_EVENTS):
            raise PermissionError(f"{denied}: {event}")

    sys.addaudithook(hook)


def limit_resources(memory_mb):
    """Ограничить память и запуск других процессов средствами ОС, если они доступны."""
    limit = memory_mb * 1024 * 1024
    try:
        if sys.platform == "win32":
            _limit_windows(limit)
        else:
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (limit * 2, limit * 2))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    except (ImportError, OSError, ValueError, AttributeError):
        pass  # без ограничения ОС остаются время, вывод и проверка действий


def _limit_windows(limit):
    """Поместить процесс в Job Object: предел памяти и ни одного дочернего процесса."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("Basic", BasicLimits),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    active_process, process_memory, extended_information = 0x8, 0x100, 9
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

    limits = ExtendedLimits()
    limits.Basic.LimitFlags = active_process | process_memory
    limits.Basic.ActiveProcessLimit = 1
    limits.ProcessMemoryLimit = limit
    job = kernel.CreateJobObjectW(None, None)
    done = (
        job
        and kernel.SetInformationJobObject(
            job, extended_information, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
    )
    if not done:
        raise OSError(ctypes.get_last_error(), "Job Object недоступен")
