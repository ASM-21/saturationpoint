"""How the synthetic feeder population compares with real and published US feeders.

Added after the literature review, which identified representativeness as the repo's
largest gap. Two kinds of check:

V.1  Published ranges. The population's parameters against summary ranges published for
     NREL's SMART-DS feeders (validated against utility feeders), the PNNL taxonomy feeders,
     the EPRI test circuits and standard planning practice. Some ranges are derived
     (published totals divided by published counts) and are labeled as such. A range is a
     weak test: a parameter mostly inside it says little, a parameter mostly outside it is
     a strong signal.
     It also checks the EV charging model against two UK field trials: the after-diversity
     peak per vehicle (Low Carbon London) and plug-in timing, plugged duration, charging
     duration and frequency (Electric Nation).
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


# what two UK trials measured, as published (the trials, not this repo, are the source)
FIELD_TRIALS = {
    "after_diversity_ratio_max": (
        0.30, "Low Carbon London (UK Power Networks), as summarized for Ofgem by G. Strbac, "
              "2015: diversified peak demand per vehicle less than 30% of a single vehicle's"),
    "plugged_hours_mean_min": (
        12.0, "Electric Nation (Western Power Distribution and partners, about 700 drivers, "
              "completed 2019): vehicles plugged in for over 12 hours on average"),
    "charging_hours_mean": (1.5, "Electric Nation: drawing power for only 1.5 hours on average"),
    "plugins_per_week": (3.0, "Electric Nation: the average owner charges about three times "
                              "a week"),
    "peak_plugin_window_h": ((17, 19), "Electric Nation: most popular plug-in time 17:00 to "
                                       "19:00 on weekdays"),
}


def ev_model_vs_field_trials(seed: int = 20261008) -> dict:
    """The repo's unmanaged home-charging model, measured the way the trials report."""
    import numpy as np

    from .shared import evsessions as evs

    p = evs.EVParams()
    out = {"after_diversity_peak_kw_per_ev": {}, "after_diversity_ratio_to_charger_kw": {}}
    for n in (50, 200, 2000):
        f = evs.sample_fleet(n, np.random.default_rng(seed), p)
        prof = evs.charging_profiles(f, "unmanaged", p)
        admd = float(prof.sum(axis=0).max() / n)
        out["after_diversity_peak_kw_per_ev"][f"n_{n}"] = round(admd, 3)
        out["after_diversity_ratio_to_charger_kw"][f"n_{n}"] = round(
            admd / float(f.power_kw.mean()), 4)
    f = evs.sample_fleet(2000, np.random.default_rng(seed), p)
    plugged = f.plugged
    hours = (f.energy_kwh / f.power_kw[:, None])[plugged]
    arrival = f.arrival_h[plugged]
    out.update({
        "mean_plugged_hours": round(float(f.dwell_h[plugged].mean()), 2),
        "mean_charging_hours": round(float(hours.mean()), 2),
        "median_charging_hours": round(float(np.median(hours)), 2),
        "plugins_per_week": round(float(plugged.mean() * 7), 2),
        "share_arriving_17_to_19": round(float(((arrival >= 17) & (arrival < 19)).mean()), 4),
        "mean_session_kwh": round(float(f.energy_kwh[plugged].mean()), 2),
        "mean_charger_kw": round(float(f.power_kw.mean()), 2),
    })
    return out


# what the US EV Project measured at home (Idaho National Laboratory), as published
INL = ("Schey, Scoffield & Smart, A First Look at the Impact of Electric Vehicle Charging on "
       "the Electric Grid in The EV Project, EVS26, 2012 (Q4 2011, 2,704 residential Level 2 "
       "EVSE serving Nissan LEAFs)")
US_FIELD = {
    "weekday_peak_hour_no_tou": (20, f"{INL}: Nashville, no TOU rate, weekday demand peaks in "
                                     f"the 20:00 hour"),
    "peak_kw_per_evse_no_tou": (0.65, f"{INL}: Nashville weekday peak median demand per EVSE"),
    "peak_kw_per_evse_tou": (1.05, f"{INL}: San Francisco, PG&E EV TOU rate with off-peak "
                                   f"from midnight, spike at 00:00 and peak at 01:00"),
    "session_kw": (3.3, "the 2011 LEAF's onboard charger rating, which caps every session"),
    "connected_hours_mean": (11.5, f"{INL}: average time connected per charging event"),
    "charging_hours_mean": (2.2, f"{INL}: average time drawing power per charging event"),
}
# what a Canadian side-by-side test house measured (Natural Resources Canada)
NRCAN = ("Sager, Armstrong & Szadkowski, Cooling and Heating Season Performance Assessment of a "
         "Cold Climate Air Source Heat Pump at the Canadian Centre for Housing Technology, "
         "NRCan, 2013")
HP_FIELD = {-21.1: (1.5, NRCAN), 4.9: (3.0, NRCAN)}


def ev_model_vs_us_field_data(seed: int = 20261008, n: int = 2000) -> dict:
    """The repo's home-charging model next to the EV Project's US home-charging data.

    The EV Project's vehicles charged at 3.3 kW and the model's mix averages about 7.5 kW,
    so demand is compared as a share of the session power, not in kW.
    """
    import numpy as np

    from .shared import evsessions as evs

    p = evs.EVParams()
    f = evs.sample_fleet(n, np.random.default_rng(seed), p)
    un = evs.charging_profiles(f, "unmanaged", p)
    timer = evs.charging_profiles(f, "tou_timer", evs.EVParams(tou_start_h=0.0),
                                  rng=np.random.default_rng(seed))
    kw = float(f.power_kw.mean())
    tot_un, tot_t = un.sum(axis=0), timer.sum(axis=0)
    out = {
        "peak_hour_unmanaged": {"winter_day": int(np.argmax(tot_un[:24])),
                                "summer_day": int(np.argmax(tot_un[24:]))},
        "peak_share_of_session_kw_unmanaged": round(float(tot_un.max() / n / kw), 4),
        "peak_share_of_session_kw_midnight_timer": round(float(tot_t.max() / n / kw), 4),
        "peak_hour_midnight_timer": {"winter_day": int(np.argmax(tot_t[:24])),
                                     "summer_day": int(np.argmax(tot_t[24:]))},
    }
    sess = US_FIELD["session_kw"][0]
    out["field"] = {
        "peak_share_of_session_kw_no_tou": round(US_FIELD["peak_kw_per_evse_no_tou"][0] / sess, 4),
        "peak_share_of_session_kw_tou": round(US_FIELD["peak_kw_per_evse_tou"][0] / sess, 4),
        "weekday_peak_hour_no_tou": US_FIELD["weekday_peak_hour_no_tou"][0],
        "connected_hours_mean": US_FIELD["connected_hours_mean"][0],
        "charging_hours_mean": US_FIELD["charging_hours_mean"][0],
    }
    return out


def hp_model_vs_field_cop() -> dict:
    import numpy as np

    from .shared.loads import hp_cop

    t = np.array(sorted(HP_FIELD), dtype=float)
    model = hp_cop(t, HomeParams())
    return {f"{tc:+.1f}C": {"model_cop": round(float(m), 2), "measured_cop": HP_FIELD[tc][0]}
            for tc, m in zip(t, model)}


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
        Result("V.1", "ev_model_vs_field_trials", ev_model_vs_field_trials(), "mixed", MODELED,
               "The unmanaged home-charging model measured the way two UK field trials report: "
               "after-diversity peak per vehicle as a share of the mean charger rating (Low "
               "Carbon London), and plug-in timing, plugged duration, charging duration and "
               "plug-ins per week (Electric Nation).",
               scope="Hourly design days, so the diversified peak is an hourly peak (track 1.7 "
                     "sizes the sub-hourly correction). The trials are UK fleets with UK "
                     "driving; the model's daily energy is an assumed US figure.",
               inputs={"published": {k: {"value": v, "source": src}
                                     for k, (v, src) in FIELD_TRIALS.items()},
                       "seed": 20261008}),
        Result("V.1", "ev_model_vs_us_field_data", ev_model_vs_us_field_data(), "mixed",
               MODELED,
               "The home-charging model next to the US EV Project's residential data: the "
               "hour unmanaged home charging peaks, the fleet's coincident peak as a share of "
               "session power with no TOU rate and with every vehicle on a midnight timer, "
               "and the connected and charging durations reported per event.",
               scope="The EV Project's no-TOU and TOU figures come from different cities "
                     "(Nashville and San Francisco), and in San Francisco not every driver "
                     "used a timer, so the TOU comparison bounds rather than matches. The "
                     "model's durations are per day and the project's per event.",
               inputs={"published": {k: {"value": v, "source": src}
                                     for k, (v, src) in US_FIELD.items()},
                       "seed": 20261008, "n_vehicles": 2000}),
        Result("V.1", "hp_model_vs_field_cop", hp_model_vs_field_cop(), "COP", MODELED,
               "The heat pump model's COP curve at the two outdoor temperatures a Canadian "
               "test-house study reported for a cold-climate air-source heat pump.",
               scope="One unit of 2013 vintage in one test house; a point check of the curve, "
                     "not of seasonal performance.",
               inputs={"published": {f"{k:+.1f}C": {"cop": v[0], "source": v[1]}
                                     for k, v in HP_FIELD.items()}}),
        Result("V.1", "population_peak_vs_trunk_planning_limits", planning, "share of feeders",
               MODELED,
               "How many feeders' existing peak current at the substation already exceeds the "
               "400 A normal and 600 A emergency planning limits utilities typically apply to "
               "a 12.47 kV main trunk. The population's trunks are sized by conductor rating "
               "(530-900 A at the head), not by those planning limits; the robustness sweep "
               "re-runs every headline with the limits imposed.",
               inputs={"power_factor_assumed": 0.98, "kv": 12.47}),
    ], df
