"""The one measurement every chapter computes.

`saturation()` returns the penetration of a single load type at which the feeder first
violates a steady-state constraint, *with whatever else is already on the feeder held
fixed*, plus which constraint binds and in which season. Computed identically in chapters
1, 2, 3 and 4 so chapter 4's synthesis compares like with like.

Penetration units, stated once here and referenced everywhere else:
  ev   % of households on the feeder that own an EV
  hp   % of *gas-heated* households converted to a heat pump
  dc   point-load MW at the reference node, reported as % of the feeder's baseline peak
       MW (so it is not bounded at 100%)

Two headroom measures accompany it:
  firm_headroom_kw   largest constant point load addable at the reference node without
                     violating anything in any evaluated hour ("firm" capacity)
  headroom_hours     sum over hours of the largest point load addable *in that hour alone*.
                     This is the metric chapter 5 was scoped around; chapter 5 shows it is
                     close to conserved under pure load shifting, which is why the firm
                     measure carries the ranking instead.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .feeder_state import FeederState, evaluate

CEILING = {"ev": 100.0, "hp": 100.0, "dc": 60.0}     # dc ceiling in MW
TOL = {"ev": 0.25, "hp": 0.25, "dc": 0.02}


@dataclass
class Saturation:
    load_type: str
    penetration: float          # % (see module docstring)
    raw: float                  # same as penetration for ev/hp; MW for dc
    binding: str
    binding_season: str
    binding_hour: int
    censored: bool              # no violation even at the search ceiling
    baseline_infeasible: bool
    u_at_zero: float
    peak_mw: float

    def to_dict(self) -> dict:
        return {k: (float(v) if isinstance(v, (int, float, np.floating)) else v)
                for k, v in self.__dict__.items()}


def _eval(state: FeederState, load_type: str, x: float, bg: dict, profile_fn=None):
    kw = dict(bg)
    # profile_fn(x) returns the EV schedule at x: for "ev", a coordinated schedule rebuilt
    # at each EV penetration; for "hp", a schedule that sees the heat pumps present at x
    # (track 4.8). Nothing else passes one.
    if profile_fn is not None and load_type in ("ev", "hp"):
        kw["ev_kw"] = profile_fn(x)
    if load_type == "ev":
        kw["ev_pen"] = x
    elif load_type == "hp":
        kw["hp_pen"] = x
    elif load_type == "dc":
        kw["dc_mw"] = x
    else:
        raise ValueError(f"unknown load type {load_type!r}")
    return evaluate(state, **kw)


def _violated(e, criterion: str, share_threshold: float) -> bool:
    if criterion == "first":
        return e.u_max > 1.0
    if criterion == "share":
        return (max(e.u_line, e.u_volt) > 1.0
                or e.detail["xfmr_share_over"] > share_threshold)
    raise ValueError(f"unknown criterion {criterion!r}")


def saturation(state: FeederState, load_type: str, background: dict | None = None,
               ceiling: float | None = None, tol: float | None = None,
               criterion: str = "first", share_threshold: float = 0.05,
               profile_fn=None) -> Saturation:
    bg = dict(background or {})
    bg.pop({"ev": "ev_pen", "hp": "hp_pen", "dc": "dc_mw"}[load_type], None)
    hi = CEILING[load_type] if ceiling is None else ceiling
    tol = TOL[load_type] if tol is None else tol

    e0 = _eval(state, load_type, 0.0, bg, profile_fn)
    if _violated(e0, criterion, share_threshold):
        return Saturation(load_type, 0.0, 0.0, e0.binding, e0.binding_season,
                          e0.binding_hour, False, True, e0.u_max, e0.peak_mw)
    e_hi = _eval(state, load_type, hi, bg, profile_fn)
    if not _violated(e_hi, criterion, share_threshold):
        pen = hi if load_type != "dc" else 100.0 * hi / max(e0.peak_mw, 1e-6)
        return Saturation(load_type, pen, hi, e_hi.binding, e_hi.binding_season,
                          e_hi.binding_hour, True, False, e0.u_max, e0.peak_mw)

    lo, last = 0.0, e_hi
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        e = _eval(state, load_type, mid, bg, profile_fn)
        if _violated(e, criterion, share_threshold):
            hi, last = mid, e
        else:
            lo = mid
    pen = lo if load_type != "dc" else 100.0 * lo / max(e0.peak_mw, 1e-6)
    return Saturation(load_type, pen, lo, last.binding, last.binding_season,
                      last.binding_hour, False, False, e0.u_max, e0.peak_mw)


def firm_headroom_kw(state: FeederState, background: dict | None = None,
                     ceiling_mw: float = 60.0, tol_kw: float = 5.0) -> float:
    """Largest constant point load (kW) addable at the reference node."""
    bg = dict(background or {})
    bg.pop("dc_mw", None)
    lo, hi = 0.0, ceiling_mw * 1000.0
    if evaluate(state, **bg).u_max > 1.0:
        return 0.0
    if evaluate(state, dc_mw=hi / 1000.0, **bg).u_max <= 1.0:
        return hi
    while hi - lo > tol_kw:
        mid = 0.5 * (lo + hi)
        if evaluate(state, dc_mw=mid / 1000.0, **bg).u_max > 1.0:
            hi = mid
        else:
            lo = mid
    return lo


def hourly_headroom_kw(state: FeederState, background: dict | None = None,
                       ceiling_mw: float = 60.0, tol_kw: float = 10.0) -> np.ndarray:
    """(48,) largest point load addable in each hour considered on its own."""
    bg = dict(background or {})
    bg.pop("dc_mw", None)
    node = (bg.get("dc_node") or state.spec.dc_node) - 1
    n_nodes = state.spec.n_nodes

    def u_hours(add_kw: np.ndarray) -> np.ndarray:
        extra = np.zeros((n_nodes, 48))
        extra[node] = add_kw
        ev = evaluate(state, extra_node_kw=extra, **bg)
        return ev.detail["u_hour"]

    lo = np.zeros(48)
    hi = np.full(48, ceiling_mw * 1000.0)
    if np.any(u_hours(lo) > 1.0):
        hi = np.where(u_hours(lo) > 1.0, 0.0, hi)
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        bad = u_hours(mid) > 1.0
        hi = np.where(bad, mid, hi)
        lo = np.where(bad, lo, mid)
        if np.all(hi - lo <= tol_kw):
            break
    return lo


def headroom_hours_kwh(state: FeederState, background: dict | None = None) -> float:
    """Sum of hourly headroom over the two design days, in kWh."""
    return float(hourly_headroom_kw(state, background).sum())
