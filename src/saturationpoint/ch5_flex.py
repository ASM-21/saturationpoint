"""Chapter 5 - what a unit of flexibility is worth, in one currency, across load types.

The chapter exists because chapters 1-3 each measure "flexibility" in their own units
(charging strategy, thermostat setback, curtailable fraction) and none of them can be
compared to the others. Here every intervention is scored by what it does to the same two
feeder quantities, on the same feeders, in the same hours:

  firm headroom      kW of firm point load the feeder can additionally serve
  headroom-hours     kWh of energy the feeder could additionally serve across the two
                     design days, hour by hour

5.4 is the honest part: these two metrics do not rank interventions the same way, and the
scope doc's original plan to lead with headroom-hours would have produced a different
league table than the firm measure. Both are reported; the firm measure carries the
ranking because it is the one a planner can actually sell an interconnection against.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .provenance import ASSUMED, MODELED, Result
from .shared.evsessions import EVParams
from .shared.feeder_state import FeederState, attach_ev, attach_hp, evaluate
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import firm_headroom_kw, headroom_hours_kwh
from .shared.stats import kendall_tau
from .shared.weather import load_stations

BASE_SCENARIO = {"ev_pen": 10.0, "hp_pen": 10.0}
# 10/10, not chapter 4's 20/20: at 20/20 most feeders are already over a limit, firm
# headroom is zero with or without any intervention, and every gain rounds to zero. The
# share of feeders with positive firm headroom is reported with the gains.


@dataclass
class ProgramCost:
    """ASSUMED annualized program costs. Every ranking in this chapter is conditional."""

    managed_charging_usd_per_ev_year: float = 60.0
    tou_randomization_usd_per_ev_year: float = 5.0
    hp_setback_control_usd_per_home_year: float = 40.0
    dc_curtailment_usd_per_mw_year: float = 25000.0


def _interventions(spec, stations, p: HomeParams):
    """Build (name, state, background, adopters) tuples that differ only in flexibility."""
    from .ch1_ev import _managed_profile_fn

    out = {}
    st = FeederState.build(spec, stations[spec.station_key], p)
    attach_hp(st)
    attach_ev(st, "unmanaged", EVParams())
    out["none"] = (st, dict(BASE_SCENARIO), 0.0)

    st_tou = FeederState.build(spec, stations[spec.station_key], p)
    attach_hp(st_tou)
    attach_ev(st_tou, "tou_random", EVParams())
    out["tou_randomized_start"] = (st_tou, dict(BASE_SCENARIO), 0.0)

    st_mg = FeederState.build(spec, stations[spec.station_key], p)
    attach_hp(st_mg)
    attach_ev(st_mg, "managed", EVParams())
    st_mg.ev_home_kw = _managed_profile_fn(st_mg, EVParams())(BASE_SCENARIO["ev_pen"])
    out["managed_charging"] = (st_mg, {"ev_pen": 100.0, "hp_pen": BASE_SCENARIO["hp_pen"]}, 0.0)

    st_hp = FeederState.build(spec, stations[spec.station_key], p)
    attach_hp(st_hp)
    attach_ev(st_hp, "unmanaged", EVParams())
    # heat pump flexibility as a 2-hour pre-heat: shift 35% of the peak-hour heating load
    # into the two hours before it. Thermal-mass-limited, so only the peak hours move.
    prof = st_hp.hp_home_kw.copy()
    for day in range(2):
        sl = slice(day * 24, (day + 1) * 24)
        agg = prof[:, sl].sum(axis=0)
        peak = int(np.argmax(agg))
        move = 0.35 * prof[:, sl][:, peak]
        prof[:, sl][:, peak] -= move
        prof[:, sl][:, (peak - 1) % 24] += 0.5 * move
        prof[:, sl][:, (peak - 2) % 24] += 0.5 * move
    st_hp.hp_home_kw = prof
    out["hp_preheat"] = (st_hp, dict(BASE_SCENARIO), 0.0)
    return out


def track_5_1(limit=None, p=None) -> tuple[list[Result], pd.DataFrame]:
    """Every intervention scored in the same two units on the same feeders."""
    p = p or HomeParams()
    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        ivs = _interventions(spec, stations, p)
        base_state, base_bg, _ = ivs["none"]
        row = {"fid": spec.fid, "zone": stations[spec.station_key].zone,
               "n_homes": len(base_state.lay.homes)}
        for name, (st, bg, _) in ivs.items():
            row[f"{name}_firm_kw"] = firm_headroom_kw(st, background=bg)
            row[f"{name}_hh_kwh"] = headroom_hours_kwh(st, background=bg)
        rows.append(row)
    df = pd.DataFrame(rows)
    names = [n for n in ("tou_randomized_start", "managed_charging", "hp_preheat")]
    firm = {n: float((df[f"{n}_firm_kw"] - df["none_firm_kw"]).median()) for n in names}
    firm_mean = {n: float((df[f"{n}_firm_kw"] - df["none_firm_kw"]).mean()) for n in names}
    positive = float((df["none_firm_kw"] > 0).mean())
    hh = {n: float((df[f"{n}_hh_kwh"] - df["none_hh_kwh"]).mean()) for n in names}
    out = [
        Result("5.1", "firm_headroom_gain_kw", firm_mean, "kW (population mean)", MODELED,
               "Mean gain in firm point-load headroom per feeder from each flexibility "
               "intervention, against the same feeder with no intervention. The median "
               "gain is zero for all three (most feeders do not change), so the mean is "
               "the informative aggregate; medians are in inputs.",
               scope=f"Scenario: {BASE_SCENARIO}. Gains are per feeder, not per device.",
               inputs={"n_feeders": int(len(df)), "scenario": BASE_SCENARIO,
                       "median_gain_kw": firm,
                       "share_with_positive_firm_headroom_without_intervention": positive}),
        Result("5.1", "headroom_hours_gain_kwh", hh, "kWh over two design days", MODELED,
               "The same interventions scored in headroom-hours instead (population mean).",
               inputs={"n_feeders": int(len(df))}),
    ]
    return out, df


def track_5_2(limit=None, costs: ProgramCost | None = None, precomputed=None
              ) -> tuple[list[Result], pd.DataFrame]:
    """Cost per unit of capacity released, which is the number a planner can act on."""
    costs = costs or ProgramCost()
    res, df = precomputed if precomputed is not None else track_5_1(limit)
    # population MEAN gain, not the median: most feeders show zero firm change (they are
    # either over a limit with or without the program, or unconstrained), so the median is
    # zero for every program and cost-per-kW is undefined. A program is deployed across a
    # fleet of feeders, so total kW released per feeder on average is the planner's number.
    names = ["tou_randomized_start", "managed_charging", "hp_preheat"]
    firm = {n: float((df[f"{n}_firm_kw"] - df["none_firm_kw"]).mean()) for n in names}
    rows = []
    for name, gain in firm.items():
        n_dev = df.n_homes.median() * (BASE_SCENARIO["ev_pen"] / 100.0
                                       if "charging" in name or "tou" in name
                                       else BASE_SCENARIO["hp_pen"] / 100.0)
        unit = {"managed_charging": costs.managed_charging_usd_per_ev_year,
                "tou_randomized_start": costs.tou_randomization_usd_per_ev_year,
                "hp_preheat": costs.hp_setback_control_usd_per_home_year}[name]
        annual = unit * n_dev
        rows.append({"intervention": name, "gain_kw": gain, "devices": float(n_dev),
                     "annual_cost_usd": float(annual),
                     "usd_per_kw_firm_year": float(annual / gain) if gain > 0 else np.inf})
    out_df = pd.DataFrame(rows).sort_values("usd_per_kw_firm_year")
    out = [
        Result("5.2", "cost_per_kw_firm_year",
               {r.intervention: (None if not np.isfinite(r.usd_per_kw_firm_year)
                                 else round(float(r.usd_per_kw_firm_year), 1))
                for r in out_df.itertuples()},
               "$/kW-firm-year", MODELED,
               "Annualized program cost per kW of firm feeder headroom released, by "
               "intervention, using the population-mean kW released per feeder. null "
               "means the intervention released no firm headroom on average (or removed "
               "some), so cost per kW is undefined rather than infinite-and-plotted.",
               scope="Program costs are ASSUMED and swept in 5.5; the ordering is the "
                     "claim, not the level.",
               inputs={"costs": costs.__dict__, "scenario": BASE_SCENARIO}),
        Result("5.2", "cheapest_intervention", str(out_df.iloc[0].intervention), "name",
               MODELED, "Lowest cost per kW-firm-year at the assumed program costs."),
    ]
    return out, out_df


def track_5_4(limit=None, precomputed=None) -> tuple[list[Result], pd.DataFrame]:
    """Does the metric choice change the answer? (It does.)"""
    res, df = precomputed if precomputed is not None else track_5_1(limit)
    names = ["tou_randomized_start", "managed_charging", "hp_preheat"]
    per_feeder = []
    for _, row in df.iterrows():
        f = np.array([row[f"{n}_firm_kw"] - row["none_firm_kw"] for n in names])
        h = np.array([row[f"{n}_hh_kwh"] - row["none_hh_kwh"] for n in names])
        # only feeders where BOTH metrics name a strict winner; ties at zero say nothing
        if (f == f.max()).sum() > 1 or (h == h.max()).sum() > 1:
            continue
        per_feeder.append({"fid": row.fid, "firm_best": names[int(np.argmax(f))],
                           "hh_best": names[int(np.argmax(h))],
                           "agree": names[int(np.argmax(f))] == names[int(np.argmax(h))]})
    pf = pd.DataFrame(per_feeder, columns=["fid", "firm_best", "hh_best", "agree"])
    firm_rank = [float((df[f"{n}_firm_kw"] - df["none_firm_kw"]).mean()) for n in names]
    hh_rank = [float((df[f"{n}_hh_kwh"] - df["none_hh_kwh"]).mean()) for n in names]
    tau, p = kendall_tau(firm_rank, hh_rank)
    out = [
        Result("5.4", "metric_choice_agreement",
               {"share_of_feeders_same_winner": float(pf.agree.mean()) if len(pf) else None,
                "n_feeders_with_strict_winners": int(len(pf)),
                "kendall_tau_of_population_rankings": round(float(tau), 3),
                "firm_ranking": dict(zip(names, firm_rank)),
                "headroom_hours_ranking": dict(zip(names, hh_rank))},
               "share / tau", MODELED,
               "Whether firm headroom and headroom-hours pick the same best intervention. "
               "They do not always, which is why this repo leads with the firm measure and "
               "publishes both.",
               scope="Headroom-hours is close to conserved under pure load shifting: moving "
                     "load out of the peak hour buys firm capacity but often gives the "
                     "energy back in the hours it moves into.",
               inputs={"n_feeders": int(len(df))}),
    ]
    return out, pf


def track_5_5(limit=None, precomputed=None) -> tuple[list[Result], pd.DataFrame]:
    """Falsification: is the 5.2 ranking an artifact of the assumed program costs?"""
    base = ProgramCost()
    variants = {
        "base": base,
        "managed_charging_half_cost": ProgramCost(managed_charging_usd_per_ev_year=30.0),
        "managed_charging_double_cost": ProgramCost(managed_charging_usd_per_ev_year=120.0),
        "hp_control_half_cost": ProgramCost(hp_setback_control_usd_per_home_year=20.0),
        "tou_costs_10x": ProgramCost(tou_randomization_usd_per_ev_year=50.0),
    }
    pre = precomputed if precomputed is not None else track_5_1(limit)
    rows = []
    for name, c in variants.items():
        res, df = track_5_2(limit, c, precomputed=pre)
        vals = {r.name: r for r in res}["cost_per_kw_firm_year"].value
        winner = {r.name: r for r in res}["cheapest_intervention"].value
        rows.append({"variant": name, "winner": winner,
                     **{f"cost_{k}": v for k, v in vals.items()}})
    d = pd.DataFrame(rows)
    out = [
        Result("5.5", "ranking_stability_under_cost_assumptions",
               {r.variant: r.winner for r in d.itertuples()}, "intervention name", MODELED,
               "Which intervention is cheapest per kW-firm-year under each program-cost "
               "assumption. A ranking that survives a 2x cost swing in either direction is "
               "a ranking; one that does not is a restatement of the cost assumption.",
               inputs={"n_feeders": "as run"}),
    ]
    return out, d


# --- 5.6 delivered flexibility ---------------------------------------------------------
# Pre-registered in PREREGISTRATION.md, addendum 3 (1 December 2026), before this code.
SHARE_GRID = tuple(round(0.1 * i, 1) for i in range(11))
BOOTSTRAP_5_6 = 2_000
SEED_5_6 = 20261201
PROGRAMS_5_6 = ("tou_randomized_start", "managed_charging")


def load_realisation() -> dict:
    """Residential DR realisation from phantomload (tools/build_dr_realisation.py)."""
    import json

    from .paths import DERIVED

    with open(DERIVED / "dr_realisation_residential.json") as fh:
        return json.load(fh)


def realisation_shares() -> tuple[float, ...]:
    a = load_realisation()["anchors"]
    return tuple(sorted(set(SHARE_GRID) | {a["low"], a["mean"], a["high"]}))


def partial_managed_profile(state: FeederState, share: float, ev_pen: float) -> np.ndarray:
    """Managed charging when only `share` of the enrolled vehicles follow the coordinator.

    Non-responders charge on arrival. Responders valley-fill around the existing load plus
    the non-responders' charging (the coordinator sees what it does not control). At
    share 1.0 this is exactly ch1's _managed_profile_fn, which tests/test_model.py pins.
    """
    from .shared import evsessions as evs
    from .shared.feeder_state import feeder_base_kw

    params = EVParams(responder_share=share)
    rng = np.random.default_rng(state.spec.seed)
    fleet = evs.sample_fleet(len(state.lay.homes), rng, params)
    mask = state.lay.rank_ev < ev_pen / 100.0

    def sub(keep):
        return evs.Fleet(fleet.energy_kwh * keep[:, None], fleet.power_kw * keep,
                         fleet.arrival_h, fleet.dwell_h, fleet.plugged & keep[:, None],
                         fleet.responder)

    non = mask & ~fleet.responder
    resp = mask & fleet.responder
    unm = evs.charging_profiles(sub(non), "unmanaged", params, rng=rng)
    base = feeder_base_kw(state) + unm.sum(axis=0)
    vf = evs.charging_profiles(sub(resp), "managed", params, base_kw=base, rng=rng)
    return unm + vf


def _feeder_5_6(job) -> dict:
    """Firm headroom for one feeder at every responder share. Top level for spawn."""
    fid, shares, p = job
    specs, _ = load_population(None)
    spec = next(s for s in specs if s.fid == fid)
    stations = load_stations()
    st0 = FeederState.build(spec, stations[spec.station_key], p)
    attach_hp(st0)
    attach_ev(st0, "unmanaged", EVParams())
    row = {"fid": fid, "n_homes": len(st0.lay.homes),
           "none_firm_kw": firm_headroom_kw(st0, background=dict(BASE_SCENARIO))}
    for s in shares:
        st = FeederState.build(spec, stations[spec.station_key], p)
        attach_hp(st)
        attach_ev(st, "tou_random", EVParams(responder_share=s))
        row[f"tou_randomized_start@{s}"] = firm_headroom_kw(
            st, background=dict(BASE_SCENARIO))
        st = FeederState.build(spec, stations[spec.station_key], p)
        attach_hp(st)
        attach_ev(st, "managed", EVParams())
        st.ev_home_kw = partial_managed_profile(st, s, BASE_SCENARIO["ev_pen"])
        row[f"managed_charging@{s}"] = firm_headroom_kw(
            st, background={"ev_pen": 100.0, "hp_pen": BASE_SCENARIO["hp_pen"]})
    return row


def sweep_5_6(limit=None, shares=None, p=None, n_workers: int | None = None) -> pd.DataFrame:
    """Per-feeder firm headroom for both programs across responder shares."""
    import concurrent.futures as cf
    import multiprocessing as mp
    import os

    p = p or HomeParams()
    shares = tuple(shares or realisation_shares())
    specs, _ = load_population(limit)
    jobs = [(s.fid, shares, p) for s in specs]
    workers = n_workers or max(1, (os.cpu_count() or 1))
    if workers > 1 and len(jobs) > 1:
        with cf.ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as pool:
            rows = list(pool.map(_feeder_5_6, jobs, chunksize=4))
    else:
        rows = [_feeder_5_6(j) for j in jobs]
    return pd.DataFrame(rows)


def _gain(df: pd.DataFrame, prog: str, s: float) -> np.ndarray:
    return (df[f"{prog}@{s}"] - df["none_firm_kw"]).to_numpy(float)


def _retained_ci(df: pd.DataFrame, prog: str, s: float, rng) -> tuple[float, float]:
    g_s, g_1 = _gain(df, prog, s), _gain(df, prog, 1.0)
    n = len(df)
    draws = []
    for _ in range(BOOTSTRAP_5_6):
        ix = rng.integers(0, n, n)
        den = g_1[ix].mean()
        if den > 0:
            draws.append(g_s[ix].mean() / den)
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


def _crossing(xs, ys, target) -> float | None:
    """Lowest x at which ys first reaches target, interpolated on the grid."""
    for i in range(len(xs)):
        if ys[i] >= target:
            if i == 0:
                return float(xs[0])
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return float(x0 + (target - y0) * (x1 - x0) / (y1 - y0))
    return None


def track_5_6(limit=None, costs: ProgramCost | None = None, precomputed=None
              ) -> tuple[list[Result], pd.DataFrame]:
    """Chapter 5's programs discounted by measured demand response realisation."""
    costs = costs or ProgramCost()
    df = precomputed if precomputed is not None else sweep_5_6(limit)
    real = load_realisation()
    a = real["anchors"]
    shares = sorted(float(c.split("@")[1]) for c in df.columns
                    if c.startswith("managed_charging@"))
    rng = np.random.default_rng(SEED_5_6)
    n_dev = float(df.n_homes.median() * BASE_SCENARIO["ev_pen"] / 100.0)
    unit = {"managed_charging": costs.managed_charging_usd_per_ev_year,
            "tou_randomized_start": costs.tou_randomization_usd_per_ev_year}

    curve, cost = {}, {}
    for prog in PROGRAMS_5_6:
        curve[prog] = {str(s): float(_gain(df, prog, s).mean()) for s in shares}
        cost[prog] = {str(s): (round(unit[prog] * n_dev / g, 1) if g > 0 else None)
                      for s, g in ((s, curve[prog][str(s)]) for s in shares)}

    retained, ci = {}, {}
    for prog in PROGRAMS_5_6:
        full = curve[prog]["1.0"]
        retained[prog] = {str(s): (curve[prog][str(s)] / full if full > 0 else None)
                          for s in (a["low"], a["mean"], a["high"])}
        ci[prog] = _retained_ci(df, prog, a["mean"], rng)

    m_ret = retained["managed_charging"][str(a["mean"])]
    t_lo = ci["tou_randomized_start"][0]
    order = {str(s): (cost["tou_randomized_start"][str(s)] is not None
                      and (cost["managed_charging"][str(s)] is None
                           or cost["tou_randomized_start"][str(s)]
                           < cost["managed_charging"][str(s)]))
             for s in (a["low"], a["mean"], a["high"])}
    predictions = {
        "P1_managed_proportional": bool(m_ret is not None and abs(m_ret - a["mean"]) <= 0.10),
        "P2_tou_less_than_proportional": bool(t_lo > a["mean"]),
        "P3_ordering_holds_at_anchors": bool(all(order.values())),
    }
    m_curve = [curve["managed_charging"][str(s)] for s in shares]
    beat_tou = _crossing(shares, m_curve, curve["tou_randomized_start"]["1.0"])
    keep = {}
    for prog in PROGRAMS_5_6:
        pos1 = _gain(df, prog, 1.0) > 0
        posm = _gain(df, prog, a["mean"]) > 0
        keep[prog] = float((pos1 & posm).sum() / pos1.sum()) if pos1.any() else None

    assumption = ("Residential DR realisation (EIA-861 actual over potential peak savings, "
                  "via phantomload) is read as the share of enrolled vehicles that follow "
                  "the signal. It is measured on mostly air-conditioner and water heater "
                  "programs, not EV programs.")
    inputs = {"n_feeders": int(len(df)), "scenario": BASE_SCENARIO, "shares": shares,
              "anchors": a, "phantomload_commit": real["phantomload_commit"],
              "costs": {k: unit[k] for k in PROGRAMS_5_6}, "bootstrap": BOOTSTRAP_5_6}
    out = [
        Result("5.6", "firm_gain_by_responder_share", curve, "kW (population mean)",
               MODELED,
               "Mean firm headroom released per feeder by each program as the share of "
               "enrolled vehicles that respond falls from 1.0 to 0.0.",
               scope=f"Scenario: {BASE_SCENARIO}. Non-responders charge on arrival.",
               inputs=inputs),
        Result("5.6", "retained_gain_at_measured_realisation",
               {"retained": retained, "ci95_at_mean": ci}, "fraction of full-response gain",
               MODELED,
               "Share of each program's full-response firm headroom gain that survives at "
               "phantomload's lowest, mean and highest residential realisation, with a "
               "feeder bootstrap interval at the mean.",
               scope=assumption, inputs=inputs),
        Result("5.6", "cost_per_kw_firm_year_by_responder_share", cost, "$/kW-firm-year",
               MODELED,
               "Program cost per kW of firm headroom when every enrolled vehicle is paid "
               "for and only the responders deliver. null means no headroom on average.",
               scope="Program costs are ASSUMED, as in 5.2.", inputs=inputs),
        Result("5.6", "delivered_flexibility_predictions",
               {"predictions": predictions, "ordering_by_anchor": order,
                "managed_share_to_beat_full_tou": (round(beat_tou, 3)
                                                   if beat_tou is not None else None),
                "feeders_keeping_a_positive_gain": keep},
               "pass / fail", MODELED,
               "Pre-registered predictions P1 to P3 (PREREGISTRATION.md addendum 3), the "
               "responder share managed charging needs to beat a fully obeyed randomized "
               "start, and the share of feeders with a positive gain at full response that "
               "keep one at the mean realisation.",
               scope=assumption, inputs=inputs),
    ]
    return out, df
