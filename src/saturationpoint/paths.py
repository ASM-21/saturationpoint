"""Repo-relative paths. No absolute paths anywhere else in the package."""

from __future__ import annotations

import os
from pathlib import Path

_env = os.environ.get("SATURATIONPOINT_ROOT")
ROOT = Path(_env).resolve() if _env else Path(__file__).resolve().parents[2]

DATA = ROOT / "data"
RAW = DATA / "raw"
DERIVED = DATA / "derived"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

for _p in (RAW, DERIVED, RESULTS, FIGURES):
    _p.mkdir(parents=True, exist_ok=True)
