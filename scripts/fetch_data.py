#!/usr/bin/env python3
"""Fetch the public datasets SaturationPoint runs on, into data/raw/.

Everything here is a public dataset reachable from GitHub. Nothing is fetched from an
employer system and nothing non-public is used anywhere in this repo.

    python scripts/fetch_data.py            # weather + queue + the 538 cross-check set
    python scripts/fetch_data.py --acn      # also the 2.2 GB ACN-Data mirror tarball

The committed files under data/derived/ are already reduced from these sources, so the
repo runs end to end without this script. Run it to rebuild them from scratch.

Sources
-------
TMY3 (.epw)   NREL/OpenStudio-HPXML weather/ (BSD-3-Clause)
LBNL queue    keanuhea/interconnection-queue-analysis mirror of Berkeley Lab "Queued Up"
              (emp.lbl.gov itself is blocked from this environment)
ACN-Data      tongxin-li/ACN-Data-Static, a static snapshot of Caltech ACN-Data
538 weather   fivethirtyeight/data us-weather-history (CC BY 4.0)
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from saturationpoint.paths import RAW  # noqa: E402

HPXML = "https://raw.githubusercontent.com/NREL/OpenStudio-HPXML/master/weather/"
EPW_FILES = [
    "USA_AR_Fayetteville-Drake.Field.723445_TMY3.epw",
    "USA_AZ_Phoenix-Sky.Harbor.Intl.AP.722780_TMY3.epw",
    "USA_CO_Colorado.Springs-Peterson.Field.724660_TMY3.epw",
    "USA_CO_Denver.Intl.AP.725650_TMY3.epw",
    "USA_DE_Wilmington-New.Castle.County.AP.724089_TMY3.epw",
    "USA_FL_Miami.Intl.AP.722020_TMY3.epw",
    "USA_HI_Honolulu.Intl.AP.911820_TMY3.epw",
    "USA_IA_Cedar.Rapids.Muni.AP.725450_TMY3.epw",
    "USA_IN_Lafayette-Purdue.University.AP.724386_TMY3.epw",
    "USA_MD_Baltimore-Washington.Intl.AP.724060_TMY3.epw",
    "USA_MN_Duluth.Intl.AP.727450_TMY3.epw",
    "USA_MT_Helena.Rgnl.AP.727720_TMY3.epw",
    "USA_NC_Charlotte-Douglas.Intl.AP.723140_TMY3.epw",
    "USA_NJ_Cape.May.County.AP.745966_TMY3.epw",
    "USA_NV_Las.Vegas-McCarran.Intl.AP.723860_TMY3.epw",
    "USA_OK_Oklahoma.City-Wiley.Post.Field.723544_TMY3.epw",
    "USA_OR_Portland.Intl.AP.726980_TMY3.epw",
    "USA_TX_Dallas-Fort.Worth.Intl.AP.722590_TMY3.epw",
    "USA_TX_Houston-Bush.Intercontinental.AP.722430_TMY3.epw",
]
QUEUE_URL = ("https://raw.githubusercontent.com/keanuhea/interconnection-queue-analysis/"
             "main/data/LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx")
FTE = "https://raw.githubusercontent.com/fivethirtyeight/data/master/us-weather-history/"
FTE_STATIONS = ["KCLT", "KCQT", "KHOU", "KIND", "KJAX", "KMDW", "KNYC", "KPHL", "KPHX", "KSEA"]
ACN_TARBALL = "https://codeload.github.com/tongxin-li/ACN-Data-Static/tar.gz/refs/heads/main"


def get(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  have {dest.name}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  get  {dest.name}")
    urllib.request.urlretrieve(url, dest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--acn", action="store_true", help="also fetch the 2.2 GB ACN-Data tarball")
    args = ap.parse_args()

    print("TMY3 weather (NREL/OpenStudio-HPXML):")
    for f in EPW_FILES:
        get(HPXML + f, RAW / "epw" / f)
    get("https://raw.githubusercontent.com/NREL/OpenStudio-HPXML/master/LICENSE.md",
        RAW / "epw" / "OpenStudio-HPXML_LICENSE.md")

    print("LBNL Queued Up (keanuhea mirror):")
    get(QUEUE_URL, RAW / "LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx")

    print("538 us-weather-history (independent degree-day cross-check):")
    for s in FTE_STATIONS:
        get(FTE + f"{s}.csv", RAW / "fte" / f"{s}.csv")

    if args.acn:
        print("ACN-Data static mirror (2.2 GB):")
        get(ACN_TARBALL, RAW / "ACN-Data-Static.tar.gz")
    else:
        print("ACN-Data: skipped (--acn to fetch 2.2 GB); "
              "data/derived/acn_session_stats.json is the committed reduction")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
