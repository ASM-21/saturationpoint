"""A feeder state that carries several simultaneous load additions.

This is the object chapter 4 needs and that the three source ideas did not have: one
feeder, one set of design-day hours, and EV + heat pump + point load stacked on it at the
same time, evaluated against the same constraints in the same call.

Time base: 48 hours = the station's winter design day (hours 0-23) followed by its summer
design day (hours 24-47), both real TMY3 days. Hourly, which smooths intra-hour charging
peaks; `xval/ev_des.py` quantifies that smoothing at 1-minute resolution.

Constraints, all steady-state:
  u_line  max branch current / conductor ampacity
  u_xfmr  max service-transformer apparent load / nameplate kVA
  u_volt  (1 - min service voltage) / (1 - 0.95), i.e. voltage drop against ANSI Range A
A feeder is *saturated* when max(u) > 1. "Saturation" in this repo therefore means a
steady-state thermal or voltage limit, never protection coordination, transformer thermal
aging, flicker, or dynamic/ride-through behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import powerflow as pf
from .feeders import (COMMERCIAL_SHAPE, FeederSpec, V_MIN_SERVICE_PU, XFMR_LIMIT_PU,
                      FeederLayout, layout, network, next_standard_kva)
from .loads import HomeParams, base_loads
from .weather import Station

WINTER = slice(0, 24)
SUMMER = slice(24, 48)


def _tan_phi(pf_: float) -> float:
    return float(np.tan(np.arccos(pf_)))


@dataclass
class Evaluation:
    u_line: float
    u_xfmr: float
    u_volt: float
    binding: str
    binding_hour: int
    binding_season: str
    peak_mw: float
    converged: bool
    v_min: float = 1.0
    u_max: float = 0.0
    detail: dict = field(default_factory=dict)

    @property
    def violated(self) -> bool:
        return self.u_max > 1.0


@dataclass
class FeederState:
    spec: FeederSpec
    station: Station
    hp: HomeParams
    lay: FeederLayout
    temps: np.ndarray                 # (48,)
    base_home_kw: np.ndarray          # (n_homes, 48)
    comm_kw: np.ndarray               # (n_nodes, 48)
    hp_home_kw: np.ndarray | None = None      # (n_homes, 48) if every home converted
    hp_backup_kw: np.ndarray | None = None
    ev_home_kw: np.ndarray | None = None      # (n_homes, 48) if every home had an EV
    xfmr_cap_kva: np.ndarray | None = None    # sized in build()
    xfmr_limit: float = XFMR_LIMIT_PU
    v_min_service: float = V_MIN_SERVICE_PU
    extra_ev: dict = field(default_factory=dict)
    amp_cap: float | None = None   # planning cap on branch ampacity (A); robustness only
    thermal: object | None = None  # a shared.thermal.ThermalCriterion: replaces the
                                   # nameplate test with C57.91 hot-spot and aging (R.2)

    # ---------------------------------------------------------------- construction
    @classmethod
    def build(cls, spec: FeederSpec, station: Station, hp: HomeParams | None = None,
              rho_adoption: float = 0.0) -> "FeederState":
        hp = hp or HomeParams()
        lay = layout(spec, hp, rho_adoption=rho_adoption)
        temps = station.design_temps()
        base = base_loads(lay.homes, temps, hp)
        comm = np.zeros((spec.n_nodes, 48))
        comm[spec.comm_node - 1] = spec.comm_peak_kw * np.tile(COMMERCIAL_SHAPE, 2)
        st = cls(spec=spec, station=station, hp=hp, lay=lay, temps=temps,
                 base_home_kw=base, comm_kw=comm)
        base_kva = np.hypot(1.0, _tan_phi(hp.base_pf)) * st._xfmr_sum(base).max(axis=1)
        st.xfmr_cap_kva = next_standard_kva(
            np.maximum(lay.xfmr_cap_kva, base_kva * spec.xfmr_margin))
        return st

    # ---------------------------------------------------------------- aggregation
    def _xfmr_sum(self, home_kw: np.ndarray) -> np.ndarray:
        return np.add.reduceat(home_kw, self.lay.home_xfmr_start, axis=0)

    def _node_sum(self, xfmr_kw: np.ndarray) -> np.ndarray:
        return np.add.reduceat(xfmr_kw, self.lay.xfmr_node_start, axis=0)

    def home_kw(self, ev_pen: float = 0.0, hp_pen: float = 0.0,
                ev_kw: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Return (active kW, reactive kvar) per home for the requested penetrations."""
        p = self.base_home_kw.copy()
        q = p * _tan_phi(self.hp.base_pf)
        if hp_pen > 0:
            if self.hp_home_kw is None:
                raise ValueError("heat pump profiles not attached; call attach_hp()")
            mask = (self.lay.rank_hp < hp_pen / 100.0) & self.lay.homes.gas_heated
            add = self.hp_home_kw * mask[:, None]
            p += add
            q += add * _tan_phi(self.hp.hp_pf)
        if ev_pen > 0:
            prof = self.ev_home_kw if ev_kw is None else ev_kw
            if prof is None:
                raise ValueError("EV profiles not attached; call attach_ev()")
            mask = self.lay.rank_ev < ev_pen / 100.0
            add = prof * mask[:, None]
            p += add
            q += add * _tan_phi(self.hp.ev_pf)
        return p, q


def evaluate(state: FeederState, ev_pen: float = 0.0, hp_pen: float = 0.0,
             dc_mw: float = 0.0, dc_node: int | None = None,
             dc_profile: np.ndarray | None = None,
             ev_kw: np.ndarray | None = None,
             extra_node_kw: np.ndarray | None = None) -> Evaluation:
    """Evaluate all constraints with EV, heat pump and point load stacked together."""
    spec = state.spec
    p_home, q_home = state.home_kw(ev_pen, hp_pen, ev_kw=ev_kw)
    p_x, q_x = state._xfmr_sum(p_home), state._xfmr_sum(q_home)
    s_x = np.hypot(p_x, q_x)
    u_x = s_x / state.xfmr_cap_kva[:, None]

    p_node = state._node_sum(p_x) + state.comm_kw
    q_node = state._node_sum(q_x) + state.comm_kw * _tan_phi(state.hp.base_pf)
    if extra_node_kw is not None:
        p_node = p_node + extra_node_kw
        q_node = q_node + extra_node_kw * _tan_phi(state.hp.base_pf)
    if dc_mw > 0:
        node = (dc_node or spec.dc_node) - 1
        prof = np.ones(48) if dc_profile is None else np.asarray(dc_profile, dtype=float)
        p_node[node] += dc_mw * 1000.0 * prof
        q_node[node] += dc_mw * 1000.0 * prof * _tan_phi(state.hp.dc_pf)

    s_pu = (p_node.T + 1j * q_node.T) / 1000.0 / pf.S_BASE_MVA      # (48, n_nodes)
    net = network(spec)
    v, j, converged = pf.solve(net, s_pu)
    amps = pf.branch_amps(j)
    amp_lim = net.amp if state.amp_cap is None else np.minimum(net.amp, state.amp_cap)
    u_line_mat = amps / amp_lim[None, :]

    v_node = np.abs(v)                                              # (48, n_nodes)
    v_service = v_node[:, state.lay.xfmr_node - 1] - spec.lv_drop_pu * u_x.T
    u_volt_mat = (1.0 - v_service) / (1.0 - state.v_min_service)
    if state.thermal is None:
        u_x_mat = u_x.T / state.xfmr_limit
    else:
        from .thermal import utilization
        u_x_mat = np.vstack([utilization(u_x[:, sl], state.temps[sl], state.thermal)[0]
                             for sl in (WINTER, SUMMER)])

    u_line, u_xfmr, u_volt = float(u_line_mat.max()), float(u_x_mat.max()), float(u_volt_mat.max())
    share_over = float((u_x_mat.max(axis=0) > 1.0).mean())
    us = {"line_thermal": u_line, "xfmr_thermal": u_xfmr, "voltage": u_volt}
    binding = max(us, key=us.get)
    mats = {"line_thermal": u_line_mat, "xfmr_thermal": u_x_mat, "voltage": u_volt_mat}
    mat = mats[binding]
    hour = int(np.unravel_index(np.argmax(mat), mat.shape)[0])
    peak_mw = float(p_node.sum(axis=0).max() / 1000.0)
    by_season = {}
    for name, sl in (("winter", WINTER), ("summer", SUMMER)):
        su = {k: float(m[sl].max()) for k, m in mats.items()}
        by_season[name] = {"u_max": max(su.values()), "binding": max(su, key=su.get), **su}
    return Evaluation(
        u_line=u_line, u_xfmr=u_xfmr, u_volt=u_volt, binding=binding, binding_hour=hour,
        binding_season="winter" if hour < 24 else "summer", peak_mw=peak_mw,
        converged=bool(converged), v_min=float(v_service.min()), u_max=max(us.values()),
        detail={"node_kw_peak": float(p_node.sum(axis=0).max()), "season": by_season,
                "u_hour": np.maximum(np.maximum(u_line_mat.max(axis=1), u_x_mat.max(axis=1)),
                                     u_volt_mat.max(axis=1)),
                "xfmr_share_over": share_over,
                "xfmr_k_max": float(u_x.max()),
                "xfmr_k_max_season": "winter" if int(np.argmax(u_x.max(axis=0))) < 24
                                     else "summer"},
    )


# ------------------------------------------------------------------ load attachment

def attach_hp(state: FeederState) -> FeederState:
    """Attach the per-home heat-pump profile (what each home would draw if converted)."""
    from .loads import hp_loads
    total, backup, _ = hp_loads(state.lay.homes, state.temps, state.hp,
                                state.station.design_temp_99pct())
    # a converted home stops drawing its old furnace fan / resistance heat
    from .loads import nonhvac_shape  # noqa: F401  (kept for symmetry of provenance)
    q_th = np.maximum(state.hp.t_balance_heat_c - state.temps, 0.0)
    old = (q_th > 0)[None, :] * state.hp.furnace_fan_kw
    state.hp_home_kw = np.maximum(total - old, 0.0)
    state.hp_backup_kw = backup
    return state


def feeder_base_kw(state: FeederState) -> np.ndarray:
    """(48,) aggregate existing feeder load, homes plus commercial."""
    return state.base_home_kw.sum(axis=0) + state.comm_kw.sum(axis=0)


def attach_ev(state: FeederState, strategy: str, params=None, seed: int | None = None,
              stats: dict | None = None) -> FeederState:
    """Attach the per-home EV profile for one charging strategy."""
    from .evsessions import EVParams, charging_profiles, sample_fleet
    params = params or EVParams()
    rng = np.random.default_rng(state.spec.seed if seed is None else seed)
    fleet = sample_fleet(len(state.lay.homes), rng, params, stats=stats)
    base = feeder_base_kw(state)
    state.ev_home_kw = charging_profiles(fleet, strategy, params, base_kw=base, rng=rng)
    state.extra_ev = {"strategy": strategy, "fleet": fleet, "params": params}
    return state
