"""Chapter 2 - heat pump electrification, economics and winter peak.

Positioning: heat-pump payback by climate and cold-climate capacity degradation are
established literatures. 2.6 in particular replicates a comparison Synapse Energy's
"Switch on the Savings" already makes (failed-equipment vs still-operational replacement)
and that Gillingham & Palmer (2014) formalize as a payback threshold; the contribution
here is the cross-zone gap computed on one consistent hourly model, not the framing.

Tracks
2.1 payback by climate zone against the 19-station mean
2.2 realized seasonal COP against the rated value
2.3 winter peak shift: the HP penetration at which the binding season flips
2.4 breakeven carbon price for gas vs heat pump
2.5 the incentive regimes: pre-IRA, IRA-era 25C, the federal rebate as first designed, and
    mid-2026 onward (no federal incentive for replacing gas heat)
2.6 the early-replacement penalty by zone
2.7 cross-validation of degree days against an independent station set
2.8 falsification: zone ranking under envelope, price and equipment assumptions
2.9 payback against every displaced fuel, not only natural gas (added after the
    literature review: Wilson et al. 2024, Joule, find savings for most households that
    displace propane, fuel oil or electric resistance, so the gas-only result is scoped)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .paths import DERIVED
from .provenance import ASSUMED, MEASURED, MODELED, Result
from .shared.feeder_state import FeederState, attach_hp, evaluate
from .shared.feeders import load_population
from .shared.loads import HomeParams, Homes, hp_capacity_ratio, hp_cop
from .shared.saturation_metric import saturation
from .shared.stats import kendall_tau
from .shared.weather import Station, load_stations

KWH_PER_THERM = 29.3


@dataclass
class Econ:
    """Every economic assumption for chapter 2, in one reportable place."""

    elec_usd_kwh: float = 0.165          # ~2024 US residential average (EIA, not fetched)
    gas_usd_therm: float = 1.45          # ~2024 US residential average
    furnace_afue: float = 0.92
    hp_install_usd: float = 14000.0
    furnace_ac_replace_usd: float = 9500.0
    existing_ac_seer: float = 10.0
    hp_seer: float = 16.0
    rated_hspf2: float = 8.5             # -> rated seasonal COP = hspf2 / 3.412
    life_years: float = 15.0
    discount_rate: float = 0.05
    grid_kg_co2_per_kwh: float = 0.37
    gas_kg_co2_per_therm: float = 5.31
    credit_25c_usd: float = 2000.0
    heehr_rebate_usd: float = 8000.0
    price_escalation: float = 0.0
    extra: dict = field(default_factory=dict)


def representative_home(p: HomeParams) -> Homes:
    ua = np.array([p.ua_kw_per_k_median * p.envelope_multiplier])
    return Homes(ua, np.ones(1), np.zeros(1, dtype=int), np.array([True]),
                 np.array([True]), np.array([False]), np.array([True]))


def annual_energy(station: Station, p: HomeParams, e: Econ) -> dict:
    """Annual heating/cooling energy for one representative home on real TMY3 hours."""
    from .shared.loads import hp_loads

    homes = representative_home(p)
    temps = station.temp_c
    total, backup, q_th = hp_loads(homes, temps, p, station.design_temp_99pct())
    hp_kwh = float(total.sum())
    backup_kwh = float(backup.sum())
    heat_kwh_th = float(q_th[0])
    gas_therms = heat_kwh_th / (KWH_PER_THERM * e.furnace_afue)
    cool_th = np.maximum(temps - p.t_balance_cool_c, 0.0).sum() * homes.ua[0]
    cool_old = cool_th / (e.existing_ac_seer / 3.412)
    cool_new = cool_th / (e.hp_seer / 3.412)
    seasonal_cop = heat_kwh_th / hp_kwh if hp_kwh else float("nan")
    return {"hp_kwh": hp_kwh, "backup_kwh": backup_kwh, "backup_share": backup_kwh / hp_kwh,
            "heat_kwh_thermal": heat_kwh_th, "gas_therms": gas_therms,
            "cool_kwh_old": float(cool_old), "cool_kwh_new": float(cool_new),
            "seasonal_cop": float(seasonal_cop)}


def annual_savings(a: dict, e: Econ) -> float:
    gas_cost = a["gas_therms"] * e.gas_usd_therm
    hp_cost = a["hp_kwh"] * e.elec_usd_kwh
    cooling_saving = (a["cool_kwh_old"] - a["cool_kwh_new"]) * e.elec_usd_kwh
    return gas_cost - hp_cost + cooling_saving


def payback_years(incremental_usd: float, savings_usd: float) -> float:
    if savings_usd <= 0:
        return float("inf")
    return incremental_usd / savings_usd


def _zone_table(p: HomeParams | None = None, e: Econ | None = None) -> pd.DataFrame:
    p, e = p or HomeParams(), e or Econ()
    rows = []
    for key, st in sorted(load_stations().items()):
        a = annual_energy(st, p, e)
        sav = annual_savings(a, e)
        inc_failed = e.hp_install_usd - e.furnace_ac_replace_usd
        rows.append({"station": key, "zone": st.zone, "hdd65": st.hdd65_f,
                     "cdd65": st.cdd65_f, **a, "annual_savings_usd": sav,
                     "payback_failed_yr": payback_years(inc_failed, sav),
                     "payback_early_yr": payback_years(e.hp_install_usd, sav)})
    return pd.DataFrame(rows)


def track_2_1(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    e = e or Econ()
    df = _zone_table(p, e)
    by_zone = df.groupby("zone").payback_failed_yr.median().round(2).to_dict()
    finite = df.payback_failed_yr.replace(np.inf, np.nan).dropna()
    out = [
        Result("2.1", "payback_years_by_zone", {int(k): float(v) for k, v in by_zone.items()},
               "years", MODELED,
               "Simple payback on the incremental cost of a heat pump over a like-for-like "
               "gas furnace+AC replacement, by climate zone, on real TMY3 hours. Against "
               "natural gas only; track 2.9 covers propane, fuel oil and resistance heat.",
               scope="Failed-equipment case (the counterfactual is a replacement you were "
                     "going to buy anyway). inf means the heat pump never pays back at "
                     "these prices.",
               inputs={"elec_usd_kwh": e.elec_usd_kwh, "gas_usd_therm": e.gas_usd_therm,
                       "incremental_usd": e.hp_install_usd - e.furnace_ac_replace_usd}),
        Result("2.1", "payback_station_mean_years", float(finite.mean()), "years", MODELED,
               "Mean payback across the 19 stations that pay back at all.",
               scope="An unweighted station mean, NOT a population-weighted national "
                     "average: these 19 stations are not a sample of US households.",
               inputs={"n_stations_paying_back": int(len(finite)), "n_stations": int(len(df))}),
        Result("2.1", "breakeven_elec_price_by_zone",
               {int(k): float(v) for k, v in
                df.assign(be=lambda d: (d.gas_therms * e.gas_usd_therm
                                        + (d.cool_kwh_old - d.cool_kwh_new) * e.elec_usd_kwh)
                          / d.hp_kwh).groupby("zone").be.median().round(4).items()},
               "$/kWh", MODELED,
               "Electricity price at which the heat pump's annual operating cost equals "
               "the gas system's, by zone, holding the gas price fixed. Above this price "
               "the conversion never pays back on fuel cost alone.",
               scope="This, not the equipment cost, is what drives the infinite paybacks "
                     "in the cold zones: at US-average prices the fuel switch is close to "
                     "a wash and most of the saving comes from the cooling upgrade.",
               inputs={"gas_usd_therm": e.gas_usd_therm, "furnace_afue": e.furnace_afue}),
        Result("2.1", "payback_never_stations", sorted(df.loc[~np.isfinite(df.payback_failed_yr),
                                                              "station"].tolist()),
               "station keys", MODELED,
               "Stations where a heat pump never pays back at these prices (electricity "
               "cost of the heat rises above the displaced gas cost).",
               inputs={"gas_usd_therm": e.gas_usd_therm, "elec_usd_kwh": e.elec_usd_kwh}),
    ]
    return out, df


def track_2_2(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    p, e = p or HomeParams(), e or Econ()
    df = _zone_table(p, e)
    rated = e.rated_hspf2 / 3.412
    df["cop_gap"] = df.seasonal_cop / rated
    by_zone = df.groupby("zone")[["seasonal_cop", "backup_share", "cop_gap"]].median().round(3)
    out = [
        Result("2.2", "realized_vs_rated_cop_by_zone",
               {int(z): {k: float(v) for k, v in r.items()} for z, r in by_zone.iterrows()},
               "COP and ratio", MODELED,
               "Realized seasonal COP (thermal kWh delivered / electric kWh drawn, backup "
               "included) against the rated value implied by HSPF2, plus the share of "
               "heating energy served by resistance backup, by zone.",
               scope="Realized COP here is a model output driven by real hourly "
                     "temperatures and a published COP regression, not a field measurement.",
               inputs={"rated_hspf2": e.rated_hspf2, "rated_seasonal_cop": float(rated),
                       "cap_ratio_5f": p.cap_ratio_5f}),
    ]
    return out, df


def track_2_3(limit=None, p=None) -> tuple[list[Result], pd.DataFrame]:
    """At what heat pump penetration does the feeder's binding season flip to winter?"""
    p = p or HomeParams()
    specs, _ = load_population(limit)
    stations = load_stations()
    grid = np.arange(0, 101, 5.0)
    rows = []
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], p)
        attach_hp(st)
        base = evaluate(st)
        base_season = max(("winter", "summer"),
                          key=lambda s: base.detail["season"][s]["u_max"])
        flip = np.nan
        for pen in (grid if base_season == "summer" else []):
            ev = evaluate(st, hp_pen=pen)
            if ev.detail["season"]["winter"]["u_max"] > ev.detail["season"]["summer"]["u_max"]:
                flip = pen
                break
        s = saturation(st, "hp")
        rows.append({"fid": spec.fid, "zone": st.station.zone, "station": spec.station_key,
                     "design_t_c": st.station.design_temp_99pct(),
                     "hdd65": st.station.hdd65_f,
                     "base_season": base_season, "flip_pen": flip,
                     "hp_sat": s.penetration, "hp_bind": s.binding,
                     "hp_season": s.binding_season})
    df = pd.DataFrame(rows)
    summer_first = df[df.base_season == "summer"]
    from scipy.stats import spearmanr
    rho_t = spearmanr(df.design_t_c, df.hp_sat).correlation
    rho_h = spearmanr(df.hdd65, df.hp_sat).correlation
    out = [
        Result("2.3", "winter_flip_penetration_median",
               float(np.nanmedian(summer_first.flip_pen)) if summer_first.flip_pen.notna().any()
               else None,
               "% of gas-heated homes converted", MODELED,
               "Among feeders whose worst constraint is in summer today, the median heat "
               "pump penetration at which it flips to winter.",
               scope="Most feeders in the population are ALREADY winter-binding at zero heat "
                     "pumps (existing resistance heat and furnace fans on a real TMY3 "
                     "winter design day), so the flip is only defined for the rest; both "
                     "counts are in inputs.",
               inputs={"n_feeders": int(len(df)),
                       "already_winter_at_zero": int((df.base_season == "winter").sum()),
                       "summer_binding_at_zero": int(len(summer_first))}),
        Result("2.3", "hp_saturation_predictor",
               {"spearman_vs_design_temp_c": round(float(rho_t), 3),
                "spearman_vs_hdd65": round(float(rho_h), 3)}, "rank correlation", MODELED,
               "How well each station descriptor predicts heat pump saturation across "
               "feeders. Climate zone is an HDD construct; the grid binds on the coldest "
               "hours, so the 99% design temperature is the better screen.",
               scope="Across 300 feeders but only 19 stations, so each correlation rests on "
                     "19 distinct descriptor values."),
        Result("2.3", "hp_saturation_by_zone",
               {int(z): float(v) for z, v in df.groupby("zone").hp_sat.median().items()},
               "% of gas-heated homes", MODELED,
               "Median heat pump saturation penetration by climate zone."),
        Result("2.3", "hp_binding_constraint_mix",
               df.hp_bind.value_counts(normalize=True).round(4).to_dict(),
               "share of feeders", MODELED,
               "Which constraint binds first as heat pumps are added."),
        Result("2.3", "hp_binding_season_share",
               df.hp_season.value_counts(normalize=True).round(4).to_dict(),
               "share of feeders", MODELED,
               "Season in which the heat pump saturation violation occurs."),
    ]
    return out, df


def track_2_4(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    """Breakeven carbon price at which heat pump lifetime cost equals gas."""
    p, e = p or HomeParams(), e or Econ()
    df = _zone_table(p, e)
    r = e.discount_rate
    af = (1 - (1 + r) ** -e.life_years) / r
    rows = []
    for _, row in df.iterrows():
        d_cost = (e.hp_install_usd - e.furnace_ac_replace_usd) - af * row.annual_savings_usd
        d_co2_t = (row.gas_therms * e.gas_kg_co2_per_therm
                   - (row.hp_kwh + row.cool_kwh_new - row.cool_kwh_old)
                   * e.grid_kg_co2_per_kwh) / 1000.0
        be = d_cost / (af * d_co2_t) if d_co2_t > 0 else float("nan")
        rows.append({"station": row.station, "zone": row.zone, "annual_co2_saved_t": d_co2_t,
                     "breakeven_carbon_usd_t": max(be, 0.0) if np.isfinite(be) else be})
    out_df = pd.DataFrame(rows)
    by_zone = out_df.groupby("zone").breakeven_carbon_usd_t.median().round(1)
    out = [
        Result("2.4", "breakeven_carbon_price_by_zone",
               {int(k): (None if not np.isfinite(v) else float(v)) for k, v in by_zone.items()},
               "$/tonne CO2", MODELED,
               "Carbon price at which the heat pump's lifetime cost equals the gas "
               "system's, by zone. Zero means it is already cheaper; null means the heat "
               "pump does not cut emissions at this grid intensity, so no carbon price "
               "closes the gap.",
               scope="Single fixed grid emissions factor; a marginal, time-varying factor "
                     "would move these numbers and is out of scope here.",
               inputs={"grid_kg_co2_per_kwh": e.grid_kg_co2_per_kwh,
                       "gas_kg_co2_per_therm": e.gas_kg_co2_per_therm,
                       "discount_rate": e.discount_rate, "life_years": e.life_years}),
        Result("2.4", "annual_co2_saved_tonnes_by_zone",
               {int(k): float(v) for k, v in
                out_df.groupby("zone").annual_co2_saved_t.median().round(3).items()},
               "tonnes CO2/year", MODELED,
               "Median annual CO2 saved per converted home by zone (negative means the "
               "conversion raises emissions at this grid intensity)."),
    ]
    return out, out_df


def track_2_5(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    """Federal incentive regimes for a gas-heated home, including mid-2026 onward."""
    p, e = p or HomeParams(), e or Econ()
    df = _zone_table(p, e)
    inc = e.hp_install_usd - e.furnace_ac_replace_usd
    regimes = {
        "pre_ira_no_credit": inc,
        "ira_25c_2023_2025": max(inc - min(e.credit_25c_usd, 0.30 * e.hp_install_usd), 0.0),
        "heehr_income_qualified_fuel_switch_until_may_2026": max(inc - e.heehr_rebate_usd,
                                                                  0.0),
        "from_june_2026_gas_to_heat_pump": inc,
    }
    rows = []
    for name, cost in regimes.items():
        pb = df.annual_savings_usd.apply(lambda s: payback_years(cost, s))
        rows.append({"regime": name, "incremental_usd": cost,
                     "median_payback_yr": float(pb.replace(np.inf, np.nan).median()),
                     "share_never_pays_back": float((~np.isfinite(pb)).mean())})
    out_df = pd.DataFrame(rows)
    out = [
        Result("2.5", "payback_by_incentive_regime",
               {r.regime: {"incremental_usd": float(r.incremental_usd),
                           "median_payback_yr": float(r.median_payback_yr),
                           "share_never_pays_back": float(r.share_never_pays_back)}
                for r in out_df.itertuples()},
               "years", MODELED,
               "Median payback across stations under each federal incentive regime for a "
               "gas-heated home. Section 25C was repealed for property placed in service "
               "after 31 Dec 2025 (P.L. 119-21, July 2025), and DOE Program Notice 26-2 "
               "(effective 29 May 2026) ended fuel-switching rebates under the "
               "High-Efficiency Electric Home Rebates program (until then called Home "
               "Electrification and Appliance Rebates): rebates now cover only upgrades "
               "from electric equipment and new construction. A gas-heated household "
               "switching to a heat pump therefore has no federal incentive from mid-2026, "
               "the same position as before the IRA; rebates reserved before the change can "
               "still be paid.",
               scope="Federal only; state and utility incentives are not modeled. The "
                     "rebate still applies to replacing electric resistance heat, the case "
                     "track 2.9 finds pays back fastest without it.",
               inputs={"credit_25c_usd": e.credit_25c_usd,
                       "heehr_rebate_usd": e.heehr_rebate_usd,
                       "source": "DOE Program Notice 26-2, effective 29 May 2026"}),
    ]
    return out, out_df


def track_2_6(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    """The early-replacement penalty, by zone (replication of a Synapse-style comparison)."""
    p, e = p or HomeParams(), e or Econ()
    df = _zone_table(p, e)
    df["penalty_yr"] = df.payback_early_yr - df.payback_failed_yr
    finite = df[np.isfinite(df.penalty_yr)]
    by_zone = finite.groupby("zone").penalty_yr.median().round(2)
    out = [
        Result("2.6", "early_replacement_penalty_by_zone",
               {int(k): float(v) for k, v in by_zone.items()}, "years", MODELED,
               "Extra payback years from replacing working equipment instead of waiting "
               "for it to fail, by zone.",
               scope="Replicates the failed-vs-operational comparison in Synapse Energy's "
                     "'Switch on the Savings' and the payback-threshold framing of "
                     "Gillingham & Palmer (2014); the cross-zone gap is what is added here.",
               inputs={"hp_install_usd": e.hp_install_usd,
                       "furnace_ac_replace_usd": e.furnace_ac_replace_usd}),
        Result("2.6", "early_replacement_penalty_ratio", float(
            (finite.payback_early_yr / finite.payback_failed_yr).median()), "ratio", MODELED,
               "Median ratio of early-replacement payback to failed-equipment payback.",
               scope="This ratio is an IDENTITY, not a finding: with simple payback = "
                     "cost / savings, it equals full install cost divided by incremental "
                     "cost for every station. The zone-varying quantity is the gap in "
                     "years above, which is what 2.6 actually reports.",
               inputs={"identity": "hp_install_usd / (hp_install_usd - furnace_ac_replace_usd)"}),
    ]
    return out, df


def track_2_7() -> tuple[list[Result], pd.DataFrame]:
    """Cross-validate TMY3 degree days against an independent station set."""
    path = DERIVED / "weather_538.csv"
    d = pd.read_csv(path)
    d["mean_normal_f"] = (d.average_min_temp + d.average_max_temp) / 2.0
    hdd = d.groupby("station").apply(
        lambda g: np.maximum(65.0 - g.mean_normal_f, 0).sum(), include_groups=False)
    cdd = d.groupby("station").apply(
        lambda g: np.maximum(g.mean_normal_f - 65.0, 0).sum(), include_groups=False)
    pairs = {"KCLT": "charlotte_douglas", "KPHX": "phoenix_sky", "KHOU": "houston_bush",
             "KPHL": "wilmington_new", "KIND": "lafayette_purdue"}
    stations = load_stations()
    rows = []
    for k, v in pairs.items():
        st = stations[v]
        # match the method: 538 gives daily normals, so compute TMY3 degree days the same
        # way (daily mean of the day's own min and max), not by the hourly method.
        t_f = st.temp_c[: 365 * 24].reshape(365, 24) * 9 / 5 + 32
        daily_mean = (t_f.min(axis=1) + t_f.max(axis=1)) / 2
        tmy_hdd_daily = float(np.maximum(65 - daily_mean, 0).sum())
        tmy_cdd_daily = float(np.maximum(daily_mean - 65, 0).sum())
        rows.append({"fte_station": k, "tmy3_station": v,
                     "fte_hdd65": float(hdd[k]), "tmy3_hdd65_daily": tmy_hdd_daily,
                     "tmy3_hdd65_hourly": st.hdd65_f,
                     "fte_cdd65": float(cdd[k]), "tmy3_cdd65_daily": tmy_cdd_daily,
                     "tmy3_cdd65_hourly": st.cdd65_f,
                     "hdd_ratio": tmy_hdd_daily / float(hdd[k]),
                     "cdd_ratio": tmy_cdd_daily / float(cdd[k]),
                     "method_ratio_hdd": st.hdd65_f / tmy_hdd_daily})
    df = pd.DataFrame(rows)
    out = [
        Result("2.7", "degree_day_cross_check", {r.tmy3_station: {
            "hdd_ratio_tmy3_over_538": round(float(r.hdd_ratio), 3),
            "cdd_ratio_tmy3_over_538": round(float(r.cdd_ratio), 3)} for r in df.itertuples()},
               "ratio", MEASURED,
               "TMY3 degree days divided by degree days computed from an independent "
               "source (538's us-weather-history daily normals) for five co-located or "
               "nearby stations.",
               scope="Two pairs are metro-adjacent rather than the same airport "
                     "(Philadelphia vs Wilmington, Indianapolis vs Lafayette), so some "
                     "disagreement is real geography, not error.",
               inputs={"dataset": "fivethirtyeight/data us-weather-history (CC BY 4.0) "
                                  "and NREL TMY3"}),
        Result("2.7", "degree_day_method_effect",
               {r.tmy3_station: round(float(r.method_ratio_hdd), 3) for r in df.itertuples()},
               "ratio", MEASURED,
               "HDD65 by the hourly method divided by HDD65 by the daily min/max method on "
               "the SAME TMY3 file. In warm climates the method choice moves heating "
               "degree days by more than the disagreement between independent sources does.",
               inputs={"dataset": "NREL TMY3"}),
        Result("2.7", "degree_day_max_abs_deviation",
               float(np.max(np.abs(np.concatenate([df.hdd_ratio - 1, df.cdd_ratio - 1])))),
               "fraction", MEASURED,
               "Largest absolute deviation between the two independent degree-day sources.",
               inputs={"dataset": "fivethirtyeight us-weather-history + NREL TMY3"}),
    ]
    return out, df


def track_2_8() -> tuple[list[Result], pd.DataFrame]:
    """Falsification: is the zone payback ranking stable under the assumptions?"""
    base = _zone_table(HomeParams(), Econ()).set_index("station")
    variants = {
        "leaky_envelope": (HomeParams(envelope_multiplier=1.4), Econ()),
        "tight_envelope": (HomeParams(envelope_multiplier=0.7), Econ()),
        "standard_not_cold_climate_hp": (HomeParams(cap_ratio_5f=0.55), Econ()),
        "undersized_hp": (HomeParams(sizing_factor=0.8), Econ()),
        "cheap_gas": (HomeParams(), Econ(gas_usd_therm=1.00)),
        "expensive_electricity": (HomeParams(), Econ(elec_usd_kwh=0.22)),
        "cheap_electricity": (HomeParams(), Econ(elec_usd_kwh=0.12)),
    }
    rows = []
    for name, (p, e) in variants.items():
        t = _zone_table(p, e).set_index("station")
        both = pd.concat([base.payback_failed_yr.rename("base"),
                          t.payback_failed_yr.rename("var")], axis=1)
        both = both.replace(np.inf, 1e6)
        tau, pval = kendall_tau(both.base, both["var"])
        rows.append({"variant": name, "kendall_tau_vs_base": tau, "p_value": pval,
                     "median_payback_yr": float(t.payback_failed_yr.replace(
                         np.inf, np.nan).median()),
                     "share_never": float((~np.isfinite(t.payback_failed_yr)).mean())})
    df = pd.DataFrame(rows)
    out = [
        Result("2.8", "zone_ranking_stability",
               {r.variant: {"kendall_tau": round(float(r.kendall_tau_vs_base), 3),
                            "median_payback_yr": (None if not np.isfinite(r.median_payback_yr)
                                                  else round(float(r.median_payback_yr), 2)),
                            "share_never_pays_back": round(float(r.share_never), 3)}
                for r in df.itertuples()},
               "Kendall tau / years", MODELED,
               "Rank correlation of station-level payback against the base case under each "
               "assumption change, with the median payback that variant produces.",
               scope="Ranking stability is not level stability: tau near 1 with a very "
                     "different median means the ordering survives and the magnitude does not.",
               inputs={"n_stations": 19}),
    ]
    return out, df


# ASSUMED fuel prices (US residential, roughly 2024) and heating-system efficiencies.
FUELS = {
    "natural_gas": {"price": 1.45, "kwh_per_unit": KWH_PER_THERM, "eff": 0.92, "unit": "therm"},
    "propane": {"price": 2.60, "kwh_per_unit": 26.8, "eff": 0.92, "unit": "gal"},
    "fuel_oil": {"price": 3.70, "kwh_per_unit": 40.6, "eff": 0.85, "unit": "gal"},
    "electric_resistance": {"price": None, "kwh_per_unit": 1.0, "eff": 1.0, "unit": "kWh"},
}


def track_2_9(p=None, e=None) -> tuple[list[Result], pd.DataFrame]:
    """Heat pump payback against each fuel it can displace, by climate zone."""
    p, e = p or HomeParams(), e or Econ()
    inc = e.hp_install_usd - e.furnace_ac_replace_usd
    rows = []
    for key, st in sorted(load_stations().items()):
        a = annual_energy(st, p, e)
        cooling_saving = (a["cool_kwh_old"] - a["cool_kwh_new"]) * e.elec_usd_kwh
        hp_cost = a["hp_kwh"] * e.elec_usd_kwh
        for fuel, f in FUELS.items():
            price = e.elec_usd_kwh if f["price"] is None else f["price"]
            old_cost = a["heat_kwh_thermal"] / (f["kwh_per_unit"] * f["eff"]) * price
            sav = old_cost - hp_cost + cooling_saving
            rows.append({"station": key, "zone": st.zone, "fuel": fuel,
                         "annual_savings_usd": sav, "payback_yr": payback_years(inc, sav)})
    df = pd.DataFrame(rows)
    by = {}
    for fuel in FUELS:
        d = df[df.fuel == fuel]
        by[fuel] = {
            "median_payback_yr_by_zone": {
                int(z): (None if not np.isfinite(v) else round(float(v), 1))
                for z, v in d.groupby("zone").payback_yr.median().items()},
            "share_of_stations_never_paying_back":
                round(float((~np.isfinite(d.payback_yr)).mean()), 3),
            "median_annual_savings_usd": round(float(d.annual_savings_usd.median()), 0),
        }
    out = [Result("2.9", "payback_by_displaced_fuel", by, "years", MODELED,
                  "Simple payback of a heat pump against each heating fuel it can displace, "
                  "by climate zone, with the same incremental cost, home and TMY3 hours as "
                  "track 2.1. null means it never pays back on operating cost at these prices.",
                  scope="Fuel prices are assumed US residential averages and regional prices "
                        "move every number. One incremental cost is used for every fuel for "
                        "comparability; real incremental costs differ by home (an oil boiler "
                        "or a ductless resistance home is not a furnace-plus-AC swap).",
                  inputs={"fuels": {k: dict(v) for k, v in FUELS.items()},
                          "elec_usd_kwh": e.elec_usd_kwh, "incremental_usd": inc})]
    return out, df
