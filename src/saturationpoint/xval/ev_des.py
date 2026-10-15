"""Track 1.7: an independent 1-minute discrete-event EV charging simulator.

Written from the session primitives only (arrival, energy need, power cap, TOU boundary),
with no call into shared/evsessions.py, so it can disagree. Its job is to quantify how
much intra-hour detail the hourly model in chapter 1 smooths away: the hourly model can
never show a 20-minute synchronized spike, and 1.2's rebound-peak number would be
understated if that spike is what matters.
"""

from __future__ import annotations

import numpy as np

MIN_PER_DAY = 1440


def simulate_day(arrivals_h, energy_kwh, power_kw, strategy: str = "unmanaged",
                 tou_start_h: float = 21.0, spread_h: float = 0.0, seed: int = 0):
    """Return a (1440,) kW aggregate charging profile at 1-minute resolution."""
    rng = np.random.default_rng(seed)
    out = np.zeros(MIN_PER_DAY)
    # a boundary before noon is the next morning's (00:00 is midnight, not "any time")
    boundary = tou_start_h + 24.0 if tou_start_h < 12.0 else tou_start_h
    for i in range(len(arrivals_h)):
        if energy_kwh[i] <= 0 or power_kw[i] <= 0:
            continue
        if strategy == "unmanaged":
            start = arrivals_h[i]
        elif strategy == "tou_timer":
            start = max(boundary, arrivals_h[i])
        else:
            start = max(boundary + rng.uniform(0.0, spread_h), arrivals_h[i])
        start_min = int(round(start * 60)) % MIN_PER_DAY
        dur_min = int(np.ceil(energy_kwh[i] / power_kw[i] * 60))
        idx = (start_min + np.arange(dur_min)) % MIN_PER_DAY
        out[idx] += power_kw[i]
    return out


def hourly_from_minutes(minute_kw: np.ndarray) -> np.ndarray:
    return np.asarray(minute_kw).reshape(24, 60).mean(axis=1)


def sharpening(minute_kw: np.ndarray) -> float:
    """Peak of the 1-minute profile divided by the peak of its hourly average."""
    h = hourly_from_minutes(minute_kw)
    return float(np.max(minute_kw) / max(h.max(), 1e-9))
