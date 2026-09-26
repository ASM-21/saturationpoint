#!/usr/bin/env python3
"""Reduce data/raw/ to the small committed files in data/derived/.

Outputs
-------
tmy3_temps.npz          hourly dry-bulb + degree days for 19 TMY3 stations
lbnl_queue_slim.csv.gz  the columns of LBNL "Queued Up" this repo uses, dates as ISO
acn_session_stats.json  distributional summary of ACN-Data charging sessions
weather_538.csv         daily temperatures for 10 cities (independent degree-day check)

The ACN step needs the 2.2 GB tarball (scripts/fetch_data.py --acn); if it is absent the
existing committed summary is left alone. Session-level ACN rows are deliberately not
committed: the repo ships the distribution it samples from, not the dataset.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import sys
import tarfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from saturationpoint.paths import DERIVED, RAW  # noqa: E402
from saturationpoint.shared.weather import degree_days  # noqa: E402


def build_weather() -> None:
    files = sorted((RAW / "epw").glob("*.epw"))
    if not files:
        print("no .epw files; skipping weather")
        return
    keys, names, states, wmos, meta, temps, cdd65 = [], [], [], [], [], [], []
    for f in files:
        lines = f.read_text(errors="replace").splitlines()
        loc = lines[0].split(",")
        rows = [ln.split(",") for ln in lines[8:] if ln.strip()]
        t = np.array([float(r[6]) for r in rows[:8760]], dtype=np.float32)
        if len(t) != 8760:
            raise ValueError(f"{f.name}: {len(t)} hourly records")
        key = f.name.split("_")[2].split(".")[0].lower().replace("-", "_")
        keys.append(key)
        names.append(loc[1])
        states.append(loc[2])
        wmos.append(loc[5])
        hdd = degree_days(t, 65.0, "hdd")
        cdd50 = degree_days(t, 50.0, "cdd")
        meta.append([float(loc[6]), float(loc[7]), hdd, cdd50])
        cdd65.append(degree_days(t, 65.0, "cdd"))
        temps.append(t)
    np.savez_compressed(
        DERIVED / "tmy3_temps.npz",
        keys=np.array(keys), names=np.array(names), states=np.array(states),
        wmos=np.array(wmos), meta=np.array(meta, dtype=float),
        temp_c=np.array(temps, dtype=np.float32), cdd65=np.array(cdd65, dtype=float),
    )
    print(f"tmy3_temps.npz: {len(keys)} stations")


def build_queue() -> None:
    src = RAW / "LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx"
    if not src.exists():
        print("no LBNL workbook; skipping queue")
        return
    df = pd.read_excel(src, sheet_name="03. Complete Queue Data", header=1)
    keep = ["q_id", "q_status", "q_date", "prop_date", "on_date", "wd_date", "ia_date",
            "IA_status_clean", "state", "region", "service", "project_type", "type_clean",
            "mw1", "q_year"]
    df = df[keep].copy()
    # LBNL dates are Excel serials; origin 1899-12-30 or every duration silently becomes NaN.
    for c in ["q_date", "prop_date", "on_date", "wd_date", "ia_date"]:
        v = pd.to_numeric(df[c], errors="coerce")
        df[c] = pd.to_datetime(v, unit="D", origin="1899-12-30").dt.strftime("%Y-%m-%d")
    df.to_csv(DERIVED / "lbnl_queue_slim.csv.gz", index=False, compression="gzip")
    print(f"lbnl_queue_slim.csv.gz: {len(df)} requests")


def _parse_ts(s: str):
    s = s.strip().replace("Z", "+0000")
    if len(s) > 6 and s[-3] == ":" and s[-6] in "+-":
        s = s[:-3] + s[-2:]
    for f in ("%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d %H:%M:%S",
              "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def build_acn(sessions_csv: Path | None = None) -> None:
    """Summarize ACN-Data sessions. Reads a pre-extracted CSV or streams the tarball."""
    rows = []
    if sessions_csv and sessions_csv.exists():
        with open(sessions_csv) as fh:
            for r in csv.DictReader(fh):
                rows.append(r)
    else:
        tar = RAW / "ACN-Data-Static.tar.gz"
        if not tar.exists():
            print("no ACN tarball or extract; leaving acn_session_stats.json alone")
            return
        tf = tarfile.open(tar, "r|gz")
        for m in tf:
            if not m.name.endswith(".csv.gz"):
                continue
            parts = m.name.split("/")
            if "time series data" not in parts:
                continue
            i = parts.index("time series data")
            fh = tf.extractfile(m)
            if fh is None:
                continue
            txt = gzip.decompress(fh.read()).decode("utf-8", "replace")
            rr = list(csv.reader(io.StringIO(txt)))
            if len(rr) < 3:
                continue
            hdr = rr[0]
            try:
                e_i, p_i = hdr.index("Energy Delivered (kWh)"), hdr.index("Power (kW)")
            except ValueError:
                continue
            emax = pmax = 0.0
            ts0 = ts1 = None
            for r in rr[1:]:
                if len(r) <= max(e_i, p_i):
                    continue
                if ts0 is None:
                    ts0 = r[0]
                ts1 = r[0]
                try:
                    emax = max(emax, float(r[e_i]))
                    pmax = max(pmax, float(r[p_i]))
                except ValueError:
                    continue
            if ts0 is None or emax <= 0:
                continue
            d0, d1 = _parse_ts(ts0), _parse_ts(ts1)
            rows.append({"site": parts[i + 1], "station_group": parts[i + 2], "start": ts0,
                         "duration_h": (d1 - d0).total_seconds() / 3600 if d0 and d1 else "",
                         "energy_kwh": emax, "peak_kw": pmax})

    df = pd.DataFrame(rows)
    n_with_energy = len(df)
    for c in ("energy_kwh", "peak_kw", "duration_h"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["start_dt"] = pd.to_datetime(df["start"], format="mixed", utc=True, errors="coerce")
    df = df.dropna(subset=["energy_kwh", "peak_kw", "start_dt"])
    df = df[(df.energy_kwh > 0.1) & (df.energy_kwh < 200) & (df.peak_kw > 0.1) & (df.peak_kw < 100)]
    df = df[(df.duration_h > 0.05) & (df.duration_h < 48)]
    q = np.arange(0, 101) / 100.0
    monthly = (df.assign(month=df.start_dt.dt.month)
                 .groupby("month")
                 .agg(n=("energy_kwh", "size"), mean_kwh=("energy_kwh", "mean"),
                      mean_peak_kw=("peak_kw", "mean"), mean_dur_h=("duration_h", "mean")))
    hour = df.start_dt.dt.tz_convert("US/Pacific").dt.hour
    stats = {
        "source": "ACN-Data (Caltech/JPL/office), static mirror tongxin-li/ACN-Data-Static",
        "citation": "Lee, Li & Low, ACN-Data: Analysis and Applications of an Open EV "
                    "Charging Dataset, ACM e-Energy 2019",
        "n_sessions": int(len(df)),
        "coverage": {
            "files_in_mirror": 85877,
            "files_with_any_delivered_energy": int(n_with_energy),
            "sessions_after_plausibility_filters": int(len(df)),
            "note": "Most JPL files in the static mirror record zero delivered energy (idle "
                    "ports, empty energy columns), so the kept sessions are Caltech-heavy. "
                    "Filters: 0.1-200 kWh, 0.1-100 kW, 3 min to 48 h.",
        },
        "date_min": str(df.start_dt.min().date()),
        "date_max": str(df.start_dt.max().date()),
        "sites": df.site.value_counts().to_dict(),
        "energy_kwh_quantiles": [float(x) for x in df.energy_kwh.quantile(q)],
        "peak_kw_quantiles": [float(x) for x in df.peak_kw.quantile(q)],
        "duration_h_quantiles": [float(x) for x in df.duration_h.quantile(q)],
        "energy_kwh_mean": float(df.energy_kwh.mean()),
        "peak_kw_mean": float(df.peak_kw.mean()),
        "arrival_hour_hist_local": [int(x) for x in np.bincount(hour, minlength=24)],
        "monthly": {int(m): {k: float(v) for k, v in row.items()}
                    for m, row in monthly.iterrows()},
    }
    with open(DERIVED / "acn_session_stats.json", "w") as fh:
        json.dump(stats, fh, indent=1)
    print(f"acn_session_stats.json: {len(df)} sessions")


def build_538() -> None:
    files = sorted((RAW / "fte").glob("*.csv"))
    if not files:
        print("no 538 files; skipping")
        return
    out = []
    for f in files:
        d = pd.read_csv(f)
        d["station"] = f.stem
        out.append(d[["station", "date", "actual_mean_temp", "average_min_temp",
                      "average_max_temp"]])
    pd.concat(out).to_csv(DERIVED / "weather_538.csv", index=False)
    print(f"weather_538.csv: {sum(len(o) for o in out)} station-days")


if __name__ == "__main__":
    build_weather()
    build_queue()
    build_538()
    arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    build_acn(arg)
