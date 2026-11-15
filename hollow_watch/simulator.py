"""Simulated sensor feed for the Hollow. Deeper levels are noisier and weaker."""
import random
from dataclasses import dataclass, field
from typing import Dict, List

from .detector import METRICS


@dataclass
class Level:
    number: int
    name: str
    base: Dict[str, float]
    noise: Dict[str, float]
    fault_metric: str = ""
    fault_rate: float = 0.0
    drift: float = 0.0
    history: Dict[str, List[float]] = field(default_factory=dict)

    def __post_init__(self):
        for m in METRICS:
            self.history[m.name] = []

    @property
    def label(self) -> str:
        return f"Level {self.number} ({self.name})"


def default_levels() -> List[Level]:
    names = ["Terraces", "Market Ring", "Farm Lamps", "Water Works", "Low Quarter", "Deep Works"]
    levels = []
    for i, name in enumerate(names):
        levels.append(Level(
            number=i + 1, name=name,
            base={"power": 98 - i * 3.2, "oxygen": 20.9 - i * 0.25, "heat": 22 + i * 1.8},
            noise={"power": 0.4 + i * 0.25, "oxygen": 0.02 + i * 0.01, "heat": 0.1 + i * 0.05},
        ))
    return levels


class Simulator:
    def __init__(self, levels=None, seed=None):
        self.levels = levels or default_levels()
        self.rng = random.Random(seed)
        self.minute = 0

    def inject_fault(self, level_number: int, metric: str, rate: float):
        """rate is how many units per minute the metric degrades."""
        lv = self.levels[level_number - 1]
        lv.fault_metric, lv.fault_rate, lv.drift = metric, rate, 0.0

    def step(self):
        self.minute += 1
        for lv in self.levels:
            if lv.fault_metric:
                lv.drift += lv.fault_rate * (0.8 + self.rng.random() * 0.4)
            for m in METRICS:
                v = lv.base[m.name] + self.rng.uniform(-1, 1) * lv.noise[m.name]
                if lv.fault_metric == m.name:
                    v += -lv.drift if m.falling else lv.drift
                lv.history[m.name].append(max(0.0, v))
                del lv.history[m.name][:-60]
