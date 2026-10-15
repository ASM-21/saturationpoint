"""A small retail tariff engine: enough to price a design-day load shape.

Deliberately minimal. The author's `tariff-explorer` repo prices real filed tariffs with
tiers, ratchets and export compensation; nothing is imported from it (it is unpublished),
and this program only needs (a) a TOU price vector to define an off-peak window and an
arbitrage spread and (b) a demand charge to test the chapter 6.2 redesign. Every price
here is an ASSUMED input, reported with the result that uses it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Tariff:
    name: str
    energy_rate: float = 0.17                 # $/kWh flat portion
    tou: dict = field(default_factory=dict)   # hour -> $/kWh, overrides energy_rate
    demand_rate: float = 0.0                  # $/kW on the billing-period peak
    off_peak_hours: tuple = tuple(range(21, 24)) + tuple(range(0, 7))
    fixed_monthly: float = 0.0

    def rate_vector(self) -> np.ndarray:
        v = np.full(24, self.energy_rate)
        for h, r in self.tou.items():
            v[int(h) % 24] = r
        return v

    @property
    def spread(self) -> float:
        v = self.rate_vector()
        return float(v.max() - v.min())

    def bill(self, load_kw: np.ndarray) -> dict:
        """Cost of one day (or stack of days) of hourly load."""
        load_kw = np.asarray(load_kw, dtype=float)
        days = load_kw.size // 24
        rates = np.tile(self.rate_vector(), days)
        energy = float((load_kw * rates).sum())
        demand = float(self.demand_rate * load_kw.max())
        return {"energy": energy, "demand": demand, "total": energy + demand}


def flat(rate: float = 0.17) -> Tariff:
    return Tariff("flat", energy_rate=rate)


def simple_tou(on_peak: float = 0.28, off_peak: float = 0.11,
               off_start: int = 21, off_end: int = 7) -> Tariff:
    hours = list(range(off_start, 24)) + list(range(0, off_end))
    tou = {h: off_peak for h in hours}
    return Tariff("tou", energy_rate=on_peak, tou=tou,
                  off_peak_hours=tuple(hours))


def staggered_tou(on_peak: float = 0.28, off_peak: float = 0.11, starts=(21, 22, 23, 0),
                  off_end: int = 7) -> list[Tariff]:
    """One TOU variant per customer group, off-peak starting at different hours.

    This is the chapter 6.2 redesign: the same price signal, de-synchronized. A start
    before `off_end` is the next morning's (00:00 is midnight): until v1.2.0 a start of 0
    read as range(0, 24) and priced the whole day off-peak. Nothing computed from these
    tariffs reached a result; the charging side had the same reading (evsessions).
    """
    out = []
    for s in starts:
        hours = (list(range(s, 24)) + list(range(0, off_end)) if s >= off_end
                 else list(range(s, off_end)))
        out.append(Tariff(f"tou_start{s}", energy_rate=on_peak,
                          tou={h: off_peak for h in hours}, off_peak_hours=tuple(hours)))
    return out
