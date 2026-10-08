"""How the synthetic feeder population compares with real and published US feeders.

Added after the literature review, which identified representativeness as the repo's
largest gap. Two kinds of check:

V.1  Published ranges. The population's parameters against summary ranges published for
     NREL's SMART-DS feeders (validated against utility feeders), the PNNL taxonomy feeders,
     the EPRI test circuits and standard planning practice. Some ranges are derived
     (published totals divided by published counts) and are labeled as such. A range is a
     weak test: a parameter mostly inside it says little, a parameter mostly outside it is
     a strong signal.
V.2  Real feeder models. See xval/real_feeders.py: the same parameters, and a like-for-like
     EV saturation, computed on public utility-derived test circuits.

SMART-DS itself (data.openei.org / the OEDI S3 data lake) is not reachable from the build
environment, so the protocol for running the metric on SMART-DS is in CONTRIBUTING.md.
"""

from __future__ import annotations

from .provenance import MODELED, Result
from .shared.feeder_state import FeederState, evaluate
from .shared.feeders import CONDUCTORS, load_population
from .shared.loads import HomeParams
from .shared.weather import load_stations

PALMINTIER = "Palmintier et al. 2021, Electric Power Systems Research 190:106665 (SMART-DS)"
POSTIGO = "Postigo Marcos et al. 2017, Energies 10(11):1896"
SHORT = "Short, Electric Power Distribution Handbook"

# parameter -> ((low, high), source, derived?)
BENCHMARKS = {
    "customers_per_feeder": ((94.0, 2607.0), f"typical range across 9,734 utility feeders, "
                                             f"{PALMINTIER}", False),
    "customers_per_service_transformer": ((5.2, 7.7), f"regional means derived from published "
                                                      f"totals, {PALMINTIER}; includes "
                                                      f"commercial customers", True),
    "installed_kva_per_customer": ((3.4, 11.8), f"EPRI Ckt7 to Ckt5, derived, {POSTIGO}", True),
    "trunk_length_km": ((0.0, 33.5), f"typical three-phase MV length, 0 to 20.84 mi, "
                                     f"{PALMINTIER}", False),
    "peak_mw": ((4.181, 13.793), f"typical total real load per feeder, {PALMINTIER}", False),
    "peak_mw_vs_pnnl_1247kv": ((1.4, 9.4), f"PNNL taxonomy 12.47 kV-class feeders, via "
                                           f"{POSTIGO}", False),
    "first_trunk_section_ampacity_a": ((400.0, 600.0), f"main feeder planned for 400 A normal "
                                                       f"and 600 A emergency, {SHORT}", False),
}


def population_stats(limit=None) -> list[dict]:
    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], HomeParams())
        n_homes = len(st.lay.homes)
        peak = evaluate(st).peak_mw
        rows.append({
            "fid": spec.fid,
            "customers_per_feeder": n_homes,
            "customers_per_service_transformer": n_homes / st.lay.n_xfmr,
            "installed_kva_per_customer": float(st.xfmr_cap_kva.sum()) / n_homes,
            "trunk_length_km": spec.length_km,
            "peak_mw": peak,
            "peak_mw_vs_pnnl_1247kv": peak,
            "first_trunk_section_ampacity_a": CONDUCTORS[spec.cond_start][3],
            "peak_amps_at_head": peak * 1e3 / (3 ** 0.5 * 12.47 * 0.98),
        })
    return rows


def track_v1(limit=None):
    import pandas as pd

    df = pd.DataFrame(population_stats(limit))
    out = {}
    for key, ((lo, hi), source, derived) in BENCHMARKS.items():
        v = df[key].astype(float)
        out[key] = {"population_min": round(float(v.min()), 3),
                    "population_median": round(float(v.median()), 3),
                    "population_max": round(float(v.max()), 3),
                    "published_range": [lo, hi],
                    "share_inside_published_range": round(float(v.between(lo, hi).mean()), 4),
                    "share_below": round(float((v < lo).mean()), 4),
                    "share_above": round(float((v > hi).mean()), 4),
                    "source": source, "derived_benchmark": derived}
    head = df.peak_amps_at_head
    planning = {"share_of_feeders_whose_peak_exceeds_400a": round(float((head > 400).mean()), 4),
                "share_of_feeders_whose_peak_exceeds_600a": round(float((head > 600).mean()), 4),
                "median_peak_amps_at_head": round(float(head.median()), 1)}
    return [
        Result("V.1", "population_vs_published_feeder_benchmarks", out, "mixed", MODELED,
               "Each population parameter's spread against the published range for real or "
               "utility-validated US feeders, with the share of the 300 feeders inside it.",
               scope="Benchmarks are summary ranges, not distributions. Derived benchmarks "
                     "are less reliable than published ones and are flagged.",
               inputs={"n_feeders": int(len(df))}),
        Result("V.1", "population_peak_vs_trunk_planning_limits", planning, "share of feeders",
               MODELED,
               "How many feeders' existing peak current at the substation already exceeds the "
               "400 A normal and 600 A emergency planning limits utilities typically apply to "
               "a 12.47 kV main trunk. The population's trunks are sized by conductor rating "
               "(530-900 A at the head), not by those planning limits; the robustness sweep "
               "re-runs every headline with the limits imposed.",
               inputs={"power_factor_assumed": 0.98, "kv": 12.47}),
    ], df
