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
from .store import read_json

log = logging.getLogger(__name__)
HOST = re.compile(r"(127\.0\.0\.1|localhost)(:\d{1,5})?")
FILES = Path(__file__).parent
ASSETS = {"/page.js": "text/javascript", "/page.css": "text/css"}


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
        store, settings, now = self.server.store, self.server.settings, self.server.clock()
        pending = review.waiting(store, settings, now)
        done = review.done(store, now)
        state = {"picture": None, "boxes": [], "done": done, "total": done + len(pending)}
        if pending:
            state["picture"] = pending[0]
            # Only the boxes: whether the detectors agreed stays unsaid.
            state["boxes"] = read_json(store.label_path(pending[0]), {}).get("boxes", [])
        return state

    def do_GET(self):
        if not self.trusted():
            return self.reply(403)
        if self.path == "/":
            page = (FILES / "page.html").read_text(encoding="utf-8")
            page = page.replace("{token}", self.server.token)
            return self.reply(200, page.encode(), "text/html; charset=utf-8")
        if self.path in ASSETS:
            file = (FILES / self.path[1:]).read_bytes()
            return self.reply(200, file, f"{ASSETS[self.path]}; charset=utf-8")
        if self.path == "/state":
            return self.json(self.state())
        if self.path.startswith("/picture/"):
            server, name = self.server, self.path.removeprefix("/picture/")
            if name in review.waiting(server.store, server.settings, server.clock()):
                return self.reply(200, (server.store.pictures / name).read_bytes(), "image/jpeg")
        return self.reply(404)

    def do_POST(self):
        token = self.headers.get("X-Token", "")
        if not (
            self.trusted()
            and self.headers.get("Origin")
            and hmac.compare_digest(token.encode(), self.server.token.encode())
        ):
            return self.reply(403)
        store, now = self.server.store, self.server.clock()
        if self.path == "/undo":
            review.undo(store, now)
        elif self.path == "/answer":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(min(length, 4096)))
                review.answer(store, now, str(body["picture"]), str(body["answer"]))
            except (ValueError, TypeError, KeyError):
                return self.reply(400)
            except review.Refused:
                return self.reply(409)
        else:
            return self.reply(404)
        return self.json(self.state())


def make_server(store, settings, port=None, clock=time.time):
    # Never another address: the pictures show a home.
    server = ThreadingHTTPServer(("127.0.0.1", settings.port if port is None else port), Handler)
    server.store, server.settings, server.clock = store, settings, clock
    server.token = secrets.token_urlsafe(32)
    return server
