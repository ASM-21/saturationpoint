"""Berkeley Lab "Queued Up" interconnection queue data, and survival estimators.

MEASURED layer. `data/derived/lbnl_queue_slim.csv.gz` is the subset of columns this repo
uses, rebuilt by scripts/build_derived.py from the mirrored workbook (emp.lbl.gov is not
reachable from this environment; keanuhea/interconnection-queue-analysis mirrors it).

Two traps carried over from the author's earlier work on this dataset, both pinned by
tests here: LBNL dates are Excel serials and need origin 1899-12-30, and outcome must be
read from `q_status`, not from the presence of a date, because most withdrawn requests
carry no withdrawal date.

The load-side question this program actually wants to ask cannot be asked of this dataset:
`project_type` takes the values Generation / Surplus / Upgrade / Replacement and never
Load. See chapter 3.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..paths import DERIVED

STUDY_END = pd.Timestamp("2024-12-31")


def load_queue() -> pd.DataFrame:
    p = DERIVED / "lbnl_queue_slim.csv.gz"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run scripts/build_derived.py")
    df = pd.read_csv(p)
    for c in ("q_date", "prop_date", "on_date", "wd_date", "ia_date"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["mw1"] = pd.to_numeric(df["mw1"], errors="coerce")
    return df


def duration_years(a: pd.Series, b: pd.Series) -> pd.Series:
    return (b - a).dt.days / 365.25


def outcome_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Time-to-event frame: event 1 = operational, 2 = withdrawn, 0 = still active."""
    out = pd.DataFrame(index=df.index)
    out["q_date"] = df["q_date"]
    status = df["q_status"].astype(str).str.lower()
    end = df["on_date"].where(status.eq("operational"))
    end = end.fillna(df["wd_date"].where(status.eq("withdrawn")))
    # withdrawn requests with no withdrawal date: censor at study end for timing work,
    # but keep the withdrawal outcome for rate work (see `event` below).
    out["t"] = duration_years(df["q_date"], end.fillna(STUDY_END))
    out["event"] = np.where(status.eq("operational"), 1,
                            np.where(status.eq("withdrawn") & df["wd_date"].notna(), 2, 0))
    out["status"] = status
    out["dated_withdrawal"] = status.eq("withdrawn") & df["wd_date"].notna()
    return out[out["t"].notna() & (out["t"] >= 0)]


def kaplan_meier(t: np.ndarray, event: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """S(t) for a single event type; any other event value is censoring."""
    t = np.asarray(t, dtype=float)
    e = np.asarray(event).astype(bool)
    order = np.argsort(t)
    t, e = t[order], e[order]
    times = np.unique(t[e])
    n = len(t)
    s, surv = 1.0, []
    for tt in times:
        at_risk = (t >= tt).sum()
        d = ((t == tt) & e).sum()
        if at_risk > 0:
            s *= 1.0 - d / at_risk
        surv.append(s)
    return times, np.asarray(surv) if len(times) else (np.array([]), np.array([]))


def km_median(t: np.ndarray, event: np.ndarray) -> float:
    """Median time to event, or nan when S(t) never reaches 0.5 (the usual case here)."""
    times, surv = kaplan_meier(t, event)
    below = np.where(surv <= 0.5)[0]
    return float(times[below[0]]) if len(below) else float("nan")


def cumulative_incidence(t: np.ndarray, event: np.ndarray, cause: int = 1,
                         hazard_multiplier: float = 1.0):
    """Aalen-Johansen cumulative incidence with competing risks.

    `hazard_multiplier` scales the cause-specific hazard of the *other* cause, which is
    how chapter 3.8 tests "what if large loads withdraw 1.5x or 2x as readily" without
    letting a probability leave [0, 1].
    """
    t = np.asarray(t, dtype=float)
    e = np.asarray(event, dtype=int)
    order = np.argsort(t)
    t, e = t[order], e[order]
    times = np.unique(t[e > 0])
    n = len(t)
    s, ci, out = 1.0, 0.0, []
    for tt in times:
        at_risk = (t >= tt).sum()
        if at_risk == 0:
            break
        d_cause = ((t == tt) & (e == cause)).sum()
        d_other = ((t == tt) & (e > 0) & (e != cause)).sum()
        h_cause = d_cause / at_risk
        h_other = min(1.0, hazard_multiplier * d_other / at_risk)
        ci += s * h_cause
        s *= max(0.0, 1.0 - h_cause - h_other)
        out.append(ci)
    return times, np.asarray(out)


def incidence_at(t: np.ndarray, event: np.ndarray, horizon: float, cause: int = 1,
                 hazard_multiplier: float = 1.0) -> float:
    times, ci = cumulative_incidence(t, event, cause, hazard_multiplier)
    if not len(times):
        return 0.0
    idx = np.searchsorted(times, horizon, side="right") - 1
    return float(ci[idx]) if idx >= 0 else 0.0
