"""Start Hollow Watch:  python app.py   (opens your browser)

On Railway (or any host that sets PORT), it starts the public demo instead:
each visitor gets a private simulation, nothing is saved to disk, and only
the public domain names in RAILWAY_PUBLIC_DOMAIN / PUBLIC_HOSTS are accepted.
"""
import argparse
import os

from hollow_watch.server import serve, serve_hosted


def hosted_hosts():
    names = [os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")]
    names += os.environ.get("PUBLIC_HOSTS", "").split(",")
    names.append("healthcheck.railway.app")       # Railway's deploy health check
    names.append("hollow-watch.sidnemani.com")    # portfolio subdomain
    return {n.strip().lower() for n in names if n.strip()}


if __name__ == "__main__":
    if os.environ.get("PORT"):
        serve_hosted(int(os.environ["PORT"]), hosted_hosts())
    else:
        ap = argparse.ArgumentParser(description="Hollow Watch: underground early-warning app")
        ap.add_argument("--port", type=int, default=8765)
        ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
        a = ap.parse_args()
        serve(port=a.port, open_browser=not a.no_browser)
