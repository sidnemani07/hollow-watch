"""Run:  python -m hollow_watch demo --fault 5 power
        python -m hollow_watch checkin add "Mum" 2
"""
import argparse
import csv
from pathlib import Path

from . import checkin
from .detector import METRICS, advice, classify, minutes_to_limit, worst
from .simulator import Simulator

CHECKIN_FILE = Path("checkins.json")


def run_demo(args):
    sim = Simulator(seed=args.seed)
    for _ in range(30):          # warm-up so the detector has history
        sim.step()
    sim.inject_fault(args.level, args.metric, args.rate)
    seen = {}
    rows = []
    for _ in range(args.minutes):
        sim.step()
        for lv in sim.levels:
            for m in METRICS:
                h = lv.history[m.name][-12:]
                status = classify(h, m)
                eta = minutes_to_limit(h, m)
                rows.append([sim.minute, lv.number, m.name, round(h[-1], 2),
                             status, "" if eta is None else round(eta, 1)])
                key = (lv.number, m.name)
                if LEVEL_RANK(status) > LEVEL_RANK(seen.get(key, "Stable")):
                    print(f"[min {sim.minute:3d}] {advice(lv.label, m, status, eta)}")
                if LEVEL_RANK(status) > LEVEL_RANK(seen.get(key, "Stable")):
                    seen[key] = status   # remember the worst state so noise can't repeat an alert
    out = Path(args.out)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["minute", "level", "metric", "value", "status", "eta_minutes"])
        w.writerows(rows)
    print(f"\nWrote {len(rows)} readings to {out}")


def LEVEL_RANK(s):
    from .detector import LEVELS
    return LEVELS.index(s)


def run_checkin(args):
    people = checkin.load(CHECKIN_FILE)
    if args.action == "add":
        people.append({"name": args.name, "level": int(args.level), "state": "unknown", "minute": 0})
    elif args.action in ("safe", "help"):
        checkin.set_state(people, args.name, args.action, minute=0)
    elif args.action == "export":
        print(checkin.export_code(people))
        return
    elif args.action == "import":
        people = checkin.import_code(args.name)
    elif args.action == "list":
        for p in people:
            print(f"{p['name']:<15} Level {p['level']}  {p['state']}")
        return
    checkin.save(CHECKIN_FILE, people)


def main():
    ap = argparse.ArgumentParser(prog="hollow_watch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="simulate a failing system and print warnings")
    d.add_argument("--level", type=int, default=5)
    d.add_argument("--metric", choices=[m.name for m in METRICS], default="power")
    d.add_argument("--rate", type=float, default=1.2)
    d.add_argument("--minutes", type=int, default=60)
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--out", default="readings.csv")
    d.set_defaults(fn=run_demo)
    c = sub.add_parser("checkin", help="family check-ins")
    c.add_argument("action", choices=["add", "safe", "help", "list", "export", "import"])
    c.add_argument("name", nargs="?")
    c.add_argument("level", nargs="?", default=1)
    c.set_defaults(fn=run_checkin)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
