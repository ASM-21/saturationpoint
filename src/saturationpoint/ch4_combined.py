"""Chapter 4 - the three loads on the same feeder at the same time.

Honest framing, repeated wherever this chapter is quoted: the two-load EV + heat pump
version of this question is published (Edmunds et al. 2021; Damianakis et al. 2023), and
4.1's two-load baseline is a replication of it on US data. What this chapter adds is
(a) a third, structurally different load type (a concentrated point load rather than
distributed residential load), (b) a heterogeneous 300-feeder population with an
adversarial worst-case search rather than one or a few real networks, and (c) the
cross-load flexibility question in H1, which the two-load literature does not isolate.

H1 (4.3): managing EV charging raises the feeder's remaining hosting capacity for the
OTHER load types, beyond what it buys EV charging itself. Pre-registered in
PREREGISTRATION.md before the test was run; 4.7 re-runs it under 4.5's worst case.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .provenance import MODELED, Result
from .shared import evsessions as evs
from .shared.evsessions import EVParams
from .shared.feeder_state import (FeederState, attach_ev, attach_hp, evaluate,
                                  feeder_base_kw)
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import firm_headroom_kw, saturation
from .shared.stats import wilcoxon_paired
from .shared.weather import load_stations

BASELINE = {"ev_pen": 20.0, "hp_pen": 20.0}       # the co-occurrence scenario, ASSUMED

# Why 20/20 and not something higher: most feeders in this population are already over a
# limit at 30% EV and 30% heat pump penetration, so a "remaining capacity given the other
# load" number computed there is mostly zeros and says nothing. The share of feeders that
# are already violated AT the scenario is reported as its own result instead of being
# buried inside a conditional median.


def build_state(spec, stations, p=None, strategy="unmanaged", ev_params=None,
                rho=0.0) -> FeederState:
    p = p or HomeParams()
    st = FeederState.build(spec, stations[spec.station_key], p, rho_adoption=rho)
    attach_hp(st)
    attach_ev(st, strategy, ev_params or EVParams())
    return st


def _states(limit=None, strategy="unmanaged", ev_params=None, rho=0.0):
    specs, _ = load_population(limit)
    stations = load_stations()
    for spec in specs:
        yield spec, build_state(spec, stations, strategy=strategy,
                                ev_params=ev_params, rho=rho)


def _joint_saturation(state, tol=0.5, hi=100.0) -> float:
    """Penetration t at which violation occurs with EV and heat pumps both at t%."""
    if evaluate(state, ev_pen=hi, hp_pen=hi).u_max <= 1.0:
        return hi
    lo = 0.0
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if evaluate(state, ev_pen=mid, hp_pen=mid).u_max > 1.0:
            hi = mid
        else:
            lo = mid
    return lo


def track_4_1(limit=None) -> tuple[list[Result], pd.DataFrame]:
    """Baseline stacking: alone, given each other, and along a joint trajectory."""
    rows = []
    for spec, st in _states(limit):
        ev_alone = saturation(st, "ev")
        hp_alone = saturation(st, "hp")
        # background = half of the OTHER load's own standalone capacity on this feeder, so
        # the interaction is measured on every feeder rather than only on the minority
        # that survive a fixed absolute scenario (conditioning on survival selects the
        # warm-climate feeders where heat pumps add nothing).
        ev_given = saturation(st, "ev", background={"hp_pen": 0.5 * hp_alone.penetration})
        hp_given = saturation(st, "hp", background={"ev_pen": 0.5 * ev_alone.penetration})
        joint = _joint_saturation(st)
        viol = evaluate(st, **BASELINE).u_max > 1.0
        rows.append({
            "fid": spec.fid, "zone": st.station.zone, "mode": spec.mode,
            "ev_alone": ev_alone.penetration, "hp_alone": hp_alone.penetration,
            "ev_given_hp": ev_given.penetration, "hp_given_ev": hp_given.penetration,
            "joint": joint, "ev_bind": ev_alone.binding, "hp_bind": hp_alone.binding,
            "ev_season": ev_alone.binding_season, "hp_season": hp_alone.binding_season,
            "first_alone": "ev" if ev_alone.penetration < hp_alone.penetration else "hp",
            "baseline_violated": bool(viol)})
    df = pd.DataFrame(rows)
    df["ev_shrink"] = 1 - df.ev_given_hp / df.ev_alone.replace(0, np.nan)
    df["hp_shrink"] = 1 - df.hp_given_ev / df.hp_alone.replace(0, np.nan)
    both = df[(df.ev_alone > 0) & (df.hp_alone > 0) & (df.ev_alone < 100) & (df.hp_alone < 100)]
    out = [
        Result("4.1", "saturation_alone_vs_stacked",
               {"ev_alone_median": float(df.ev_alone.median()),
                "hp_alone_median": float(df.hp_alone.median()),
                "ev_given_half_hp_median": float(df.ev_given_hp.median()),
                "hp_given_half_ev_median": float(df.hp_given_ev.median()),
                "joint_trajectory_median": float(df.joint.median()),
                "no_interaction_joint_median": float(np.minimum(df.ev_alone, df.hp_alone).median()),
                "share_joint_below_no_interaction":
                    float((df.joint < np.minimum(df.ev_alone, df.hp_alone) - 0.5).mean())},
               "% penetration", MODELED,
               "Median saturation penetration for each load type alone, for each in the "
               "presence of the other at the baseline scenario, and along a joint "
               "trajectory where both grow together.",
               scope="Two-load result; this is a replication of Edmunds 2021 / Damianakis "
                     "2023 on a US synthetic population, not a new finding.",
               inputs={"background_rule": "half of the other load's own standalone "
                                          "saturation on the same feeder",
                       "n_feeders": int(len(df))}),
        Result("4.1", "baseline_scenario_already_violated_share",
               float(df.baseline_violated.mean()), "share of feeders", MODELED,
               "Share of the population already over a steady-state limit at the baseline "
               "co-occurrence scenario itself, before any further load is added.",
               scope="This is the denominator for every conditional number in chapters 4 "
                     "and 5: on these feeders there is no remaining capacity to allocate.",
               inputs={"baseline": BASELINE}),
        Result("4.1", "capacity_shrinkage_from_co_occurrence",
               {"ev_median_shrink": float(both.ev_shrink.median()),
                "hp_median_shrink": float(both.hp_shrink.median()),
                "ev_shrink_p90": float(both.ev_shrink.quantile(0.9)),
                "hp_shrink_p90": float(both.hp_shrink.quantile(0.9)),
                "n_feeders_with_both_finite": int(len(both))},
               "fraction", MODELED,
               "Fraction of a load type's standalone hosting capacity that disappears once "
               "the other load type is present at half of its own standalone capacity.",
               scope="Feeders where either load is censored at 100% or saturates at 0% are "
                     "excluded because the ratio is undefined there.",
               inputs={"background_rule": "half of the other load's standalone saturation"}),
        Result("4.1", "which_load_saturates_first",
               df.first_alone.value_counts(normalize=True).round(4).to_dict(),
               "share of feeders", MODELED,
               "Which load type saturates the feeder first when adopted alone."),
        Result("4.1", "binding_constraint_by_load_type",
               {"ev": df.ev_bind.value_counts(normalize=True).round(4).to_dict(),
                "hp": df.hp_bind.value_counts(normalize=True).round(4).to_dict()},
               "share of feeders", MODELED,
               "The two distributed load types do not stress the same element: this is the "
               "comparison the shared saturation metric exists to make."),
    ]
    return out, df


def track_4_2(limit=None) -> tuple[list[Result], pd.DataFrame]:
    """Data center as the marginal stressor on top of residential electrification."""
    rows = []
    for spec, st in _states(limit):
        clean = saturation(st, "dc")
        loaded = saturation(st, "dc", background=BASELINE)
        e0 = evaluate(st)
        rows.append({"fid": spec.fid, "peak_mw": e0.peak_mw,
                     "dc_clean_mw": clean.raw, "dc_loaded_mw": loaded.raw,
                     "clean_bind": clean.binding, "loaded_bind": loaded.binding,
                     "loss": clean.raw - loaded.raw,
                     "baseline_violated": bool(evaluate(st, **BASELINE).u_max > 1.0)})
    df = pd.DataFrame(rows)
    df["retained"] = df.dc_loaded_mw / df.dc_clean_mw.replace(0, np.nan)
    out = [
        Result("4.2", "dc_capacity_before_and_after_electrification",
               {"clean_median_mw": float(df.dc_clean_mw.median()),
                "with_ev_and_hp_median_mw": float(df.dc_loaded_mw.median()),
                "median_retained_fraction": float(df.retained.median()),
                "median_mw_lost": float(df.loss.median()),
                "already_violated_at_baseline_share": float(df.baseline_violated.mean()),
                "median_retained_among_feasible_feeders": (
                    float(df.loc[~df.baseline_violated, "retained"].median())
                    if (~df.baseline_violated).any() else None)},
               "MW", MODELED,
               "Point-load hosting capacity on a feeder with today's load, and on the same "
               "feeder once EV and heat pump adoption reach the baseline scenario.",
               scope="The point load is firm and sited at the reference node (60% down the "
                     "trunk); siting it at the substation end would raise all three numbers.",
               inputs={"baseline": BASELINE, "n_feeders": int(len(df))}),
        Result("4.2", "dc_capacity_zeroed_share",
               float((df.dc_loaded_mw < 0.25).mean()), "share of feeders", MODELED,
               "Share of feeders left with under 0.25 MW of point-load headroom once "
               "residential electrification reaches the baseline scenario."),
    ]
    return out, df


def track_4_3(limit=None, ev_pen: float = 20.0) -> tuple[list[Result], pd.DataFrame]:
    """H1: does managing EV charging free capacity for the OTHER load types?"""
    from .ch1_ev import _managed_profile_fn

    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        base_un = build_state(spec, stations, strategy="unmanaged")
        managed_state = build_state(spec, stations, strategy="managed")
        fn = _managed_profile_fn(managed_state, EVParams())
        managed_state.ev_home_kw = fn(ev_pen)
        # managed profile is built for the adopting subset, so mask at 100% when applying
        hp_un = saturation(base_un, "hp", background={"ev_pen": ev_pen})
        hp_mg = saturation(managed_state, "hp", background={"ev_pen": 100.0})
        dc_un = firm_headroom_kw(base_un, background={"ev_pen": ev_pen})
        dc_mg = firm_headroom_kw(managed_state, background={"ev_pen": 100.0})
        ev_un = saturation(base_un, "ev")
        ev_mg = saturation(managed_state, "ev", profile_fn=fn)
        # Mechanism diagnostic (post hoc, added after the literature review proposed it):
        # where does each schedule put winter-day EV energy relative to the hours of highest
        # aggregate heat pump load? The coordinator fills the valley of the existing feeder
        # load and never sees heat pumps.
        hp_w = (base_un.hp_home_kw[:, :24] * base_un.lay.homes.gas_heated[:, None]).sum(axis=0)
        top = np.argsort(-hp_w)[:6]
        adopt = base_un.lay.rank_ev < ev_pen / 100.0
        un_w = base_un.ev_home_kw[adopt, :24].sum(axis=0)
        mg_w = managed_state.ev_home_kw[:, :24].sum(axis=0)
        rows.append({"fid": spec.fid, "zone": stations[spec.station_key].zone,
                     "hp_unmanaged": hp_un.penetration, "hp_managed": hp_mg.penetration,
                     "dc_kw_unmanaged": dc_un, "dc_kw_managed": dc_mg,
                     "ev_unmanaged": ev_un.penetration, "ev_managed": ev_mg.penetration,
                     "ev_in_hp_peak_unmanaged": float(un_w[top].sum() / max(un_w.sum(), 1e-9)),
                     "ev_in_hp_peak_managed": float(mg_w[top].sum() / max(mg_w.sum(), 1e-9)),
                     "hp_peak_hour": int(np.argmax(hp_w)),
                     "hp_bind_hour_unmanaged": int(hp_un.binding_hour),
                     "hp_bind_hour_managed": int(hp_mg.binding_hour),
                     "hp_bind_season_managed": hp_mg.binding_season})
    df = pd.DataFrame(rows)
    hp_test = wilcoxon_paired(df.hp_managed.values, df.hp_unmanaged.values)
    dc_test = wilcoxon_paired(df.dc_kw_managed.values, df.dc_kw_unmanaged.values)
    ev_test = wilcoxon_paired(df.ev_managed.values, df.ev_unmanaged.values)
    med_hp = float(df.hp_unmanaged.median())
    out = [
        Result("4.3", "h1_spillover_to_heat_pump_capacity", hp_test.to_dict(),
               "percentage points of heat pump penetration", MODELED,
               "H1 test: paired change in heat pump hosting capacity on the same feeder "
               "when EV charging at the same penetration is valley-filled instead of "
               "unmanaged. Positive median means managing EVs frees capacity for heat pumps.",
               scope="Pre-registered two-sided Wilcoxon signed-rank, alpha 0.05, 80% power. "
                     "mde_units is the minimum detectable median shift in penetration "
                     "points given the observed spread; read a null against it.",
               inputs={"ev_penetration_pct": ev_pen, "n_feeders": int(len(df)),
                       "median_unmanaged_hp_capacity_pct": med_hp,
                       "mde_as_share_of_median_capacity":
                           float(hp_test.mde_units / med_hp) if med_hp else None}),
        Result("4.3", "h1_spillover_to_point_load_headroom", dc_test.to_dict(), "kW", MODELED,
               "Same test on firm point-load headroom instead of heat pump penetration.",
               inputs={"ev_penetration_pct": ev_pen}),
        Result("4.3", "h1_mechanism_ev_energy_in_heat_pump_peak_hours",
               {"median_share_unmanaged": round(float(df.ev_in_hp_peak_unmanaged.median()), 4),
                "median_share_managed": round(float(df.ev_in_hp_peak_managed.median()), 4),
                "share_of_feeders_managed_higher": round(float(
                    (df.ev_in_hp_peak_managed > df.ev_in_hp_peak_unmanaged).mean()), 4),
                "modal_heat_pump_peak_hour": int(df.hp_peak_hour.mode().iloc[0]),
                "share_hp_binding_overnight_unmanaged": round(float(
                    df.hp_bind_hour_unmanaged.isin(range(0, 7)).mean()), 4),
                "share_hp_binding_overnight_managed": round(float(
                    df.hp_bind_hour_managed.isin(range(0, 7)).mean()), 4)},
               "share", MODELED,
               "Share of winter-design-day EV charging energy that lands in the six hours of "
               "highest aggregate heat pump load, unmanaged versus valley-filled, and the share "
               "of feeders whose heat pump limit binds overnight (00:00-06:59) under each. A "
               "higher share under valley filling means the coordinator moves EV energy into "
               "the hours heat pumps need, which would explain H1's null primary outcome.",
               scope="Post-hoc diagnostic, not pre-registered. The coordinator is blind to heat "
                     "pump load by construction, so this measures what a heat-pump-blind "
                     "schedule does, not what a coordinated one would.",
               inputs={"ev_penetration_pct": ev_pen, "peak_hours_counted": 6}),
        Result("4.3", "ev_self_benefit_from_management", ev_test.to_dict(),
               "percentage points of EV penetration", MODELED,
               "The comparison H1 has to be separated from: how much managing EV charging "
               "raises EV hosting capacity itself. Spillover is only interesting relative "
               "to this."),
    ]
    return out, df


def track_4_4(limit=None) -> tuple[list[Result], pd.DataFrame]:
    """Seasonal interaction between EV charging and heat pump load."""
    rows = []
    for spec, st in _states(limit):
        base = feeder_base_kw(st)
        mask_ev = st.lay.rank_ev < BASELINE["ev_pen"] / 100.0
        mask_hp = (st.lay.rank_hp < BASELINE["hp_pen"] / 100.0) & st.lay.homes.gas_heated
        ev = (st.ev_home_kw * mask_ev[:, None]).sum(axis=0)
        hpl = (st.hp_home_kw * mask_hp[:, None]).sum(axis=0)
        win = slice(0, 24)
        tot_w = base[win] + ev[win] + hpl[win]
        coincidence = float((ev[win] + hpl[win]).max() / (ev[win].max() + hpl[win].max()))
        rows.append({"fid": spec.fid, "zone": st.station.zone,
                     "ev_peak_hour_winter": int(np.argmax(ev[win])),
                     "hp_peak_hour_winter": int(np.argmax(hpl[win])),
                     "coincidence_factor": coincidence,
                     "winter_peak_kw": float(tot_w.max()),
                     "summer_peak_kw": float((base[24:] + ev[24:] + hpl[24:]).max()),
                     "ev_winter_energy_uplift": float(ev[win].sum() / max(ev[24:].sum(), 1e-9))})
    df = pd.DataFrame(rows)
    out = [
        Result("4.4", "winter_coincidence_of_ev_and_hp",
               {"median_coincidence_factor": float(df.coincidence_factor.median()),
                "modal_ev_peak_hour": int(df.ev_peak_hour_winter.mode().iloc[0]),
                "modal_hp_peak_hour": int(df.hp_peak_hour_winter.mode().iloc[0]),
                "share_winter_peak_exceeds_summer":
                    float((df.winter_peak_kw > df.summer_peak_kw).mean())},
               "factor / hour / share", MODELED,
               "Whether the EV evening peak and the heat pump winter peak land in the same "
               "hours. A coincidence factor of 1.0 means the two peaks fall together.",
               scope="Winter design day, baseline penetrations, unmanaged charging.",
               inputs={"baseline": BASELINE}),
        Result("4.4", "ev_winter_energy_uplift_measured",
               float(df.ev_winter_energy_uplift.median()), "ratio", MODELED,
               "Winter-day EV charging energy divided by summer-day energy on the same "
               "feeder. The seasonal ratio itself is measured from ACN-Data month-to-month "
               "session energy; what is modeled here is how it lands on a feeder.",
               inputs={"acn_monthly": "mean session kWh, Dec-Feb vs Jun-Aug"}),
    ]
    return out, df


def _mix_penetrations(state, mix, budget_share=0.25):
    """Translate an energy mix onto penetrations that deliver that much added energy."""
    base_e = feeder_base_kw(state).sum()
    budget = budget_share * base_e
    ev_full = state.ev_home_kw.sum()
    hp_full = (state.hp_home_kw * state.lay.homes.gas_heated[:, None]).sum()
    p_ev = np.clip(100.0 * mix[0] * budget / max(ev_full, 1e-9), 0, 100)
    p_hp = np.clip(100.0 * mix[1] * budget / max(hp_full, 1e-9), 0, 100)
    dc_mw = mix[2] * budget / 48.0 / 1000.0
    return float(p_ev), float(p_hp), float(dc_mw)


def track_4_5(limit=None, budget_share: float = 0.25) -> tuple[list[Result], pd.DataFrame]:
    """Adversarial worst-case co-occurrence at a fixed added-energy budget."""
    grid = [(a / 10, b / 10, 1 - a / 10 - b / 10)
            for a in range(0, 11) for b in range(0, 11 - a)]
    rows = []
    for spec, st in _states(limit):
        best = None
        for mix in grid:
            p_ev, p_hp, dc = _mix_penetrations(st, mix, budget_share)
            u = evaluate(st, ev_pen=p_ev, hp_pen=p_hp, dc_mw=dc).u_max
            if best is None or u > best[0]:
                best = (u, mix, p_ev, p_hp, dc)
        even = (1 / 3, 1 / 3, 1 / 3)
        p_ev, p_hp, dc = _mix_penetrations(st, even, budget_share)
        u_even = evaluate(st, ev_pen=p_ev, hp_pen=p_hp, dc_mw=dc).u_max
        u_ev_only = evaluate(st, **dict(zip(("ev_pen", "hp_pen", "dc_mw"),
                                            _mix_penetrations(st, (1, 0, 0), budget_share)))).u_max
        rows.append({"fid": spec.fid, "worst_u": best[0], "mix_ev": best[1][0],
                     "mix_hp": best[1][1], "mix_dc": best[1][2], "even_u": u_even,
                     "ev_only_u": u_ev_only, "worst_ev_pen": best[2],
                     "worst_hp_pen": best[3], "worst_dc_mw": best[4]})
    df = pd.DataFrame(rows)
    dominant = df[["mix_ev", "mix_hp", "mix_dc"]].idxmax(axis=1).str.replace("mix_", "")
    out = [
        Result("4.5", "worst_case_mix",
               {"share_of_feeders_by_dominant_load":
                    dominant.value_counts(normalize=True).round(4).to_dict(),
                "median_worst_u": float(df.worst_u.median()),
                "median_even_split_u": float(df.even_u.median()),
                "median_ev_only_u": float(df.ev_only_u.median()),
                "median_worst_over_even": float((df.worst_u / df.even_u).median())},
               "utilization ratio", MODELED,
               "For a fixed budget of added energy, the mix of EV, heat pump and point "
               "load that stresses each feeder hardest, versus an even split and versus "
               "spending the whole budget on EVs.",
               scope="Grid search over the mix simplex at 10% steps, added energy fixed at "
                     "a share of the feeder's own design-day energy so the adversary must "
                     "choose a mix rather than simply add more load.",
               inputs={"budget_share_of_design_day_energy": budget_share,
                       "n_feeders": int(len(df))}),
    ]
    return out, df


def track_4_7(limit=None, budget_share: float = 0.25) -> tuple[list[Result], pd.DataFrame]:
    """Falsification of H1: does the spillover survive the worst-case mix from 4.5?"""
    from .ch1_ev import _managed_profile_fn

    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        st_un = build_state(spec, stations, strategy="unmanaged")
        st_mg = build_state(spec, stations, strategy="managed")
        fn = _managed_profile_fn(st_mg, EVParams())
        # worst-case mix for this feeder, EV share pinned at the adversarial optimum
        best = None
        for a in range(0, 11):
            for b in range(0, 11 - a):
                mix = (a / 10, b / 10, 1 - a / 10 - b / 10)
                p_ev, p_hp, dc = _mix_penetrations(st_un, mix, budget_share)
                u = evaluate(st_un, ev_pen=p_ev, hp_pen=p_hp, dc_mw=dc).u_max
                if best is None or u > best[0]:
                    best = (u, p_ev, p_hp, dc)
        _, p_ev, p_hp, dc = best
        st_mg.ev_home_kw = fn(p_ev)
        hp_un = saturation(st_un, "hp", background={"ev_pen": p_ev, "dc_mw": dc})
        hp_mg = saturation(st_mg, "hp", background={"ev_pen": 100.0, "dc_mw": dc})
        rows.append({"fid": spec.fid, "worst_ev_pen": p_ev, "worst_dc_mw": dc,
                     "hp_unmanaged": hp_un.penetration, "hp_managed": hp_mg.penetration})
    df = pd.DataFrame(rows)
    test = wilcoxon_paired(df.hp_managed.values, df.hp_unmanaged.values)
    out = [
        Result("4.7", "h1_spillover_under_adversarial_mix", test.to_dict(),
               "percentage points of heat pump penetration", MODELED,
               "H1 re-tested at each feeder's own worst-case load mix from 4.5 instead of "
               "the realistic baseline. A spillover that holds at baseline and fails here "
               "is a scoped result, not a failed study.",
               scope="Same estimator and alpha as 4.3; the only change is the background "
                     "load the test runs against.",
               inputs={"budget_share": budget_share, "n_feeders": int(len(df))}),
    ]
    return out, df


def _aware_profile_fn(state: FeederState, params: EVParams, ev_pen: float, level: str):
    """A coordinator that sees heat pump load, rebuilt at each heat pump penetration.

    level "feeder": fill the valleys of existing feeder load plus the heat pumps present.
    level "transformer": each vehicle fills the valleys of its own service transformer's
    load (its homes, the heat pumps among them, and the vehicles already scheduled there).
    The vehicles and adoption order are exactly 4.3's.
    """
    fleet = evs.sample_fleet(len(state.lay.homes), np.random.default_rng(state.spec.seed),
                             params)
    mask = state.lay.rank_ev < ev_pen / 100.0
    sub = evs.Fleet(fleet.energy_kwh * mask[:, None], fleet.power_kw * mask,
                    fleet.arrival_h, fleet.dwell_h, fleet.plugged & mask[:, None],
                    fleet.responder)
    gas = state.lay.homes.gas_heated
    base_feeder = feeder_base_kw(state)
    n_homes = len(state.lay.homes)
    xf_of_home = np.searchsorted(state.lay.home_xfmr_start, np.arange(n_homes),
                                 side="right") - 1
    cache: dict[float, np.ndarray] = {}

    def fn(hp_pen: float) -> np.ndarray:
        key = round(float(hp_pen), 9)
        if key not in cache:
            conv = (state.lay.rank_hp < hp_pen / 100.0) & gas
            hp = state.hp_home_kw * conv[:, None]
            if level == "feeder":
                cache[key] = evs.valley_fill_grouped(
                    sub, params, (base_feeder + hp.sum(axis=0))[None, :],
                    np.zeros(n_homes, dtype=int))
            else:
                cache[key] = evs.valley_fill_grouped(
                    sub, params, state._xfmr_sum(state.base_home_kw + hp), xf_of_home)
        return cache[key]

    return fn


def figure_4_8(df: pd.DataFrame) -> str:
    from .shared.figures import plt, save

    fig, (a, b) = plt.subplots(1, 2, figsize=(8.2, 3.4))
    labels = ["feeder fill,\nblind (4.3)", "feeder fill,\nsees heat\npumps",
              "per-transformer\nfill, sees\nheat pumps"]
    gain, lose = [], []
    for col in ("hp_blind", "hp_aware_feeder", "hp_aware_xfmr"):
        d = df[col] - df.hp_unmanaged
        gain.append(100 * float((d > 0).mean()))
        lose.append(100 * float((d < 0).mean()))
    x = np.arange(3)
    a.bar(x - 0.18, gain, 0.36, color="C2", label="gain")
    a.bar(x + 0.18, lose, 0.36, color="C3", label="lose")
    for xi, (gv, lv) in enumerate(zip(gain, lose)):
        a.annotate(f"{gv:.0f}%", (xi - 0.18, gv), ha="center", va="bottom", fontsize=7)
        a.annotate(f"{lv:.0f}%", (xi + 0.18, lv), ha="center", va="bottom", fontsize=7)
    a.set_xticks(x, labels, fontsize=7)
    a.set_ylim(0, max(gain) * 1.18)
    a.set_ylabel("% of feeders")
    a.set_title("Heat pump capacity against unmanaged charging", fontsize=9)
    a.legend(fontsize=7, loc="upper left")
    shares = [100 * float(df[c].median()) for c in
              ("ev_in_hp_peak_unmanaged", "ev_in_hp_peak_blind", "ev_in_hp_peak_aware_feeder",
               "ev_in_hp_peak_aware_xfmr")]
    b.bar(np.arange(4), shares, color=["0.6", "C0", "C1", "C4"])
    for xi, v in enumerate(shares):
        b.annotate(f"{v:.1f}%", (xi, v), ha="center", va="bottom", fontsize=7)
    b.set_xticks(np.arange(4), ["unmanaged"] + labels, fontsize=7)
    b.set_ylim(0, max(shares) * 1.15)
    b.set_ylabel("% of winter EV energy (median feeder)")
    b.set_title("EV energy in the six highest heat pump hours", fontsize=9)
    fig.suptitle("Track 4.8: where coordination happens, at 20% EV adoption", fontsize=9.5)
    fig.tight_layout()
    return save(fig, "ch4_h1_aware")


def track_4_8(limit=None, ev_pen: float = 20.0) -> tuple[list[Result], pd.DataFrame]:
    """Does a coordinator that sees heat pump load reach H1's primary outcome?

    Pre-registered in PREREGISTRATION.md (addendum 2, committed before this code existed):
    P1 fewer feeders lose heat pump capacity than under the blind fill, and less winter EV
    energy lands in the heat pump peak hours than under unmanaged charging; P2 the median
    paired change in heat pump capacity is positive and significant; P3 per-transformer
    coordination gains on at least as many feeders as feeder-level coordination.
    """
    from .ch1_ev import _managed_profile_fn

    specs, _ = load_population(limit)
    stations = load_stations()
    params = EVParams()
    rows = []
    for spec in specs:
        st_un = build_state(spec, stations, strategy="unmanaged")
        st_mg = build_state(spec, stations, strategy="managed")
        blind = _managed_profile_fn(st_mg, params)(ev_pen)
        st_mg.ev_home_kw = blind
        hp_un = saturation(st_un, "hp", background={"ev_pen": ev_pen})
        hp_bl = saturation(st_mg, "hp", background={"ev_pen": 100.0})
        fn_f = _aware_profile_fn(st_mg, params, ev_pen, "feeder")
        fn_x = _aware_profile_fn(st_mg, params, ev_pen, "transformer")
        hp_af = saturation(st_mg, "hp", background={"ev_pen": 100.0}, profile_fn=fn_f)
        hp_ax = saturation(st_mg, "hp", background={"ev_pen": 100.0}, profile_fn=fn_x)
        # point-load headroom with no heat pumps (4.3's secondary outcome): there the
        # feeder-level aware fill is the blind fill, so only the per-transformer one differs
        st_x = build_state(spec, stations, strategy="managed")
        st_x.ev_home_kw = fn_x(0.0)
        dc_bl = firm_headroom_kw(st_mg, background={"ev_pen": 100.0})
        dc_x = firm_headroom_kw(st_x, background={"ev_pen": 100.0})
        dc_un = firm_headroom_kw(st_un, background={"ev_pen": ev_pen})
        # mechanism, measured as in 4.3 (the six highest hours of the all-converted heat
        # pump load), with the aware schedules at this feeder's unmanaged heat pump level
        hp_w = (st_un.hp_home_kw[:, :24] * st_un.lay.homes.gas_heated[:, None]).sum(axis=0)
        top = np.argsort(-hp_w)[:6]
        adopt = st_un.lay.rank_ev < ev_pen / 100.0

        def share(prof):
            w = prof[:, :24].sum(axis=0)
            return float(w[top].sum() / max(w.sum(), 1e-9))

        at = hp_un.penetration
        rows.append({
            "fid": spec.fid, "zone": stations[spec.station_key].zone,
            "hp_unmanaged": hp_un.penetration, "hp_blind": hp_bl.penetration,
            "hp_aware_feeder": hp_af.penetration, "hp_aware_xfmr": hp_ax.penetration,
            "bind_hour_unmanaged": int(hp_un.binding_hour),
            "bind_hour_aware_feeder": int(hp_af.binding_hour),
            "dc_kw_unmanaged": dc_un, "dc_kw_blind": dc_bl, "dc_kw_aware_xfmr": dc_x,
            "ev_in_hp_peak_unmanaged": share(st_un.ev_home_kw * adopt[:, None]),
            "ev_in_hp_peak_blind": share(blind),
            "ev_in_hp_peak_aware_feeder": share(fn_f(at)),
            "ev_in_hp_peak_aware_xfmr": share(fn_x(at)),
        })
    df = pd.DataFrame(rows)
    t_bl = wilcoxon_paired(df.hp_blind.values, df.hp_unmanaged.values)
    t_af = wilcoxon_paired(df.hp_aware_feeder.values, df.hp_unmanaged.values)
    t_ax = wilcoxon_paired(df.hp_aware_xfmr.values, df.hp_unmanaged.values)
    t_dc = wilcoxon_paired(df.dc_kw_aware_xfmr.values, df.dc_kw_blind.values)
    t_dcu = wilcoxon_paired(df.dc_kw_aware_xfmr.values, df.dc_kw_unmanaged.values)
    mech = {k: round(float(df[f"ev_in_hp_peak_{k}"].median()), 4)
            for k in ("unmanaged", "blind", "aware_feeder", "aware_xfmr")}
    p1 = bool(t_af.share_negative < t_bl.share_negative
              and mech["aware_feeder"] < mech["unmanaged"])
    p2 = bool(t_af.median_diff > 0 and t_af.p_value < 0.05)
    p3 = bool(t_ax.share_positive >= t_af.share_positive)
    out = [
        Result("4.8", "h1_aware_coordination_heat_pump_capacity",
               {"blind_vs_unmanaged": t_bl.to_dict(),
                "aware_feeder_vs_unmanaged": t_af.to_dict(),
                "aware_transformer_vs_unmanaged": t_ax.to_dict(),
                "median_capacity_pct": {
                    "unmanaged": float(df.hp_unmanaged.median()),
                    "blind": float(df.hp_blind.median()),
                    "aware_feeder": float(df.hp_aware_feeder.median()),
                    "aware_transformer": float(df.hp_aware_xfmr.median())},
                "share_binding_overnight": {
                    "unmanaged": round(float(df.bind_hour_unmanaged.isin(range(0, 7)).mean()), 4),
                    "aware_feeder": round(float(
                        df.bind_hour_aware_feeder.isin(range(0, 7)).mean()), 4)}},
               "percentage points of heat pump penetration", MODELED,
               "H1's primary outcome re-tested with coordinators that see heat pump load: "
               "paired change in heat pump hosting capacity relative to unmanaged charging "
               "at 20% EV, for the blind feeder-level fill of 4.3, a feeder-level fill that "
               "sees the heat pumps present, and the same fill run per service transformer.",
               scope="Pre-registered in PREREGISTRATION.md addendum 2 before the code was "
                     "written; same estimator, alpha and minimum detectable effect as 4.3.",
               inputs={"ev_penetration_pct": ev_pen, "n_feeders": int(len(df))}),
        Result("4.8", "h1_aware_coordination_mechanism",
               {"median_share_ev_energy_in_hp_peak_hours": mech,
                "heat_pump_level_for_aware_schedules": "each feeder's unmanaged heat pump "
                                                       "saturation"},
               "share", MODELED,
               "Share of winter-design-day EV energy in the six highest heat pump hours, "
               "per schedule, measured as in 4.3's diagnostic.",
               inputs={"ev_penetration_pct": ev_pen, "peak_hours_counted": 6}),
        Result("4.8", "h1_aware_coordination_predictions",
               {"P1_fewer_losers_and_less_ev_in_hp_peak": p1,
                "P2_positive_significant_median": p2,
                "P3_transformer_gains_on_at_least_as_many": p3,
                "share_losing_blind": round(t_bl.share_negative, 4),
                "share_losing_aware_feeder": round(t_af.share_negative, 4),
                "share_gaining_aware_feeder": round(t_af.share_positive, 4),
                "share_gaining_aware_transformer": round(t_ax.share_positive, 4)},
               "outcome", MODELED,
               "Outcome of the three predictions committed in PREREGISTRATION.md addendum 2, "
               "each scored by the rule written there.",
               inputs={"preregistration": "PREREGISTRATION.md, addendum 2"}),
        Result("4.8", "transformer_coordination_point_load_headroom",
               {"aware_transformer_vs_blind": t_dc.to_dict(),
                "aware_transformer_vs_unmanaged": t_dcu.to_dict()},
               "kW", MODELED,
               "Firm point-load headroom at 20% EV with no heat pumps when charging is "
               "coordinated per service transformer, against the feeder-level fill (the "
               "price of coordinating per transformer instead of at the feeder head) and "
               "against unmanaged charging. Reported without a prediction.",
               inputs={"ev_penetration_pct": ev_pen}),
    ]
    return out, df
