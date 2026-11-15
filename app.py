"""Start Hollow Watch:  python app.py   (opens your browser)"""
import argparse
from hollow_watch.server import serve

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Hollow Watch: underground early-warning app")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    a = ap.parse_args()
    serve(port=a.port, open_browser=not a.no_browser)
