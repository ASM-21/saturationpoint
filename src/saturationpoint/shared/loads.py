"""Household electrical load model.

Three layers, deliberately separable so the README can say which is which:

1. Non-HVAC shape  REAL published schedule. The 24-hour weekday fractions below are
   Tables C.3(1)/(3)/(5) of ANSI/RESNET/ICC 301-2022 Addendum C as distributed in
   NREL/OpenStudio-HPXML `default_schedules.csv` (BSD-3-Clause, see NOTICE).
2. Thermal loads     MODELED. UA-times-delta-T building model driven by *real* TMY3
   hourly dry-bulb temperature, with a published heat-pump COP regression.
3. Magnitudes        ASSUMED. Annual end-use kWh, envelope UA distribution, equipment
   shares. All in `HomeParams`, all swept in the falsification tracks.

The heat pump COP regression is Staffell, Brett, Brandon & Hawkes (2012), "A review of
domestic heat pumps", Energy & Environmental Science 5:9291, air-source fit
COP = 6.81 - 0.121*dT + 0.000630*dT^2 with dT = T_sink - T_source, as used by Ruhnau et
al. (2019) in when2heat. Capacity retention with outdoor temperature is a two-point
linear model (100% at 47F, `cap_ratio_5f` at 5F) in the shape NEEP's cold-climate ASHP
listings report; the NEEP database itself is not reachable from this environment, so the
retention value is an ASSUMED input, swept in 2.8.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# ---------------------------------------------------------------- ANSI 301 schedules
_SCHED = {
    "lighting_interior": [0.012, 0.010, 0.010, 0.010, 0.011, 0.018, 0.030, 0.038, 0.041,
                          0.041, 0.039, 0.037, 0.036, 0.035, 0.037, 0.041, 0.050, 0.065,
                          0.086, 0.106, 0.110, 0.079, 0.040, 0.018],
    "plug_loads_other": [0.036, 0.036, 0.036, 0.036, 0.036, 0.036, 0.038, 0.041, 0.042,
                         0.042, 0.042, 0.042, 0.042, 0.042, 0.042, 0.044, 0.047, 0.050,
                         0.051, 0.050, 0.048, 0.044, 0.040, 0.037],
    "plug_loads_tv": [0.014, 0.007, 0.004, 0.003, 0.004, 0.006, 0.010, 0.015, 0.020,
                      0.025, 0.028, 0.031, 0.033, 0.038, 0.042, 0.046, 0.054, 0.062,
                      0.080, 0.110, 0.132, 0.125, 0.077, 0.034],
    "cooking_range": [0.008, 0.008, 0.008, 0.008, 0.008, 0.015, 0.023, 0.039, 0.046,
                      0.046, 0.046, 0.054, 0.062, 0.046, 0.039, 0.054, 0.076, 0.134,
                      0.114, 0.058, 0.039, 0.031, 0.023, 0.015],
    "dishwasher": [0.015, 0.007, 0.005, 0.003, 0.003, 0.010, 0.020, 0.031, 0.058, 0.065,
                   0.056, 0.048, 0.042, 0.046, 0.036, 0.038, 0.038, 0.049, 0.087, 0.111,
                   0.090, 0.067, 0.044, 0.031],
    "clothes_washer": [0.009, 0.007, 0.004, 0.004, 0.007, 0.011, 0.022, 0.049, 0.073,
                       0.086, 0.084, 0.075, 0.067, 0.060, 0.049, 0.051, 0.050, 0.049,
                       0.049, 0.049, 0.049, 0.047, 0.032, 0.017],
    "clothes_dryer": [0.010, 0.006, 0.004, 0.002, 0.004, 0.006, 0.016, 0.032, 0.048,
                      0.068, 0.078, 0.081, 0.074, 0.067, 0.058, 0.061, 0.055, 0.054,
                      0.051, 0.051, 0.052, 0.054, 0.044, 0.024],
    "refrigerator": [0.040, 0.039, 0.038, 0.037, 0.036, 0.036, 0.038, 0.040, 0.041,
                     0.041, 0.040, 0.040, 0.042, 0.042, 0.042, 0.041, 0.044, 0.048,
                     0.050, 0.048, 0.047, 0.046, 0.044, 0.041],
    "water_heater": [0.023, 0.021, 0.021, 0.025, 0.027, 0.038, 0.044, 0.039, 0.037,
                     0.037, 0.034, 0.035, 0.035, 0.035, 0.039, 0.043, 0.051, 0.064,
                     0.065, 0.072, 0.073, 0.063, 0.045, 0.034],
}
# ASSUMED annual kWh per end use (Building America / RECS-typical magnitudes).
_END_USE_KWH = {
    "lighting_interior": 900.0, "plug_loads_other": 2200.0, "plug_loads_tv": 400.0,
    "cooking_range": 250.0, "dishwasher": 100.0, "clothes_washer": 60.0,
    "clothes_dryer": 700.0, "refrigerator": 650.0, "water_heater": 2500.0,
}


def nonhvac_shape(elec_water_heat: bool) -> np.ndarray:
    """(24,) kW shape for one average home's non-HVAC load, normalized to its own mean."""
    total = 0.0
    prof = np.zeros(24)
    for k, frac in _SCHED.items():
        if k == "water_heater" and not elec_water_heat:
            continue
        kwh = _END_USE_KWH[k]
        prof += np.asarray(frac) * kwh / 365.0
        total += kwh
    return prof  # kW by hour (fractions sum to 1 per day, so kwh/365 lands in kW)


@dataclass
class HomeParams:
    """Every ASSUMED magnitude in the household model, in one place."""

    ua_kw_per_k_median: float = 0.28       # envelope conductance, kW/K
    ua_log_sigma: float = 0.35
    envelope_multiplier: float = 1.0       # 2.8 sweeps this
    t_balance_heat_c: float = 15.6         # 60F
    t_balance_cool_c: float = 20.0
    cop_cooling: float = 3.6               # ~SEER2 12.3
    ac_share: float = 0.90
    elec_water_heat_share: float = 0.45
    elec_resistance_heat_share: float = 0.12   # existing electric-resistance heated homes
    furnace_fan_kw: float = 0.40
    nonhvac_scale_log_sigma: float = 0.30
    # heat pump
    cop_sink_c: float = 40.0
    cap_ratio_5f: float = 0.75             # cold-climate unit; 2.8 sweeps down to 0.55
    lockout_c: float = -25.0
    defrost_penalty: float = 0.90
    sizing_factor: float = 1.0             # rated heating capacity / design heating load
    hp_pf: float = 0.90
    base_pf: float = 0.98
    ev_pf: float = 0.99
    dc_pf: float = 0.98
    extra: dict = field(default_factory=dict)


@dataclass
class Homes:
    ua: np.ndarray            # (n,) kW/K
    scale: np.ndarray         # (n,) non-HVAC multiplier
    shift: np.ndarray         # (n,) integer hour shift
    has_ac: np.ndarray        # (n,) bool
    elec_wh: np.ndarray       # (n,) bool
    resistance_heat: np.ndarray   # (n,) bool: already all-electric heated
    gas_heated: np.ndarray    # (n,) bool: candidate for heat pump conversion

    def __len__(self) -> int:
        return len(self.ua)


def sample_homes(n: int, rng: np.random.Generator, p: HomeParams) -> Homes:
    ua = rng.lognormal(np.log(p.ua_kw_per_k_median), p.ua_log_sigma, n) * p.envelope_multiplier
    scale = rng.lognormal(0.0, p.nonhvac_scale_log_sigma, n)
    scale /= scale.mean()
    shift = rng.integers(-1, 2, n)
    has_ac = rng.random(n) < p.ac_share
    elec_wh = rng.random(n) < p.elec_water_heat_share
    resistance = rng.random(n) < p.elec_resistance_heat_share
    return Homes(ua, scale, shift, has_ac, elec_wh, resistance, ~resistance)


def base_loads(homes: Homes, temp_c: np.ndarray, p: HomeParams) -> np.ndarray:
    """(n_homes, T) kW of existing (pre-electrification) household load.

    temp_c is a stack of whole days: len(temp_c) must be a multiple of 24.
    """
    t = np.asarray(temp_c, dtype=float)
    if t.size % 24:
        raise ValueError("temp_c must be whole days")
    n_days = t.size // 24
    n = len(homes)
    hours = np.tile(np.arange(24), n_days)

    out = np.zeros((n, t.size))
    for wh in (False, True):
        idx = np.where(homes.elec_wh == wh)[0]
        if not len(idx):
            continue
        shape = nonhvac_shape(wh)
        shifted = np.stack([np.roll(shape, s)[hours] for s in (-1, 0, 1)])
        pick = np.clip(homes.shift[idx] + 1, 0, 2)
        out[idx] = shifted[pick] * homes.scale[idx][:, None]

    cool_kw = np.maximum(t - p.t_balance_cool_c, 0.0)[None, :] * homes.ua[:, None] / p.cop_cooling
    out += cool_kw * homes.has_ac[:, None]

    heat_kw_th = np.maximum(p.t_balance_heat_c - t, 0.0)[None, :] * homes.ua[:, None]
    out += heat_kw_th * homes.resistance_heat[:, None]                      # resistance heat
    heating_now = (heat_kw_th > 0).astype(float)
    out += heating_now * homes.gas_heated[:, None] * p.furnace_fan_kw       # furnace fan
    return out


def hp_cop(temp_c: np.ndarray, p: HomeParams) -> np.ndarray:
    """Staffell 2012 air-source COP regression with a defrost penalty band."""
    dt = p.cop_sink_c - np.asarray(temp_c, dtype=float)
    cop = 6.81 - 0.121 * dt + 0.000630 * dt**2
    cop = np.clip(cop, 1.0, 6.0)
    band = (np.asarray(temp_c) > -7.0) & (np.asarray(temp_c) < 5.0)
    return np.where(band, cop * p.defrost_penalty, cop)


def hp_capacity_ratio(temp_c: np.ndarray, p: HomeParams) -> np.ndarray:
    """Heating capacity as a fraction of the 47F rating (two-point linear, NEEP-shaped)."""
    t = np.asarray(temp_c, dtype=float)
    t47, t5 = 8.33, -15.0
    ratio = 1.0 + (p.cap_ratio_5f - 1.0) * (t47 - t) / (t47 - t5)
    ratio = np.clip(ratio, 0.15, 1.15)
    return np.where(t < p.lockout_c, 0.0, ratio)


def hp_loads(homes: Homes, temp_c: np.ndarray, p: HomeParams, design_t_c: float):
    """(n_homes, T) kW electric if every home converted, plus the backup-resistance share.

    Returns (total_kw, backup_kw, thermal_kwh_per_home).
    """
    t = np.asarray(temp_c, dtype=float)
    q_th = np.maximum(p.t_balance_heat_c - t, 0.0)[None, :] * homes.ua[:, None]  # kW thermal
    rated = homes.ua * max(p.t_balance_heat_c - design_t_c, 1.0) * p.sizing_factor  # kW at 47F
    cap = rated[:, None] * hp_capacity_ratio(t, p)[None, :]
    cop = hp_cop(t, p)[None, :]
    q_hp = np.minimum(q_th, cap)
    backup = np.maximum(q_th - cap, 0.0)                     # resistance, COP 1
    total = q_hp / cop + backup
    return total, backup, q_th.sum(axis=1)
