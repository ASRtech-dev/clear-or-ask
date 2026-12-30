"""The review screen on this computer, and the door for n8n. Only this computer can reach it."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from .desk import STATE, Desk
from .erp import DATA, ROOT

DOCS = ROOT / "docs"
MAX_BODY = 8_000_000  # a PDF from the mailbox
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".jpg": "image/jpeg",
         ".png": "image/png", ".gif": "image/gif", ".woff2": "font/woff2"}
SAFE = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"}
TIMING = ROOT / "runs" / "timing-list.json"


def make_handler(desk: Desk) -> type[BaseHTTPRequestHandler]:
    lock = threading.Lock()
    prints = {value: name for name, value in json.loads((DATA / "fingerprints.json").read_text(encoding="utf-8")).items()}

    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def answer(self, status: int, body: object, kind: str = "application/json") -> None:
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for name, value in SAFE.items():
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(data)
            except ConnectionError:  # the other side hung up
                pass

        def called_by_its_name(self) -> bool:
            """A web page can point its own name at this computer to read the answers. Then the name in the request is another one."""
            return bool(re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", self.headers.get("Host", "")))

        def from_own_page(self) -> bool:
            """Decisions only come from this screen, not from another web page."""
            return self.headers.get("Origin") == f"http://{self.headers.get('Host', '')}"

        def do_GET(self) -> None:
            if not self.called_by_its_name():
                return self.answer(403, {"error": "Only from this computer"})
            path, _, query = self.path.partition("?")
            if path == "/health":
                return self.answer(200, {"ok": True})
            if path == "/api/cases":
                with lock:
                    return self.answer(200, [{key: case[key] for key in ("invoice", "status", "reasons", "confidence")} | title(case) for case in desk.cases()])
            if path == "/api/timing":
                wanted = json.loads(TIMING.read_text(encoding="utf-8")) if TIMING.exists() else []
                with lock:
                    done = {(row["invoice"], row["mode"]) for row in desk.history() if row["action"] in ("approve", "ask", "do_not_post")}
                return self.answer(200, [item | {"done": (item["invoice"], item["mode"]) in done} for item in wanted])
            if path == "/api/search":
                with lock:
                    return self.answer(200, desk.erp.search(parse_qs(query).get("q", [""])[0]))
            case = re.fullmatch(r"/api/cases/(\d{3})", path)
            if case:
                try:
                    with lock:
                        return self.answer(200, desk.view(case[1]) | {"log": desk.history(case[1])})
                except LookupError as error:
                    return self.answer(404, {"error": str(error)})
            page = re.fullmatch(r"/invoices/(\d{3})\.jpg", path)
            if page and desk.case(page[1]):
                from .document import picture
                return self.answer(200, picture(DATA / "invoices" / f"{page[1]}.pdf"), "image/jpeg")
            self.file("/index.html" if path == "/" else path)

        def file(self, path: str) -> None:
            target = (DOCS / path.lstrip("/")).resolve()
            if not target.is_relative_to(DOCS) or not target.is_file() or target.suffix not in KINDS:
                return self.answer(404, {"error": "Not found"})
            data = target.read_bytes()
            if target.name == "index.html":
                data = data.replace(b'<html lang="en">', b'<html lang="en" data-live="1">')
            self.answer(200, data, KINDS[target.suffix])

        def do_POST(self) -> None:
            if not self.called_by_its_name():
                return self.answer(403, {"error": "Only from this computer"})
            size = self.headers.get("Content-Length") or "0"
            if not size.isdecimal() or int(size) > MAX_BODY:
                return self.answer(413, {"error": "Too large"})
            raw = self.rfile.read(int(size))
            try:
                if self.path == "/api/inbox":  # n8n is a program: it can hand over an invoice, but not decide
                    if self.headers.get("Origin"):
                        return self.answer(403, {"error": "Not from a web page"})
                    name = prints.get(hashlib.sha256(raw).hexdigest())
                    if not name:
                        return self.answer(422, {"error": "This PDF is not one of the 200 invoices, and this project does not read new ones without the key"})
                    with lock:
                        return self.answer(200, desk.receive(name, "mail"))
                body = json.loads(raw or b"{}")
                action = re.fullmatch(r"/api/cases/(\d{3})/(decide|correct)", self.path)
                if not action or not isinstance(body, dict):
                    return self.answer(404, {"error": "Not found"})
                if not self.from_own_page():
                    return self.answer(403, {"error": "Only the review screen can decide"})
                with lock:
                    self.answer(200, getattr(desk, action[2])(action[1], body))
            except (ValueError, UnicodeDecodeError) as error:
                self.answer(400, {"error": str(error)})
            except LookupError as error:
                self.answer(404, {"error": str(error)})
            except FileExistsError as error:
                self.answer(409, {"error": str(error)})

        def log_message(self, *_: object) -> None:
            pass

    return Handler


def title(case: dict) -> dict:
    reading = case["reading"] or {}
    return {"supplier": (reading.get("supplier") or {}).get("value"), "number": (reading.get("number") or {}).get("value"),
            "total": (reading.get("total") or {}).get("value"), "currency": (reading.get("currency") or {}).get("value")}


def serve(port: int = 8770, state: Path | str = STATE) -> ThreadingHTTPServer:
    desk = Desk(state)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(desk))
    server.desk = desk
    return server
