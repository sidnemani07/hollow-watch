import json, tempfile, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path
from hollow_watch.server import App, make_handler


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(data_dir=Path(tempfile.mkdtemp()), seed=3)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, path, body=None, host=None, origin=None, ctype="application/json"):
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if origin: h["Origin"] = origin
        data = None
        if body is not None:
            data = json.dumps(body).encode(); h["Content-Type"] = ctype
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=h)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {}

    def test_state_shape(self):
        code, s = self.call("/api/state")
        self.assertEqual(code, 200); self.assertEqual(len(s["levels"]), 6)

    def test_fault_raises_warning(self):
        self.call("/api/restore", {})
        self.assertEqual(self.call("/api/fault", {"level": 5, "metric": "power"})[0], 200)
        for _ in range(45): self.app.tick()
        _, s = self.call("/api/state")
        self.assertNotEqual(s["levels"][4]["status"], "Stable")
        self.assertTrue(s["alerts"])

    def test_bad_input_rejected(self):
        self.assertEqual(self.call("/api/fault", {"level": 99, "metric": "power"})[0], 400)
        self.assertEqual(self.call("/api/fault", {"level": 1, "metric": "rm -rf"})[0], 400)

    def test_foreign_host_and_origin_rejected(self):
        self.assertEqual(self.call("/api/state", host="evil.example")[0], 403)
        self.assertEqual(self.call("/api/restore", {}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.call("/api/restore", {}, ctype="text/plain")[0], 415)

    def test_people_flow(self):
        self.call("/api/people", {"action": "add", "name": "<b>Mum</b>", "level": 2})
        self.assertEqual(self.call("/api/people", {"action": "state", "name": "<b>Mum</b>", "state": "safe"})[0], 200)
        self.assertEqual(self.call("/api/people", {"action": "state", "name": "<b>Mum</b>", "state": "bogus"})[0], 400)


if __name__ == "__main__":
    unittest.main()
