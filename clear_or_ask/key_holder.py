"""Keeps the key in the memory of one program, so that it is pasted once and never written down.

It asks for the key in a window and passes requests on to Gemini. Only this computer can reach it, only for the two
models of this project, and never from a web page. Closing the program forgets the key."""
from __future__ import annotations

import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .ai import GOOGLE, READER, SECOND

PORT = 8769
ADDRESS = f"http://127.0.0.1:{PORT}"


def is_open() -> bool:
    try:
        with urllib.request.urlopen(f"{ADDRESS}/ready", timeout=2) as answer:
            return answer.read() == b"clear-or-ask"
    except OSError:
        return False


def hold(key: str, port: int = PORT) -> ThreadingHTTPServer:
    allowed = {f"/{model}:generateContent" for model in (READER, SECOND)}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self.answer(200, b"clear-or-ask") if self.path == "/ready" else self.answer(404, b"{}")

        def do_POST(self) -> None:
            if self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site") or self.path not in allowed:
                return self.answer(403, b"{}")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            request = urllib.request.Request(GOOGLE + self.path, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(request, timeout=110) as response:
                    self.answer(200, response.read())
            except urllib.error.HTTPError as error:
                self.answer(error.code, error.read())
            except OSError:
                self.answer(504, b"{}")

        def log_message(self, *_: object) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> int:
    from .key_window import ask
    key = ask()
    if not key:
        print("No key received.")
        return 1
    print("The key is ready. Close this program to forget it.", flush=True)
    try:
        hold(key).serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
