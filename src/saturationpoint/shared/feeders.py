"""The shared feeder population. Every chapter uses this and only this.

Method, not data: this is a re-implementation of the population-sampling approach used in
the author's earlier `hc-sweep` audit (continuous parameter box, rejection sampling on
baseline feasibility, half the population with a regulated substation and half with an
explicit source impedance). hc-sweep is not published, so nothing is imported from it and
the parameter box below is this repo's own; the transferable part was the methodology.
Two traps that audit found are carried over deliberately:

* a substation modeled as an ideal slack bus makes source strength irrelevant, so half
  the population instead carries an explicit Thevenin impedance behind the bus;
* sampling a box and keeping only feasible draws biases the population (58% of draws were
  rejected there). The acceptance rate here is recorded and published, not hidden. The
  rejected draws are overwhelmingly long, high-impedance feeders that fail on baseline
  undervoltage, which a real utility would fix with a mid-line regulator this model does
  not have, so the population skews short. Stated in THREATS, not patched over.

Service transformers are sized the way a planner sizes them: at least `kva_per_home` per
connected home, and never below the feeder's own baseline transformer peak times
`xfmr_margin`. Without that rule the screen rejects cold-climate feeders (which carry real
existing resistance heating) at several times the rate of mild ones and the population
quietly stops being national.

Scope: 12.47 kV three-phase radial trunk, lumped loads, no mid-line regulator, no
capacitor banks, steady state only. A feeder here is a *representative synthetic US
feeder*, not any specific utility's feeder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field

import numpy as np

from ..paths import DERIVED
from . import powerflow as pf
from .loads import HomeParams, Homes, sample_homes
from .weather import Station, load_stations

# r, x (ohm/km), ampacity (A). Typical ACSR values, Kersting-style conductor tables.
CONDUCTORS = [
    ("795 ACSR", 0.0882, 0.38, 900.0),
    ("477 ACSR", 0.1434, 0.40, 670.0),
    ("336 ACSR", 0.2006, 0.41, 530.0),
    ("4/0 ACSR", 0.3676, 0.44, 340.0),
    ("1/0 ACSR", 0.6957, 0.47, 230.0),
]

# Commercial/small-industrial daily shape (ASSUMED, daytime-peaking), normalized to peak 1.
COMMERCIAL_SHAPE = np.array([
    0.30, 0.28, 0.27, 0.27, 0.28, 0.32, 0.45, 0.62, 0.82, 0.93, 0.98, 1.00,
    0.99, 1.00, 0.98, 0.95, 0.88, 0.78, 0.66, 0.56, 0.48, 0.42, 0.37, 0.33])

V_MIN_SERVICE_PU = 0.95      # ANSI C84.1 Range A lower limit, at the service
XFMR_LIMIT_PU = 1.0          # nameplate; falsification sweeps 1.2 (short-term loading)

# Standard single-phase distribution transformer ratings (kVA). Sizing to the next
# standard size up is what gives a real transformer its diversity headroom; sizing
# continuously to the connected peak gives every unit zero headroom and makes the first
# EV on the worst transformer the saturation point, which is an artifact, not a finding.
STANDARD_KVA = np.array([15.0, 25.0, 37.5, 50.0, 75.0, 100.0, 167.0, 250.0, 333.0, 500.0])


def next_standard_kva(kva):
    kva = np.asarray(kva, dtype=float)
    idx = np.searchsorted(STANDARD_KVA, kva)
    idx = np.clip(idx, 0, len(STANDARD_KVA) - 1)
    out = STANDARD_KVA[idx]
    return np.where(kva > STANDARD_KVA[-1], kva, out)


@dataclass
class FeederSpec:
    fid: int
    mode: str                     # "regulated" | "source_z"
    n_nodes: int
    length_km: float
    cond_start: int
    n_homes: int
    comm_peak_kw: float
    comm_node: int
    share: list                   # home allocation across nodes
    homes_per_xfmr: int
    kva_per_home: float
    xfmr_margin: float
    lv_drop_pu: float
    v_source: float
    z_src_r: float
    z_src_x: float
    station_key: str
    seed: int
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def dc_node(self) -> int:
        """Reference node for a point-load interconnection: 60% down the trunk."""
        return max(1, int(round(0.6 * self.n_nodes)))


def sample_spec(fid: int, mode: str, station_key: str, rng: np.random.Generator) -> FeederSpec:
    n_nodes = int(rng.integers(8, 25))
    share = rng.dirichlet(np.full(n_nodes, 2.0))
    if mode == "source_z":
        sc_mva = float(rng.uniform(80, 900))
        xfmr_mva = float(rng.uniform(10, 40))
        x_r = float(rng.uniform(6, 14))
        z_mag = pf.S_BASE_MVA / sc_mva + 0.08 * (pf.S_BASE_MVA / xfmr_mva)
        ang = np.arctan(x_r)
        z_r, z_x = z_mag * np.cos(ang), z_mag * np.sin(ang)
    else:
        z_r = z_x = 0.0
        sc_mva = xfmr_mva = x_r = float("nan")
    return FeederSpec(
        fid=fid, mode=mode, n_nodes=n_nodes,
        length_km=float(rng.uniform(2.0, 18.0)),
        cond_start=int(rng.integers(0, 3)),
        n_homes=int(rng.integers(400, 2401)),
        comm_peak_kw=float(rng.uniform(0.0, 2500.0)),
        comm_node=int(rng.integers(1, n_nodes + 1)),
        share=[float(s) for s in share],
        homes_per_xfmr=int(rng.integers(4, 11)),
        kva_per_home=float(rng.uniform(4.0, 8.0)),
        xfmr_margin=float(rng.uniform(1.05, 1.50)),
        lv_drop_pu=float(rng.uniform(0.020, 0.045)),
        v_source=float(rng.uniform(1.02, 1.05)),
        z_src_r=z_r, z_src_x=z_x, station_key=station_key, seed=fid * 7919 + 13,
        extra={"sc_mva": sc_mva, "xfmr_mva": xfmr_mva, "x_r": x_r},
    )


def network(spec: FeederSpec) -> pf.Network:
    seg = spec.length_km / spec.n_nodes
    idx = np.arange(spec.n_nodes)
    zone = np.where(idx < 0.40 * spec.n_nodes, 0, np.where(idx < 0.75 * spec.n_nodes, 1, 2))
    ci = np.clip(spec.cond_start + zone, 0, len(CONDUCTORS) - 1)
    r = np.array([CONDUCTORS[i][1] for i in ci]) * seg
    x = np.array([CONDUCTORS[i][2] for i in ci]) * seg
    amp = np.array([CONDUCTORS[i][3] for i in ci])
    return pf.Network(z_pu=(r + 1j * x) / pf.Z_BASE_OHM, amp=amp,
                      v_source=spec.v_source, z_src_pu=complex(spec.z_src_r, spec.z_src_x))


@dataclass
class FeederLayout:
    """Deterministic expansion of a spec into homes, transformers and nodes."""

    spec: FeederSpec
    homes: Homes
    home_xfmr_start: np.ndarray    # reduceat offsets, homes sorted by transformer
    xfmr_node_start: np.ndarray    # reduceat offsets, transformers sorted by node
    xfmr_cap_kva: np.ndarray
    xfmr_node: np.ndarray
    home_node: np.ndarray
    rank_ev: np.ndarray            # (n_homes,) nested adoption ranks
    rank_hp: np.ndarray
    n_xfmr: int


def layout(spec: FeederSpec, hp: HomeParams, rho_adoption: float = 0.0) -> FeederLayout:
    rng = np.random.default_rng(spec.seed)
    counts = np.maximum(1, np.round(np.asarray(spec.share) * spec.n_homes).astype(int))
    home_node = np.repeat(np.arange(1, spec.n_nodes + 1), counts)
    n_homes = len(home_node)
    homes = sample_homes(n_homes, rng, hp)

    xfmr_id = np.zeros(n_homes, dtype=int)
    nxt, xf_node = 0, []
    for node in range(1, spec.n_nodes + 1):
        idx = np.where(home_node == node)[0]
        groups = np.ceil(len(idx) / spec.homes_per_xfmr).astype(int)
        assign = np.minimum((np.arange(len(idx)) // spec.homes_per_xfmr), groups - 1)
        xfmr_id[idx] = nxt + assign
        xf_node.extend([node] * groups)
        nxt += groups
    xfmr_node = np.asarray(xf_node)
    sizes = np.bincount(xfmr_id, minlength=nxt)
    cap = sizes * spec.kva_per_home

    order = np.argsort(xfmr_id, kind="stable")
    homes = Homes(homes.ua[order], homes.scale[order], homes.shift[order],
                  homes.has_ac[order], homes.elec_wh[order],
                  homes.resistance_heat[order], homes.gas_heated[order])
    home_node = home_node[order]
    xf_sorted = xfmr_id[order]
    starts = np.searchsorted(xf_sorted, np.arange(nxt))
    node_starts = np.searchsorted(xfmr_node, np.arange(1, spec.n_nodes + 1))

    u = rng.random(n_homes)
    v = rng.random(n_homes)
    # rho couples EV and heat-pump adoption order (Gaussian copula on the ranks).
    if rho_adoption:
        from scipy.stats import norm
        z1, z2 = norm.ppf(np.clip(u, 1e-6, 1 - 1e-6)), norm.ppf(np.clip(v, 1e-6, 1 - 1e-6))
        v = norm.cdf(rho_adoption * z1 + np.sqrt(max(0.0, 1 - rho_adoption**2)) * z2)
    return FeederLayout(spec, homes, starts, node_starts, cap, xfmr_node, home_node,
                        u, v, nxt)


def baseline_ok(spec: FeederSpec, hp: HomeParams, station: Station,
                margin: float = 0.95) -> tuple[bool, dict]:
    """Feasibility screen: existing load only, both design days, with headroom `margin`."""
    from .feeder_state import FeederState, evaluate

    st = FeederState.build(spec, station, hp)
    ev = evaluate(st)
    ok = (ev.u_line <= margin and ev.u_xfmr <= margin and ev.u_volt <= margin and ev.converged)
    return ok, {"u_line": ev.u_line, "u_xfmr": ev.u_xfmr, "u_volt": ev.u_volt,
                "peak_mw": ev.peak_mw}


def build_population(n_per_mode: int = 150, seed: int = 20260917,
                     hp: HomeParams | None = None, max_draws: int = 40000):
    """Rejection-sample the parameter box until `n_per_mode` feeders of each mode pass."""
    hp = hp or HomeParams()
    stations = load_stations()
    keys = sorted(stations)
    rng = np.random.default_rng(seed)
    accepted: list[FeederSpec] = []
    draws = {"regulated": 0, "source_z": 0}
    fid = 0
    for mode in ("regulated", "source_z"):
        got = 0
        while got < n_per_mode and draws[mode] < max_draws:
            key = keys[fid % len(keys)]
            spec = sample_spec(fid, mode, key, rng)
            draws[mode] += 1
            ok, _ = baseline_ok(spec, hp, stations[key])
            if ok:
                accepted.append(spec)
                got += 1
                fid += 1
            else:
                fid += 1
        if got < n_per_mode:
            raise RuntimeError(f"only {got} feasible {mode} feeders in {max_draws} draws")
    meta = {"seed": seed, "n_per_mode": n_per_mode, "draws": draws,
            "acceptance_rate": {m: n_per_mode / draws[m] for m in draws}}
    return accepted, meta


def population_path() -> "object":
    return DERIVED / "population.json"


def save_population(specs: list[FeederSpec], meta: dict) -> None:
    with open(population_path(), "w") as fh:
        json.dump({"meta": meta, "feeders": [s.to_dict() for s in specs]}, fh)


def load_population(limit: int | None = None) -> tuple[list[FeederSpec], dict]:
    p = population_path()
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run python scripts/run_all.py population")
    with open(p) as fh:
        blob = json.load(fh)
    specs = [FeederSpec(**f) for f in blob["feeders"]]
    if limit:
        # keep both modes represented when subsetting
        reg = [s for s in specs if s.mode == "regulated"][: limit // 2]
        src = [s for s in specs if s.mode == "source_z"][: limit - limit // 2]
        specs = reg + src
    return specs, blob["meta"]
