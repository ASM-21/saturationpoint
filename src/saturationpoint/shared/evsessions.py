"""EV charging load: measured session distributions, assumed residential timing.

MEASURED: per-session energy (kWh), vehicle power acceptance (kW), dwell (h) and the
month-to-month energy pattern come from ACN-Data (Caltech/JPL/office garages, Lee, Li &
Low, ACM e-Energy 2019), reduced to quantiles in `data/derived/acn_session_stats.json`.

ASSUMED, and this is the construct limitation of the whole chapter: ACN-Data is workplace
and campus charging, so its *arrival times* are a commute-in distribution and cannot be
used for home charging. Residential arrival is modeled as a truncated normal centred on
18:00, with a per-day plug-in probability below 1, which is the standard NHTS-shaped
assumption in the EV hosting-capacity literature. Track 1.8 re-tests the headline with
that assumption broken in four directions.

Strategies
----------
unmanaged    start on arrival, charge at full power until the energy need is met
tou_timer    every responder starts exactly at the off-peak boundary (the timer peak)
tou_random   responders start uniformly in the first `spread_h` of the off-peak window
managed      feeder-coordinated valley filling inside each vehicle's own dwell window
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np

from ..paths import DERIVED

STRATEGIES = ("unmanaged", "tou_timer", "tou_random", "managed")


@dataclass
class EVParams:
    plugin_prob: float = 0.65            # share of days a vehicle plugs in
    arrival_mean_h: float = 18.0
    arrival_sd_h: float = 2.0
    departure_mean_h: float = 7.5
    evse_mix: tuple = ((1.4, 0.10), (7.2, 0.70), (11.5, 0.20))   # (kW, share)
    tou_start_h: float = 21.0
    spread_h: float = 3.0
    responder_share: float = 1.0         # share that actually follows the TOU signal
    timer_jitter_h: float = 0.0          # heterogeneous timer settings (1.8)
    winter_energy_multiplier: float | None = None   # None -> take it from ACN monthly data
    daily_kwh_per_ev: float = 11.0       # ~37 mi/day (NHTS-typical) x 0.30 kWh/mi, ASSUMED
    power_source: str = "evse_mix"       # "evse_mix" (home EVSE) | "acn" (measured accept)
    energy_scale: float = 1.0            # extra multiplier on top (1.6/1.8 sweeps)
    extra: dict = field(default_factory=dict)


def load_acn_stats() -> dict:
    p = DERIVED / "acn_session_stats.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run scripts/build_derived.py")
    with open(p) as fh:
        return json.load(fh)


def acn_winter_multiplier(stats: dict | None = None) -> float:
    """Measured ratio of mean session energy in Dec-Feb to Jun-Aug (ACN-Data)."""
    stats = stats or load_acn_stats()
    m = {int(k): v for k, v in stats["monthly"].items()}
    win = np.average([m[k]["mean_kwh"] for k in (12, 1, 2)],
                     weights=[m[k]["n"] for k in (12, 1, 2)])
    sum_ = np.average([m[k]["mean_kwh"] for k in (6, 7, 8)],
                      weights=[m[k]["n"] for k in (6, 7, 8)])
    return float(win / sum_)


def _sample_quantile(q: list, u: np.ndarray) -> np.ndarray:
    grid = np.linspace(0.0, 1.0, len(q))
    return np.interp(u, grid, np.asarray(q, dtype=float))


@dataclass
class Fleet:
    energy_kwh: np.ndarray       # (n, 2) winter day, summer day
    power_kw: np.ndarray         # (n,) min(vehicle acceptance, EVSE)
    arrival_h: np.ndarray        # (n, 2)
    dwell_h: np.ndarray          # (n, 2)
    plugged: np.ndarray          # (n, 2) bool
    responder: np.ndarray        # (n,) bool


def sample_fleet(n: int, rng: np.random.Generator, p: EVParams,
                 stats: dict | None = None) -> Fleet:
    stats = stats or load_acn_stats()
    energy = _sample_quantile(stats["energy_kwh_quantiles"], rng.random((n, 2)))
    # ACN supplies the SHAPE of the energy distribution; its level is workplace top-up
    # energy, not a day of household driving, so the level is set explicitly here.
    energy *= (p.daily_kwh_per_ev / p.plugin_prob) / stats["energy_kwh_mean"]
    energy *= p.energy_scale
    kw, share = zip(*p.evse_mix)
    evse = np.asarray(kw)[rng.choice(len(kw), size=n, p=np.asarray(share) / sum(share))]
    if p.power_source == "acn":
        # measured acceptance, but truncated by ACN's own EVSE ratings (documented in 1.6)
        power = np.minimum(_sample_quantile(stats["peak_kw_quantiles"], rng.random(n)), evse)
    else:
        power = evse
    wm = p.winter_energy_multiplier
    if wm is None:
        wm = acn_winter_multiplier(stats)
    energy[:, 0] *= wm
    # No charger delivers more than 24 h x its rating in a day. The ACN energy tail paired
    # with a 1.4 kW Level 1 charger can ask for 80+ hours, which every strategy then
    # handled differently (the unmanaged path wrapped and doubled its power, the valley
    # fill stopped at departure). Truncating once, here, keeps all four strategies
    # delivering identical energy; tests/test_model.py pins that.
    energy = np.minimum(energy, 0.9 * 24.0 * power[:, None])
    arrival = rng.normal(p.arrival_mean_h, p.arrival_sd_h, (n, 2))
    arrival = np.clip(arrival, 13.0, 23.5)
    departure = rng.normal(p.departure_mean_h, 1.0, (n, 2))
    dwell = np.clip(24.0 + departure - arrival, 2.0, 20.0)
    plugged = rng.random((n, 2)) < p.plugin_prob
    responder = rng.random(n) < p.responder_share
    return Fleet(energy, power, arrival, dwell, plugged, responder)


def _place(profile: np.ndarray, day: int, start_h: float, kw: float, energy: float) -> None:
    """Add `energy` kWh at `kw` starting at `start_h`, wrapping within the same day."""
    if kw <= 0 or energy <= 0:
        return
    remaining = energy
    h = start_h
    guard = 0
    while remaining > 1e-9 and guard < 24:
        hour = int(np.floor(h)) % 24
        frac = 1.0 - (h - np.floor(h))
        e = min(remaining, kw * frac)
        profile[day * 24 + hour] += e
        remaining -= e
        h = np.floor(h) + 1.0
        guard += 1


def charging_profiles(fleet: Fleet, strategy: str, p: EVParams,
                      base_kw: np.ndarray | None = None,
                      rng: np.random.Generator | None = None) -> np.ndarray:
    """(n, 48) kW per vehicle over the winter then summer design day."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    n = len(fleet.power_kw)
    rng = rng or np.random.default_rng(0)
    out = np.zeros((n, 48))
    if strategy == "managed":
        if base_kw is None:
            raise ValueError("managed charging needs the feeder base profile")
        return _valley_fill(fleet, p, np.asarray(base_kw, dtype=float))
    boundary = evening_boundary(p.tou_start_h)
    for day in range(2):
        for i in range(n):
            if not fleet.plugged[i, day]:
                continue
            arr = fleet.arrival_h[i, day]
            if strategy == "unmanaged" or not fleet.responder[i]:
                start = arr
            elif strategy == "tou_timer":
                start = boundary
                if p.timer_jitter_h:
                    start += rng.uniform(-p.timer_jitter_h, p.timer_jitter_h)
                start = max(start, arr)
            else:  # tou_random
                start = max(boundary + rng.uniform(0.0, p.spread_h), arr)
            _place(out[i], day, start, fleet.power_kw[i], fleet.energy_kwh[i, day])
    return out


def evening_boundary(tou_start_h: float) -> float:
    """The off-peak boundary as a time after the evening's arrivals.

    Arrivals fall between 13:00 and 23:30, so a boundary before noon is the next morning's:
    00:00 means midnight, 24.0 here, and `_place` wraps it onto the same cyclic design day.
    Read literally, max(0.0, arrival) started a midnight group on arrival; until v1.2.0
    that made one of the four staggered groups unmanaged (FALSIFICATION.md section 4).
    """
    return float(tou_start_h) + (24.0 if tou_start_h < 12.0 else 0.0)


def _valley_fill(fleet: Fleet, p: EVParams, base_kw: np.ndarray) -> np.ndarray:
    """Greedy feeder-coordinated valley filling within each vehicle's dwell window.

    Vehicles are served in descending energy need; each fills the lowest-load hours of its
    own window at full power. The schedule is coordinated at the feeder head, which is why
    1.1 finds it can still overload an individual service transformer.
    """
    n = len(fleet.power_kw)
    return valley_fill_grouped(fleet, p, np.asarray(base_kw, dtype=float)[None, :],
                               np.zeros(n, dtype=int))


def valley_fill_grouped(fleet: Fleet, p: EVParams, base_by_group: np.ndarray,
                        group: np.ndarray) -> np.ndarray:
    """Valley filling in which each vehicle sees only its own group's load.

    With one group this is the feeder-level fill above. With one group per service
    transformer (track 4.8) each vehicle fills the valleys of its own transformer's load,
    including the vehicles already scheduled there: balancing grouped by grid asset rather
    than at the feeder head.
    """
    n = len(fleet.power_kw)
    out = np.zeros((n, 48))
    total = np.array(base_by_group, dtype=float)
    for day in range(2):
        order = np.argsort(-fleet.energy_kwh[:, day])
        off = day * 24
        for i in order:
            if not fleet.plugged[i, day] or fleet.energy_kwh[i, day] <= 0:
                continue
            cap = fleet.power_kw[i]
            need = fleet.energy_kwh[i, day]
            # A vehicle stays plugged in until it is full, exactly as in the unmanaged and
            # TOU strategies. Without this, a window too short for the energy need made
            # valley filling deliver ~6% LESS energy than unmanaged charging and look
            # better for it (caught by tests/test_model.py energy conservation).
            w = int(min(24, max(np.ceil(fleet.dwell_h[i, day]), np.ceil(need / cap))))
            hours = (np.floor(fleet.arrival_h[i, day]).astype(int) + np.arange(w)) % 24
            hours = np.unique(hours)
            g = group[i]
            rank = np.argsort(total[g, off + hours], kind="stable")
            ordered = hours[rank]
            alloc = np.clip(need - cap * np.arange(len(ordered)), 0.0, cap)
            out[i, off + ordered] = alloc
            total[g, off + ordered] += alloc
    return out
