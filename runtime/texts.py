"""Язык сообщений исполнителя. Его выбирает игра при запуске программы."""

_language = "ru"


def set_language(code):
    global _language
    _language = "en" if code == "en" else "ru"


def t(russian, english):
    """Вернуть вариант текста на выбранном языке."""
    return english if _language == "en" else russian
