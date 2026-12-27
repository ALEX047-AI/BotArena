"""Исполнитель программ игрока в браузере.

Работает внутри Pyodide в отдельном Web Worker. Команды робота и сообщения об
ошибках те же, что на компьютере: отличается только способ связи с игрой.
"""

import json

import code_tools
import errors
import texts
from botarena_runtime import Session


class WebConnection:
    """Обмен сообщениями с игрой через функции рабочего потока браузера."""

    def __init__(self, post, wait):
        self._post = post
        self._wait = wait

    def send(self, message):
        self._post(json.dumps(message, ensure_ascii=False))

    def receive(self):
        return json.loads(self._wait())


class WebSession(Session):
    """Запуск без вспомогательного потока: за временем следит страница."""

    def _start_watch(self):
        pass

    def _report(self, error):
        # Страница прерывает слишком долгие вычисления как нажатие Ctrl+C.
        if isinstance(error, KeyboardInterrupt):
            place = errors.describe(error, self._files)
            return {"type": "timeout", "file": place.get("file", "main"), "line": place["line"]}
        return super()._report(error)


def main(request_text, post, wait):
    request = json.loads(request_text)
    connection = WebConnection(post, wait)
    texts.set_language(request.get("lang"))
    if request.get("mode") in code_tools.MODES:
        connection.send({"type": "tool", **code_tools.handle(request)})
        return
    WebSession(connection, request.get("limits", {})).run(request["code"], request.get("files", {}))
