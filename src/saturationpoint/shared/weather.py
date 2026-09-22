"""Weather layer: real TMY3 hourly dry-bulb temperature for 19 US stations.

Source: EnergyPlus weather (TMY3) files distributed with NREL/OpenStudio-HPXML
(BSD-3-Clause; see NOTICE). `scripts/fetch_data.py` downloads the .epw files and
`scripts/build_derived.py` reduces them to `data/derived/tmy3_temps.npz`, which is what
is committed: hourly dry-bulb only, not the full EPW.

Climate zone is the ASHRAE 169 / IECC *thermal* criterion applied to these files'
degree days (no moisture letter, so "5" not "5A"). Stations, not counties: a zone here
means "the zone this station's TMY3 year falls in", which is how every number in
chapter 2 should be read.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..paths import DERIVED

HOURS = 8760


def _zone_from_dd(hdd65_f: float, cdd50_f: float) -> int:
    if cdd50_f > 9000:
        return 1
    if cdd50_f > 6300:
        return 2
    if cdd50_f > 4500 or hdd65_f <= 3600:
        return 3
    if hdd65_f <= 5400:
        return 4
    if hdd65_f <= 7200:
        return 5
    if hdd65_f <= 9000:
        return 6
    if hdd65_f <= 12600:
        return 7
    return 8


@dataclass
class Station:
    key: str
    name: str
    state: str
    wmo: str
    lat: float
    lon: float
    temp_c: np.ndarray          # (8760,) dry-bulb
    hdd65_f: float
    cdd65_f: float
    cdd50_f: float

    @property
    def zone(self) -> int:
        return _zone_from_dd(self.hdd65_f, self.cdd50_f)

    @property
    def design_days(self) -> tuple[int, int]:
        """(winter design day index, summer design day index) as day-of-year 0..364."""
        daily = self.temp_c[: 365 * 24].reshape(365, 24).mean(axis=1)
        return int(np.argmin(daily)), int(np.argmax(daily))

    def design_temps(self) -> np.ndarray:
        """48 hourly temperatures: winter design day then summer design day."""
        w, s = self.design_days
        t = self.temp_c[: 365 * 24].reshape(365, 24)
        return np.concatenate([t[w], t[s]])

    def design_temp_99pct(self) -> float:
        """99% heating design temperature (the 88th coldest hour), ASHRAE convention."""
        return float(np.percentile(self.temp_c, 1.0))


_CACHE: dict[str, Station] | None = None


def load_stations() -> dict[str, Station]:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    path = DERIVED / "tmy3_temps.npz"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} missing. Run: python scripts/fetch_data.py && python scripts/build_derived.py"
        )
    z = np.load(path, allow_pickle=False)
    keys = [str(k) for k in z["keys"]]
    meta = z["meta"]          # (n, 4) float: lat, lon, hdd65, cdd50
    names = [str(s) for s in z["names"]]
    states = [str(s) for s in z["states"]]
    wmos = [str(s) for s in z["wmos"]]
    temps = z["temp_c"].astype(float)
    cdd65 = z["cdd65"].astype(float)
    out: dict[str, Station] = {}
    for i, k in enumerate(keys):
        out[k] = Station(
            key=k, name=names[i], state=states[i], wmo=wmos[i],
            lat=float(meta[i, 0]), lon=float(meta[i, 1]), temp_c=temps[i],
            hdd65_f=float(meta[i, 2]), cdd50_f=float(meta[i, 3]), cdd65_f=float(cdd65[i]),
        )
    _CACHE = out
    return out


def degree_days(temp_c: np.ndarray, base_f: float = 65.0, kind: str = "hdd") -> float:
    """Degree-days in F-days from hourly C temperatures (hourly method / 24)."""
    t_f = temp_c * 9.0 / 5.0 + 32.0
    if kind == "hdd":
        return float(np.maximum(base_f - t_f, 0.0).sum() / 24.0)
    return float(np.maximum(t_f - base_f, 0.0).sum() / 24.0)


def zone_of(hdd65_f: float, cdd50_f: float) -> int:
    return _zone_from_dd(hdd65_f, cdd50_f)
