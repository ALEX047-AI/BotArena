"""Исполнитель программ игрока BotArena.

Отдельный процесс Python. Подключается к игре через локальный сокет, получает
текст программы, исполняет его настоящим интерпретатором и превращает вызовы
``robot.*`` в запросы к игре. Протокол описан в docs/PYTHON_RUNTIME.md.
"""

import json
import os
import socket
import sys
import threading
import time
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import code_tools  # noqa: E402
import errors  # noqa: E402
import guard  # noqa: E402
import robot_api  # noqa: E402
import texts  # noqa: E402

MAIN = "<main>"
MAX_VARIABLES = 16
MAX_VALUE = 80
FLUSH_PERIOD_S = 0.1
FLUSH_SIZE = 2000


class OutputLimitError(Exception):
    """Программа напечатала слишком много."""


class Connection:
    """Обмен сообщениями с игрой: одна строка JSON — одно сообщение."""

    def __init__(self, port, token):
        self._socket = socket.create_connection(("127.0.0.1", port), timeout=10)
        self._socket.settimeout(None)
        self._socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._lock = threading.Lock()
        self._stream = self._socket.makefile("rb")
        self.send({"type": "hello", "token": token, "python": sys.version.split()[0]})

    def send(self, message):
        # surrogatepass не нужен: недопустимые символы заменяются, а не роняют программу.
        data = json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
        with self._lock:
            self._socket.sendall(data)

    def receive(self):
        """Следующее сообщение игры. Чтение в том же потоке вдвое быстрее, чем через очередь."""
        line = b""
        try:
            line = self._stream.readline()
        except OSError:
            pass
        if not line:
            os._exit(0)  # игра закрыта: программа не должна остаться работать одна
        return json.loads(line)


class Session:
    """Состояние одного запуска."""

    def __init__(self, connection, limits):
        self._connection = connection
        self._compute_limit = float(limits.get("compute_seconds", 5))
        self._output_limit = int(limits.get("output_chars", 100_000))
        self._output_total = 0
        self._buffer = []
        self._buffer_size = 0
        self._buffer_lock = threading.Lock()
        self._next_id = 0
        self._main_thread = threading.get_ident()
        #: Имя файла для traceback -> его текст. Все файлы игрока, начиная с главного.
        self._files = {}
        self._modules = {}
        self._namespace = {}
        #: Момент, с которого программа считает сама, не ожидая игру.
        self._computing_since = None

    # --- Вызовы робота --------------------------------------------------------------

    def call(self, name, *args):
        """Отправить команду игре и дождаться результата."""
        if threading.get_ident() != self._main_thread:
            raise RuntimeError(
                texts.t(
                    "Команды робота доступны только в основном потоке программы.",
                    "Robot commands work only in the main thread of the program.",
                )
            )
        self.flush()
        self._next_id += 1
        self._computing_since = None
        file, line, variables = self._where()
        self._connection.send(
            {
                "type": "call",
                "id": self._next_id,
                "name": name,
                "args": list(args),
                "file": file,
                "line": line,
                "vars": variables,
            }
        )
        reply = self._connection.receive()
        self._computing_since = time.monotonic()
        if reply["type"] == "failure":
            raise robot_api.ERRORS.get(reply["error"], robot_api.RobotError)(reply["message"])
        return reply.get("value")

    def _where(self):
        """Файл, строка и простые переменные программы в текущий момент."""
        frame = sys._current_frames().get(self._main_thread)
        while frame is not None:
            if frame.f_code.co_filename in self._files:
                return (
                    frame.f_code.co_filename.strip("<>"),
                    frame.f_lineno,
                    self._variables(frame.f_locals),
                )
            frame = frame.f_back
        return "main", 0, []

    def _variables(self, values):
        shown = []
        for name, value in list(values.items()):
            if name.startswith("_") or not isinstance(
                value, (int, float, str, bool, list, tuple, dict, set, type(None))
            ):
                continue
            if isinstance(value, (list, tuple, dict, set)) and len(value) > 40:
                text = f"{type(value).__name__}, len = {len(value)}"
            else:
                try:
                    text = repr(value)
                except Exception:  # чужой __repr__ внутри коллекции может сломаться
                    continue
            shown.append([name, text if len(text) <= MAX_VALUE else text[: MAX_VALUE - 3] + "..."])
            if len(shown) == MAX_VARIABLES:
                break
        return shown

    # --- Вывод print() ----------------------------------------------------------------

    def write(self, text):
        text = str(text)
        self._output_total += len(text)
        if self._output_total > self._output_limit:
            raise OutputLimitError(
                texts.t("Больше символов, чем разрешено: ", "More characters than allowed: ")
                + str(self._output_limit)
            )
        with self._buffer_lock:
            self._buffer.append(text)
            self._buffer_size += len(text)
        if self._buffer_size > FLUSH_SIZE:
            self.flush()
        return len(text)

    def flush(self):
        with self._buffer_lock:
            text = "".join(self._buffer)
            self._buffer.clear()
            self._buffer_size = 0
            if text:
                self._connection.send({"type": "print", "text": text})

    # --- Запуск -----------------------------------------------------------------------

    def _own_module(self, name):
        """Модуль из соседнего файла игрока. Выполняется один раз, как обычный import."""
        file = f"<{name}>"
        if file not in self._files or file == MAIN:
            return None
        if name not in self._modules:
            module = types.ModuleType(name)
            module.__dict__.update({**self._namespace, "__name__": name})
            self._modules[name] = module
            try:
                exec(compile(self._files[file], file, "exec"), module.__dict__)
            except BaseException:
                del self._modules[name]
                raise
        return self._modules[name]

    def run(self, source, files):
        """Исполнить программу и сообщить игре, чем она закончилась."""
        self._files = {MAIN: source, **{f"<{name}>": text for name, text in files.items()}}
        robot = robot_api.Robot(self.call)
        sys.stdout = sys.stderr = self
        sys.stdin = None
        self._namespace = {
            "__builtins__": guard.player_builtins(self._own_module),
            "robot": robot,
            **robot_api.ERRORS,
        }
        namespace = {**self._namespace, "__name__": "__main__"}
        time.sleep = robot.wait
        self._connection.send({"type": "code", "constructs": code_tools.constructs(source, files)})
        guard.arm()
        self._computing_since = time.monotonic()
        self._start_watch()
        result = {"type": "finished"}
        try:
            exec(compile(source, MAIN, "exec"), namespace)
        except SystemExit:
            pass
        except BaseException as error:  # игроку нужно показать любую ошибку
            result = self._report(error)
        self._computing_since = None
        self.flush()
        self._connection.send(result)

    def _report(self, error):
        """Сообщение игре об ошибке, которая остановила программу."""
        return {"type": "error", **errors.describe(error, self._files)}

    def _start_watch(self):
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        """Останавливает программу, которая слишком долго не обращается к роботу."""
        pause = threading.Event().wait
        while True:
            pause(FLUSH_PERIOD_S)
            self.flush()
            since = self._computing_since
            if since is not None and time.monotonic() - since > self._compute_limit:
                file, line, _ = self._where()
                self._connection.send({"type": "timeout", "file": file, "line": line})
                os._exit(3)

    # Атрибуты, которые print() и библиотеки ожидают у потока вывода.
    encoding = "utf-8"

    def isatty(self):
        return False


def main():
    port = int(os.environ.pop("BOTARENA_PORT"))
    token = os.environ.pop("BOTARENA_TOKEN")
    connection = Connection(port, token)
    request = connection.receive()
    texts.set_language(request.get("lang"))
    if request.get("mode") in code_tools.MODES:
        connection.send({"type": "tool", **code_tools.handle(request)})
        threading.Event().wait(5)
        os._exit(0)
    limits = request.get("limits", {})
    guard.limit_resources(int(limits.get("memory_mb", 512)))
    Session(connection, limits).run(request["code"], request.get("files", {}))
    # Дать игре прочитать последнее сообщение: она закроет соединение сама.
    threading.Event().wait(5)
    os._exit(0)


if __name__ == "__main__":
    main()
