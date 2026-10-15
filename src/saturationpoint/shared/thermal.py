"""Service-transformer thermal limits: IEEE C57.91 Clause 7 exponential equations.

Track R.2 uses this to replace the 120%-of-nameplate sensitivity bound with the quantity
C57.91 actually limits: winding hottest-spot temperature and the insulation aging it
causes, given each transformer's hour-by-hour load and the station's hour-by-hour air
temperature on the design day.

Model (C57.91-2011 Clause 7, exponential solution, load constant within each hour):
  ultimate top-oil rise      dTO_U = dTO_R * ((K^2 R + 1) / (R + 1))^n
  top-oil rise               dTO(t + dt) = dTO_U + (dTO(t) - dTO_U) exp(-dt / tau_TO)
  hottest-spot rise over oil dH = dH_R * K^(2m)       (winding time constant of ~4 min:
                                                     treated as instantaneous)
  hottest spot               TH = TA + dTO + dH
  aging acceleration         F_AA = exp(15000/383 - 15000/(TH + 273))   (110 C reference)
K is apparent load over nameplate kVA. Each design day is treated as a repeating 24-hour
cycle and run to its periodic steady state, the usual treatment of a daily load cycle.

Parameters, ASSUMED, one set for every service transformer (stated with sources in the
`inputs` of every result that uses them):
  dTO_R = 55 C, dH_R = 25 C  an 80 C hottest-spot rise at rated load: the 65 C average
                             winding rise convention behind C57.91's 110 C reference
                             (110 C = 80 C rise over a 30 C ambient)
  n = m = 0.8                IEC 60076-7 exponents for ONAN distribution transformers
                             (oil x = 0.8, winding y = 2m = 1.6)
  tau_TO = 3 h               IEC 60076-7 oil time constant for distribution transformers
                             (180 min)
  R = 5                      ratio of load loss to no-load loss at rated load
Criteria:
  normal_life  daily equivalent aging F_EQA <= 1 on each design day and hottest spot
               <= 120 C at all times (C57.91's ceiling for a variable daily profile at
               normal life expectancy)
  gassing      hottest spot <= 140 C, above which C57.91 warns of gas bubbles in the oil
               (clause 8.2.1 for distribution transformers), with no aging limit on the
               design day: planned loading beyond nameplate, paid for in insulation life
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

AGING_B = 15000.0
REF_K = 383.0                 # 110 C in kelvin


@dataclass(frozen=True)
class ThermalParams:
    d_to_rated: float = 55.0
    d_h_rated: float = 25.0
    n: float = 0.8
    m: float = 0.8
    tau_to_h: float = 3.0
    r_loss: float = 5.0
    substeps: int = 6
    cycles: int = 3


@dataclass(frozen=True)
class ThermalCriterion:
    name: str                       # "normal_life" | "gassing"
    hot_spot_limit_c: float
    aging_limit: float | None       # daily F_EQA ceiling, or None
    params: ThermalParams = ThermalParams()


NORMAL_LIFE = ThermalCriterion("normal_life", 120.0, 1.0)
GASSING = ThermalCriterion("gassing", 140.0, None)


def aging_factor(hot_spot_c: np.ndarray) -> np.ndarray:
    return np.exp(AGING_B / REF_K - AGING_B / (np.asarray(hot_spot_c) + 273.0))


def equivalent_hot_spot(f_eqa: np.ndarray) -> np.ndarray:
    """The constant hottest spot that ages insulation at the rate F_EQA."""
    return AGING_B / (AGING_B / REF_K - np.log(np.maximum(f_eqa, 1e-300))) - 273.0


def day_cycle(k: np.ndarray, ambient_c: np.ndarray, p: ThermalParams = ThermalParams()):
    """Periodic steady state of one design day.

    k: (n_x, 24) load over nameplate; ambient_c: (24,). Returns (hot_spot (n_x, 24, s),
    top_oil_rise (n_x, 24, s)) at the end of each of `s` substeps per hour.
    """
    k = np.asarray(k, dtype=float)
    amb = np.asarray(ambient_c, dtype=float)
    n_x = k.shape[0]
    s = p.substeps
    decay = np.exp(-(1.0 / s) / p.tau_to_h)
    d_to_u = p.d_to_rated * ((k ** 2 * p.r_loss + 1.0) / (p.r_loss + 1.0)) ** p.n
    d_h = p.d_h_rated * k ** (2.0 * p.m)
    d_to = d_to_u.mean(axis=1)                       # start near the daily mean
    hs = np.empty((n_x, 24, s))
    to = np.empty((n_x, 24, s))
    for _ in range(p.cycles):
        for h in range(24):
            for j in range(s):
                d_to = d_to_u[:, h] + (d_to - d_to_u[:, h]) * decay
                to[:, h, j] = d_to
                hs[:, h, j] = amb[h] + d_to + d_h[:, h]
    return hs, to


def utilization(k: np.ndarray, ambient_c: np.ndarray, crit: ThermalCriterion) -> tuple:
    """(24, n_x) thermal utilization for one design day, > 1 exactly when the criterion
    is violated, plus per-transformer peak hottest spot and daily aging.

    Hourly entries are hottest-spot rise over its allowance at that hour's ambient,
    (TH - TA) / (limit - TA); the daily aging test, expressed the same way through the
    aging-equivalent constant hottest spot, is added at each transformer's hottest hour.
    """
    hs, _ = day_cycle(k, ambient_c, crit.params)
    amb = np.asarray(ambient_c, dtype=float)
    hs_hour = hs.max(axis=2)                                         # (n_x, 24)
    u = (hs_hour - amb[None, :]) / (crit.hot_spot_limit_c - amb[None, :])
    f_eqa = aging_factor(hs).mean(axis=(1, 2))                       # (n_x,)
    if crit.aging_limit is not None:
        eq = equivalent_hot_spot(f_eqa / crit.aging_limit)
        ta = amb.mean()
        u_age = (eq - ta) / (110.0 - ta)
        hot = hs_hour.argmax(axis=1)
        rows = np.arange(len(hot))
        u[rows, hot] = np.maximum(u[rows, hot], u_age)
    return u.T, {"peak_hot_spot_c": hs_hour.max(axis=1), "f_eqa": f_eqa}
