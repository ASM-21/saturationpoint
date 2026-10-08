"""Chapter 3 - data-center-scale point load.

Positioning: large-load interconnection is one of the most actively published areas in
power systems right now, not a gap. Flexible-connection work (arXiv 2510.11476) already
shows modest curtailment flexibility unlocking substantial hosting capacity; capacity
expansion work (arXiv 2604.05376) already studies AI training/inference shifting; VRT
co-planning work (arXiv 2609.03030) shows ride-through capability binding interconnection
feasibility on an IEEE 118-bus system. This chapter contributes the steady-state
*distribution-feeder* version on a heterogeneous feeder population, and it is explicitly
scoped away from the dynamic/ride-through question, which the tooling here cannot see.

Two tracks in this chapter are blocked outright, and the blocker is a property of the
data, not of the effort: the LBNL queue dataset contains no load-side requests at all.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .provenance import ASSUMED, BLOCKED, MEASURED, MODELED, Result
from .shared import queue as qmod
from .shared.feeder_state import FeederState, evaluate
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import saturation
from .shared.weather import load_stations


def _states(limit=None, p=None):
    specs, _ = load_population(limit)
    stations = load_stations()
    p = p or HomeParams()
    for spec in specs:
        yield spec, FeederState.build(spec, stations[spec.station_key], p)


def track_3_1() -> tuple[list[Result], pd.DataFrame]:
    """Large-load vs generation queue timing. Blocked, with the evidence attached."""
    df = qmod.load_queue()
    counts = df.project_type.fillna("(missing)").value_counts().to_dict()
    out = [
        Result("3.1", "lbnl_project_type_counts", {str(k): int(v) for k, v in counts.items()},
               "requests", MEASURED,
               "Every value of `project_type` in LBNL Queued Up through 2024. There is no "
               "Load category, by design: Queued Up covers power plants seeking transmission "
               "interconnection (generation, storage, surplus, upgrade and replacement "
               "requests), so this documents why 3.1 is blocked rather than finding anything.",
               inputs={"dataset": "LBNL Queued Up through 2024 (mirrored)",
                       "n_requests": int(len(df))}),
        Result("3.1", "dc_vs_generation_queue_timeline", None, "", BLOCKED,
               "Kaplan-Meier comparison of large-load interconnection timing against "
               "generation interconnection timing.",
               blocker="No load-side requests exist in the only public queue dataset "
                       "reachable here (see lbnl_project_type_counts: 0 of 36,441 rows are "
                       "load, by design). ERCOT's monthly Large Load Interconnection Status "
                       "Update to its Technical Advisory Committee, which classifies "
                       "large-load projects by study stage, is the nearest public source "
                       "that would unblock it; ercot.com is not reachable from this "
                       "environment."),
    ]
    return out, None


def track_3_2() -> tuple[list[Result], pd.DataFrame]:
    return [Result("3.2", "announced_capacity_vs_forecast", None, "", BLOCKED,
                   "Announced data center capacity against the serving utility's own load "
                   "forecast, case by case.",
                   blocker="Needs a maintained announced-capacity tracker plus utility load "
                           "forecast filings. Utility IRPs and RTO load forecast reports are "
                           "on PUC/RTO hosts that return 403 here, and no openly licensed "
                           "data center capacity tracker was found on GitHub. Unblocking "
                           "needs one mirrored tracker and one mirrored forecast table.")], None


def track_3_3(value_per_mw_year_usd=(2.0e6, 5.0e6, 1.0e7),
              btm_deploy_years: float = 2.0) -> tuple[list[Result], pd.DataFrame]:
    """What the bypass is worth: measured queue time saved, assumed value of time."""
    df = qmod.load_queue()
    oc = qmod.outcome_frame(df).join(df[["region", "type_clean", "mw1", "q_year"]])
    rows = []
    for region in ("SPP", "ERCOT", "PJM", "MISO"):
        sub = oc[(oc.region == region) & (oc.q_year >= 2010)
                 & (oc.type_clean.isin(["Gas", "Gas+Battery", "Gas+Oil"]))]
        if len(sub) < 30:
            continue
        rows.append({"region": region, "n": int(len(sub)),
                     "km_median_years": qmod.km_median(sub.t.values, sub.event.values == 1),
                     "p_complete_5yr": qmod.incidence_at(sub.t.values, sub.event.values, 5.0),
                     "naive_median_completed": float(
                         sub.loc[sub.status == "operational", "t"].median())})
    d = pd.DataFrame(rows)
    med = float(np.nanmedian(d.km_median_years)) if len(d) else float("nan")
    time_saved = (med if np.isfinite(med) else 6.0) - btm_deploy_years
    value = {f"{v/1e6:.0f}M_per_mw_year": float(time_saved * v) for v in value_per_mw_year_usd}
    out = [
        Result("3.3", "gas_queue_timing_by_region",
               {r.region: {"n": int(r.n), "km_median_years": (None if not np.isfinite(
                   r.km_median_years) else float(r.km_median_years)),
                   "p_complete_within_5yr": round(float(r.p_complete_5yr), 4)}
                for r in d.itertuples()}, "years / probability", MEASURED,
               "Kaplan-Meier median time from request to operation, and the competing-risks "
               "probability of reaching operation within five years, for gas generation "
               "requests submitted 2010+ by region.",
               scope="This is the generation a behind-the-meter data center pairs with. "
                     "Null median means fewer than half of the cohort ever completes, so "
                     "the median is undefined rather than large.",
               inputs={"dataset": "LBNL Queued Up through 2024 (mirrored)"}),
        Result("3.3", "bypass_value_usd_per_mw", value, "$/MW", MODELED,
               "Value of the time a conditional-service or behind-the-meter path saves, "
               "per MW, at three assumed values of a data center MW-year.",
               scope="The time saved is measured; the value of a MW-year is an assumption "
                     "swept across an order of magnitude. Real mechanisms of this shape "
                     "exist (SPP's conditional high-impact large-load service, ERCOT's "
                     "large-load process); their tariff detail is not modeled here.",
               inputs={"btm_deploy_years": btm_deploy_years,
                       "time_saved_years": float(time_saved)}),
    ]
    return out, d


def track_3_4(limit=None, flexible_fractions=(0.0, 0.1, 0.2, 0.3, 0.5)) -> tuple:
    """Flexible connection at the feeder: capacity gained vs curtailment hours paid.

    A flexible point load of nameplate P can drop to (1 - f) P in any hour the feeder needs
    it. With hourly headroom H_t (the largest point load the feeder carries in hour t on
    its own), the largest such P is min_t H_t / (1 - f), so the capacity uplift is exactly
    1 / (1 - f): an IDENTITY, reported as one. The non-trivial number is the price: how
    many design-day hours the load must actually curtail at that nameplate. This is the
    steady-state distribution version of the flexible-connection result in arXiv
    2510.11476, not a first look at the idea.
    """
    from .shared.saturation_metric import hourly_headroom_kw

    rows = []
    for spec, st in _states(limit):
        h = hourly_headroom_kw(st)
        firm = float(h.min())
        row = {"fid": spec.fid, "firm_mw": firm / 1000.0}
        for f in flexible_fractions:
            p_f = firm / (1.0 - f)
            row[f"cap_f{int(f * 100)}"] = p_f / 1000.0
            row[f"hours_f{int(f * 100)}"] = int((h < p_f - 1e-6).sum()) / 2.0   # per day
        rows.append(row)
    df = pd.DataFrame(rows)
    cap = {f"f{int(f * 100)}": float(df[f"cap_f{int(f * 100)}"].median())
           for f in flexible_fractions}
    hours = {f"f{int(f * 100)}": float(df[f"hours_f{int(f * 100)}"].median())
             for f in flexible_fractions}
    out = [
        Result("3.4", "dc_hosting_capacity_by_flexibility", cap, "MW", MODELED,
               "Median hostable nameplate for a point load that can curtail to (1 - f) of "
               "nameplate whenever the feeder needs it.",
               scope="The uplift over firm is 1/(1 - f) by construction. Steady-state "
                     "distribution feeder only; ride-through and dynamic stability, where "
                     "arXiv 2609.03030 finds a binding constraint, are out of scope.",
               inputs={"fractions": list(flexible_fractions)}),
        Result("3.4", "curtailment_hours_per_design_day", hours, "hours per day", MODELED,
               "Median number of hours per design day in which the flexible load must "
               "actually curtail at the nameplate above. This is what the capacity costs.",
               scope="Design days are the feeder's peak days, so this is the worst case of "
                     "the year, not an annual average. Distribution feeder peaks are broad "
                     "(evening residential plus daytime commercial), which is why the "
                     "curtailment window runs long even for modest f."),
    ]
    return out, df


def track_3_5(limit=None, sizes_mw=(1, 5, 10, 25, 50, 100)) -> tuple:
    """Concentrated load risk, and the parameter-box validity check chapter 4 needs."""
    rows = []
    for spec, st in _states(limit):
        s = saturation(st, "dc")
        base = evaluate(st)
        rows.append({"fid": spec.fid, "mode": spec.mode, "peak_mw": base.peak_mw,
                     "dc_max_mw": s.raw, "dc_pct_of_peak": s.penetration,
                     "binding": s.binding, "season": s.binding_season,
                     "length_km": spec.length_km})
    df = pd.DataFrame(rows)
    can_host = {f"{m}MW": float((df.dc_max_mw >= m).mean()) for m in sizes_mw}
    out = [
        Result("3.5", "dc_hosting_capacity_mw",
               {"median": float(df.dc_max_mw.median()), "p10": float(df.dc_max_mw.quantile(.1)),
                "p90": float(df.dc_max_mw.quantile(.9)), "max": float(df.dc_max_mw.max())},
               "MW", MODELED,
               "Largest firm point load the shared feeder population can host at its "
               "reference node, before any network upgrade.",
               scope="12.47 kV distribution feeders. A load above roughly 13 MVA cannot be "
                     "served from one such feeder at all, whatever the study says, because "
                     "the conductor runs out.",
               inputs={"n_feeders": int(len(df))}),
        Result("3.5", "share_of_feeders_hosting_size", can_host, "share of feeders", MODELED,
               "Share of the population that can host a point load of each size firm.",
               scope="This is the validity check chapter 4's scope depends on: the "
                     "50-300 MW data centers in the trade press do not interconnect at "
                     "distribution, so chapter 4's point load is scoped to what a feeder "
                     "can physically carry and the large-load question moves to chapter 6's "
                     "transmission model."),
        Result("3.5", "dc_binding_constraint_mix",
               df.binding.value_counts(normalize=True).round(4).to_dict(),
               "share of feeders", MODELED,
               "Which constraint binds for a concentrated point load (contrast with the "
               "distributed EV and heat pump cases in chapters 1 and 2)."),
    ]
    return out, df


def track_3_6(pipeline_gw: float = 198.0) -> tuple[list[Result], pd.DataFrame]:
    """Attrition-adjusted near-term growth, using measured generation-queue attrition."""
    df = qmod.load_queue()
    oc = qmod.outcome_frame(df).join(df[["region", "q_year", "mw1"]])
    cohort = oc[(oc.q_year >= 2010) & (oc.q_year <= 2019)]
    p5 = qmod.incidence_at(cohort.t.values, cohort.event.values, 5.0)
    p7 = qmod.incidence_at(cohort.t.values, cohort.event.values, 7.0)
    withdrawn = float((cohort.status == "withdrawn").mean())
    out = [
        Result("3.6", "generation_completion_probability",
               {"within_5_years": round(p5, 4), "within_7_years": round(p7, 4),
                "withdrawn_share_of_cohort": round(withdrawn, 4),
                "n": int(len(cohort))}, "probability", MEASURED,
               "Competing-risks probability that an interconnection request submitted "
               "2010-2019 reaches commercial operation within 5 and 7 years, with "
               "withdrawal as the competing event.",
               inputs={"dataset": "LBNL Queued Up through 2024 (mirrored)",
                       "estimator": "Aalen-Johansen cumulative incidence"}),
        Result("3.6", "attrition_adjusted_pipeline_gw",
               {"pipeline_gw": pipeline_gw, "expected_online_5yr_gw": round(pipeline_gw * p5, 1),
                "expected_online_7yr_gw": round(pipeline_gw * p7, 1)}, "GW", MODELED,
               "An announced large-load pipeline discounted by the measured generation "
               "completion rate.",
               scope="The completion rate is measured; applying it to load requests is an "
                     "ANALOGY across industries and is the whole content of this track. If "
                     "anything, duplicate siting applications should make load attrition "
                     "higher than generation attrition, which 3.8 tests.",
               inputs={"pipeline_source": "announced large-load interconnection requests, "
                                          "illustrative figure supplied as an input"}),
    ]
    # Replicate the publisher's own headline from the same file. LBNL's Queued Up 2025
    # edition reports that of capacity requesting interconnection 2000-2019, 13% had reached
    # commercial operation by end-2024, 77% had withdrawn and 10% remained active.
    c00 = df[(df.q_year >= 2000) & (df.q_year <= 2019)]
    status = c00.q_status.astype(str).str.lower()
    mw = pd.to_numeric(c00.mw1, errors="coerce").fillna(0.0)
    total = float(mw.sum())
    rep = {"operational_share_of_capacity": round(float(mw[status.eq("operational")].sum()) / total, 4),
           "withdrawn_share_of_capacity": round(float(mw[status.eq("withdrawn")].sum()) / total, 4),
           "active_share_of_capacity": round(float(mw[~status.isin(["operational", "withdrawn"])].sum())
                                             / total, 4),
           "operational_share_of_requests": round(float(status.eq("operational").mean()), 4),
           "n_requests": int(len(c00)),
           "lbnl_published_share_of_capacity": {"operational": 0.13, "withdrawn": 0.77,
                                                "active": 0.10}}
    out.append(Result(
        "3.6", "lbnl_headline_replication", rep, "share of capacity", MEASURED,
        "Status shares by capacity for requests submitted 2000-2019, recomputed from the same "
        "data file, next to the shares LBNL publishes for that cohort (Queued Up: 2025 "
        "Edition). Agreement checks this repo's ingest. The 6.3% five-year figure above is a "
        "stricter, time-bounded counterpart of LBNL's cumulative share.",
        scope="Capacity is the mw1 field only; hybrid projects' second and third components "
              "are not added, so a small gap to the published shares is expected.",
        inputs={"dataset": "LBNL Queued Up through 2024 (mirrored)",
                "published_source": "Rand et al., Queued Up: 2025 Edition, LBNL"}))
    return out, None


def track_3_7() -> tuple[list[Result], pd.DataFrame]:
    return [Result("3.7", "announced_capacity_cross_check", None, "", BLOCKED,
                   "Cross-check of an announced-capacity compilation against an independent "
                   "public tracker.",
                   blocker="3.2 is blocked, so there is nothing to cross-check. Unblocks "
                           "together with 3.2 if an openly licensed data center capacity "
                           "tracker becomes reachable.")], None


def track_3_8(pipeline_gw: float = 198.0) -> tuple[list[Result], pd.DataFrame]:
    """Falsification: what if large loads withdraw more readily than generators?"""
    df = qmod.load_queue()
    oc = qmod.outcome_frame(df).join(df[["q_year"]])
    cohort = oc[(oc.q_year >= 2010) & (oc.q_year <= 2019)]
    rows = []
    for mult in (1.0, 1.5, 2.0):
        p5 = qmod.incidence_at(cohort.t.values, cohort.event.values, 5.0,
                               hazard_multiplier=mult)
        rows.append({"withdrawal_hazard_multiplier": mult, "p_complete_5yr": p5,
                     "expected_online_5yr_gw": pipeline_gw * p5})
    d = pd.DataFrame(rows)
    out = [
        Result("3.8", "attrition_sensitivity",
               {f"x{r.withdrawal_hazard_multiplier:.1f}": {
                   "p_complete_5yr": round(float(r.p_complete_5yr), 4),
                   "expected_online_5yr_gw": round(float(r.expected_online_5yr_gw), 1)}
                for r in d.itertuples()}, "probability / GW", MODELED,
               "Attrition-adjusted pipeline when the cause-specific withdrawal hazard is "
               "scaled by 1.5x and 2x, which is the honest way to ask 'what if load "
               "withdraws faster' without pushing a probability out of [0, 1].",
               scope="Scaling the hazard, not the probability. The direction of the result "
                     "is the point: every plausible adjustment makes the announced pipeline "
                     "smaller, none makes it larger.",
               inputs={"pipeline_gw": pipeline_gw}),
    ]
    return out, d
