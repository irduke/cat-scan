import http.client
import json
import threading

from cat_scan import check

from .support import NOW, DataTest, name


class PageTest(DataTest):
    def setUp(self):
        super().setUp()
        self.filename = self.add(name(1000), sure=False, boxes=[(0.1, 0.1, 0.2, 0.2, 0.9)])
        self.server = check.make_server(self.store, self.settings, port=0, clock=lambda: NOW)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]
        self.host = f"127.0.0.1:{self.port}"

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.putrequest(method, path, skip_host=True)
        for key, value in ({"Host": self.host} | (headers or {})).items():
            if value is not None:
                connection.putheader(key, value)
        if body is not None:
            connection.putheader("Content-Length", str(len(body)))
        connection.endheaders(body)
        response = connection.getresponse()
        return response.status, dict(response.headers), response.read()

    def answer(self, **change):
        headers = {
            "Origin": f"http://{self.host}",
            "X-Token": self.server.token,
            "Content-Type": "application/json",
        } | change
        body = json.dumps({"picture": self.filename, "answer": "cat"}).encode()
        return self.request("POST", "/answer", headers, body)[0]

    def answered(self):
        return self.store.answer_path(self.filename).exists()

    def test_listens_only_on_this_computer(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_the_page_can_answer_and_undo(self):
        status, headers, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(self.server.token.encode(), page)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        status, _, state = self.request("GET", "/state")
        self.assertEqual(json.loads(state)["picture"], self.filename)
        self.assertNotIn(b"sure", state)
        self.assertEqual(self.request("GET", f"/picture/{self.filename}")[0], 200)
        self.assertEqual(self.answer(), 200)
        self.assertTrue(self.answered())

    def test_refuses_another_host_name(self):
        # A website whose name was made to point here sends its own name.
        for host in ("evil.example", f"evil.example:{self.port}", "127.0.0.1.evil.example", None):
            for path in ("/", "/state", f"/picture/{self.filename}"):
                self.assertEqual(self.request("GET", path, {"Host": host})[0], 403, (host, path))
        self.assertEqual(self.answer(Host="evil.example", Origin="http://evil.example"), 403)
        self.assertFalse(self.answered())

    def test_refuses_changes_from_another_origin(self):
        for origin in (
            "http://evil.example",
            "null",
            None,
            f"https://{self.host}",
            f"http://127.0.0.1:{self.port + 1}",
        ):
            self.assertEqual(self.answer(Origin=origin), 403, origin)
        self.assertFalse(self.answered())

    def test_refuses_changes_without_the_token(self):
        for token in (None, "", "x" * 43):
            self.assertEqual(self.answer(**{"X-Token": token}), 403, token)
        self.assertFalse(self.answered())

    def test_shows_only_the_pictures_that_are_asked(self):
        other = self.add(name(5000))
        for path in (f"/picture/{other}", "/picture/../week.json", "/picture/%2e%2e%2fweek.json"):
            self.assertEqual(self.request("GET", path)[0], 404, path)

    def test_refuses_nonsense(self):
        headers = {
            "Origin": f"http://{self.host}",
            "X-Token": self.server.token,
            "Content-Type": "application/json",
        }
        for body in (b"", b"[]", b"{", b'{"picture": 1, "answer": []}', b"x" * 100_000):
            self.assertEqual(self.request("POST", "/answer", headers, body)[0], 400, body[:20])
        self.assertFalse(self.answered())
