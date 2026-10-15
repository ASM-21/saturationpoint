"""Track R.2: service-transformer saturation under IEEE C57.91 thermal limits.

The analyst choice that moves claim 1 most is the transformer loading limit: nameplate
gives 22.5% EV saturation on the median feeder, 120% of nameplate gives 52.9%, and claim 1
calls the 120% case a sensitivity bound because C57.91 does not limit loading as a
percentage. It limits winding hottest-spot temperature and the insulation aging that
temperature causes, which depend on how long a load lasts and how hot the air is. This
track replaces the percentage with that physics (`shared/thermal.py`) on the same feeders
and design days, for the two loads claim 1 is about and for the TOU timer of claim 2:
  * EV adoption, unmanaged and single-boundary TOU timer;
  * heat pump conversion of gas-heated homes, no EVs;
under four transformer criteria: nameplate (the headline), 120% of nameplate (the old
sensitivity bound), C57.91 normal life expectancy and the C57.91 gassing limit. Lines and
voltage are tested exactly as everywhere else. A parameter sweep over the oil time
constant and the loss ratio runs the normal-life criterion again.

Added in v1.2.0, after the results; reported as a falsification of claim 1's level, not
as a new headline.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from .provenance import MODELED, Result
from .shared.evsessions import EVParams
from .shared.feeder_state import FeederState, attach_ev, attach_hp, evaluate
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import saturation
from .shared.thermal import GASSING, NORMAL_LIFE, ThermalParams
from .shared.weather import load_stations

CRITERIA = {"nameplate": None, "pct120": None, "normal_life": NORMAL_LIFE,
            "gassing": GASSING}
SENSITIVITY = {"tau_2h": {"tau_to_h": 2.0}, "tau_4h": {"tau_to_h": 4.0},
               "r_loss_2": {"r_loss": 2.0}, "r_loss_9": {"r_loss": 9.0}}
PARAM_SOURCES = {
    "model": "IEEE C57.91-2011 Clause 7 exponential equations; aging acceleration "
             "exp(15000/383 - 15000/(TH + 273)), 110 C reference",
    "rated_rises_c": "top oil 55, hottest spot over top oil 25: the 80 C hottest-spot "
                     "rise of the 65 C average-rise convention (ASSUMED)",
    "exponents": "n = m = 0.8 (IEC 60076-7 ONAN distribution transformers: x 0.8, y 1.6, "
                 "as tabulated in Electricity North West, ENWL002 thermal monitoring "
                 "report, Table 2-1)",
    "oil_time_constant_h": "3 (IEC 60076-7: 180 min, same source)",
    "loss_ratio": "R = 5 (ASSUMED; swept 2 to 9)",
    "normal_life": "daily F_EQA <= 1 and hottest spot <= 120 C",
    "gassing": "hottest spot <= 140 C (C57.91 clause 8.2.1), no daily aging limit",
    "ambient": "the station's hourly TMY3 dry-bulb temperature on each design day",
}


def _with(st: FeederState, crit: str, params: ThermalParams | None = None) -> FeederState:
    st.xfmr_limit = 1.2 if crit == "pct120" else 1.0
    c = CRITERIA[crit]
    if c is not None and params is not None:
        c = replace(c, params=params)
    st.thermal = c
    return st


def _point(st, load: str, x: float) -> dict:
    """Peak transformer loading and its season at the last feasible level."""
    e = evaluate(st, **({"ev_pen": x} if load == "ev" else {"hp_pen": x}))
    return {"k": e.detail["xfmr_k_max"], "k_season": e.detail["xfmr_k_max_season"]}


def _share(df, col, crit, field, value):
    live = ~df[f"{col}_{crit}_cens"]
    return round(float((df.loc[live, f"{col}_{crit}_{field}"] == value).mean()), 4) \
        if live.any() else None


def track_r2(limit=None) -> tuple[list[Result], pd.DataFrame]:
    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        station = stations[spec.station_key]
        row = {"fid": spec.fid, "zone": station.zone, "station": spec.station_key}
        ev = {}
        for strat in ("unmanaged", "tou_timer"):
            st = FeederState.build(spec, station, HomeParams())
            attach_ev(st, strat, EVParams())
            ev[strat] = st
        hp = FeederState.build(spec, station, HomeParams())
        attach_hp(hp)
        for crit in CRITERIA:
            for strat, st in ev.items():
                s = saturation(_with(st, crit), "ev")
                row[f"ev_{strat}_{crit}"] = s.penetration
                row[f"ev_{strat}_{crit}_bind"] = s.binding
                row[f"ev_{strat}_{crit}_season"] = s.binding_season
                row[f"ev_{strat}_{crit}_cens"] = bool(s.censored)
                if strat == "unmanaged":
                    pt = _point(st, "ev", s.penetration)
                    row[f"ev_unmanaged_{crit}_k"] = pt["k"]
                    row[f"ev_unmanaged_{crit}_k_season"] = pt["k_season"]
            s = saturation(_with(hp, crit), "hp")
            row[f"hp_{crit}"] = s.penetration
            row[f"hp_{crit}_bind"] = s.binding
            row[f"hp_{crit}_season"] = s.binding_season
            row[f"hp_{crit}_cens"] = bool(s.censored)
            pt = _point(hp, "hp", s.penetration)
            row[f"hp_{crit}_k"] = pt["k"]
            row[f"hp_{crit}_k_season"] = pt["k_season"]
        for name, kw in SENSITIVITY.items():
            params = replace(ThermalParams(), **kw)
            row[f"ev_unmanaged_sens_{name}"] = saturation(
                _with(ev["unmanaged"], "normal_life", params), "ev").penetration
            row[f"hp_sens_{name}"] = saturation(_with(hp, "normal_life", params),
                                                "hp").penetration
        rows.append(row)
    df = pd.DataFrame(rows)

    def med(col):
        return float(df[col].median())

    by_crit = {}
    for crit in CRITERIA:
        by_crit[crit] = {
            "ev_unmanaged_median": med(f"ev_unmanaged_{crit}"),
            "ev_tou_timer_median": med(f"ev_tou_timer_{crit}"),
            "hp_median": med(f"hp_{crit}"),
            # shares among feeders that reach a limit below 100% (censored ones have no
            # binding element); the censored share is reported beside them
            "ev_unmanaged_no_limit_by_100pct_share": round(float(
                df[f"ev_unmanaged_{crit}_cens"].mean()), 4),
            "hp_no_limit_by_100pct_share": round(float(df[f"hp_{crit}_cens"].mean()), 4),
            "ev_unmanaged_winter_binding_share": _share(df, "ev_unmanaged", crit, "season",
                                                        "winter"),
            "hp_winter_binding_share": _share(df, "hp", crit, "season", "winter"),
            "ev_unmanaged_transformer_binding_share": _share(df, "ev_unmanaged", crit, "bind",
                                                             "xfmr_thermal"),
            "hp_transformer_binding_share": _share(df, "hp", crit, "bind", "xfmr_thermal"),
            "timer_below_unmanaged_share": round(float(
                (df[f"ev_tou_timer_{crit}"] < df[f"ev_unmanaged_{crit}"]).mean()), 4),
        }
        # how far above nameplate each criterion lets a transformer go before it binds:
        # peak loading at saturation, only on feeders where a transformer is what binds
        for col in ("ev_unmanaged", "hp"):
            xf = (df[f"{col}_{crit}_bind"] == "xfmr_thermal") & ~df[f"{col}_{crit}_cens"]
            by_crit[crit][f"{col}_transformer_peak_loading_when_binding"] = {
                season: (float(df.loc[xf & (df[f"{col}_{crit}_season"] == season),
                                      f"{col}_{crit}_k"].median())
                         if (xf & (df[f"{col}_{crit}_season"] == season)).any() else None)
                for season in ("winter", "summer")}
    sens = {name: {"ev_unmanaged_median": med(f"ev_unmanaged_sens_{name}"),
                   "hp_median": med(f"hp_sens_{name}")} for name in SENSITIVITY}
    sens["base"] = {"ev_unmanaged_median": by_crit["normal_life"]["ev_unmanaged_median"],
                    "hp_median": by_crit["normal_life"]["hp_median"]}
    lo = min(v["ev_unmanaged_median"] for v in sens.values())
    hi = max(v["ev_unmanaged_median"] for v in sens.values())
    hlo = min(v["hp_median"] for v in sens.values())
    hhi = max(v["hp_median"] for v in sens.values())
    out = [
        Result("R.2", "saturation_under_thermal_limits", by_crit,
               "% of households (EV) / % of gas-heated homes (heat pumps)", MODELED,
               "Median saturation on the 300-feeder population with the service-"
               "transformer test set four ways: nameplate, 120% of nameplate, the IEEE "
               "C57.91 normal-life criterion and the C57.91 gassing limit, each with lines "
               "and voltage tested as everywhere else; with the season and element that "
               "bind, the peak transformer loading each criterion allows at saturation, "
               "and how often the single-boundary TOU timer saturates below unmanaged "
               "charging under each.",
               scope="One thermal parameter set for every transformer, hourly load and "
                     "hourly ambient, each design day repeated to its daily steady state. "
                     "No transformer is assumed pre-aged, and real units differ from the "
                     "assumed rises and time constant.",
               inputs={"n_feeders": int(len(df)), **PARAM_SOURCES}),
        Result("R.2", "thermal_parameter_sensitivity",
               {"runs": sens, "ev_unmanaged_median_range": [lo, hi],
                "hp_median_range": [hlo, hhi]},
               "% of households / % of gas-heated homes", MODELED,
               "The normal-life criterion re-run with the oil time constant at 2 h and 4 h "
               "and the loss ratio at 2 and 9.",
               inputs={"variants": SENSITIVITY}),
    ]
    return out, df


def figure_r2(df: pd.DataFrame) -> str:
    from .shared.figures import plt, save

    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.3), sharey=True)
    labels = {"nameplate": "nameplate (headline)", "pct120": "120% of nameplate",
              "normal_life": "C57.91 normal life", "gassing": "C57.91 gassing limit"}
    styles = {"nameplate": ("0.2", "-"), "pct120": ("0.55", "--"),
              "normal_life": ("C0", "-"), "gassing": ("C3", "-")}
    for ax, (col, title) in zip(axes, (("ev_unmanaged", "EV adoption, unmanaged"),
                                       ("hp", "Heat pump conversion"))):
        for crit, lab in labels.items():
            v = np.sort(df[f"{col}_{crit}"].to_numpy(dtype=float))
            c, ls = styles[crit]
            ax.step(v, np.arange(1, len(v) + 1) / len(v), where="post", color=c, ls=ls,
                    label=lab)
        ax.set_xlim(0, 100)
        ax.set_title(title, fontsize=9)
        ax.set_xlabel("saturation (%)")
    axes[0].set_ylabel("cumulative share of feeders")
    axes[1].legend(fontsize=7, loc="lower right")
    fig.suptitle("Transformer limit as a percentage vs as C57.91 temperature and aging",
                 fontsize=9.5)
    fig.text(0.5, 0.005, "Feeders that reach no limit by 100% adoption are drawn at 100%, "
             "hence the final step. Heat pumps: % of gas-heated homes converted.",
             ha="center", va="bottom", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return save(fig, "r2_thermal_limits")
