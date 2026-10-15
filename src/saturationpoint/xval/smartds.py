"""Track V.3: the saturation metric on an NREL SMART-DS feeder.

Since v1.1.0 FINDINGS.md has named this as the falsification test for claim 13: the claim
(the synthetic population's saturation levels do not carry over to real circuits) is
falsified, in the direction of making the synthetic levels usable, if the metric run on
SMART-DS feeders lands inside the synthetic population's interquartile range.

SMART-DS (NREL) is itself synthetic: NREL calls it "realistic but not real". Its feeders
were generated to match utility statistics, which makes them the closest public stand-in
for a utility-validated feeder and is why claim 13 names them. They are not utility
circuits, so this feeder is kept out of track V.2's seven-circuit tallies.

Reachability, stated once. NREL's OEDI bucket is not reachable from the build environment.
One full SMART-DS feeder is: SMART-DS v1.0, 2018, Austin (AUS) region P1U, feeder
p1uhs19_1247--p1udt17263, which a public GitHub repository vendors together with an August
2018 slice of its load shapes. That repository's data-sources note says the model files
are byte-identical to NREL's copy; that statement is not verified here, because OEDI is not
reachable. `scripts/fetch_data.py --smartds` fetches the eight model files and the slice at
a pinned commit and checks every file against the sha256 manifest below. Nothing is
redistributed here. Licence: CC BY 4.0, NREL.

V.2's protocol, plus what only this feeder allows:
  * Loads. SMART-DS gives each load its own annual peak (the loads sum to about twice the
    coincident August peak), not an allocated share of the feeder peak as the EPRI circuits
    do. Each load is therefore allocated its own value at the feeder's coincident peak in
    the August slice (kW times its shape at that 15-minute step, kvar likewise), which puts
    it on the same footing as an EPRI circuit; V.2's household-profile shaping then applies
    unchanged.
  * Climate. The protocol run uses V.2's reference station (Baltimore-Washington) and is
    compared with the synthetic zone 4 feeders. A second run uses Houston, the one station
    in the set in Austin's ASHRAE climate zone (2A), compared with the synthetic zone 2
    feeders.
  * Native loads. Because the shapes exist, a third run drops the allocation and the
    household profile: each load follows its own SMART-DS shape over the August
    coincident-peak day, hour by hour, which keeps the feeder's own transformer-level
    diversity. Only summer is in the slice, so this run uses the summer EV day only.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np

from ..paths import RAW
from ..provenance import MEASURED, MODELED, Result
from .real_feeders import (CHECK_HOURS, N_DRAWS, SHARE_THRESHOLD, TAN_EV, Baseline,
                           CircuitDef, RealFeeder, _q, _site_sum, baseline, before_any_ev,
                           ev_tests, reference_shape, saturation, structure,
                           synthetic_comparator)

MIRROR_URL = "https://github.com/namana-labs/hugging-base.git"
MIRROR_COMMIT = "9d0b983673fcf7a79ad2b5ef06ce276b85fec173"     # 2026-09-27
MIRROR_PATHS = ("/data/smartds/", "/data/profiles/smartds_2018_aug.npz")
DEFAULT_ROOT = RAW / "smart-ds"
FEEDER = "p1uhs19_1247--p1udt17263"
KEY = "NREL SMART-DS AUS P1U"
DATASET = (f"NREL SMART-DS v1.0, 2018, AUS P1U, feeder {FEEDER} (CC BY 4.0), via the "
           f"GitHub mirror namana-labs/hugging-base @ {MIRROR_COMMIT[:10]}")
SHA256 = {
    "data/smartds/Buscoords.dss": "c7234f0aabf761fbfd3edb800cf0fe1f185a1b7dd62ecbea888a1431205bef16",
    "data/smartds/Capacitors.dss": "8142eb53ad8ab4df7db2f1017b48ad6fb87c166397b7a8cb7d9b42040090c479",
    "data/smartds/LineCodes.dss": "d8c8454671bc1cb28efdb969f5415bfdead0913268ff0c295c69621562387e3b",
    "data/smartds/Lines.dss": "343eb27d669ea3c6a279ceab290f7d9b9f756cbeac2c4fc4b8fe172d5d129341",
    "data/smartds/Loads.dss": "9cb3eddd6ea9e56b7e2da3f9a04f8992027266175c259d6e8c7f139eb120e6fc",
    "data/smartds/Master.dss": "6efc3559b62f08d841acc0af330f00c66248787ec5e328e8224659675a1a06c5",
    "data/smartds/Substation.dss": "0f717dad5ac34c4e64afb9165bcf69ce81c2713cb6a5e571fb8a220fdd55c5ae",
    "data/smartds/Transformers.dss": "71f50d59f8646382ce117ab656821362b30f56e9f66f48ae1d5a18508c121e8f",
    "data/profiles/smartds_2018_aug.npz": "1d30e06c69a9c59804c5a5546f5bedd4dd422acd47fef13134ada0b11c46f9e5",
}
AUGUST_STEPS = 31 * 96        # the slice runs past 1 September 06:00; August proper only
CLIMATE_STATION = "houston_bush"
GENERATED_MASTER = "data/smartds/Master_saturationpoint.dss"
GENERATED_LOADS = "Loads_allocated.dss"
# the only commands kept from the upstream master; everything else there (load shapes,
# monitors, a yearly solve, exports and plots) is dropped
_KEEP = re.compile(r"(?i)^(clear|new circuit\.|redirect (linecodes|lines|transformers|loads|"
                   r"capacitors)\.dss|set voltagebases=|calcvoltagebases)")
_LOAD = re.compile(r"^New Load\.(\S+) ")


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(root: Path) -> None:
    """Every fetched file must match the pinned manifest, or nothing runs."""
    root = Path(root)
    bad = [rel for rel, digest in SHA256.items()
           if not (root / rel).exists() or _sha256(root / rel) != digest]
    if bad:
        raise RuntimeError(f"SMART-DS files missing or changed under {root}: {bad}")


def _parse_loads(path: Path) -> list[dict]:
    rows = []
    for line in Path(path).read_text().splitlines():
        m = _LOAD.match(line)
        if not m:
            continue
        kv = dict(re.findall(r"(\w+)=(\S+)", line))
        rows.append({"name": m.group(1).lower(), "line": line, "kw": float(kv["kW"]),
                     "kvar": float(kv["kvar"]), "shape": kv["yearly"],
                     "bus": kv["bus1"].split(".")[0].lower()})
    if not rows:
        raise RuntimeError(f"{path}: no loads parsed")
    return rows


def load_shapes(root: Path) -> dict:
    """Per-load kW and kvar over the August slice (15-minute steps), in Loads.dss order."""
    root = Path(root)
    loads = _parse_loads(root / "data/smartds/Loads.dss")
    z = np.load(root / "data/profiles/smartds_2018_aug.npz", allow_pickle=False)
    kw_names = [str(n) for n in z["kw_names"]]
    kvar_names = [str(n) for n in z["kvar_names"]]
    if not (z["kw_ok"].all() and z["kvar_ok"].all()):
        raise RuntimeError("the August slice is missing shapes")
    kw_i = {n: i for i, n in enumerate(kw_names)}
    kvar_i = {n: i for i, n in enumerate(kvar_names)}
    s_kw = np.array([kw_i[ld["shape"]] for ld in loads])
    s_kvar = np.array([kvar_i[ld["shape"].replace("_kw_", "_kvar_")] for ld in loads])
    # the mirror's own load table must agree with Loads.dss before anything is computed
    names = [str(n).lower() for n in z["load_names"]]
    if names != [ld["name"] for ld in loads] or not np.allclose(
            z["load_kw"], [ld["kw"] for ld in loads]) or not np.array_equal(
            z["load_shape"], s_kw):
        raise RuntimeError("the August slice does not match Loads.dss")
    kw = np.array([ld["kw"] for ld in loads])[:, None] * z["kw"].astype(float)[s_kw]
    kvar = np.array([ld["kvar"] for ld in loads])[:, None] * z["kvar"].astype(float)[s_kvar]
    if int(z["step_minutes"]) != 15 or str(z["source_t0"]) != "2018-08-01T00:00":
        raise RuntimeError("unexpected time base in the August slice")
    return {"loads": loads, "kw": kw[:, :AUGUST_STEPS], "kvar": kvar[:, :AUGUST_STEPS],
            "t0": str(z["source_t0"]), "step_minutes": 15}


def coincident_peak(sh: dict) -> dict:
    tot = sh["kw"].sum(axis=0)
    t = int(np.argmax(tot))
    noncoincident = float(sum(ld["kw"] for ld in sh["loads"]))
    return {"step": t, "day_of_august": t // 96 + 1,
            "time": f"{(t % 96) // 4:02d}:{(t % 96) % 4 * 15:02d}",
            "coincident_peak_kw": float(tot[t]),
            "sum_of_load_peaks_kw": noncoincident,
            "coincidence_factor": float(tot[t] / noncoincident),
            "slice_start": sh["t0"]}


def prepare(root: Path = DEFAULT_ROOT, check: bool = True) -> dict:
    """Write the allocated loads and a master that compiles without the absent load shapes.

    Generated files sit next to the fetched ones and are never committed. `check=False`
    skips the sha256 manifest, for the tests' miniature feeder only.
    """
    root = Path(root)
    if check:
        verify(root)
    sh = load_shapes(root)
    peak = coincident_peak(sh)
    t = peak["step"]
    out = []
    for k, ld in enumerate(sh["loads"]):
        line = re.sub(r" kW=\S+", f" kW={sh['kw'][k, t]:.10g}", ld["line"])
        line = re.sub(r" kvar=\S+", f" kvar={sh['kvar'][k, t]:.10g}", line)
        out.append(re.sub(r" yearly=\S+", "", line))
    folder = root / "data/smartds"
    (folder / GENERATED_LOADS).write_text(
        "! generated by saturationpoint.xval.smartds.prepare: each load at its own value at\n"
        f"! the feeder's coincident August peak ({peak['time']} on day {peak['day_of_august']} "
        "of the slice); load shapes removed\n" + "\n".join(out) + "\n")
    master = []
    for line in (folder / "Master.dss").read_text().splitlines():
        s = line.strip()
        if _KEEP.match(s):
            master.append(re.sub(r"(?i)^redirect loads\.dss$", f"Redirect {GENERATED_LOADS}", s))
    if not any(m.lower().startswith("new circuit.") for m in master):
        raise RuntimeError("upstream Master.dss defines no circuit")
    (root / GENERATED_MASTER).write_text(
        "! generated by saturationpoint.xval.smartds.prepare from the upstream Master.dss\n"
        + "\n".join(master) + "\n")
    return peak


CDEF = CircuitDef(KEY, GENERATED_MASTER, "12.47 kV", True,
                  note="synthetic (NREL: realistic but not real); each load allocated its "
                       "value at the feeder's coincident August peak")


# ---------------------------------------------------------------- native-load run

def native_day(f: RealFeeder, sh: dict, step: int) -> tuple[np.ndarray, np.ndarray]:
    """(24, n_loads) hourly kW and kvar on the coincident-peak day, in OpenDSS load order."""
    d = step // 96
    kw = sh["kw"][:, d * 96:(d + 1) * 96].reshape(len(sh["loads"]), 24, 4).mean(axis=2)
    kvar = sh["kvar"][:, d * 96:(d + 1) * 96].reshape(len(sh["loads"]), 24, 4).mean(axis=2)
    order = {ld["name"]: k for k, ld in enumerate(sh["loads"])}
    names = [n.lower() for n in f.dss.Loads.AllNames()]
    idx = np.array([order[n] for n in names])
    return kw[idx].T, kvar[idx].T


def native_baseline(f: RealFeeder, kw: np.ndarray, kvar: np.ndarray) -> Baseline:
    unit = np.zeros(len(f.xf_kva))
    area = np.zeros(f.n_areas)
    line = np.zeros(len(f.ln_off))
    unrated = np.zeros(len(f.un_off))
    vmin = np.full(len(f.cust_nodes), np.inf)
    conv = True
    for h in range(kw.shape[0]):
        snap = f.snapshot(kw[h], kvar[h])
        conv &= snap.converged
        unit = np.maximum(unit, snap.unit_u)
        area = np.maximum(area, snap.area_u)
        line = np.maximum(line, snap.line_u)
        unrated = np.maximum(unrated, snap.unrated_u)
        vmin = np.minimum(vmin, snap.v)
    valid = (vmin > 0.5) & (vmin < 1.5)
    return Baseline(unit, area, line, unrated, vmin, valid, conv)


def native_violated(f, kw, kvar, base, prof, ranks, pen, criterion) -> tuple[bool, str]:
    """V.2's test with each load on its own SMART-DS shape and the summer EV day."""
    adopt = ranks < pen / 100.0
    ev_site = _site_sum(f, prof[:, 24:] * adopt[:, None])            # (n_sites, 24)
    total = kw.sum(axis=1) + ev_site.sum(axis=0)
    new_area = ~base.area_over
    new_line = ~base.line_over
    new_v = base.valid_v & ~base.v_under
    for h in np.argsort(-total)[:CHECK_HOURS]:
        ev = f.site_to_load @ ev_site[:, h]
        snap = f.snapshot(kw[h] + ev, kvar[h] + ev * TAN_EV)
        if not snap.converged:
            return True, "nonconvergence"
        line = bool((snap.line_u[new_line] > 1.0).any())
        volt = bool((snap.v[new_v] < 0.95).any())
        if criterion == "first":
            area = bool((snap.area_u[new_area] > 1.0).any())
        else:
            area = (float((snap.area_u[new_area] > 1.0).sum()) / max(f.n_areas, 1)
                    > SHARE_THRESHOLD)
        if area or line or volt:
            return True, ("service_transformer" if area else "primary_line" if line
                          else "voltage")
    return False, ""


def native_saturation(f, kw, kvar, base, prof, ranks, criterion, tol=0.5):
    if criterion == "first" and not base.feasible:
        return 0.0, "over_a_limit_before_any_ev"
    hit, why = native_violated(f, kw, kvar, base, prof, ranks, 100.0, criterion)
    if not hit:
        return 100.0, "none_at_100pct"
    lo, hi = 0.0, 100.0
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        hit_mid, why_mid = native_violated(f, kw, kvar, base, prof, ranks, mid, criterion)
        if hit_mid:
            hi, why = mid, why_mid
        else:
            lo = mid
    return lo, why


# ---------------------------------------------------------------- the three runs

def _run(job) -> tuple[str, dict, dict, dict]:
    """One run on its own process: 'protocol' (reference station), 'climate' (Houston)
    or 'native' (the feeder's own August shapes)."""
    mode, root, n_draws = job
    root = Path(root)
    f = RealFeeder(CDEF, root)
    st = structure(f)
    if mode == "native":
        sh = load_shapes(root)
        peak = coincident_peak(sh)
        kw, kvar = native_day(f, sh, peak["step"])
        base = native_baseline(f, kw, kvar)
        rec = ev_tests(f, base, n_draws, lambda prof, ranks, crit: native_saturation(
            f, kw, kvar, base, prof, ranks, crit))
    else:
        shape = reference_shape() if mode == "protocol" else reference_shape(CLIMATE_STATION)
        base = baseline(f, shape)
        rec = ev_tests(f, base, n_draws, lambda prof, ranks, crit: saturation(
            f, shape, base, prof, ranks, crit))
    return mode, st, before_any_ev(f, base), rec


MODES = ("protocol", "climate", "native")
COMPARATOR_ZONE = {"protocol": 4, "climate": 2, "native": 2}


def _figure(syn, runs: dict) -> str:
    """Synthetic ECDFs above; below, one row per SMART-DS run, each drawn over the
    interquartile range of the synthetic feeders it is compared with."""
    from ..shared.figures import plt, save

    fig, (top, bot) = plt.subplots(2, 1, figsize=(7.0, 5.0), sharex=True,
                                   gridspec_kw={"height_ratios": [2.0, 1.3]})
    colors = {4: "C0", 2: "C2"}
    for zone in (4, 2):
        v = np.sort(syn.loc[syn.zone == zone, "share_unmanaged"].to_numpy(dtype=float))
        top.step(v, np.arange(1, len(v) + 1) / len(v), where="post", color=colors[zone],
                 label=f"synthetic zone {zone} feeders (n={len(v)})")
    top.set_ylabel("cumulative share\nof synthetic feeders")
    top.set_title("NREL SMART-DS feeder vs the synthetic population\n"
                  "EV saturation at >5% of transformers overloaded, unmanaged",
                  fontsize=9.5)
    top.legend(fontsize=7, loc="upper left")
    rows = [("protocol", "Baltimore profile (V.2 protocol)\nvs synthetic zone 4"),
            ("climate", "Houston profile\nvs synthetic zone 2"),
            ("native", "own August loads, summer only\nvs synthetic zone 2")]
    for i, (mode, label) in enumerate(rows):
        zone = COMPARATOR_ZONE[mode]
        q25, q75 = np.percentile(syn.loc[syn.zone == zone, "share_unmanaged"], [25, 75])
        bot.fill_betweenx([i - 0.32, i + 0.32], q25, q75, color=colors[zone], alpha=0.15,
                          lw=0)
        e = runs[mode]["share_unmanaged"]
        bot.errorbar(e["median"], i, xerr=[[e["median"] - e["min"]], [e["max"] - e["median"]]],
                     fmt="o", color="C1", ms=5, capsize=3)
        if e["min"] >= 100.0:
            bot.annotate("no violation\nat 100%", (100, i), (88, i), fontsize=6.5,
                         va="center", ha="right")
    bot.set_yticks(range(len(rows)), [r[1] for r in rows], fontsize=7)
    bot.set_ylim(-0.6, len(rows) - 0.4)
    bot.invert_yaxis()
    bot.set_xlim(0, 102)
    bot.set_xlabel(f"EV adoption, % of customers\nSMART-DS: median and range over "
                   f"{N_DRAWS} draws; shading: comparator interquartile range", fontsize=8)
    fig.tight_layout()
    return save(fig, "v3_smartds_vs_synthetic")


def track_v3(root=None, limit=None, n_draws: int = N_DRAWS,
             n_workers: int | None = None) -> list[Result]:
    import concurrent.futures as cf
    import multiprocessing as mp
    import os

    from scipy.stats import percentileofscore

    root = Path(root) if root else DEFAULT_ROOT
    if not (root / "data/smartds/Master.dss").exists():
        raise SystemExit(f"SMART-DS feeder not found under {root}; run "
                         f"python scripts/fetch_data.py --smartds first")
    peak = prepare(root)
    workers = n_workers or max(1, min(2, os.cpu_count() or 1))
    jobs = [(m, str(root), n_draws) for m in MODES]
    if workers > 1:
        with cf.ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as pool:
            done = {r[0]: r[1:] for r in pool.map(_run, jobs)}
    else:
        done = {m: _run(j)[1:] for m, j in zip(MODES, jobs)}
    struct = done["protocol"][0]
    before = {m: done[m][1] for m in MODES}
    runs = {m: done[m][2] for m in MODES}

    syn = synthetic_comparator(limit)
    comp = {}
    for mode in MODES:
        z = syn[syn.zone == COMPARATOR_ZONE[mode]]
        rec = runs[mode]
        q = _q(z.share_unmanaged)
        m = rec["share_unmanaged"]["median"]
        entry = {
            "comparator": f"synthetic zone {COMPARATOR_ZONE[mode]} feeders",
            "synthetic_share_unmanaged": q,
            "synthetic_first_unmanaged": _q(z.first_unmanaged),
            "share_unmanaged_median": m,
            "share_unmanaged_percentile": float(percentileofscore(z.share_unmanaged, m)),
            "share_unmanaged_inside_iqr": bool(q["p25"] <= m <= q["p75"]),
            "first_violation_defined": rec["first_violation_defined"],
            "timer_below_unmanaged": rec["timer_below_unmanaged"],
            "staggered_above_timer": rec["staggered_above_timer"],
        }
        if rec["first_violation_defined"]:
            fm = rec["first_unmanaged"]["median"]
            qf = _q(z.first_unmanaged)
            entry.update({"first_unmanaged_median": fm,
                          "first_unmanaged_percentile": float(
                              percentileofscore(z.first_unmanaged, fm)),
                          "first_unmanaged_inside_iqr": bool(qf["p25"] <= fm <= qf["p75"])})
        comp[mode] = entry
    verdict_inside = comp["protocol"]["share_unmanaged_inside_iqr"]
    comp["claim_13_falsification_test"] = {
        "criterion": "the 5%-criterion level of the V.2 protocol run lands inside the "
                     "synthetic zone 4 interquartile range",
        "met": verdict_inside,
        "feeders_tested": 1,
    }
    try:
        import pandas as pd

        from ..validation import population_stats
        pop = pd.DataFrame(population_stats(limit))
        cols = {"customers": "customers_per_feeder",
                "installed_service_kva_per_customer": "installed_kva_per_customer",
                "customer_peak_mw": "peak_mw", "primary_reach_km": "trunk_length_km"}
        struct["percentile_in_population"] = {
            k: (float(percentileofscore(pop[c], struct[k])) if struct[k] is not None else None)
            for k, c in cols.items()}
    except Exception:                                       # pragma: no cover
        pass
    struct["coincident_august_peak"] = peak
    _figure(syn, runs)

    scope = ("One synthetic feeder generated by NREL to match utility statistics; not a "
             "utility circuit and not a sample. The protocol run holds weather and EV "
             "behaviour fixed exactly as V.2 does; the native run is summer only.")
    return [
        Result("V.3", "smartds_structure", struct, "mixed", MEASURED,
               "Structure of the NREL SMART-DS feeder read from the model itself "
               "(customers, service transformers, service areas, installed kVA, reach), "
               "its coincident August peak computed from its own load shapes, and where it "
               "falls in the synthetic population's spread.",
               scope="Customer peak here is the allocated coincident peak, the sum of every "
                     "load at the feeder's own August peak step.",
               inputs={"dataset": DATASET, "mirror_commit": MIRROR_COMMIT,
                       "sha256_checked": sorted(SHA256)}),
        Result("V.3", "smartds_before_any_ev", before, "mixed", MODELED,
               "The SMART-DS feeder before any EV in each of the three runs: the most "
               "loaded service area, rated primary line, lowest customer voltage, and "
               "whether it is already over a limit or would pass the synthetic screen.",
               scope=scope, inputs={"runs": list(MODES), "climate_station": CLIMATE_STATION}),
        Result("V.3", "smartds_ev_saturation", runs, "% of customers with an EV", MODELED,
               "EV saturation on the SMART-DS feeder, median, minimum and maximum over 12 "
               "independent draws, under V.2's criteria and strategies, in the three runs.",
               scope=scope, inputs={"n_draws": n_draws, "check_hours": CHECK_HOURS,
                                    "share_threshold": SHARE_THRESHOLD, "dataset": DATASET}),
        Result("V.3", "smartds_vs_synthetic", comp, "% of customers with an EV", MODELED,
               "Where the SMART-DS feeder's saturation falls in the synthetic population "
               "(zone 4 for the protocol run, zone 2 for the Austin-climate runs), and the "
               "outcome of the falsification test FINDINGS.md set for claim 13.",
               scope=scope, inputs={"n_synthetic": int(len(syn))}),
    ]
