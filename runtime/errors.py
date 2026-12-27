"""Понятные объяснения ошибок Python. Исходное сообщение всегда сохраняется."""

import difflib
import re
import traceback

import guard
import robot_api
from texts import t

#: (тип ошибки, образец сообщения, (объяснение ru, en), (что проверить ru, en)).
#: Берётся первое совпадение.
RULES = (
    (
        "SyntaxError",
        r"expected ':'",
        ("В конце строки не хватает двоеточия.", "A colon is missing at the end of the line."),
        ("После if, else, for, while и def ставится двоеточие.", "Put a colon after if, else, for, while and def."),
    ),
    (
        "SyntaxError",
        r"was never closed|unexpected EOF",
        ("Скобка открыта, но не закрыта.", "A bracket is opened but never closed."),
        ("Посчитайте открывающие и закрывающие скобки в этой строке и выше.", "Count opening and closing brackets on this line and above."),
    ),
    (
        "SyntaxError",
        r"unmatched|does not match",
        ("Лишняя или неподходящая закрывающая скобка.", "There is an extra or mismatched closing bracket."),
        ("Проверьте, что у каждой закрывающей скобки есть своя открывающая.", "Check that every closing bracket has its opening one."),
    ),
    (
        "SyntaxError",
        r"unterminated .*string",
        ("Строка в кавычках не закончена.", "A string in quotes is not finished."),
        ("Поставьте вторую кавычку, такую же, как первая.", "Add the second quote, the same kind as the first."),
    ),
    (
        "SyntaxError",
        r"Maybe you meant '=='|cannot assign to",
        ("Знак = присваивает значение, а здесь нужно сравнение или другое имя.", "The = sign assigns a value, but a comparison or another name is needed here."),
        ("Для сравнения используйте два знака равенства: ==.", "Use two equals signs to compare: ==."),
    ),
    (
        "SyntaxError",
        r"invalid character|invalid non-printable",
        ("В программе есть символ, который Python не понимает.", "The program contains a character Python does not understand."),
        ("Частая причина — кавычки «ёлочки», длинное тире или русская буква в команде.", "Common causes are curly quotes, a long dash or a non-Latin letter in a command."),
    ),
    (
        "SyntaxError",
        r"outside (function|loop)",
        ("Эта команда работает только внутри функции или цикла.", "This statement works only inside a function or a loop."),
        ("Проверьте отступы: возможно, строка оказалась снаружи.", "Check the indentation: the line may have ended up outside."),
    ),
    (
        "TabError",
        r"",
        ("В отступах смешаны табуляция и пробелы.", "Tabs and spaces are mixed in the indentation."),
        ("Сделайте отступы одинаковыми: четыре пробела.", "Use the same indentation everywhere: four spaces."),
    ),
    (
        "IndentationError",
        r"expected an indented block",
        ("После двоеточия нужна строка с отступом.", "An indented line is needed after the colon."),
        ("Сдвиньте команды, которые относятся к этому блоку, на четыре пробела.", "Move the commands of this block four spaces to the right."),
    ),
    (
        "IndentationError",
        r"",
        ("Отступ строки не совпадает с соседними.", "The indentation does not match the neighbouring lines."),
        ("Строки одного блока должны начинаться на одном уровне.", "Lines of one block must start at the same level."),
    ),
    (
        "SyntaxError",
        r"",
        ("Python не может разобрать эту строку.", "Python cannot read this line."),
        ("Проверьте скобки, кавычки, двоеточия и запятые, а также конец предыдущей строки.", "Check brackets, quotes, colons and commas, and the end of the previous line."),
    ),
    (
        "UnboundLocalError",
        r"",
        ("Переменная внутри функции используется раньше, чем получила значение.", "A variable inside a function is used before it gets a value."),
        ("Передайте её в функцию как параметр или присвойте значение до использования.", "Pass it to the function as a parameter or assign it first."),
    ),
    (
        "NameError",
        r"",
        ("Python не знает такого имени.", "Python does not know this name."),
        ("Проверьте написание. Переменной нужно присвоить значение до использования.", "Check the spelling. A variable needs a value before it is used."),
    ),
    (
        "TypeError",
        r"missing \d+ required|takes .* positional|unexpected keyword",
        ("Функция вызвана с неверным количеством параметров.", "The function is called with the wrong number of arguments."),
        ("Сравните скобки в вызове с тем, как функция описана.", "Compare the brackets of the call with the function definition."),
    ),
    (
        "TypeError",
        r"not callable",
        ("Скобки стоят после значения, которое не является функцией.", "There are brackets after a value that is not a function."),
        ("Возможно, имя функции занято переменной или пропущен знак умножения.", "A variable may have taken the function name, or a multiplication sign is missing."),
    ),
    (
        "TypeError",
        r"can only concatenate|unsupported operand|must be str",
        ("Действие применено к данным разных типов, например к строке и числу.", "The operation is applied to different types, for example a string and a number."),
        ("Преобразуйте число в строку через str() или строку в число через int().", "Turn a number into a string with str() or a string into a number with int()."),
    ),
    (
        "TypeError",
        r"not supported between",
        ("Сравниваются данные разных типов.", "Values of different types are being compared."),
        ("Посмотрите через print(), что лежит в каждой переменной.", "Use print() to see what each variable holds."),
    ),
    (
        "TypeError",
        r"",
        ("Значение имеет не тот тип, который здесь нужен.", "The value has a type that does not fit here."),
        ("Посмотрите через print(), что лежит в переменных этой строки.", "Use print() to see what the variables on this line hold."),
    ),
    (
        "ZeroDivisionError",
        r"",
        ("На ноль делить нельзя.", "You cannot divide by zero."),
        ("Проверьте делитель условием if до деления.", "Check the divisor with if before dividing."),
    ),
    (
        "IndexError",
        r"",
        ("В списке нет элемента с таким номером.", "The list has no element with this number."),
        ("Номера начинаются с 0, последний элемент имеет номер len(список) - 1.", "Numbering starts at 0, the last element is len(list) - 1."),
    ),
    (
        "KeyError",
        r"",
        ("В словаре нет такого ключа.", "The dictionary has no such key."),
        ("Проверьте ключ через in или возьмите значение методом get().", "Check the key with in or use the get() method."),
    ),
    (
        "ValueError",
        r"",
        ("Тип значения верный, но само значение не подходит.", "The type is right but the value does not fit."),
        ("Прочитайте сообщение: в нём указано, какое значение ожидалось.", "Read the message: it says which value was expected."),
    ),
    (
        "RecursionError",
        r"",
        ("Функция вызывает саму себя слишком много раз.", "The function calls itself too many times."),
        ("Добавьте условие, при котором функция завершается без нового вызова.", "Add a condition that ends the function without another call."),
    ),
    (
        "MemoryError",
        r"",
        ("Программе не хватило памяти.", "The program ran out of memory."),
        ("Проверьте, не растёт ли список или число внутри цикла без остановки.", "Check whether a list or a number grows in an endless loop."),
    ),
    (
        "OutputLimitError",
        r"",
        ("Программа печатает слишком много.", "The program prints too much."),
        ("Проверьте, не стоит ли print() внутри бесконечного цикла.", "Check whether print() is inside an endless loop."),
    ),
    (
        "CollisionError",
        r"",
        ("Робот не может ехать дальше: впереди препятствие.", "The robot cannot go further: there is an obstacle ahead."),
        ("Посчитайте клетки до препятствия или проверьте путь через robot.obstacle_ahead().", "Count the cells to the obstacle or check the way with robot.obstacle_ahead()."),
    ),
    (
        "EnergyError",
        r"",
        ("Батарея разряжена.", "The battery is empty."),
        ("Сократите маршрут или заедьте на зарядную станцию и вызовите robot.charge().", "Shorten the route or visit a charging station and call robot.charge()."),
    ),
    (
        "InventoryError",
        r"",
        ("Действие с предметом сейчас невозможно.", "This action with an item is not possible now."),
        ("Проверьте клетку через robot.resource_here(), а багажник через robot.inventory().", "Check the cell with robot.resource_here() and the cargo with robot.inventory()."),
    ),
    (
        "LockedError",
        r"",
        ("Эта команда ещё не открыта.", "This command is not unlocked yet."),
        ("Пройдите следующие уроки или решите задачу уже открытыми командами.", "Complete the next lessons or use the commands you already have."),
    ),
    (
        "EquipmentError",
        r"",
        ("У этого робота нет нужного оборудования.", "This robot does not have the equipment."),
        (
            "Выберите другого робота, поставьте модуль или обойдитесь другими командами.",
            "Choose another robot, install a module or use other commands.",
        ),
    ),
    (
        "PermissionError",
        r"",
        ("Программам робота нельзя работать с файлами, сетью и другими программами.", "Robot programs may not use files, the network or other programs."),
        ("Для вывода используйте print() или robot.say().", "Use print() or robot.say() for output."),
    ),
)


def describe(error, files):
    """Сведения об ошибке для игры: тип, строка, исходный текст и объяснение."""
    kind = type(error).__name__
    message = str(error)
    name, line, column = "main", 0, 0
    if isinstance(error, SyntaxError):
        message = error.msg
        if error.filename in files:
            name = error.filename
            line, column = error.lineno or 0, error.offset or 0
    else:
        frames = [
            frame
            for frame in traceback.extract_tb(error.__traceback__)
            if frame.filename in files
        ]
        if frames:
            name, line = frames[-1].filename, frames[-1].lineno or 0
    lines = files.get(name, "").splitlines()
    text = lines[line - 1].strip() if 0 < line <= len(lines) else ""
    explanation, hint = _explain(error, kind, message)
    return {
        "kind": kind,
        "file": name.strip("<>"),
        "message": message[:500],
        "line": line,
        "column": column,
        "text": text[:200],
        "explanation": explanation,
        "hint": hint,
    }


def _explain(error, kind, message):
    if isinstance(error, AttributeError) and "Robot" in message:
        return _unknown_command(error)
    if isinstance(error, ImportError):
        return (
            t("Этот модуль в программах робота недоступен.", "Robot programs cannot use this module."),
            t("Можно использовать: ", "Available modules: ") + ", ".join(sorted(guard.ALLOWED_MODULES)) + ".",
        )
    for expected, pattern, explanation, hint in RULES:
        if kind == expected and re.search(pattern, message):
            if kind == "NameError":
                return t(*explanation), _similar_name(error) or t(*hint)
            return t(*explanation), t(*hint)
    if isinstance(error, robot_api.RobotError):
        return (
            t("Робот не смог выполнить команду.", "The robot could not carry out the command."),
            t("Причина указана в сообщении.", "The message explains why."),
        )
    if isinstance(error, AttributeError):
        return (
            t(
                "У этого значения нет такого свойства или метода.",
                "This value has no such attribute or method.",
            ),
            t(
                "Проверьте написание после точки и тип значения.",
                "Check the spelling after the dot and the type of the value.",
            ),
        )
    return (
        t("Во время работы программы произошла ошибка.", "An error happened while the program was running."),
        t(
            "Прочитайте сообщение и посмотрите на указанную строку.",
            "Read the message and look at the marked line.",
        ),
    )


def _unknown_command(error):
    name = getattr(error, "name", None) or ""
    commands = [item for item in dir(robot_api.Robot) if not item.startswith("_")]
    close = difflib.get_close_matches(name, commands, n=1, cutoff=0.6)
    if close:
        hint = t("Возможно, нужна команда", "Perhaps you need") + f" robot.{close[0]}()."
    else:
        hint = t("Список команд есть в справочнике.", "See the command reference for the list.")
    return t("У робота нет такой команды.", "The robot has no such command."), hint


def _similar_name(error):
    name = getattr(error, "name", None) or ""
    known = {"robot", "print", "range", "len", "True", "False", "None", "for", "while"}
    frame = error.__traceback__
    while frame is not None and frame.tb_next is not None:
        frame = frame.tb_next
    if frame is not None:
        known |= {key for key in frame.tb_frame.f_globals if not key.startswith("_")}
        known |= set(frame.tb_frame.f_locals)
    close = difflib.get_close_matches(name, sorted(known), n=1, cutoff=0.6)
    return t("Возможно, имелось в виду", "Perhaps you meant") + f" «{close[0]}»." if close else ""
