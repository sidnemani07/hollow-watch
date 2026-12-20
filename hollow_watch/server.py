"""Local web app: Python engine behind a browser dashboard.

Binds to 127.0.0.1 only. Requests are rejected unless the Host header is ours,
and POSTs must be same-origin JSON, which blocks other web pages (and DNS
rebinding) from driving the app.
"""
import json
import os
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import checkin
from .detector import LEVELS, METRICS, advice, classify, minutes_to_limit, worst
from .simulator import Simulator

STATIC = Path(__file__).parent / "static"
DATA_DIR = Path.home() / ".hollow_watch"
DEFAULT_RATES = {"power": 1.2, "oxygen": 0.08, "heat": 0.15}
RISKY = {"Warning", "Imminent", "Failed"}
MAX_BODY = 20_000


class App:
    def __init__(self, data_dir=DATA_DIR, seed=None):
        """data_dir=None keeps check-ins in memory only (used for the hosted demo)."""
        self.lock = threading.Lock()
        self.sim = Simulator(seed=seed)
        self.alerts, self.seen, self.speed = [], {}, 1
        if data_dir is None:
            self.checkin_path, self.people = None, []
        else:
            data_dir.mkdir(parents=True, exist_ok=True)
            self.checkin_path = data_dir / "checkins.json"
            self.people = checkin.load(self.checkin_path)
        for _ in range(30):                      # warm-up history
            self.sim.step()
        self.last_seen = time.monotonic()

    def catch_up(self, max_steps=600):
        """Hosted mode: advance the clock for the real time since the last request,
        instead of running one background thread per visitor."""
        now = time.monotonic()
        steps = min(int((now - self.last_seen) * self.speed), max_steps)
        if steps:
            self.last_seen += steps / self.speed
            for _ in range(steps):
                self.tick()
        if now - self.last_seen > 5:             # visitor was away; don't replay hours
            self.last_seen = now

    def tick(self):
        with self.lock:
            self.sim.step()
            for lv in self.sim.levels:
                for m in METRICS:
                    h = lv.history[m.name][-12:]
                    st = classify(h, m)
                    key = (lv.number, m.name)
                    if LEVELS.index(st) > LEVELS.index(self.seen.get(key, "Stable")):
                        self.seen[key] = st      # remember worst, so noise can't repeat alerts
                        self.alerts.insert(0, {
                            "minute": self.sim.minute, "status": st, "metric": m.name,
                            "level": lv.number,
                            "text": advice(lv.label, m, st, minutes_to_limit(h, m))})
            del self.alerts[40:]

    def run_clock(self):
        def loop():
            while True:
                time.sleep(1 / self.speed)
                self.tick()
        threading.Thread(target=loop, daemon=True).start()

    def snapshot(self):
        with self.lock:
            levels, status_by_level = [], {}
            for lv in self.sim.levels:
                mets, sts = {}, []
                for m in METRICS:
                    h = lv.history[m.name]
                    st = classify(h[-12:], m)
                    eta = minutes_to_limit(h[-12:], m)
                    sts.append((st, m.name))
                    conv = (lambda c: c * 9 / 5 + 32) if m.name == "heat" else (lambda x: x)
                    mets[m.name] = {"hist": [round(conv(x), 2) for x in h[-40:]], "value": round(conv(h[-1]), 1),
                                    "unit": "°F" if m.name == "heat" else m.unit, "limit": conv(m.limit),
                                    "falling": m.falling, "status": st,
                                    "eta": None if eta is None else round(eta)}
                    top = max(sts, key=lambda s: LEVELS.index(s[0]))
                status_by_level[lv.number] = top[0]
                levels.append({"n": lv.number, "name": lv.name, "metrics": mets,
                               "status": top[0], "worst_metric": top[1]})
            people = [dict(p, at_risk=status_by_level.get(p["level"]) in RISKY) for p in self.people]
            return {"minute": self.sim.minute, "speed": self.speed, "levels": levels,
                    "alerts": self.alerts[:8], "people": people}

    # ---- actions (all inputs validated here) ----
    def fault(self, level, metric):
        if not (isinstance(level, int) and 1 <= level <= len(self.sim.levels)):
            raise ValueError("bad level")
        if metric not in DEFAULT_RATES:
            raise ValueError("bad metric")
        with self.lock:
            self.sim.inject_fault(level, metric, DEFAULT_RATES[metric])

    def restore(self):
        with self.lock:
            for lv in self.sim.levels:
                lv.fault_metric, lv.drift = "", 0.0
            self.alerts.clear()
            self.seen.clear()

    def set_speed(self, speed):
        if speed not in (1, 2, 5, 10):
            raise ValueError("bad speed")
        self.speed = speed

    def people_action(self, body):
        act = body.get("action")
        with self.lock:
            if act == "add":
                name = str(body.get("name", "")).strip()[:30]
                level = body.get("level")
                if not name or not (isinstance(level, int) and 1 <= level <= len(self.sim.levels)):
                    raise ValueError("bad person")
                self.people.append({"name": name, "level": level, "state": "unknown", "minute": 0})
            elif act == "state":
                checkin.set_state(self.people, str(body.get("name", "")), body.get("state"), self.sim.minute)
            elif act == "remove":
                self.people = [p for p in self.people if p["name"].lower() != str(body.get("name", "")).lower()]
            elif act == "import":
                incoming = checkin.import_code(str(body.get("code", "")))
                known = {p["name"].lower() for p in self.people}
                self.people += [p for p in incoming if p["name"].lower() not in known]
            else:
                raise ValueError("bad action")
            if self.checkin_path is not None:
                checkin.save(self.checkin_path, self.people)

    def export(self):
        with self.lock:
            return checkin.export_code(self.people)


class Sessions:
    """Hosted mode: every visitor gets a private simulation, keyed by a cookie.
    Old sessions expire, and the total is capped so memory stays bounded."""

    def __init__(self, max_sessions=200, idle_seconds=1800):
        self.lock = threading.Lock()
        self.apps = {}
        self.max_sessions, self.idle = max_sessions, idle_seconds

    def get(self, sid):
        """Return (sid, app, is_new)."""
        with self.lock:
            now = time.monotonic()
            for k in [k for k, a in self.apps.items() if now - a.last_seen > self.idle]:
                del self.apps[k]
            if sid in self.apps:
                return sid, self.apps[sid], False
            if len(self.apps) >= self.max_sessions:   # drop the oldest visitor
                del self.apps[min(self.apps, key=lambda k: self.apps[k].last_seen)]
            sid = secrets.token_urlsafe(16)
            self.apps[sid] = App(data_dir=None)
            return sid, self.apps[sid], True


COOKIE = "hw_sid"


def make_handler(app, hosts=None, sessions=None):
    """hosts: extra Host header values to accept (the public domain when hosted).
    sessions: a Sessions object for hosted mode; then `app` is ignored."""
    hosts = set(hosts or ())

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _app(self):
            if sessions is None:
                self._new_sid = None
                return app
            sid = None
            for part in self.headers.get("Cookie", "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    sid = v
            sid, a, new = sessions.get(sid)
            self._new_sid = sid if new else None
            a.catch_up()
            a.last_seen = max(a.last_seen, time.monotonic() - 5)
            return a

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            if getattr(self, "_new_sid", None):
                self.send_header("Set-Cookie", f"{COOKIE}={self._new_sid}; Path=/; HttpOnly; Secure; SameSite=Lax")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(data)

        def _host_ok(self):
            port = self.server.server_address[1]
            host = self.headers.get("Host", "")
            if host in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return True
            name = host.lower().split(":")[0]
            # Hosted mode: also accept Railway's own *.up.railway.app address,
            # because RAILWAY_PUBLIC_DOMAIN is unset if the domain was made after deploy.
            # (.railway.internal: requests from the sidnemani.com router over Railway's private network)
            return name in hosts or (sessions is not None and name.endswith((".up.railway.app", ".railway.internal")))

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, {"error": "bad host"})
            if self.path == "/healthz":
                return self._send(200, {"ok": True})
            app = self._app()
            if self.path == "/":
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self._send(200, app.snapshot())
            if self.path == "/api/export":
                return self._send(200, {"code": app.export()})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._host_ok():
                return self._send(403, {"error": "bad host"})
            origin = self.headers.get("Origin")
            host = self.headers.get("Host")
            if origin and origin not in (f"http://{host}", f"https://{host}"):
                return self._send(403, {"error": "bad origin"})
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._send(415, {"error": "json only"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n > MAX_BODY:
                    return self._send(413, {"error": "too large"})
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("body must be an object")
                app = self._app()
                if self.path == "/api/fault":
                    app.fault(body.get("level"), body.get("metric"))
                elif self.path == "/api/restore":
                    app.restore()
                elif self.path == "/api/speed":
                    app.set_speed(body.get("speed"))
                elif self.path == "/api/people":
                    app.people_action(body)
                else:
                    return self._send(404, {"error": "not found"})
            except (ValueError, KeyError, TypeError) as e:
                return self._send(400, {"error": str(e) or "bad request"})
            self._send(200, {"ok": True})
    return Handler


def serve(port=8765, open_browser=True):
    app = App()
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    except OSError:
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))   # port busy: pick a free one
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    app.run_clock()
    print(f"Hollow Watch is running at {url}\nPress Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


def serve_hosted(port, hosts):
    """Public demo mode (Railway). Listens on all interfaces, accepts only the
    given public host names, and gives each visitor a private simulation."""
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(None, hosts=hosts, sessions=Sessions()))
    print(f"Hollow Watch (hosted) on port {port}, hosts: {sorted(hosts)}")
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
