"""Chapter 1 - EV charging on the shared feeder population.

Positioning (see LITERATURE.md): the EV-alone and EV+heat-pump hosting-capacity questions
are an established literature, not a gap. Edmunds et al. (2021, Applied Energy) and
Damianakis et al. (2023, Applied Energy) already run these load types on real LV networks
and already show optimized charging raising combined hosting capacity. The TOU timer peak
(1.1, 1.2, 1.8) is also published: Jones et al. (2022, Energy Reports) find peaks up to 20%
higher when charging starts at the off-peak boundary on 10 US feeders, and 5% lower with
randomized starts; Powell et al. (2022) and Bailey et al. (2024) show the same effect at
scale and in the field. This chapter is a methods transfer to a US synthetic feeder
*population* with US charging data, and it exists to feed chapter 4, not to claim a new
finding.

Tracks
1.1 saturation penetration by charging strategy and feeder type
1.2 the rebound peak: does a single off-peak boundary make the peak worse
1.3 V2G revenue against degradation cost (breakeven spread)
1.4 small-request interconnection timing as a DCFC-buildout analogy (LBNL, measured)
1.5 BLOCKED: utility IRP EV forecasts are not reachable from this environment
1.6 charger power mix sensitivity
1.7 cross-validation against an independent 1-minute discrete-event simulator
1.8 falsification: the rebound peak under heterogeneous driver response
1.9 how long a randomized start delay must be to remove the timer peak, at 1-minute
    resolution, against the 600-second default in the UK Smart Charge Points Regulations
"""

from __future__ import annotations

import numpy as np

from .provenance import ASSUMED, BLOCKED, MEASURED, MODELED, Result
from .shared import evsessions as evs
from .shared import queue as qmod
from .shared.evsessions import EVParams
from .shared.feeder_state import FeederState, attach_ev, attach_hp, evaluate, feeder_base_kw
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import saturation
from .shared.weather import load_stations

STRATEGY_LABEL = {"unmanaged": "unmanaged", "tou_timer": "TOU timer (single boundary)",
                  "tou_random": "TOU with randomized start", "managed": "feeder valley fill"}


def _states(limit=None, hp_params=None):
    specs, meta = load_population(limit)
    stations = load_stations()
    hp = hp_params or HomeParams()
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], hp)
        yield spec, st


def _managed_profile_fn(state, params):
    """Valley fill has to be recomputed at each penetration: it is a coordinated schedule."""
    base = feeder_base_kw(state)

    def fn(pen: float) -> np.ndarray:
        rng = np.random.default_rng(state.spec.seed)
        fleet = evs.sample_fleet(len(state.lay.homes), rng, params)
        mask = state.lay.rank_ev < pen / 100.0
        sub = evs.Fleet(fleet.energy_kwh * mask[:, None], fleet.power_kw * mask,
                        fleet.arrival_h, fleet.dwell_h, fleet.plugged & mask[:, None],
                        fleet.responder)
        return evs.charging_profiles(sub, "managed", params, base_kw=base, rng=rng)

    return fn


def track_1_1(limit=None, params: EVParams | None = None) -> list[Result]:
    """Saturation penetration by charging strategy, feeder type and binding constraint."""
    params = params or EVParams()
    rows = []
    for spec, st in _states(limit):
        row = {"fid": spec.fid, "mode": spec.mode, "zone": st.station.zone,
               "length_km": spec.length_km, "peak_mw": evaluate(st).peak_mw}
        for strat in evs.STRATEGIES:
            attach_ev(st, strat, params)
            fn = _managed_profile_fn(st, params) if strat == "managed" else None
            s = saturation(st, "ev", profile_fn=fn)
            s5 = saturation(st, "ev", criterion="share", profile_fn=fn)
            row[f"{strat}_sat"] = s.penetration
            row[f"{strat}_bind"] = s.binding
            row[f"{strat}_season"] = s.binding_season
            row[f"{strat}_sat5"] = s5.penetration
        rows.append(row)
    import pandas as pd

    df = pd.DataFrame(rows)
    med = {s: float(df[f"{s}_sat"].median()) for s in evs.STRATEGIES}
    med5 = {s: float(df[f"{s}_sat5"].median()) for s in evs.STRATEGIES}
    binding = {s: df[f"{s}_bind"].value_counts(normalize=True).round(4).to_dict()
               for s in evs.STRATEGIES}
    worse = float((df["tou_timer_sat"] < df["unmanaged_sat"]).mean())
    vf_worse = float((df["managed_sat"] < df["unmanaged_sat"]).mean())
    out = [
        Result("1.1", "ev_saturation_median_by_strategy", med, "% of households", MODELED,
               "Median EV penetration at the first steady-state violation, by charging "
               "strategy, across the shared 300-feeder population.",
               scope="First-violation criterion; 12.47 kV radial feeders; hourly design days.",
               inputs={"criterion": "first", "n_feeders": int(len(df))}),
        Result("1.1", "ev_saturation_median_5pct_criterion", med5, "% of households", MODELED,
               "Same, with saturation defined as >5% of service transformers overloaded "
               "rather than the first one.",
               scope="Robustness criterion for the extreme-value sensitivity of first-violation.",
               inputs={"criterion": "share_5pct"}),
        Result("1.1", "ev_binding_constraint_mix", binding, "share of feeders", MODELED,
               "Which constraint binds at EV saturation, by strategy.",
               scope="line_thermal / xfmr_thermal / voltage as defined in feeder_state.py"),
        Result("1.1", "tou_timer_worse_than_unmanaged_share", worse, "share of feeders", MODELED,
               "Share of feeders where a single-boundary TOU timer saturates at a LOWER "
               "EV penetration than unmanaged charging.",
               scope="Full responder share (every EV obeys the timer); 1.8 relaxes that."),
        Result("1.1", "valley_fill_worse_than_unmanaged_share", vf_worse, "share of feeders",
               MODELED,
               "Share of feeders where feeder-level valley filling saturates EARLIER than "
               "unmanaged charging, because the schedule is feeder-coordinated but not "
               "service-transformer-aware.",
               scope="Valley fill flattens the feeder head, not the LV transformer it lands on."),
    ]
    return out, df


def track_1_2(limit=None, params: EVParams | None = None) -> list[Result]:
    """The rebound peak: peak-to-average ratio and feeder peak by strategy."""
    params = params or EVParams()
    import pandas as pd

    pen = 40.0
    rows = []
    for spec, st in _states(limit):
        base = feeder_base_kw(st)
        row = {"fid": spec.fid, "base_par": float(base.max() / base.mean())}
        for strat in evs.STRATEGIES:
            if strat == "managed":
                prof = _managed_profile_fn(st, params)(pen)
                total = base + prof.sum(axis=0)
            else:
                attach_ev(st, strat, params)
                mask = st.lay.rank_ev < pen / 100.0
                total = base + (st.ev_home_kw * mask[:, None]).sum(axis=0)
            row[f"{strat}_par"] = float(total.max() / total.mean())
            row[f"{strat}_peak"] = float(total.max())
            row[f"{strat}_peak_hour"] = int(np.argmax(total) % 24)
        rows.append(row)
    df = pd.DataFrame(rows)
    par = {s: float(df[f"{s}_par"].median()) for s in evs.STRATEGIES}
    peak_vs_unmanaged = {s: float((df[f"{s}_peak"] / df["unmanaged_peak"]).median())
                         for s in evs.STRATEGIES}
    peak_hour = {s: int(df[f"{s}_peak_hour"].mode().iloc[0]) for s in evs.STRATEGIES}
    out = [
        Result("1.2", "par_by_strategy", par, "peak / average", MODELED,
               f"Median feeder peak-to-average ratio at {pen:.0f}% EV penetration by "
               "charging strategy (base feeder PAR is reported alongside).",
               scope="Design-day hourly load; PAR over the two design days.",
               inputs={"penetration_pct": pen,
                       "base_par_median": float(df["base_par"].median())}),
        Result("1.2", "peak_ratio_vs_unmanaged", peak_vs_unmanaged, "ratio", MODELED,
               "Median feeder peak under each strategy divided by the peak under "
               "unmanaged charging. Above 1.0 means the managed strategy is worse.",
               scope=f"{pen:.0f}% penetration, full responder share."),
        Result("1.2", "peak_hour_by_strategy", peak_hour, "hour of day", MODELED,
               "Modal hour of the feeder peak by strategy: the TOU timer moves the peak "
               "to the off-peak boundary rather than removing it.",
               inputs={"tou_start_h": params.tou_start_h}),
    ]
    return out, df


def track_1_3(tou_spread: float = 0.17, params: EVParams | None = None) -> list[Result]:
    """V2G: the spread a cycle has to clear before degradation eats the revenue."""
    params = params or EVParams()
    eta = 0.87                     # round-trip efficiency, ASSUMED
    pack_cost = 130.0              # $/kWh installed pack, ASSUMED (2024-ish cell+pack)
    cycles = 2500.0                # equivalent full cycles to 80% SOH, ASSUMED
    dod = 0.60                     # usable depth of discharge for V2G, ASSUMED
    # cost of one kWh delivered to the house/grid, in battery wear
    wear_per_kwh = pack_cost / (cycles * dod) / eta
    breakeven_spread = wear_per_kwh
    margin = tou_spread * eta - wear_per_kwh
    kwh_per_day = 8.0
    annual = margin * kwh_per_day * 300.0
    out = [
        Result("1.3", "v2g_breakeven_spread_usd_per_kwh", float(breakeven_spread), "$/kWh",
               MODELED,
               "Price spread a V2G cycle must clear just to pay for battery wear, before "
               "any hardware, enrolment or convenience cost.",
               scope="Retail arbitrage framing. Wholesale (LMP) prices are not reachable "
                     "from this environment, so this is a tariff-spread calculation, not a "
                     "market study.",
               inputs={"pack_cost_usd_per_kwh": pack_cost, "cycles_to_eol": cycles,
                       "usable_dod": dod, "round_trip_eff": eta}),
        Result("1.3", "v2g_annual_margin_usd", float(annual), "$/vehicle-year", MODELED,
               "Annual gross margin from daily V2G arbitrage after wear, at an assumed "
               "TOU spread and 8 kWh/day exported.",
               scope="Positive only where the retail spread exceeds the wear cost; "
                     "excludes hardware and any export compensation rules.",
               inputs={"tou_spread_usd_per_kwh": tou_spread, "kwh_per_day": kwh_per_day,
                       "days_per_year": 300}),
    ]
    return out, None


def track_1_4() -> list[Result]:
    """Small-request interconnection timing (measured), as a DCFC-buildout analogy."""
    df = qmod.load_queue()
    oc = qmod.outcome_frame(df)
    oc = oc.join(df[["mw1", "region", "q_year"]])
    small = oc[(oc.mw1 <= 5) & (oc.q_year >= 2010)]
    large = oc[(oc.mw1 > 50) & (oc.q_year >= 2010)]
    res = {}
    for name, sub in (("le_5mw", small), ("gt_50mw", large)):
        res[name] = {
            "n": int(len(sub)),
            "km_median_years_to_operation": qmod.km_median(sub.t.values, sub.event.values == 1),
            "completion_share": float((sub.status == "operational").mean()),
            "naive_median_years_completed_only": float(
                sub.loc[sub.status == "operational", "t"].median()),
        }
    out = [
        Result("1.4", "queue_timing_by_request_size", res, "years / share", MEASURED,
               "Kaplan-Meier median time from interconnection request to commercial "
               "operation for small (<=5 MW) versus large (>50 MW) requests, 2010+, with "
               "the naive completed-only median alongside for contrast.",
               scope="Transmission-level interconnection queues. A DC fast-charging hub "
                     "usually interconnects at distribution and never appears in this "
                     "dataset, so this is an ANALOGY for buildout timing, not a measurement "
                     "of charger interconnection.",
               inputs={"dataset": "LBNL Queued Up (through 2024), mirrored",
                       "cohort": "requests submitted 2010+"}),
    ]
    return out, None


def track_1_5() -> list[Result]:
    return [Result("1.5", "ev_forecast_vs_irp", None, "", BLOCKED,
                   "Whether utility IRP EV-adoption forecasts run ahead of or behind "
                   "observed adoption.",
                   blocker="Utility IRPs live on state PUC dockets and AFDC/EIA registration "
                           "counts live on .gov hosts; both return 403 from this environment, "
                           "and no GitHub mirror of either was found. Unblocking needs a "
                           "mirrored IRP load-forecast table plus a state-level EV "
                           "registration series.")], None


def track_1_6(limit=None) -> list[Result]:
    """Charger power mix sensitivity, including the ACN-measured acceptance variant."""
    import pandas as pd

    mixes = {
        "l1_heavy": ((1.4, 0.45), (7.2, 0.50), (11.5, 0.05)),
        "base": ((1.4, 0.10), (7.2, 0.70), (11.5, 0.20)),
        "l2_11kw_heavy": ((1.4, 0.02), (7.2, 0.38), (11.5, 0.60)),
    }
    rows = []
    for spec, st in _states(limit):
        row = {"fid": spec.fid}
        for name, mix in mixes.items():
            attach_ev(st, "unmanaged", EVParams(evse_mix=mix))
            row[name] = saturation(st, "ev").penetration
        attach_ev(st, "unmanaged", EVParams(power_source="acn"))
        row["acn_measured_acceptance"] = saturation(st, "ev").penetration
        rows.append(row)
    df = pd.DataFrame(rows)
    med = {c: float(df[c].median()) for c in df.columns if c != "fid"}
    out = [
        Result("1.6", "saturation_by_charger_mix", med, "% of households", MODELED,
               "Median EV saturation penetration under different home-charger power mixes, "
               "plus the variant that uses ACN-Data's measured power acceptance directly.",
               scope="ACN's measured acceptance is truncated by ACN's own EVSE ratings "
                     "(mostly 3.3-6.6 kW), so that variant is a lower bound on modern home "
                     "charging power, not a forecast.",
               inputs={"mixes": {k: list(v) for k, v in mixes.items()}}),
    ]
    return out, df


def track_1_8(limit=None) -> list[Result]:
    """Falsification: does the rebound peak survive heterogeneous driver response?"""
    import pandas as pd

    variants = {
        "all_respond": EVParams(),
        "60pct_respond": EVParams(responder_share=0.60),
        "30pct_respond": EVParams(responder_share=0.30),
        "timer_jitter_1h": EVParams(timer_jitter_h=1.0),
        "arrival_sd_3h": EVParams(arrival_sd_h=3.0),
        "energy_plus_30pct": EVParams(energy_scale=1.3),
    }
    rows = []
    for spec, st in _states(limit):
        base = feeder_base_kw(st)
        row = {"fid": spec.fid}
        for name, p in variants.items():
            attach_ev(st, "unmanaged", p)
            mask = st.lay.rank_ev < 0.40
            un = (base + (st.ev_home_kw * mask[:, None]).sum(axis=0)).max()
            attach_ev(st, "tou_timer", p)
            to = (base + (st.ev_home_kw * mask[:, None]).sum(axis=0)).max()
            row[name] = float(to / un)
        rows.append(row)
    df = pd.DataFrame(rows)
    med = {c: float(df[c].median()) for c in df.columns if c != "fid"}
    share_worse = {c: float((df[c] > 1.0).mean()) for c in df.columns if c != "fid"}
    out = [
        Result("1.8", "rebound_peak_ratio_under_heterogeneity", med, "ratio", MODELED,
               "Median ratio of the feeder peak under a single-boundary TOU timer to the "
               "peak under unmanaged charging, as driver response is made heterogeneous. "
               "Above 1.0 means the timer is worse than doing nothing.",
               scope="40% EV penetration; the rebound peak is a property of synchronization, "
                     "so it weakens exactly as synchronization is broken.",
               inputs={"penetration_pct": 40.0}),
        Result("1.8", "rebound_peak_share_worse", share_worse, "share of feeders", MODELED,
               "Share of feeders where the TOU timer still produces a higher peak than "
               "unmanaged charging under each heterogeneity assumption."),
    ]
    return out, df


def track_1_9(limit=None, pen: float = 40.0, delays_s=(0, 600, 1800, 3600, 10800)):
    """How long a randomized start delay has to be before the timer peak goes away.

    Added after the literature review. The UK Electric Vehicles (Smart Charge Points)
    Regulations 2021 make a random delay of up to 600 s the default for home charge points.
    That default is sized for the synchronized switch-on ramp at a tariff boundary. This
    track asks a different question: whether a delay of that length also removes the
    distribution-level plateau that forms when every timed vehicle then charges for hours
    at once. It runs at 1-minute resolution in the independent discrete-event simulator
    (xval/ev_des.py), because an hourly model cannot represent a 10-minute delay at all.
    """
    import pandas as pd

    from .xval.ev_des import simulate_day

    p = EVParams()
    rows = []
    for spec, st in _states(limit):
        rng = np.random.default_rng(spec.seed)
        fleet = evs.sample_fleet(len(st.lay.homes), rng, p)
        mask = st.lay.rank_ev < pen / 100.0
        base = feeder_base_kw(st)
        runs = {"unmanaged": [], **{d: [] for d in delays_s}}     # feeder total, per day
        ev_only = {d: [] for d in delays_s}                         # EV charging alone
        for day in (0, 1):
            sel = mask & fleet.plugged[:, day]
            arr = fleet.arrival_h[sel, day]
            en = fleet.energy_kwh[sel, day]
            pw = fleet.power_kw[sel]
            base_min = np.repeat(base[day * 24:(day + 1) * 24], 60)
            runs["unmanaged"].append(base_min + simulate_day(arr, en, pw, "unmanaged"))
            for d in delays_s:
                strat = "tou_timer" if d == 0 else "tou_random"
                ev = simulate_day(arr, en, pw, strat, tou_start_h=p.tou_start_h,
                                  spread_h=d / 3600.0, seed=spec.seed)
                ev_only[d].append(ev)
                runs[d].append(base_min + ev)
        peak_un = float(np.concatenate(runs["unmanaged"]).max())

        def ramp(prof_days):
            # the base load is an hourly step, so ramps are measured on EV charging alone
            return max(float(np.max(np.diff(x))) for x in prof_days)

        ramp0 = max(ramp(ev_only[delays_s[0]]), 1e-9)
        rows.append({"fid": spec.fid,
                     **{f"delay_{d}s": float(np.concatenate(runs[d]).max()) / peak_un
                        for d in delays_s},
                     **{f"ramp_{d}s": ramp(ev_only[d]) / ramp0 for d in delays_s}})
    df = pd.DataFrame(rows)
    cols = [c for c in df.columns if c.startswith("delay_")]
    ramp_med = {c.replace("ramp_", "delay_"): round(float(df[c].median()), 4)
                for c in df.columns if c.startswith("ramp_")}
    med = {c: round(float(df[c].median()), 4) for c in cols}
    worse = {c: round(float((df[c] > 1.0).mean()), 4) for c in cols}
    parity = next((d for d in delays_s if med[f"delay_{d}s"] <= 1.0), None)
    out = [
        Result("1.9", "randomized_delay_peak_ratio", med, "peak / unmanaged peak", MODELED,
               "Median feeder peak, at 1-minute resolution, under a TOU timer with a uniformly "
               "random start delay of up to N seconds, divided by the unmanaged peak on the "
               "same feeder with the same vehicles. 600 s is the UK Smart Charge Points "
               "default delay.",
               scope=f"{pen:.0f}% EV adoption, both design days, every driver obeys the "
                     "timer. A delay spreads the switch-on ramp; it can only lower the "
                     "plateau if it is comparable to the length of a charging session.",
               inputs={"penetration_pct": pen, "delays_s": list(delays_s),
                       "n_feeders": int(len(df))}),
        Result("1.9", "randomized_delay_ramp_ratio", ramp_med,
               "max 1-minute ramp / no-delay ramp", MODELED,
               "Median largest one-minute increase in aggregate EV charging load under each "
               "maximum delay, divided by the same quantity with no delay. This is what a "
               "short random delay is designed to cut: the synchronized switch-on step at "
               "the tariff boundary.",
               scope="Measured on the same simulated vehicles as the peak ratio above.",
               inputs={"penetration_pct": pen}),
        Result("1.9", "randomized_delay_share_worse", worse, "share of feeders", MODELED,
               "Share of feeders where the delayed timer still peaks above unmanaged "
               "charging, by maximum delay."),
        Result("1.9", "randomized_delay_needed_for_parity", parity, "seconds", MODELED,
               "Shortest tested maximum delay at which the median feeder peak falls to or "
               "below the unmanaged peak. null means none of the tested delays got there.",
               inputs={"delays_tested_s": list(delays_s)}),
    ]
    return out, df
