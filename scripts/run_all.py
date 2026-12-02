#!/usr/bin/env python3
"""Run SaturationPoint end to end.

    python scripts/run_all.py population       # rebuild the shared feeder population
    python scripts/run_all.py ch1              # one chapter
    python scripts/run_all.py all              # everything, writes results/ and figures/
    python scripts/run_all.py all --limit 40   # same on a 40-feeder subset (fast)

Results land in results/<chapter>.json keyed by result name, each record carrying its own
provenance. Figures land in figures/. tools/check_claims.py reads results/ and fails the
build if the prose in README.md or FINDINGS.md has drifted from them.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402

from saturationpoint.paths import DERIVED, RESULTS  # noqa: E402
from saturationpoint.provenance import dump  # noqa: E402


def build_population(n_per_mode: int = 150, seed: int = 20260917) -> None:
    from collections import Counter

    from saturationpoint.shared.feeders import build_population as build, save_population
    from saturationpoint.shared.weather import load_stations

    t0 = time.time()
    specs, meta = build(n_per_mode, seed=seed)
    stations = load_stations()
    meta["zone_counts"] = {int(k): int(v) for k, v in
                           Counter(stations[s.station_key].zone for s in specs).items()}
    meta["station_counts"] = dict(Counter(s.station_key for s in specs))
    meta["build_seconds"] = round(time.time() - t0, 2)
    save_population(specs, meta)
    print(f"population: {len(specs)} feeders in {meta['build_seconds']}s, "
          f"acceptance {meta['acceptance_rate']}")


FIGURE_FAILURES: list[str] = []


def _environment() -> dict:
    """Interpreter and library versions behind this run (requirements-results.txt pins the
    ones behind the committed results)."""
    import importlib.metadata as md
    import platform

    env = {"python": platform.python_version()}
    for pkg in ("numpy", "scipy", "pandas", "matplotlib", "statsmodels", "pandapower",
                "opendssdirect.py", "dss-python"):
        try:
            env[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            env[pkg] = None
    return env


def _fig(fn, *a, **kw):
    """Draw a figure without losing the chapter's results if drawing fails. A failure is
    still fatal at the end of the run: the committed copy of that figure would be stale."""
    try:
        return fn(*a, **kw)
    except Exception as exc:                                  # pragma: no cover
        FIGURE_FAILURES.append(f"{getattr(fn, '__name__', fn)}: {exc}")
        print(f"  figure FAILED: {exc}")
        return None


def run_ch1(limit=None):
    from saturationpoint import ch1_ev as c1
    from saturationpoint.shared import figures as F

    out = []
    r, df = c1.track_1_1(limit)
    out += r
    _fig(F.ecdf, {s: df[f"{s}_sat"] for s in ("unmanaged", "tou_timer", "tou_random",
                                              "managed")},
         "EV saturation penetration by charging strategy", "% of households with an EV",
         "ch1_saturation_ecdf")
    r, df2 = c1.track_1_2(limit)
    out += r
    r, _ = c1.track_1_3()
    out += r
    r, _ = c1.track_1_4()
    out += r
    r, _ = c1.track_1_5()
    out += r
    r, df3 = c1.track_1_6(limit)
    out += r
    _fig(F.bars, [c for c in df3.columns if c != "fid"],
         [float(df3[c].median()) for c in df3.columns if c != "fid"],
         "EV saturation by home charger mix", "% of households", "ch1_charger_mix", rotate=25)
    out += run_1_7()
    r, df4 = c1.track_1_8(limit)
    out += r
    r, _ = c1.track_1_9(limit)
    out += r
    _fig(F.bars, [c for c in df4.columns if c != "fid"],
         [float(df4[c].median()) for c in df4.columns if c != "fid"],
         "TOU-timer peak / unmanaged peak under heterogeneity", "ratio",
         "ch1_rebound_falsification", rotate=25)
    return out


def run_1_7():
    """Track 1.7: hourly model against an independent 1-minute simulator."""
    from saturationpoint.provenance import MODELED, Result
    from saturationpoint.shared.evsessions import EVParams, load_acn_stats, sample_fleet
    from saturationpoint.xval.ev_des import hourly_from_minutes, sharpening, simulate_day

    p = EVParams()
    rng = np.random.default_rng(11)
    fleet = sample_fleet(600, rng, p, stats=load_acn_stats())
    plugged = fleet.plugged[:, 1]
    arr = fleet.arrival_h[plugged, 1]
    en = fleet.energy_kwh[plugged, 1]
    pw = fleet.power_kw[plugged]
    res = {}
    for strat in ("unmanaged", "tou_timer", "tou_random"):
        m = simulate_day(arr, en, pw, strat, tou_start_h=p.tou_start_h, spread_h=p.spread_h,
                         seed=3)
        h = hourly_from_minutes(m)
        res[strat] = {"minute_peak_kw": float(m.max()), "hourly_peak_kw": float(h.max()),
                      "sharpening": round(sharpening(m), 4),
                      "energy_kwh": float(m.sum() / 60.0)}
    energy_err = abs(res["unmanaged"]["energy_kwh"] - float(en.sum())) / float(en.sum())
    return [
        Result("1.7", "intra_hour_sharpening", res, "kW and ratio", MODELED,
               "Peak of a 1-minute discrete-event charging simulation divided by the peak "
               "of its own hourly average, for the same vehicles under each strategy.",
               scope="This is how much chapter 1 understates a synchronized charging peak "
                     "by working hourly. It is a correction factor on the peak, not on the "
                     "saturation penetration, which is set by the hourly thermal limit.",
               inputs={"n_vehicles": int(plugged.sum()),
                       "energy_conservation_error": round(float(energy_err), 6)}),
    ]


def run_ch2(limit=None):
    from saturationpoint import ch2_hp as c2
    from saturationpoint.shared import figures as F

    out = []
    r, df = c2.track_2_1()
    out += r
    _fig(F.bars, df.sort_values("hdd65").station,
         df.sort_values("hdd65").payback_failed_yr.clip(upper=100),
         "Heat pump payback by station (clipped at 100 years)", "years",
         "ch2_payback_by_station", rotate=60)
    r, _ = c2.track_2_2()
    out += r
    r, df3 = c2.track_2_3(limit)
    out += r
    _fig(F.box_by_group, df3, "hp_sat", "zone",
         "Heat pump saturation penetration by climate zone", "% of gas-heated homes",
         "ch2_hp_saturation_by_zone")
    for fn in (c2.track_2_4, c2.track_2_5, c2.track_2_6, c2.track_2_7, c2.track_2_8,
               c2.track_2_9):
        r, _ = fn()
        out += r
    return out


def run_ch3(limit=None):
    from saturationpoint import ch3_dc as c3
    from saturationpoint.shared import figures as F

    out = []
    for fn in (c3.track_3_1, c3.track_3_2, c3.track_3_3):
        r, _ = fn()
        out += r
    r, df = c3.track_3_4(limit)
    out += r
    cols = [c for c in df.columns if c.startswith("hours_f")]
    _fig(F.bars, [c.replace("hours_", "") for c in cols], [float(df[c].median()) for c in cols],
         "Curtailment hours per design day by curtailable fraction", "hours/day",
         "ch3_flexibility")
    r, df2 = c3.track_3_5(limit)
    out += r
    _fig(F.ecdf, {"firm point load": df2.dc_max_mw},
         "Largest firm point load a feeder can host", "MW", "ch3_dc_hosting_ecdf")
    for fn in (c3.track_3_6, c3.track_3_7, c3.track_3_8):
        r, _ = fn()
        out += r
    return out


def run_ch4(limit=None):
    from saturationpoint import ch4_combined as c4
    from saturationpoint.shared import figures as F

    out = []
    r, df = c4.track_4_1(limit)
    out += r
    _fig(F.paired_scatter, df.ev_alone, df.hp_alone,
         "Which load saturates the feeder first", "EV saturation (%)",
         "heat pump saturation (%)", "ch4_ev_vs_hp")
    r, df2 = c4.track_4_2(limit)
    out += r
    r, df3 = c4.track_4_3(limit)
    out += r
    _fig(F.paired_scatter, df3.hp_unmanaged, df3.hp_managed,
         "H1: heat pump capacity, unmanaged vs managed EV charging",
         "unmanaged (%)", "managed (%)", "ch4_h1_paired")
    r, _ = c4.track_4_4(limit)
    out += r
    r, df5 = c4.track_4_5(limit)
    out += r
    out += run_4_6(limit)
    r, _ = c4.track_4_7(limit)
    out += r
    r, df8 = c4.track_4_8(limit)
    out += r
    _fig(c4.figure_4_8, df8)
    return out


def run_4_6(limit=None):
    """Track 4.6: independent recomputation of a stacked scenario."""
    from saturationpoint.provenance import MODELED, Result
    from saturationpoint.shared.feeder_state import evaluate
    from saturationpoint.shared.feeders import load_population
    from saturationpoint.shared.weather import load_stations
    from saturationpoint.ch4_combined import build_state
    from saturationpoint.xval.stacking_xval import recompute

    specs, _ = load_population(limit)
    stations = load_stations()
    n = min(25, len(specs))
    worst = 0.0
    for spec in specs[:n]:
        st = build_state(spec, stations)
        a = recompute(st, 20.0, 20.0, 0.5)
        b = evaluate(st, ev_pen=20.0, hp_pen=20.0, dc_mw=0.5)
        for k, v in (("u_line", b.u_line), ("u_xfmr", b.u_xfmr), ("u_volt", b.u_volt)):
            worst = max(worst, abs(a[k] - v))
    return [
        Result("4.6", "stacking_cross_validation_max_abs_diff", float(worst),
               "utilization units", MODELED,
               "Largest absolute disagreement in any constraint utilization between the "
               "vectorized evaluator used by every chapter and an independently written "
               "per-hour recomputation of the same stacked scenario. The first version of "
               "this check reported a relative difference and blew up on feeders whose "
               "voltage utilization is negative (service voltage above 1.0 pu); the "
               "independent script had also clamped it at zero. Both were fixed.",
               scope="Checks the implementation, not the model: both use the same physics "
                     "and the same assumptions, so agreement rules out coding error only.",
               inputs={"n_feeders_checked": n, "scenario": "20% EV, 20% HP, 0.5 MW point load"}),
    ]


def run_ch5(limit=None):
    from saturationpoint import ch5_flex as c5
    from saturationpoint.shared import figures as F

    out = []
    pre = c5.track_5_1(limit)       # the expensive part: computed once, reused by 5.2-5.5
    r, df = pre
    out += r
    names = ["tou_randomized_start", "managed_charging", "hp_preheat"]
    _fig(F.bars, names, [float((df[f"{n}_firm_kw"] - df["none_firm_kw"]).median())
                         for n in names],
         "Firm headroom released per feeder", "kW", "ch5_firm_gain", rotate=20)
    r, _ = c5.track_5_2(limit, precomputed=pre)
    out += r
    r, _ = c5.track_5_4(limit, precomputed=pre)
    out += r
    r, _ = c5.track_5_5(limit, precomputed=pre)
    out += r
    r, df6 = c5.track_5_6(limit)
    out += r
    a = c5.load_realisation()["anchors"]
    shares = sorted(float(c.split("@")[1]) for c in df6.columns
                    if c.startswith("managed_charging@"))
    _fig(F.curves, shares,
         {"managed charging": [float((df6[f"managed_charging@{s}"]
                                      - df6.none_firm_kw).mean()) for s in shares],
          "randomized start": [float((df6[f"tou_randomized_start@{s}"]
                                      - df6.none_firm_kw).mean()) for s in shares]},
         "Firm headroom released when only some enrolled EVs respond",
         "share of enrolled vehicles that respond", "kW per feeder (mean)",
         "ch5_delivered_flexibility", band=(a["low"], a["high"]),
         band_label="measured residential DR realisation")
    return out


def run_ch6(limit=None):
    from saturationpoint import ch6_policy as c6
    from saturationpoint.shared import figures as F

    out = []
    r, df = c6.track_6_1()
    out += r
    r6b, _ = c6.track_6_1b()
    out += r6b
    piv = df.pivot_table(index=["bus", "mw"], columns="kind", values="cost_per_mw").dropna()
    _fig(F.paired_scatter, piv["gen"] / 1e3, piv["load"] / 1e3,
         "H2: allocated upgrade cost per MW, same bus", "generation ($k/MW)",
         "load ($k/MW)", "ch6_h2_paired")
    r, df2 = c6.track_6_2(limit)
    out += r
    _fig(F.ecdf, {"unmanaged": df2.unmanaged_sat, "single boundary": df2.single_sat,
                  "staggered boundaries": df2.staggered_sat},
         "EV saturation under TOU designs", "% of households", "ch6_staggered_tou")
    r, _ = c6.track_6_3(limit)
    out += r
    return out


def run_robustness(limit=None):
    """Adversarial re-run of the README headlines across analyst choices (FALSIFICATION.md)."""
    import pandas as pd

    from saturationpoint import robustness as rb

    n = limit or 100
    frames, summaries = [], {}
    for name in rb.VARIANTS:
        t0 = time.time()
        df = rb.run_variant(name, n)
        frames.append(df)
        summaries[name] = rb.summarize(df)
        print(f"  robustness {name}: {time.time() - t0:.0f}s {summaries[name]}", flush=True)
    pd.concat(frames).to_csv(RESULTS / "robustness_feeders.csv", index=False)
    return rb.results_from(summaries)


def run_thermal(limit=None):
    """Track R.2: transformer saturation under IEEE C57.91 thermal limits."""
    from saturationpoint import thermal_check as tc

    r, df = tc.track_r2(limit)
    _fig(tc.figure_r2, df)
    return r


def run_validation(limit=None):
    """Track V.1: the population against published feeder benchmarks."""
    from saturationpoint import validation

    r, _ = validation.track_v1(limit)
    return r


def run_realfeeders(limit=None, feeders=None):
    """Track V.2: the saturation metric on public OpenDSS feeder models (needs the fetch)."""
    from saturationpoint.xval import real_feeders

    return real_feeders.track_v2(root=feeders, limit=limit)


def run_smartds(limit=None):
    """Track V.3: the saturation metric on an NREL SMART-DS feeder (needs --smartds fetch)."""
    from saturationpoint.xval import smartds

    return smartds.track_v3(limit=limit)


CHAPTERS = {"ch1": run_ch1, "ch2": run_ch2, "ch3": run_ch3, "ch4": run_ch4,
            "ch5": run_ch5, "ch6": run_ch6, "thermal": run_thermal,
            "validation": run_validation,
            "robustness": run_robustness, "realfeeders": run_realfeeders,
            "smartds": run_smartds}
# `all` never runs these three: robustness is slow, and realfeeders and smartds need
# fetched feeder models, so a machine without them cannot overwrite the committed results.
NOT_IN_ALL = ("robustness", "realfeeders", "smartds")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["population", "all", *CHAPTERS])
    ap.add_argument("--limit", type=int, default=None,
                    help="run on a subset of the feeder population")
    ap.add_argument("--feeders", default=None,
                    help="realfeeders: path to the fetched electricdss-tst checkout "
                         "(default data/raw/electricdss-tst)")
    args = ap.parse_args()

    if args.what == "population":
        build_population()
        return 0
    if not (DERIVED / "population.json").exists():
        build_population()

    targets = ({k: v for k, v in CHAPTERS.items() if k not in NOT_IN_ALL}
               if args.what == "all" else {args.what: CHAPTERS[args.what]})
    for name, fn in targets.items():
        t0 = time.time()
        results = (fn(args.limit, feeders=args.feeders) if name == "realfeeders"
                   else fn(args.limit))
        dump(results, RESULTS / f"{name}.json")
        blocked = sum(1 for r in results if r.provenance == "blocked")
        print(f"{name}: {len(results)} results ({blocked} blocked) "
              f"in {time.time() - t0:.1f}s -> results/{name}.json")
    # one entry per results file, so the metadata says when and with what versions each
    # committed file was produced (a later partial run no longer erases the others)
    meta_path = RESULTS / "run_meta.json"
    meta = {}
    if meta_path.exists():
        with open(meta_path) as fh:
            meta = json.load(fh)
    if "targets" not in meta:
        meta = {"targets": {}}
    stamp = {"limit": args.limit, "invoked_as": args.what,
             "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "environment": _environment()}
    for name in targets:
        meta["targets"][name] = stamp
    meta["targets"] = dict(sorted(meta["targets"].items()))
    with open(meta_path, "w") as fh:
        json.dump(meta, fh, indent=1)
    if FIGURE_FAILURES:
        print(f"{len(FIGURE_FAILURES)} figure(s) failed to render; the committed copies "
              f"are stale until this is fixed:")
        for f in FIGURE_FAILURES:
            print("  " + f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
