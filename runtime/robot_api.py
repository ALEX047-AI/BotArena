"""Команды робота, доступные программе игрока как объект ``robot``."""

import json

from texts import t


class RobotError(Exception):
    """Робот не смог выполнить команду."""


class CollisionError(RobotError):
    """Робот упёрся в препятствие или край арены."""


class EnergyError(RobotError):
    """Не хватает заряда."""


class InventoryError(RobotError):
    """Нечего взять, нечего положить или нет места."""


class LockedError(RobotError):
    """Команда ещё не открыта."""


class EquipmentError(RobotError):
    """У робота нет оборудования для этой команды."""


ERRORS = {
    cls.__name__: cls
    for cls in (
        RobotError,
        CollisionError,
        EnergyError,
        InventoryError,
        LockedError,
        EquipmentError,
    )
}
MAX_MESSAGE = 2000


def _whole(name: str, value) -> int:
    """Проверить целое число. ``True`` и ``False`` числом шагов не считаются."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(
            f"{name}: " + t("нужно целое число, а получено", "a whole number is needed, got") + f" {value!r}"
        )
    return value


def _item(name: str, value) -> str | None:
    if value is not None and not isinstance(value, str):
        raise TypeError(
            f"{name}: " + t("нужно название предмета, а получено", "an item name is needed, got") + f" {value!r}"
        )
    return value


def _cells(value):
    """Списки клеток из JSON превратить в списки кортежей."""
    return [tuple(cell) for cell in value]


class Robot:
    """Робот игрока. Каждый метод ждёт, пока игра выполнит команду."""

    __slots__ = ("_call",)

    def __init__(self, call):
        object.__setattr__(self, "_call", call)

    def __setattr__(self, name, value):
        raise AttributeError(
            t(
                f"нельзя изменить robot.{name}: команда вызывается со скобками, robot.{name}()",
                f"robot.{name} cannot be changed: call the command with brackets, robot.{name}()",
            )
        )

    def __repr__(self):
        return t("<робот BotArena>", "<BotArena robot>")

    # --- Движение -------------------------------------------------------------------

    def move(self, steps: int = 1) -> int:
        """Проехать вперёд. Возвращает число пройденных клеток."""
        if _whole("move()", steps) < 0:
            raise ValueError(
                "move(): "
                + t("число шагов не может быть отрицательным", "the number of steps cannot be negative")
            )
        return self._call("move", steps) if steps else 0

    def move_forward(self) -> int:
        """Проехать одну клетку вперёд."""
        return self._call("move", 1)

    def move_to(self, x: int, y: int) -> int:
        """Автопилот: доехать до клетки (x, y). Возвращает число пройденных клеток."""
        return self._call("move_to", _whole("move_to()", x), _whole("move_to()", y))

    def turn(self, angle: int) -> None:
        """Повернуться на угол, кратный 90. Положительный угол — вправо."""
        if _whole("turn()", angle) % 90:
            raise ValueError(
                "turn(): "
                + t(
                    "угол должен делиться на 90, например 90 или -90",
                    "the angle must be a multiple of 90, for example 90 or -90",
                )
            )
        quarters = (angle // 90) % 4
        if quarters:
            self._call("turn", quarters)

    def turn_left(self) -> None:
        """Повернуться налево."""
        self._call("turn", 3)

    def turn_right(self) -> None:
        """Повернуться направо."""
        self._call("turn", 1)

    def wait(self, seconds: float = 1) -> None:
        """Подождать на месте."""
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise TypeError(
                "wait(): " + t("нужно число секунд, а получено", "a number of seconds is needed, got") + f" {seconds!r}"
            )
        if not 0 <= seconds <= 60:
            raise ValueError(
                "wait(): " + t("можно ждать от 0 до 60 секунд", "you can wait from 0 to 60 seconds")
            )
        self._call("wait", seconds)

    # --- Предметы и устройства --------------------------------------------------------

    def collect(self) -> str:
        """Взять предмет из своей клетки. Возвращает название предмета."""
        return self._call("collect")

    def drop(self, item: str | None = None) -> str:
        """Положить предмет в свою клетку: указанный или взятый последним."""
        return self._call("drop", _item("drop()", item))

    def pick_up(self) -> str:
        """Захватом взять предмет из клетки впереди. Работает и с полкой."""
        return self._call("pick_up")

    def place(self, item: str | None = None) -> str:
        """Захватом положить предмет в клетку впереди."""
        return self._call("place", _item("place()", item))

    def press(self) -> bool:
        """Нажать переключатель в своей клетке. Возвращает True, если он включился."""
        return self._call("press")

    def interact(self):
        """Прочитать терминал или нажать переключатель в своей клетке."""
        return self._call("interact")

    def repair(self) -> bool:
        """Починить сломанное устройство в своей клетке или впереди."""
        return self._call("repair")

    def charge(self) -> int:
        """Зарядиться на зарядной станции. Возвращает новый заряд."""
        return self._call("charge")

    # --- Сообщения --------------------------------------------------------------------

    def say(self, *values) -> None:
        """Показать сообщение над роботом."""
        self._call("say", " ".join(str(value) for value in values)[:200])

    def send(self, message) -> None:
        """Отправить данные остальным своим роботам."""
        try:
            size = len(json.dumps(message))
        except (TypeError, ValueError):
            raise TypeError(
                "send(): "
                + t(
                    "отправить можно числа, строки, списки и словари",
                    "only numbers, strings, lists and dictionaries can be sent",
                )
            ) from None
        if size > MAX_MESSAGE:
            raise ValueError("send(): " + t("сообщение слишком длинное", "the message is too long"))
        self._call("send", message)

    def receive(self):
        """Взять следующее сообщение от другого робота или None."""
        return self._call("receive")

    def robot_id(self) -> int:
        """Номер этого робота, начиная с 0."""
        return self._call("robot_id")

    # --- Датчики ----------------------------------------------------------------------

    def position(self) -> tuple[int, int]:
        """Клетка робота: (x, y)."""
        return tuple(self._call("position"))

    def direction(self) -> str:
        """Куда смотрит робот: "north", "east", "south" или "west"."""
        return self._call("direction")

    def energy(self) -> int:
        """Заряд батареи."""
        return self._call("energy")

    def inventory(self) -> list[str]:
        """Список предметов в багажнике."""
        return list(self._call("inventory"))

    def capacity(self) -> int:
        """Сколько предметов помещается в багажник."""
        return self._call("capacity")

    def obstacle_ahead(self) -> bool:
        """True, если следующая клетка закрыта."""
        return self._call("obstacle_ahead")

    def resource_here(self) -> bool:
        """True, если в клетке робота есть предмет."""
        return self._call("resource_here")

    def at_goal(self) -> bool:
        """True, если робот стоит на контрольной точке."""
        return self._call("at_goal")

    def tile(self) -> str | None:
        """Цвет плитки под роботом, например "blue", или None."""
        return self._call("tile")

    def measure(self) -> int:
        """Уровень излучения в клетке робота."""
        return self._call("measure")

    def scan(self) -> dict:
        """Что вокруг: словарь с ключами here, ahead, left, right, distance."""
        return self._call("scan")

    def detect(self) -> list[tuple[int, int, str]]:
        """Предметы поблизости: список (x, y, название), начиная с ближайшего."""
        return _cells(self._call("detect"))

    def radar(self) -> dict:
        """Карта арены: размер, стены, предметы, цели и другие объекты."""
        data = self._call("radar")
        return {key: tuple(value) if key == "size" else _cells(value) for key, value in data.items()}
