"""Chapter 6 - who pays, and what a rate designer can do about it.

This is the chapter with no located competing literature, and also the chapter with the
weakest data, which is an uncomfortable pair. The mechanism study (6.1) is MODELED on the
IEEE 118-bus test system because no public dataset of large-load interconnection costs
exists; the empirical version of H2 is BLOCKED and says so rather than being dressed up.

H2 (6.1): a large load and a generator of the same MW at the same bus are not allocated
the same network upgrade cost, because their counterparties differ. Pre-registered in
PREREGISTRATION.md before the test was run.

6.3 is the closing falsification of the whole program: chapter 4's H1 spillover was
measured with an idealized central valley fill. Here it is re-tested with the flexibility
implemented as something a utility can actually file: a TOU rate with a randomized start.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .provenance import BLOCKED, MODELED, Result
from .shared import costalloc as ca
from .shared.evsessions import EVParams
from .shared.feeder_state import FeederState, attach_ev, attach_hp, feeder_base_kw
from .shared.feeders import load_population
from .shared.loads import HomeParams
from .shared.saturation_metric import saturation
from .shared.stats import panel_cost_regression, wilcoxon_paired
from .shared.tariffs import simple_tou, staggered_tou
from .shared.weather import load_stations


def _region_of(bus: int, n_bus: int) -> str:
    return f"area_{bus * 3 // n_bus}"


def track_6_1(n_draws: int = 400, seed: int = 7, mw_choices=(20, 50, 100, 200, 400)
              ) -> tuple[list[Result], pd.DataFrame]:
    """H2: same bus, same MW, load versus generation."""
    grid = ca.build_118()
    rng = np.random.default_rng(seed)
    n_bus = grid.ptdf.shape[1]
    rows = []
    for _ in range(n_draws):
        bus = int(rng.integers(0, n_bus))
        mw = float(rng.choice(mw_choices))
        for kind in ("gen", "load"):
            r = ca.Request(bus=bus, mw=mw, kind=kind)
            alloc = ca.allocate(grid, [r])
            rows.append({"bus": bus, "mw": mw, "kind": kind, "is_load": kind == "load",
                         "cost_usd": float(alloc["allocated_usd"][0]),
                         "cost_per_mw": float(alloc["cost_per_mw"][0]),
                         "n_upgrades": alloc["n_upgrades"],
                         "region": _region_of(bus, n_bus)})
    df = pd.DataFrame(rows)
    paired = df.pivot_table(index=["bus", "mw"], columns="kind", values="cost_per_mw")
    paired = paired.dropna()
    test = wilcoxon_paired(paired["load"].values, paired["gen"].values)
    priced = df[df.cost_per_mw > 0]
    fit = panel_cost_regression(priced, y="cost_per_mw", key="is_load", size="mw",
                                group="region", cluster="bus")
    out = [
        Result("6.1", "h2_load_vs_generation_cost_per_mw", test.to_dict(), "$/MW", MODELED,
               "H2 test: paired difference in allocated network upgrade cost per MW "
               "between a load and a generator of the same size at the same bus. Positive "
               "means the load is allocated more.",
               scope="IEEE 118-bus test system with ASSUMED branch ratings and upgrade unit "
                     "costs; the mechanism is real tariff practice, the network and the "
                     "prices are not any real system's.",
               inputs={"n_bus_mw_pairs": int(len(paired)), "n_draws": n_draws,
                       "rating_rule": grid.meta}),
        Result("6.1", "h2_panel_regression", fit.to_dict(), "log points", MODELED,
               "Coefficient on the load indicator in log(cost per MW) ~ load + log(MW) + "
               "area fixed effects, clustered by bus, reported with its confidence "
               "interval as pre-registered.",
               scope="Restricted to draws that trigger any upgrade at all; the zero-cost "
                     "draws are reported separately below.",
               inputs={"n_priced_draws": int(len(priced))}),
        Result("6.1", "share_of_draws_triggering_upgrades",
               {k: float(v) for k, v in
                (df.assign(any_up=df.n_upgrades > 0).groupby("kind").any_up.mean()).items()},
               "share of draws", MODELED,
               "Share of sited requests that trigger any network upgrade at all, by type. "
               "The asymmetry starts here, before any cost is allocated."),
        Result("6.1", "h2_empirical_version", None, "", BLOCKED,
               "The same comparison on real allocated interconnection costs.",
               blocker="LBNL's interconnection cost data files are on emp.lbl.gov (403 from "
                       "this environment) and contain generation only; no public dataset of "
                       "allocated large-load interconnection costs exists at all. Unblocking "
                       "needs an RTO's large-load study cost postings."),
    ]
    return out, df


def track_6_2(limit=None, ev_pen: float = 30.0) -> tuple[list[Result], pd.DataFrame]:
    """Staggered TOU: the same price signal, de-synchronized."""
    specs, _ = load_population(limit)
    stations = load_stations()
    starts = (21, 22, 23, 0)
    rows = []
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_hp(st)
        base = feeder_base_kw(st)
        mask = st.lay.rank_ev < ev_pen / 100.0

        attach_ev(st, "unmanaged", EVParams())
        un_peak = float((base + (st.ev_home_kw * mask[:, None]).sum(axis=0)).max())
        un_sat = saturation(st, "ev").penetration

        attach_ev(st, "tou_timer", EVParams(tou_start_h=21.0))
        single = st.ev_home_kw.copy()
        single_peak = float((base + (single * mask[:, None]).sum(axis=0)).max())
        single_sat = saturation(st, "ev").penetration

        # staggered: each home is assigned to one of four groups with different boundaries
        rng = np.random.default_rng(spec.seed + 1)
        group = rng.integers(0, len(starts), len(st.lay.homes))
        stag = np.zeros_like(single)
        for g, s in enumerate(starts):
            attach_ev(st, "tou_timer", EVParams(tou_start_h=float(s)))
            sel = group == g
            stag[sel] = st.ev_home_kw[sel]
        st.ev_home_kw = stag
        stag_peak = float((base + (stag * mask[:, None]).sum(axis=0)).max())
        stag_sat = saturation(st, "ev").penetration

        rows.append({"fid": spec.fid, "unmanaged_peak": un_peak, "single_peak": single_peak,
                     "staggered_peak": stag_peak, "unmanaged_sat": un_sat,
                     "single_sat": single_sat, "staggered_sat": stag_sat})
    df = pd.DataFrame(rows)
    test = wilcoxon_paired(df.staggered_sat.values, df.single_sat.values)
    out = [
        Result("6.2", "staggered_vs_single_boundary_tou",
               {"median_peak_ratio_single_over_unmanaged":
                    float((df.single_peak / df.unmanaged_peak).median()),
                "median_peak_ratio_staggered_over_unmanaged":
                    float((df.staggered_peak / df.unmanaged_peak).median()),
                "median_saturation_single_pct": float(df.single_sat.median()),
                "median_saturation_staggered_pct": float(df.staggered_sat.median()),
                "median_saturation_unmanaged_pct": float(df.unmanaged_sat.median())},
               "ratio / % penetration", MODELED,
               "Feeder peak and EV saturation penetration under a single off-peak "
               "boundary, under four staggered boundaries carrying the same prices, and "
               "under no signal at all.",
               scope=f"{ev_pen:.0f}% EV penetration for the peak comparison; full responder "
                     "share, which is the case that makes a single boundary worst.",
               inputs={"boundaries": list(starts), "n_feeders": int(len(df))}),
        Result("6.2", "staggering_capacity_gain", test.to_dict(),
               "percentage points of EV penetration", MODELED,
               "Paired gain in EV hosting capacity from staggering the boundary, same "
               "feeders, same prices, same responder share.",
               scope="A rate-design change with no hardware, no communications and no "
                     "customer enrolment."),
    ]
    return out, df


def track_6_3(limit=None, ev_pen: float = 20.0) -> tuple[list[Result], pd.DataFrame]:
    """Closing falsification: does H1 survive if flexibility is a price, not a controller?"""
    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        st_un = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_hp(st_un)
        attach_ev(st_un, "unmanaged", EVParams())
        hp_un = saturation(st_un, "hp", background={"ev_pen": ev_pen})

        st_px = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_hp(st_px)
        attach_ev(st_px, "tou_random", EVParams(responder_share=0.6))
        hp_px = saturation(st_px, "hp", background={"ev_pen": ev_pen})
        rows.append({"fid": spec.fid, "hp_unmanaged": hp_un.penetration,
                     "hp_price_signal": hp_px.penetration})
    df = pd.DataFrame(rows)
    test = wilcoxon_paired(df.hp_price_signal.values, df.hp_unmanaged.values)
    out = [
        Result("6.3", "h1_under_price_based_flexibility", test.to_dict(),
               "percentage points of heat pump penetration", MODELED,
               "H1 re-tested with EV flexibility implemented as a TOU rate with a "
               "randomized start and 60% driver response, instead of a central valley "
               "fill. This is the version a utility can file.",
               scope="Same feeders, same estimator and same alpha as 4.3. If the spillover "
                     "only exists under the idealized controller, that is the finding.",
               inputs={"ev_penetration_pct": ev_pen, "responder_share": 0.6,
                       "n_feeders": int(len(df))}),
    ]
    return out, df
