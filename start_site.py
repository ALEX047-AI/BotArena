"""Локальный сайт BotArena для проверки: python start_site.py [порт] [--plain]."""

import functools
import http.server
import pathlib
import sys

TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
         ".webmanifest": "application/manifest+json"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **TYPES}

    def end_headers(self):
        if "--plain" not in sys.argv:  # --plain: как обычный хостинг, без изоляции страницы
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8060
    folder = pathlib.Path(__file__).resolve().parent
    print(f"BotArena: http://localhost:{port}  (Ctrl+C — остановить)")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(folder)))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
