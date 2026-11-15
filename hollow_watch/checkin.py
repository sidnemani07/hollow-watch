"""Family check-ins stored as plain JSON, plus a compact code for offline sharing.

The share code is base64 of compact JSON, so it can be passed over a mesh
radio, written on a wall, or read aloud, with no network at all.
"""
import base64
import json
from pathlib import Path
from typing import Dict, List

STATES = {"safe", "help", "unknown"}


def load(path: Path) -> List[Dict]:
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(path: Path, people: List[Dict]) -> None:
    Path(path).write_text(json.dumps(people, indent=2))


def set_state(people: List[Dict], name: str, state: str, minute: int) -> None:
    if state not in STATES:
        raise ValueError(f"state must be one of {sorted(STATES)}")
    for p in people:
        if p["name"].lower() == name.lower():
            p["state"], p["minute"] = state, minute
            return
    raise KeyError(name)


def export_code(people: List[Dict]) -> str:
    raw = json.dumps(people, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode()


def import_code(code: str) -> List[Dict]:
    data = json.loads(base64.urlsafe_b64decode(code.encode()))
    if not isinstance(data, list):
        raise ValueError("not a check-in code")
    clean = []
    for p in data:  # accept only the fields we expect, ignore anything else
        if isinstance(p, dict) and isinstance(p.get("name"), str):
            clean.append({
                "name": p["name"][:30],
                "level": int(p.get("level", 0)),
                "state": p.get("state") if p.get("state") in STATES else "unknown",
                "minute": int(p.get("minute", 0)),
            })
    return clean
