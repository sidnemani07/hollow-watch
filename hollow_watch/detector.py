"""Trend-based early warning.

For each metric we fit a straight line to the most recent readings, then
estimate how many minutes remain until the metric crosses its failure limit.
No third-party libraries are needed.
"""
from dataclasses import dataclass
from typing import List, Optional, Sequence

LEVELS = ["Stable", "Watch", "Warning", "Imminent", "Failed"]


@dataclass(frozen=True)
class Metric:
    name: str
    unit: str
    limit: float        # value at which the system counts as failed
    falling: bool       # True if failure means the value drops (power, oxygen)
    min_slope: float    # smallest per-minute change that counts as a real trend


POWER = Metric("power", "%", limit=40.0, falling=True, min_slope=0.35)
OXYGEN = Metric("oxygen", "%", limit=17.0, falling=True, min_slope=0.03)
HEAT = Metric("heat", "C", limit=38.0, falling=False, min_slope=0.05)
METRICS = [POWER, OXYGEN, HEAT]


def slope(values: Sequence[float]) -> float:
    """Least-squares slope per reading. Returns 0.0 with fewer than 2 points."""
    n = len(values)
    if n < 2:
        return 0.0
    mean_x = (n - 1) / 2
    mean_y = sum(values) / n
    num = sum((i - mean_x) * (v - mean_y) for i, v in enumerate(values))
    den = sum((i - mean_x) ** 2 for i in range(n))
    return num / den


def minutes_to_limit(values: Sequence[float], metric: Metric) -> Optional[float]:
    """Estimated minutes until the limit is crossed, or None if no real trend."""
    if not values:
        return None
    current = values[-1]
    if metric.falling and current <= metric.limit:
        return 0.0
    if not metric.falling and current >= metric.limit:
        return 0.0
    s = slope(values)
    heading_to_failure = s < -metric.min_slope if metric.falling else s > metric.min_slope
    if not heading_to_failure:
        return None
    return abs((current - metric.limit) / s)


def classify(values: Sequence[float], metric: Metric) -> str:
    eta = minutes_to_limit(values, metric)
    if eta is None:
        return "Stable"
    if eta == 0:
        return "Failed"
    if eta <= 15:
        return "Imminent"
    if eta <= 45:
        return "Warning"
    return "Watch"


def worst(statuses: List[str]) -> str:
    return max(statuses, key=LEVELS.index)


def advice(level: str, metric: Metric, status: str, eta: Optional[float]) -> str:
    when = f"in about {eta:.0f} min" if eta else "now"
    steps = {
        "power": "charge hand lamps, fill water containers, seal food",
        "oxygen": "move toward an upper corridor, avoid exertion, share space with neighbours",
        "heat": "drink water, move to the coolest room, check on elderly neighbours",
    }[metric.name]
    if status == "Failed":
        return f"{level}: {metric.name} has failed. {steps.capitalize()}."
    return f"{level}: {metric.name} {status.lower()}, failure {when}. {steps.capitalize()}."
