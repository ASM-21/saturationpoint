#!/usr/bin/env python3
"""Build data/derived/dr_realisation_residential.json from the phantomload repository.

PROVENANCE. Form EIA-861 "Annual Electric Power Industry Report", demand response
schedule, 2013 to 2024: actual peak demand savings (the reduction delivered in the hour
of the utility's annual system peak) over potential peak demand savings (enrolled
capability), residential sector, national. US Government work.

HOW IT IS REACHED. The author's phantomload repository
(https://github.com/ASM-21/phantomload) reads and harmonises those files. This builder
calls its own sector table, phantomload.tracks.t1_utilization.utilization_table, so the
two repositories cannot disagree about the ratio, and records the phantomload commit
beside the numbers. Track 5.6 reads the three anchors below.

    python tools/build_dr_realisation.py /path/to/phantomload
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "derived" / "dr_realisation_residential.json"


def main(phantomload_dir: str) -> None:
    src = Path(phantomload_dir).resolve()
    sys.path.insert(0, str(src))
    from phantomload.tracks.t1_utilization import utilization_table  # noqa: PLC0415

    t = utilization_table()
    r = t[t.sector == "residential"].sort_values("year")
    by_year = {int(y): round(float(u), 6) for y, u in zip(r.year, r.utilization)}
    lo_year = min(by_year, key=by_year.get)
    hi_year = max(by_year, key=by_year.get)
    commit = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=True).stdout.strip()
    out = {
        "what": "EIA-861 residential actual over potential peak demand savings, national",
        "source": "phantomload.tracks.t1_utilization.utilization_table",
        "phantomload_repository": "https://github.com/ASM-21/phantomload",
        "phantomload_commit": commit,
        "by_year": {str(k): v for k, v in by_year.items()},
        "anchors": {
            "mean": round(sum(by_year.values()) / len(by_year), 3),
            "low": round(by_year[lo_year], 3), "low_year": lo_year,
            "high": round(by_year[hi_year], 3), "high_year": hi_year,
        },
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {out['anchors']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
