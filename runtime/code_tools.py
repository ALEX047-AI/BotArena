"""Работа с текстом программы без её запуска: конструкции, оформление, разбор для наставника."""

import ast
import io
import keyword
import tokenize

import errors
import robot_api
from texts import t

MODES = ("format", "analyze")
ACTIONS = {
    "move", "move_forward", "move_to", "turn", "turn_left", "turn_right", "collect", "drop",
    "pick_up", "place", "press", "interact", "repair", "charge", "wait",
}
COMMANDS = {name for name in dir(robot_api.Robot) if not name.startswith("_")}


def handle(request):
    source = request["code"]
    if request["mode"] == "format":
        return format_code(source)
    return analyze(source)


# --- Конструкции --------------------------------------------------------------------


def constructs(source, files=None):
    """Какие учебные конструкции есть в программе. При ошибке синтаксиса — пустой список."""
    found = set()
    for text in [source, *(files or {}).values()]:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            found.update(_names(node))
    return sorted(found)


def _names(node):
    simple = {
        ast.For: "for", ast.While: "while", ast.If: "if", ast.Return: "return", ast.Try: "try",
        ast.ClassDef: "class", ast.JoinedStr: "fstring", ast.BoolOp: "logic", ast.Compare: "compare",
        ast.Assign: "variable", ast.AugAssign: "counter", ast.Import: "import",
        ast.ImportFrom: "import", ast.List: "list", ast.ListComp: "list", ast.Dict: "dict",
        ast.DictComp: "dict", ast.Tuple: "tuple", ast.Set: "set", ast.Subscript: "index",
        ast.BinOp: "math", ast.Lambda: "lambda",
    }
    if type(node) in simple:
        yield simple[type(node)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield "logic"
    if isinstance(node, ast.If) and node.orelse:
        nested = len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)
        yield "elif" if nested else "else"
    if isinstance(node, ast.FunctionDef):
        yield "def"
        if node.args.args:
            yield "parameters"
    if isinstance(node, (ast.For, ast.While)):
        inner = (child for child in ast.walk(node) if child is not node)
        if any(isinstance(child, (ast.For, ast.While)) for child in inner):
            yield "nested_loop"


# --- Оформление ---------------------------------------------------------------------


def format_code(source):
    """Выровнять отступы и пробелы. Смысл программы проверяется сравнением деревьев."""
    try:
        before = ast.dump(ast.parse(source))
    except (SyntaxError, ValueError) as error:
        return {"ok": False, "error": errors.describe(error, {"<unknown>": source, "<main>": source})}
    result = _tidy(source)
    try:
        same = ast.dump(ast.parse(result)) == before
    except (SyntaxError, ValueError):
        same = False
    return {"ok": True, "code": result if same else source}


def _tidy(source):
    text = source.replace("\r\n", "\n")
    if not text.endswith("\n"):
        text += "\n"
    originals = text.split("\n")
    logical, depth, result, blank = [], 0, [], 0
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.INDENT:
            depth += 1
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER):
            logical.append(token)
        elif logical:
            comment = logical[0].type == tokenize.COMMENT
            if token.type == tokenize.NL and not comment:
                continue  # перенос строки внутри скобок
            first, last = logical[0].start[0], logical[-1].end[0]
            if comment:
                # Комментарий стоит до смены отступа: берётся отступ следующей строки.
                result.append((depth, (None, logical[0].string)))
            elif first == last:
                result.append((depth, _join(logical)))
            else:
                result.append((depth, originals[first - 1 : last]))
            logical, blank = [], 0
        elif token.type == tokenize.NL:
            blank += 1
            if blank <= 2 and result:
                result.append((0, ""))
    return _assemble(result)


def _assemble(result):
    output = []
    for index, (depth, body) in enumerate(result):
        if isinstance(body, tuple):
            following = next(
                (item for item in result[index + 1 :] if item[1] != "" and not isinstance(item[1], tuple)),
                None,
            )
            depth = following[0] if following else depth
            body = body[1]
        if isinstance(body, list):
            shift = "    " * depth
            head = body[0].lstrip()
            output.append(shift + head.rstrip())
            # Строки внутри скобок и тройных кавычек остаются как были.
            output.extend(body[1:])
        else:
            output.append(("    " * depth + body).rstrip())
    while output and output[-1] == "":
        output.pop()
    return "\n".join(output) + "\n"


_NO_SPACE_BEFORE = {",", ")", "]", "}", ":", ";", "."}
_NO_SPACE_AFTER = {"(", "[", "{", ".", "~"}
_SPACED = {
    "=", "==", "!=", "<", ">", "<=", ">=", "+", "-", "*", "/", "//", "%", "**", "+=", "-=", "*=",
    "/=", "//=", "%=", "**=", "->", "|", "&", "^", "<<", ">>", ":=", "|=", "&=",
}


def _join(tokens):
    text, brackets, previous, unary = "", [], None, False
    in_text = 0
    for token in tokens:
        value = token.string
        if in_text or token.type == getattr(tokenize, "FSTRING_START", -1):
            # Внутренность f-строки переносится дословно.
            gap = "" if not in_text else " " * (token.start[1] - previous.end[1])
            if not in_text and _needs_gap(text, previous, token, brackets, unary):
                gap = " "
            if token.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
                value = token.line[token.start[1] : token.end[1]]
            text += gap + value
            in_text += (token.type == tokenize.FSTRING_START) - (token.type == tokenize.FSTRING_END)
            previous, unary = token, False
            continue
        if token.type == tokenize.COMMENT:
            text += ("  " if text else "") + value
            previous = token
            continue
        if _needs_gap(text, previous, token, brackets, unary):
            text += " "
        text += value
        unary = value in {"-", "+", "*", "**"} and (
            previous is None
            or previous.string in _SPACED | _NO_SPACE_AFTER | {",", ":"}
            or keyword.iskeyword(previous.string)
            and previous.string not in {"True", "False", "None"}
        )
        if value in "([{" and value:
            brackets.append(value)
        elif value in ")]}" and value and brackets:
            brackets.pop()
        previous = token
    return text


def _needs_gap(text, previous, token, brackets, unary):
    if not text or previous is None:
        return False
    value, last = token.string, previous.string
    if unary or last in _NO_SPACE_AFTER:
        return False
    if value in _NO_SPACE_BEFORE:
        return False
    if last == ",":
        return True
    if last == ":":
        return not brackets or brackets[-1] == "{"
    if "=" in (value, last) and brackets and brackets[-1] == "(":
        return False
    if value in _SPACED or last in _SPACED:
        return True
    if value in {"(", "["}:
        is_word = keyword.iskeyword(last) and last not in {"True", "False", "None"}
        return is_word or last in _SPACED
    return True


# --- Разбор для наставника ------------------------------------------------------------


def analyze(source):
    """Замечания по программе и объяснение каждой строки."""
    try:
        tree = ast.parse(source, "<main>")
    except (SyntaxError, ValueError) as error:
        return {"ok": False, "error": errors.describe(error, {"<main>": source}), "notes": [], "lines": []}
    notes = []
    for check in (_forgotten_brackets, _endless_loops, _idle_loops, _frozen_condition, _unused, _repeats,
                  _after_exit, _bool_compare, _index_loop):
        notes.extend(check(tree))
    notes.sort(key=lambda note: note["line"])
    return {
        "ok": True, "error": None, "notes": notes[:12], "lines": explain(tree),
        "constructs": constructs(source),
    }


def _note(level, line, russian, english):
    return {"level": level, "line": line, "text": t(russian, english)}


def _robot_command(node):
    """Имя команды, если узел — вызов robot.команда()."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        owner = node.func.value
        if isinstance(owner, ast.Name) and owner.id == "robot":
            return node.func.attr
    return None


def _forgotten_brackets(tree):
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "robot"
            and node.attr in COMMANDS
            and id(node) not in called
        ):
            yield _note(
                "error", node.lineno,
                f"После robot.{node.attr} нет скобок, поэтому команда не выполняется. Нужно robot.{node.attr}().",
                f"There are no brackets after robot.{node.attr}, so the command does not run. "
                f"Write robot.{node.attr}().",
            )


def _always_true(node):
    return isinstance(node, ast.Constant) and bool(node.value)


def _endless_loops(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.While) and _always_true(node.test):
            leaves = any(isinstance(child, (ast.Break, ast.Return, ast.Raise)) for child in ast.walk(node))
            if not leaves:
                yield _note(
                    "tip", node.lineno,
                    "Этот цикл сам не закончится. Для фабрики это нормально, а в задании нужен break или условие.",
                    "This loop never ends by itself. That is fine for a factory, "
                    "but a task needs break or a condition.",
                )


def _calls_action(node, functions, depth=0):
    for child in ast.walk(node):
        if _robot_command(child) in ACTIONS:
            return True
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and depth < 5:
            body = functions.get(child.func.id)
            if body is not None and _calls_action(body, functions, depth + 1):
                return True
    return False


def _idle_loops(tree):
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.While):
            continue
        asks = any(_robot_command(child) in COMMANDS - ACTIONS for child in ast.walk(node.test))
        if asks and not _calls_action(node, functions):
            yield _note(
                "error", node.lineno,
                "Условие цикла спрашивает датчик, но внутри цикла робот ничего не делает. "
                "Показания не изменятся, и цикл не закончится.",
                "The loop condition reads a sensor, but the robot does nothing inside the loop. "
                "The reading will not change and the loop will not end.",
            )


def _frozen_condition(tree):
    for node in ast.walk(tree):
        if not isinstance(node, ast.While) or any(isinstance(c, ast.Call) for c in ast.walk(node.test)):
            continue
        names = {child.id for child in ast.walk(node.test) if isinstance(child, ast.Name)}
        if not names or any(isinstance(c, (ast.Break, ast.Return)) for c in ast.walk(node)):
            continue
        changed = set()
        for child in ast.walk(ast.Module(node.body, [])):
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                changed.add(child.id)
            elif isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute):
                changed.update(n.id for n in ast.walk(child.func) if isinstance(n, ast.Name))
        if not names & changed:
            listed = ", ".join(sorted(names))
            yield _note(
                "error", node.lineno,
                f"Внутри цикла не меняется то, от чего зависит условие: {listed}. Цикл не закончится.",
                f"Nothing inside the loop changes what the condition depends on: {listed}. "
                "The loop will not end.",
            )


def _unused(tree):
    stored, loaded, defined = {}, set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                stored.setdefault(node.id, node.lineno)
            else:
                loaded.add(node.id)
        elif isinstance(node, ast.FunctionDef):
            defined[node.name] = node.lineno
    loops = {
        child.id
        for node in ast.walk(tree)
        if isinstance(node, (ast.For, ast.comprehension))
        for child in ast.walk(node.target)
        if isinstance(child, ast.Name)
    }
    for name, line in stored.items():
        if name not in loaded and name not in loops and not name.startswith("_"):
            yield _note(
                "tip", line,
                f"Переменная {name} получает значение, но дальше не используется.",
                f"The variable {name} gets a value but is never used.",
            )
    for name, line in defined.items():
        if name not in loaded:
            yield _note(
                "error", line,
                f"Функция {name} описана, но нигде не вызвана, поэтому её команды не выполнятся.",
                f"The function {name} is defined but never called, so its commands will not run.",
            )


def _repeats(tree):
    """Одинаковые группы команд подряд — повод для цикла."""
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        dumps = [ast.dump(item) for item in body]
        start = 0
        while start < len(body):
            best = None
            for size in range(1, 6):
                count = 1
                while dumps[start : start + size] == dumps[start + size * count : start + size * (count + 1)]:
                    count += 1
                if count >= 3 and size * count > (best[0] * best[1] if best else 0):
                    best = (size, count)
            if best:
                size, count = best
                yield _note(
                    "tip", body[start].lineno,
                    f"Одинаковые команды повторяются {count} раза подряд или больше. "
                    f"Их можно записать циклом: for i in range({count}):",
                    f"The same commands repeat {count} times in a row. "
                    f"A loop can do it: for i in range({count}):",
                )
                start += size * count
            else:
                start += 1


def _after_exit(tree):
    for node in ast.walk(tree):
        for field in ("body", "orelse"):
            body = getattr(node, field, None)
            if not isinstance(body, list):
                continue
            for item, following in zip(body, body[1:]):
                if isinstance(item, (ast.Return, ast.Break, ast.Continue, ast.Raise)):
                    yield _note(
                        "error", following.lineno,
                        "Эта строка никогда не выполнится: перед ней стоит выход из функции или цикла.",
                        "This line never runs: the function or loop is left just before it.",
                    )


def _bool_compare(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.Eq, ast.Is)):
            right = node.comparators[0]
            if isinstance(right, ast.Constant) and right.value is True:
                text = ast.unparse(node.left)
                yield _note(
                    "tip", node.lineno,
                    f"Сравнивать с True не нужно: достаточно написать {text}.",
                    f"There is no need to compare with True: just write {text}.",
                )


def _index_loop(tree):
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.For)
            and isinstance(node.iter, ast.Call)
            and ast.unparse(node.iter.func) == "range"
            and len(node.iter.args) == 1
            and isinstance(node.iter.args[0], ast.Call)
            and ast.unparse(node.iter.args[0].func) == "len"
        ):
            name = ast.unparse(node.iter.args[0].args[0])
            yield _note(
                "tip", node.lineno,
                f"Если номер элемента не нужен, список проще перебрать так: for item in {name}:",
                f"If you do not need the index, loop over the list directly: for item in {name}:",
            )


# --- Объяснение строк -----------------------------------------------------------------


def explain(tree):
    lines = []
    _explain_block(tree.body, lines)
    return [[line, text] for line, text in lines[:60]]


def _explain_block(body, lines):
    for node in body:
        text = _sentence(node)
        if text:
            lines.append((node.lineno, text))
        for field in ("body", "orelse", "finalbody"):
            inner = getattr(node, field, None)
            if isinstance(inner, list) and not isinstance(node, ast.Lambda):
                if field == "orelse" and inner and not isinstance(inner[0], ast.If):
                    otherwise = t("Иначе, если условие неверно:", "Otherwise, if the condition is false:")
                    lines.append((inner[0].lineno, otherwise))
                _explain_block(inner, lines)
        for handler in getattr(node, "handlers", []):
            kind = ast.unparse(handler.type) if handler.type else t("любая ошибка", "any error")
            lines.append((handler.lineno, t(f"Если случится {kind}, выполнить:", f"If {kind} happens, do:")))
            _explain_block(handler.body, lines)


def _sentence(node):
    code = ast.unparse
    match node:
        case ast.Expr(value=ast.Constant(value=str())):
            return t("Описание для людей, Python его не выполняет.", "A note for people, Python does not run it.")
        case ast.Expr(value=ast.Call()) as item:
            return _call_sentence(item.value)
        case ast.Assign():
            names = ", ".join(code(target) for target in node.targets)
            return t(f"Запомнить под именем {names} значение: {code(node.value)}.",
                     f"Store under the name {names} the value: {code(node.value)}.")
        case ast.AugAssign():
            name = code(node.target)
            return t(f"Изменить {name}: новое значение вычисляется из старого и {code(node.value)}.",
                     f"Change {name}: the new value is computed from the old one and {code(node.value)}.")
        case ast.For(iter=ast.Call(func=ast.Name(id="range"), args=[count])):
            return t(f"Повторить {code(count)} раз. {code(node.target)} считает от 0.",
                     f"Repeat {code(count)} times. {code(node.target)} counts from 0.")
        case ast.For():
            return t(f"Взять по очереди каждый элемент из {code(node.iter)} и назвать его {code(node.target)}.",
                     f"Take each element of {code(node.iter)} in turn and call it {code(node.target)}.")
        case ast.While() if _always_true(node.test):
            return t("Повторять без конца, пока не встретится break.", "Repeat forever until break.")
        case ast.While():
            return t(f"Повторять, пока верно: {code(node.test)}.", f"Repeat while this is true: {code(node.test)}.")
        case ast.If():
            return t(f"Проверить условие: {code(node.test)}. Если верно, выполнить строки с отступом.",
                     f"Check the condition: {code(node.test)}. If it is true, run the indented lines.")
        case ast.FunctionDef():
            names = ", ".join(item.arg for item in node.args.args)
            tail = t(f" с параметрами {names}", f" with parameters {names}") if names else ""
            return t(f"Описать функцию {node.name}{tail}. Она сработает только при вызове.",
                     f"Define the function {node.name}{tail}. It runs only when called.")
        case ast.Return():
            value = code(node.value) if node.value else "None"
            return t(f"Закончить функцию и вернуть {value}.", f"Leave the function and return {value}.")
        case ast.Break():
            return t("Выйти из цикла.", "Leave the loop.")
        case ast.Continue():
            return t("Сразу перейти к следующему повторению.", "Go straight to the next repetition.")
        case ast.Import() | ast.ImportFrom():
            return t("Подключить готовые функции: ", "Bring in ready-made functions: ") + code(node)
        case ast.Try():
            return t("Попробовать выполнить строки и перехватить ошибку.", "Try the lines and catch an error.")
        case ast.Pass():
            return t("Ничего не делать.", "Do nothing.")
    return code(node).split("\n")[0]


def _call_sentence(call):
    command = _robot_command(call)
    values = ", ".join(ast.unparse(item) for item in call.args)
    texts = {
        "move": (f"Проехать вперёд, клеток: {values or 1}.", f"Drive forward, cells: {values or 1}."),
        "move_forward": ("Проехать одну клетку вперёд.", "Drive one cell forward."),
        "move_to": (f"Доехать на автопилоте до клетки ({values}).", f"Drive on autopilot to the cell ({values})."),
        "turn_left": ("Повернуть налево.", "Turn left."),
        "turn_right": ("Повернуть направо.", "Turn right."),
        "turn": (f"Повернуть на {values} градусов, плюс — вправо.", f"Turn by {values} degrees, plus means right."),
        "collect": ("Взять предмет из своей клетки.", "Take the item from the robot's cell."),
        "drop": ("Положить предмет в свою клетку.", "Put an item into the robot's cell."),
        "pick_up": ("Взять захватом предмет впереди.", "Grab the item ahead."),
        "place": ("Положить захватом предмет вперёд.", "Place an item ahead."),
        "press": ("Нажать переключатель.", "Press the switch."),
        "interact": ("Обратиться к терминалу или переключателю.", "Use the terminal or the switch."),
        "repair": ("Починить устройство.", "Repair the device."),
        "charge": ("Зарядиться на станции.", "Charge at the station."),
        "wait": (f"Подождать, секунд: {values or 1}.", f"Wait, seconds: {values or 1}."),
        "say": (f"Сказать: {values}.", f"Say: {values}."),
        "send": (f"Отправить другим роботам: {values}.", f"Send to the other robots: {values}."),
    }
    if command in texts:
        return t(*texts[command])
    name = ast.unparse(call.func)
    if name == "print":
        return t(f"Напечатать в панели вывода: {values}.", f"Print to the output panel: {values}.")
    return t(f"Вызвать {name}" + (f" с параметрами {values}." if values else "."),
             f"Call {name}" + (f" with {values}." if values else "."))
