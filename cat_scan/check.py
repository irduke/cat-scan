"""The page for checking, on this computer only.

It has no login, so it guards against other websites that the browser has open: the Host and Origin
must be this computer's, every change needs a token that only the page knows, and no CORS header
lets another site read anything.
"""

import hmac
import json
import logging
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import review
from .store import picture_time, read_json

log = logging.getLogger(__name__)
HOST = re.compile(r"(127\.0\.0\.1|localhost)(:\d{1,5})?")
FILES = Path(__file__).parent


class Handler(BaseHTTPRequestHandler):
    # A client that sends nothing is dropped.
    timeout = 30

    def log_message(self, form, *arguments):
        log.debug(form, *arguments)

    def reply(self, status, body=b"", kind="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # data: is the page's empty icon.
        policy = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def json(self, value, status=200):
        self.reply(status, json.dumps(value).encode(), "application/json")

    def trusted(self):
        """Whether the request was meant for this computer, by this page."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return bool(HOST.fullmatch(host)) and origin in (None, f"http://{host}")

    def state(self):
        server = self.server
        pending, done = review.progress(server.store, server.settings, server.clock())
        state = {"picture": None, "boxes": [], "done": done, "total": done + len(pending)}
        if pending:
            record = read_json(server.store.label_path(pending[0])) or {}
            state["picture"] = pending[0]
            # Only the boxes: whether the detectors agreed stays unsaid.
            state["boxes"] = record.get("boxes", [])
        return state

    def do_GET(self):
        if not self.trusted():
            return self.reply(403)
        if self.path == "/":
            page = (FILES / "page.html").read_text(encoding="utf-8")
            page = page.replace("{token}", self.server.token)
            return self.reply(200, page.encode(), "text/html; charset=utf-8")
        if self.path in ("/page.js", "/page.css"):
            kind = "text/javascript" if self.path.endswith(".js") else "text/css"
            file = (FILES / self.path[1:]).read_bytes()
            return self.reply(200, file, f"{kind}; charset=utf-8")
        if self.path == "/state":
            return self.json(self.state())
        if self.path.startswith("/picture/"):
            name = self.path.removeprefix("/picture/")
            plan = read_json(self.server.store.state / "week.json") or {}
            if picture_time(name) is not None and name in plan.get("sure", []) + plan.get(
                "doubtful", []
            ):
                try:
                    return self.reply(
                        200, (self.server.store.pictures / name).read_bytes(), "image/jpeg"
                    )
                except FileNotFoundError:
                    pass
        return self.reply(404)

    def do_POST(self):
        token = self.headers.get("X-Token", "")
        if not (
            self.trusted()
            and self.headers.get("Origin")
            and hmac.compare_digest(token.encode(), self.server.token.encode())
        ):
            return self.reply(403)
        store, settings, now = self.server.store, self.server.settings, self.server.clock()
        if self.path == "/undo":
            review.undo(store, settings, now)
            return self.json(self.state())
        if self.path != "/answer":
            return self.reply(404)
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 <= length <= 4096:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            name, choice = body["picture"], body["answer"]
            if not isinstance(name, str) or not isinstance(choice, str):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            return self.reply(400)
        try:
            review.answer(store, settings, now, name, choice)
        except review.Refused as error:
            return self.reply(409, str(error).encode())
        return self.json(self.state())


def make_server(store, settings, port=None, clock=time.time):
    # Never another address: the pictures show a home.
    server = ThreadingHTTPServer(("127.0.0.1", settings.port if port is None else port), Handler)
    server.store, server.settings, server.clock = store, settings, clock
    server.token = secrets.token_urlsafe(32)
    return server
