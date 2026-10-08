"""Re-run every headline across the analyst choices it rests on.

The falsification tracks inside each chapter attack the *model* (driver heterogeneity,
worst-case load mixes, price-based flexibility). This module attacks the *analyst*: each
headline in README.md depends on choices a reasonable reviewer could have made
differently, and here every one of them is flipped and the headline recomputed on the same
feeders. A headline whose direction survives every flip is reported as robust; one that
does not is rescoped in FALSIFICATION.md rather than defended.

Choices attacked
  xfmr_limit_1.2        transformers allowed to 120% of nameplate (short-term loading)
                        instead of 100%
  ansi_range_b          service voltage floor at ANSI C84.1 Range B (0.917 pu) instead
                        of Range A (0.95 pu)
  dc_at_substation      point load sited at the first node instead of 60% down the trunk
  dc_at_feeder_end      point load sited at the last node
  ev_8kwh / ev_14kwh    daily EV energy 8 or 14 kWh instead of 11
  resampled_population  a fresh population drawn with a different seed
  trunk_limit_600a/400a every primary branch capped at the 600 A emergency or 400 A normal
                        rating utilities typically plan a 12.47 kV main trunk to (added
                        after the literature review)
All variants run on the same 100-feeder subset (50 per substation mode) except the
resampled one, which is its own 100 feeders by construction.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .provenance import MODELED, Result
from .shared import evsessions as evs
from .shared.evsessions import EVParams
from .shared.feeder_state import FeederState, attach_ev, attach_hp, evaluate
from .shared.feeders import build_population, load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import firm_headroom_kw, saturation
from .shared.weather import load_stations

VARIANTS = {
    "base": {},
    "xfmr_limit_1.2": {"xfmr_limit": 1.2},
    "ansi_range_b": {"v_min_service": 0.917},
    "dc_at_substation": {"dc_node": "first"},
    "dc_at_feeder_end": {"dc_node": "last"},
    "ev_8kwh": {"ev": EVParams(daily_kwh_per_ev=8.0)},
    "ev_14kwh": {"ev": EVParams(daily_kwh_per_ev=14.0)},
    "resampled_population": {"resample": True},
    # Added after the literature review: utilities typically plan a 12.47 kV main trunk
    # for 400 A normal and 600 A emergency loading (Short, Electric Power Distribution
    # Handbook), below the 795 ACSR conductor rating some sampled trunks start with.
    "trunk_limit_600a": {"amp_cap": 600.0},
    "trunk_limit_400a": {"amp_cap": 400.0},
}
H1_EV_PEN = 20.0
STAGGER_STARTS = (21, 22, 23, 0)


def _state(spec, stations, v, strategy, ev_params):
    st = FeederState.build(spec, stations[spec.station_key], HomeParams())
    if "xfmr_limit" in v:
        st.xfmr_limit = v["xfmr_limit"]
    if "v_min_service" in v:
        st.v_min_service = v["v_min_service"]
    if "amp_cap" in v:
        st.amp_cap = v["amp_cap"]
    attach_hp(st)
    attach_ev(st, strategy, ev_params)
    return st


def headlines_for(spec, stations, v: dict) -> dict:
    """Every README headline for one feeder under one set of analyst choices."""
    from .ch1_ev import _managed_profile_fn

    ev_params = v.get("ev", EVParams())
    node = {"first": 1, "last": spec.n_nodes}.get(v.get("dc_node"), spec.dc_node)

    st = _state(spec, stations, v, "unmanaged", ev_params)
    out = {"fid": spec.fid, "baseline_violated": bool(evaluate(st).u_max > 1.0)}
    out["ev_unmanaged"] = saturation(st, "ev").penetration
    out["dc_mw"] = saturation(st, "dc", background={"dc_node": node}).raw
    out["h1_unmanaged_kw"] = firm_headroom_kw(st, background={"ev_pen": H1_EV_PEN,
                                                              "dc_node": node})

    attach_ev(st, "tou_timer", ev_params)
    out["ev_timer"] = saturation(st, "ev").penetration

    # staggered boundaries, same prices
    rng = np.random.default_rng(spec.seed + 1)
    group = rng.integers(0, len(STAGGER_STARTS), len(st.lay.homes))
    stag = np.zeros_like(st.ev_home_kw)
    for g, s in enumerate(STAGGER_STARTS):
        p = EVParams(**{**ev_params.__dict__, "tou_start_h": float(s)})
        attach_ev(st, "tou_timer", p)
        stag[group == g] = st.ev_home_kw[group == g]
    st.ev_home_kw = stag
    out["ev_staggered"] = saturation(st, "ev").penetration

    mg = _state(spec, stations, v, "managed", ev_params)
    mg.ev_home_kw = _managed_profile_fn(mg, ev_params)(H1_EV_PEN)
    out["h1_managed_kw"] = firm_headroom_kw(mg, background={"ev_pen": 100.0,
                                                            "dc_node": node})
    return out


def run_variant(name: str, limit: int = 100) -> pd.DataFrame:
    v = VARIANTS[name]
    stations = load_stations()
    if v.get("resample"):
        specs, _ = build_population(limit // 2, seed=20270101)
    else:
        specs, _ = load_population(limit)
    rows = [headlines_for(s, stations, v) for s in specs]
    df = pd.DataFrame(rows)
    df["variant"] = name
    return df


def summarize(df: pd.DataFrame) -> dict:
    """Headlines over the feeders that are within limits at today's load under this variant.

    A variant that tightens a limit (a 400 A trunk cap) can put a feeder over its limit
    before any new load arrives; every saturation there is zero by construction and says
    nothing about the new loads, so those feeders are excluded and counted instead. No
    variant in the original sweep excludes any feeder (the population was screened at
    95% of every limit).
    """
    excluded = float(df.baseline_violated.mean())
    df = df[~df.baseline_violated]
    h1 = df.h1_managed_kw - df.h1_unmanaged_kw
    stag = df.ev_staggered - df.ev_timer
    return {
        "baseline_violated_share": excluded,
        "ev_unmanaged_median": float(df.ev_unmanaged.median()),
        "ev_timer_median": float(df.ev_timer.median()),
        "timer_worse_share": float((df.ev_timer < df.ev_unmanaged).mean()),
        "dc_median_mw": float(df.dc_mw.median()),
        "dc_25mw_share": float((df.dc_mw >= 25.0).mean()),
        "h1_dc_median_kw": float(h1.median()),
        "h1_dc_share_positive": float((h1 > 0).mean()),
        "stagger_gain_median": float(stag.median()),
        "stagger_share_positive": float((stag > 0).mean()),
        "n": int(len(df)),
    }


# direction each headline must keep for the claim to stand
DIRECTIONS = {
    "timer_below_unmanaged": lambda s: s["ev_timer_median"] < s["ev_unmanaged_median"],
    "no_feeder_hosts_25mw": lambda s: s["dc_25mw_share"] == 0.0,
    "h1_point_load_positive": lambda s: s["h1_dc_median_kw"] > 0,
    "staggering_beats_single_boundary": lambda s: s["stagger_gain_median"] > 0,
}


def results_from(summaries: dict) -> list[Result]:
    held = {d: [v for v, s in summaries.items() if fn(s)] for d, fn in DIRECTIONS.items()}
    failed = {d: [v for v, s in summaries.items() if not fn(s)] for d, fn in DIRECTIONS.items()}
    base = summaries["base"]
    spans = {k: [min(s[k] for s in summaries.values()), max(s[k] for s in summaries.values())]
             for k in ("ev_unmanaged_median", "ev_timer_median", "dc_median_mw",
                       "h1_dc_median_kw", "stagger_gain_median")}
    return [
        Result("R.1", "robustness_by_variant", summaries, "mixed (see keys)", MODELED,
               "Every README headline recomputed under each alternative analyst choice, on "
               "the same 100 feeders (the resampled variant is its own 100).",
               scope="Directions are what the claims rest on; levels are expected to move "
                     "and the spans below say by how much.",
               inputs={"variants": {k: {kk: str(vv) for kk, vv in v.items()}
                                    for k, v in VARIANTS.items()},
                       "h1_ev_penetration_pct": H1_EV_PEN}),
        Result("R.1", "robustness_direction_verdicts",
               {d: {"held_in": len(held[d]), "of": len(summaries), "failed_in": failed[d]}
                for d in DIRECTIONS}, "variant counts", MODELED,
               "For each headline direction, in how many of the analyst-choice variants it "
               "held, and which variants broke it."),
        Result("R.1", "robustness_level_spans", spans, "min / max across variants", MODELED,
               "Range of each headline LEVEL across the variants: the honest error bar on "
               "the numbers the README quotes from the base case.",
               inputs={"base": base}),
    ]
