import json, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from hollow_watch.server import Sessions, make_handler

HOST = "hollow-watch.example.com"


class HostedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sessions = Sessions(max_sessions=3)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None, hosts={HOST}, sessions=cls.sessions))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, path, body=None, host=HOST, cookie=None, origin=None):
        h = {"Host": host}
        if cookie: h["Cookie"] = cookie
        if origin: h["Origin"] = origin
        data = None
        if body is not None:
            data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=h)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}"), r.headers.get("Set-Cookie")
        except urllib.error.HTTPError as e:
            return e.code, {}, None

    def visitor(self):
        code, _, cookie = self.call("/api/state")
        self.assertEqual(code, 200)
        self.assertIn("HttpOnly", cookie)
        return cookie.split(";")[0]

    def test_public_host_allowed_foreign_rejected(self):
        self.assertEqual(self.call("/api/state")[0], 200)
        self.assertEqual(self.call("/api/state", host="evil.example")[0], 403)

    def test_https_origin_allowed_foreign_origin_rejected(self):
        c = self.visitor()
        self.assertEqual(self.call("/api/restore", {}, cookie=c, origin=f"https://{HOST}")[0], 200)
        self.assertEqual(self.call("/api/restore", {}, cookie=c, origin="https://evil.example")[0], 403)

    def test_visitors_are_isolated(self):
        a, b = self.visitor(), self.visitor()
        self.call("/api/people", {"action": "add", "name": "Mum", "level": 2}, cookie=a)
        _, sa, _ = self.call("/api/state", cookie=a)
        _, sb, _ = self.call("/api/state", cookie=b)
        self.assertEqual([p["name"] for p in sa["people"]], ["Mum"])
        self.assertEqual(sb["people"], [])

    def test_session_count_is_capped(self):
        for _ in range(6):
            self.visitor()
        self.assertLessEqual(len(self.sessions.apps), 3)

    def test_railway_domain_allowed(self):
        self.assertEqual(self.call("/healthz", host="hollow-watch-production.up.railway.app")[0], 200)
        self.assertEqual(self.call("/healthz", host="Hollow-Watch-Production.UP.railway.app:443")[0], 200)
        self.assertEqual(self.call("/healthz", host="up.railway.app.evil.com")[0], 403)

    def test_healthcheck(self):
        self.assertEqual(self.call("/healthz")[0], 200)


if __name__ == "__main__":
    unittest.main()
