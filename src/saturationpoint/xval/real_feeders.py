"""Track V.2: the saturation metric on public utility-derived feeder models.

Added after the literature review, which named representativeness as the repo's largest
gap. The circuits are EPRI's test circuits Ckt5, Ckt7, Ckt24, J1, K1 and M1 and the IEEE
8500-node test feeder, as distributed with OpenDSS in dss-extensions/electricdss-tst
(BSD-3-Clause, Copyright EPRI and DSS-Extensions contributors). EPRI built them from real
utility feeders and sanitized them for public use. `scripts/fetch_data.py --feeders`
fetches them at a pinned commit; they are not redistributed here. They are solved with
OpenDSS through opendssdirect.py (`pip install -e ".[validation]"`).

The same metric, applied the same way as in chapter 1:
  * base load: every customer site keeps the circuit's own allocated peak and follows the
    expected household profile over the same two design days at one reference station
    (Baltimore-Washington, ASHRAE zone 4, the largest zone group in the population), so
    each circuit reaches its allocated peak at the hour the synthetic homes peak;
  * EV load: the same ACN-calibrated fleet model and timing as chapter 1, one vehicle per
    customer in a random adoption order;
  * constraints: service-area transformer loading above nameplate, rated primary line
    current above its normal rating, customer voltage below 0.95 pu (ANSI Range A);
  * loads stay constant-power down to 0.80 pu, as in the synthetic model.

What is NOT the same, and is the point of the exercise: real phase imbalance, laterals,
secondaries, regulators, capacitors and real transformer sizes, and no feasibility screen.

Handling decisions, each found necessary while building this:
  * Service areas. Ckt7 serves customers from three-phase banks of single-phase units
    sharing one secondary bus, so "customers per transformer" and transformer loading are
    computed per connected secondary network, rated at the summed kVA of the units that
    feed it.
  * Customers are counted per site (a bus carrying customer load), because the IEEE
    8500-node feeder models each customer as two 120 V half-loads on one secondary bus.
  * Ratings. OpenDSS gives a line with no rating a default 400 A. M1 and the IEEE 8500
    feeder leave most primary lines at that default (397 kcmil ACSR in the 8500 feeder is
    rated far above it), so lines at exactly 400 A are treated as unrated, excluded from
    the thermal criterion and reported separately.
  * Units. M1 gives line lengths with no unit; its line codes are annotated in ohms per
    1000 ft, so its lengths are read as kft. Reach is measured over a graph in which
    transformers (including series regulators) are zero-length edges, because a graph of
    lines alone cuts the IEEE 8500 trunk at its first regulator.
  * Controls. Regulator taps and capacitor states are restored to the solved peak case
    before every snapshot, so no result depends on the order snapshots were solved in.
  * Draws. Every random component (adoption order, vehicle fleet, staggered group) has its
    own seeded stream, and every saturation is the median of 12 independent draws, because
    one draw on one feeder is noise.
  * Which circuits get the EV test. Only circuits that model individual customers: Ckt7's
    loads are aggregated at its service transformers (up to 222 kW per load) and K1's
    carry several customers per load, so both are used for structure only.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..paths import RAW
from ..provenance import MEASURED, MODELED, Result
from ..shared import evsessions as evs
from ..shared.loads import HomeParams, base_loads, sample_homes
from ..shared.weather import load_stations

REPO_URL = "https://github.com/dss-extensions/electricdss-tst.git"
PINNED_COMMIT = "3b208397160213cae4a9e2d0a7d1aa3528ce26e1"      # 2024-06-24
SPARSE_PATHS = ("/License.txt", "/README.md", "/Version8/Distrib/EPRITestCircuits/",
                "/Version8/Distrib/IEEETestCases/8500-Node/")
DEFAULT_ROOT = RAW / "electricdss-tst"
REFERENCE_STATION = "baltimore_washington"
N_DRAWS = 12
CHECK_HOURS = 12              # highest-demand design-day hours checked at each adoption level
SHARE_THRESHOLD = 0.05        # same 5%-of-transformers criterion as chapter 1
UNRATED_AMPS = 400.0          # OpenDSS default normamps
TAN_EV = math.tan(math.acos(0.99))
STAGGER_STARTS = (21, 22, 23, 0)
LN_KV_PRIMARY = 0.6           # bus kV base (line-to-neutral) at or above which a bus is primary
_UNITS_KM = {1: 1.609344, 2: 0.3048, 3: 1.0, 4: 0.001, 5: 0.0003048, 6: 2.54e-5,
             7: 1e-5, 8: 1e-6}


@dataclass(frozen=True)
class CircuitDef:
    key: str
    master: str
    voltage_class: str
    ev_test: bool
    unitless_length: str | None = None
    note: str = ""
    customers_in_model: bool = True     # False: loads are not one per customer and the
                                        # model sets no NumCust, so customers are unknown


CIRCUITS = (
    CircuitDef("EPRI Ckt5", "Version8/Distrib/EPRITestCircuits/ckt5/Master_ckt5.dss",
               "12.47 kV", True),
    CircuitDef("EPRI Ckt7", "Version8/Distrib/EPRITestCircuits/ckt7/Master_ckt7.dss",
               "12.47 kV", False, note="loads aggregated at service transformers",
               customers_in_model=False),
    CircuitDef("EPRI Ckt24", "Version8/Distrib/EPRITestCircuits/ckt24/master_ckt24.dss",
               "34.5 kV", True, note="a higher voltage class than the population"),
    CircuitDef("EPRI J1", "Version8/Distrib/EPRITestCircuits/epri_dpv/J1/Master_noPV.dss",
               "12.47 kV", True),
    CircuitDef("EPRI K1", "Version8/Distrib/EPRITestCircuits/epri_dpv/K1/Master_NoPV.dss",
               "13.2 kV", False, note="several customers per load"),
    CircuitDef("EPRI M1", "Version8/Distrib/EPRITestCircuits/epri_dpv/M1/Master_NoPV.dss",
               "12.47 kV", True, unitless_length="kft"),
    CircuitDef("IEEE 8500-node", "Version8/Distrib/IEEETestCases/8500-Node/Master-unbal.dss",
               "12.47 kV", True),
)


SHELL_COMMAND = re.compile(r"(?im)^\s*doscmd\b")


def refuse_shell_commands(folder: Path) -> None:
    """The circuit scripts are third-party input and OpenDSS can run a shell command from
    one (DOScmd); refuse to compile a folder whose scripts contain one."""
    for f in Path(folder).rglob("*"):
        if f.is_file() and f.suffix.lower() in (".dss", ".txt") and \
                SHELL_COMMAND.search(f.read_text(errors="replace")):
            raise RuntimeError(f"{f}: contains a DOScmd shell command; refusing to compile")


def reference_shape(station_key: str = REFERENCE_STATION, n: int = 4000,
                    seed: int = 7) -> np.ndarray:
    """(48,) expected household base profile on the station's design days, peak = 1."""
    st = load_stations()[station_key]
    hp = HomeParams()
    homes = sample_homes(n, np.random.default_rng(seed), hp)
    prof = base_loads(homes, st.design_temps(), hp).mean(axis=0)
    return prof / prof.max()


def _cplx(flat) -> np.ndarray:
    a = np.asarray(flat)
    if np.iscomplexobj(a):
        return a.ravel()
    return a.reshape(-1, 2) @ np.array([1.0, 1j])


def _mag(flat_mag_ang) -> np.ndarray:
    a = np.asarray(flat_mag_ang)
    if np.iscomplexobj(a):
        return np.abs(a.ravel())
    return a.reshape(-1, 2)[:, 0]


@dataclass
class Snapshot:
    area_u: np.ndarray          # loading of each service area (S / summed kVA)
    unit_u: np.ndarray          # loading of each service transformer on its own
    line_u: np.ndarray          # rated primary lines, current / normal rating
    unrated_u: np.ndarray       # primary lines at the 400 A default, current / 400
    v: np.ndarray               # customer node voltages, pu
    converged: bool


@dataclass
class RealFeeder:
    """One compiled circuit plus everything needed to load it hour by hour."""

    cdef: CircuitDef
    root: Path
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        import opendssdirect as dss

        self.dss = dss
        self.held_snapshots = 0
        self.snapshots = 0
        refuse_shell_commands((self.root / self.cdef.master).parent)
        dss.Text.Command("clear")
        dss.Text.Command(f'compile "{self.root / self.cdef.master}"')
        for cmd in ("set maxiterations=100", "set maxcontroliter=200",
                    "set controlmode=static", "set mode=snap", "set loadmult=1",
                    "batchedit load..* vminpu=0.80 vmaxpu=1.20"):
            dss.Text.Command(cmd)
        dss.Solution.Solve()
        if not dss.Solution.Converged():
            raise RuntimeError(f"{self.cdef.key}: base case did not converge")
        self._index_buses()
        self._index_loads()
        self._index_pd()
        self._index_controls()
        self._graph_stats()

    # ------------------------------------------------------------------ indexing
    def _index_buses(self) -> None:
        dss = self.dss
        self.bus_names = [b.lower() for b in dss.Circuit.AllBusNames()]
        kvb = []
        for b in self.bus_names:
            dss.Circuit.SetActiveBus(b)
            kvb.append(dss.Bus.kVBase())
        self.bus_kv = dict(zip(self.bus_names, kvb))

    def _index_loads(self) -> None:
        dss = self.dss
        names, kw, kvar, bus, ncust, is_cust = [], [], [], [], [], []
        i = dss.Loads.First()
        while i:
            names.append(dss.Loads.Name())
            kw.append(dss.Loads.kW())
            kvar.append(dss.Loads.kvar())
            b = dss.CktElement.BusNames()[0].split(".")[0].lower()
            bus.append(b)
            ncust.append(max(1, int(dss.Loads.NumCust())))
            is_cust.append(dss.Loads.kV() < 1.0)
            i = dss.Loads.Next()
        self.load_kw = np.array(kw)
        self.load_kvar = np.array(kvar)
        self.load_bus = bus
        self.load_is_cust = np.array(is_cust)
        self.n_loads = len(names)
        # customer sites: buses carrying customer load; customers at a site = the largest
        # NumCust among its loads (two 120 V half-loads of one customer count once)
        sites: dict[str, list[int]] = {}
        for k, (b, c) in enumerate(zip(bus, is_cust)):
            if c:
                sites.setdefault(b, []).append(k)
        self.site_names = list(sites)
        self.site_loads = [sites[s] for s in self.site_names]
        self.site_customers = np.array([max(ncust[k] for k in ld) for ld in self.site_loads])
        self.site_kw = np.array([self.load_kw[ld].sum() for ld in self.site_loads])
        self.individual_customers = bool(np.all(np.array(ncust)[self.load_is_cust] == 1))
        from scipy.sparse import csr_matrix
        r, c, v = [], [], []
        for si, ld in enumerate(self.site_loads):
            tot = max(float(self.load_kw[ld].sum()), 1e-9)
            for k in ld:
                r.append(k)
                c.append(si)
                v.append(self.load_kw[k] / tot if tot > 1e-9 else 1.0 / len(ld))
        self.site_to_load = csr_matrix((v, (r, c)), shape=(self.n_loads, len(self.site_loads)))
        # customer voltage nodes: phase nodes (1-3) of customer sites
        node_names = [n.lower() for n in dss.Circuit.AllNodeNames()]
        site_set = set(self.site_names)
        idx = []
        for j, n in enumerate(node_names):
            b, _, ph = n.partition(".")
            if b in site_set and ph in ("1", "2", "3"):
                idx.append(j)
        self.cust_nodes = np.array(idx, dtype=int)

    def _index_pd(self) -> None:
        dss = self.dss
        names = [n.lower() for n in dss.PDElements.AllNames()]
        nterm = np.asarray(dss.PDElements.AllNumTerminals(), dtype=int)
        ncond = np.asarray(dss.PDElements.AllNumConductors(), dtype=int)
        nph = np.asarray(dss.PDElements.AllNumPhases(), dtype=int)
        size = nterm * ncond
        offset = np.concatenate([[0], np.cumsum(size)[:-1]])
        pos = {n: k for k, n in enumerate(names)}

        # service transformers: high side >= 1 kV, lowest winding below 1 kV
        xf_off, xf_nc, xf_kva, xf_lvbus = [], [], [], []
        self.n_transformers = 0
        i = dss.Transformers.First()
        while i:
            self.n_transformers += 1
            nw = dss.Transformers.NumWindings()
            kvs, buses = [], dss.CktElement.BusNames()
            for w in range(1, nw + 1):
                dss.Transformers.Wdg(w)
                kvs.append(dss.Transformers.kV())
            dss.Transformers.Wdg(1)
            kva = dss.Transformers.kVA()
            if max(kvs) >= 1.0 and min(kvs) < 1.0:
                k = pos["transformer." + dss.Transformers.Name().lower()]
                lo = int(np.argmin(kvs))
                xf_off.append(offset[k])
                xf_nc.append(ncond[k])
                xf_kva.append(kva)
                xf_lvbus.append(buses[lo].split(".")[0].lower())
            i = dss.Transformers.Next()
        self.xf_off = np.array(xf_off, dtype=int)
        self.xf_nc = np.array(xf_nc, dtype=int)
        self.xf_kva = np.array(xf_kva, dtype=float)

        # service areas: connected secondary (low-voltage) networks
        lv = {b for b, kv in self.bus_kv.items() if 0.0 < kv < LN_KV_PRIMARY}
        parent = {b: b for b in lv}

        def find(b):
            while parent[b] != b:
                parent[b] = parent[parent[b]]
                b = parent[b]
            return b

        line_rows = []
        i = dss.Lines.First()
        while i:
            b1 = dss.Lines.Bus1().split(".")[0].lower()
            b2 = dss.Lines.Bus2().split(".")[0].lower()
            if b1 in lv and b2 in lv:
                r1, r2 = find(b1), find(b2)
                if r1 != r2:
                    parent[r1] = r2
            line_rows.append((dss.Lines.Name().lower(), b1, b2, dss.Lines.NormAmps(),
                              bool(dss.Lines.IsSwitch()), dss.Lines.Length(),
                              int(dss.Lines.Units()), dss.Lines.LineCode()))
            i = dss.Lines.Next()
        roots = sorted({find(b) for b in xf_lvbus if b in parent})
        area_of_root = {r: a for a, r in enumerate(roots)}
        self.xf_area = np.array([area_of_root.get(find(b), -1) if b in parent else -1
                                 for b in xf_lvbus], dtype=int)
        self.n_areas = len(roots)
        self.area_kva = np.bincount(self.xf_area[self.xf_area >= 0],
                                    weights=self.xf_kva[self.xf_area >= 0],
                                    minlength=self.n_areas)
        site_area = np.array([area_of_root.get(find(s), -1) if s in parent else -1
                              for s in self.site_names], dtype=int)
        self.area_customers = np.bincount(site_area[site_area >= 0],
                                          weights=self.site_customers[site_area >= 0],
                                          minlength=self.n_areas)
        self.sites_without_area = int((site_area < 0).sum())

        # primary lines (bus1 at primary voltage, not a switch, not a dummy rating)
        ln_off, ln_nph, ln_amp, un_off, un_nph = [], [], [], [], []
        self.lines = line_rows
        for name, b1, b2, amps, sw, length, units, code in line_rows:
            if sw or self.bus_kv.get(b1, 0.0) < LN_KV_PRIMARY or amps >= 9999:
                continue
            k = pos["line." + name]
            if amps == UNRATED_AMPS:
                un_off.append(offset[k])
                un_nph.append(nph[k])
            else:
                ln_off.append(offset[k])
                ln_nph.append(nph[k])
                ln_amp.append(amps)
        self.ln_off = np.array(ln_off, dtype=int)
        self.ln_nph = np.array(ln_nph, dtype=int)
        self.ln_amp = np.array(ln_amp, dtype=float)
        self.un_off = np.array(un_off, dtype=int)
        self.un_nph = np.array(un_nph, dtype=int)

    def _index_controls(self) -> None:
        dss = self.dss
        self.regs = []
        i = dss.RegControls.First()
        while i:
            self.regs.append((dss.RegControls.Transformer(), dss.RegControls.Winding()))
            i = dss.RegControls.Next()
        self.reg_taps = []
        for xf, w in self.regs:
            dss.Transformers.Name(xf)
            dss.Transformers.Wdg(w)
            self.reg_taps.append(dss.Transformers.Tap())
        self.cap_states = []
        i = dss.Capacitors.First()
        while i:
            self.cap_states.append((dss.Capacitors.Name(), list(dss.Capacitors.States())))
            i = dss.Capacitors.Next()

    def _restore_controls(self) -> None:
        dss = self.dss
        for (xf, w), tap in zip(self.regs, self.reg_taps):
            dss.Transformers.Name(xf)
            dss.Transformers.Wdg(w)
            dss.Transformers.Tap(tap)
        for name, states in self.cap_states:
            dss.Capacitors.Name(name)
            dss.Capacitors.States(states)

    def _graph_stats(self) -> None:
        """Primary reach from the source and total primary length, in km."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import dijkstra

        dss = self.dss
        idx = {b: k for k, b in enumerate(self.bus_names)}
        edges: dict[tuple[int, int], float] = {}

        def add(a: int, b: int, km: float) -> None:
            if a == b:
                return
            key = (min(a, b), max(a, b))
            edges[key] = min(edges.get(key, np.inf), max(km, 1e-9))

        unitless = 0
        unitless_max = 0.0
        primary_km = 0.0
        line_km = {}
        for name, b1, b2, amps, sw, length, units, code in self.lines:
            if units == 0:
                unitless += 1
                unitless_max = max(unitless_max, float(length))
                if self.cdef.unitless_length == "kft":
                    units = 2
            km = length * _UNITS_KM.get(units, 0.0)
            line_km[name] = km
            if (self.bus_kv.get(b1, 0.0) >= LN_KV_PRIMARY
                    and self.bus_kv.get(b2, 0.0) >= LN_KV_PRIMARY):
                primary_km += km
        # every power-delivery element is an edge: lines carry their length, everything
        # else (transformers, series regulators, reactors, switches) is zero-length
        i = dss.PDElements.First()
        while i:
            full = dss.PDElements.Name().lower()
            kind, _, name = full.partition(".")
            bs = [b.split(".")[0].lower() for b in dss.CktElement.BusNames()]
            km = line_km.get(name, 0.0) if kind == "line" else 0.0
            for other in bs[1:]:
                if bs[0] in idx and other in idx:
                    add(idx[bs[0]], idx[other], km)
            i = dss.PDElements.Next()
        dss.Vsources.First()
        src = dss.CktElement.BusNames()[0].split(".")[0].lower()
        keys = list(edges)
        rows = [a for a, _ in keys] + [b for _, b in keys]
        cols = [b for _, b in keys] + [a for a, _ in keys]
        w = [edges[k] for k in keys] * 2
        g = coo_matrix((w, (rows, cols)), shape=(len(idx), len(idx))).tocsr()
        dist = dijkstra(g, indices=idx[src])
        prim = np.array([self.bus_kv[b] >= LN_KV_PRIMARY for b in self.bus_names])
        reach = dist[prim & np.isfinite(dist)]
        self.reach_km = float(reach.max()) if len(reach) else float("nan")
        self.primary_km = float(primary_km)
        self.unitless_lines = unitless
        self.unitless_max_length = unitless_max

    # ------------------------------------------------------------------ solving
    def snapshot(self, load_kw: np.ndarray, load_kvar: np.ndarray) -> Snapshot:
        dss = self.dss
        self.snapshots += 1
        self._restore_controls()
        k = 0
        i = dss.Loads.First()
        while i:
            dss.Loads.kW(float(load_kw[k]))
            dss.Loads.kvar(float(load_kvar[k]))
            k += 1
            i = dss.Loads.Next()
        ok = self._solve()
        p = _cplx(dss.PDElements.AllPowers())
        cur = _mag(dss.PDElements.AllCurrentsMagAng())
        s_unit = np.array([p[o:o + n].sum() for o, n in zip(self.xf_off, self.xf_nc)])
        area_s = np.zeros(self.n_areas, dtype=complex)
        good = self.xf_area >= 0
        np.add.at(area_s, self.xf_area[good], s_unit[good])
        area_u = np.abs(area_s) / np.maximum(self.area_kva, 1e-9)
        unit_u = np.abs(s_unit) / np.maximum(self.xf_kva, 1e-9)
        line_u = (np.array([cur[o:o + n].max() for o, n in zip(self.ln_off, self.ln_nph)])
                  / self.ln_amp) if len(self.ln_off) else np.zeros(0)
        unrated_u = (np.array([cur[o:o + n].max() for o, n in zip(self.un_off, self.un_nph)])
                     / UNRATED_AMPS) if len(self.un_off) else np.zeros(0)
        v = np.asarray(dss.Circuit.AllBusMagPu())[self.cust_nodes]
        return Snapshot(area_u, unit_u, line_u, unrated_u, v, ok)

    def _solve(self) -> bool:
        """Solve with controls; if regulators or capacitors hunt past the control-iteration
        limit, hold them at the restored peak-case state and solve the power flow alone.
        Held snapshots are counted and reported, not hidden."""
        dss = self.dss
        try:
            dss.Solution.Solve()
            return bool(dss.Solution.Converged())
        except Exception:
            self.held_snapshots += 1
            self._restore_controls()
            dss.Text.Command("set controlmode=off")
            try:
                dss.Solution.Solve()
                return bool(dss.Solution.Converged())
            except Exception:
                return False
            finally:
                dss.Text.Command("set controlmode=static")

    def loads_at(self, shape_h: float, ev_site_kw: np.ndarray):
        """Per-load kW and kvar: base at this hour plus each site's EV split by base kW."""
        ev = self.site_to_load @ np.asarray(ev_site_kw, dtype=float)
        return self.load_kw * shape_h + ev, self.load_kvar * shape_h + ev * TAN_EV


@dataclass
class Baseline:
    unit_max: np.ndarray
    area_max: np.ndarray
    line_max: np.ndarray
    unrated_max: np.ndarray
    v_min: np.ndarray
    valid_v: np.ndarray
    converged: bool

    @property
    def area_over(self):
        return self.area_max > 1.0

    @property
    def line_over(self):
        return self.line_max > 1.0

    @property
    def v_under(self):
        return self.valid_v & (self.v_min < 0.95)

    @property
    def feasible(self) -> bool:
        return not (self.area_over.any() or self.line_over.any() or self.v_under.any())

    @property
    def passes_population_screen(self) -> bool:
        """The synthetic population's screen: every utilization at most 0.95 today."""
        u_volt = (1.0 - self.v_min[self.valid_v]) / 0.05
        return bool(self.converged and (self.area_max <= 0.95).all()
                    and (self.line_max <= 0.95).all() and (u_volt <= 0.95).all())


def baseline(f: RealFeeder, shape: np.ndarray) -> Baseline:
    zero = np.zeros(len(f.site_names))
    unit = np.zeros(len(f.xf_kva))
    area = np.zeros(f.n_areas)
    line = np.zeros(len(f.ln_off))
    unrated = np.zeros(len(f.un_off))
    vmin = np.full(len(f.cust_nodes), np.inf)
    conv = True
    for h in range(48):
        snap = f.snapshot(*f.loads_at(shape[h], zero))
        conv &= snap.converged
        unit = np.maximum(unit, snap.unit_u)
        area = np.maximum(area, snap.area_u)
        line = np.maximum(line, snap.line_u)
        unrated = np.maximum(unrated, snap.unrated_u)
        vmin = np.minimum(vmin, snap.v)
    valid = (vmin > 0.5) & (vmin < 1.5)        # neutral or mis-based nodes are not limits
    return Baseline(unit, area, line, unrated, vmin, valid, conv)


def site_ev_profiles(f: RealFeeder, seed: int, strategy: str) -> tuple[np.ndarray, np.ndarray]:
    """(n_customers, 48) EV kW and adoption ranks, one vehicle per customer.

    Three independent streams (ranks, fleet, staggered groups) so changing one strategy
    never reshuffles another's draws.
    """
    ss = np.random.SeedSequence([20261007, seed])
    r_rank, r_fleet, r_group = [np.random.default_rng(s) for s in ss.spawn(3)]
    n = int(f.site_customers.sum())
    ranks = r_rank.random(n)
    p = evs.EVParams()
    fleet = evs.sample_fleet(n, r_fleet, p)
    if strategy == "unmanaged":
        prof = evs.charging_profiles(fleet, "unmanaged", p)
    elif strategy == "tou_timer":
        prof = evs.charging_profiles(fleet, "tou_timer", evs.EVParams(tou_start_h=21.0))
    elif strategy == "staggered":
        group = r_group.integers(0, len(STAGGER_STARTS), n)
        prof = np.zeros((n, 48))
        for g, start in enumerate(STAGGER_STARTS):
            pg = evs.charging_profiles(fleet, "tou_timer",
                                       evs.EVParams(tou_start_h=float(start)))
            prof[group == g] = pg[group == g]
    else:
        raise ValueError(strategy)
    return prof, ranks


def _site_sum(f: RealFeeder, per_customer: np.ndarray) -> np.ndarray:
    starts = np.concatenate([[0], np.cumsum(f.site_customers)[:-1]]).astype(int)
    return np.add.reduceat(per_customer, starts, axis=0)


def violated(f: RealFeeder, shape: np.ndarray, base: Baseline, prof: np.ndarray,
             ranks: np.ndarray, pen: float, criterion: str) -> tuple[bool, str]:
    """Is the circuit over a limit at this adoption level? Returns (violated, binding)."""
    adopt = ranks < pen / 100.0
    ev_site = _site_sum(f, prof * adopt[:, None])                  # (n_sites, 48)
    total = (f.load_kw.sum() * shape) + ev_site.sum(axis=0)
    new_area = ~base.area_over
    new_line = ~base.line_over
    new_v = base.valid_v & ~base.v_under
    for h in np.argsort(-total)[:CHECK_HOURS]:
        snap = f.snapshot(*f.loads_at(shape[h], ev_site[:, h]))
        if not snap.converged:
            return True, "nonconvergence"
        line = bool((snap.line_u[new_line] > 1.0).any())
        volt = bool((snap.v[new_v] < 0.95).any())
        if criterion == "first":
            area = bool((snap.area_u[new_area] > 1.0).any())
        else:
            area = float((snap.area_u[new_area] > 1.0).sum()) / max(f.n_areas, 1) > SHARE_THRESHOLD
        if area or line or volt:
            return True, ("service_transformer" if area else "primary_line" if line
                          else "voltage")
    return False, ""


def saturation(f: RealFeeder, shape: np.ndarray, base: Baseline, prof, ranks,
               criterion: str, tol: float = 0.5) -> tuple[float, str]:
    if criterion == "first" and not base.feasible:
        return 0.0, "over_a_limit_before_any_ev"
    hit, why = violated(f, shape, base, prof, ranks, 100.0, criterion)
    if not hit:
        return 100.0, "none_at_100pct"
    lo, hi = 0.0, 100.0
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        hit_mid, why_mid = violated(f, shape, base, prof, ranks, mid, criterion)
        if hit_mid:
            hi, why = mid, why_mid
        else:
            lo = mid
    return lo, why


def structure(f: RealFeeder) -> dict:
    known = f.cdef.customers_in_model
    cust = int(f.site_customers.sum()) if known else None
    area_cust = f.area_customers[f.area_customers > 0] if known else np.array([])
    return {
        "voltage_class": f.cdef.voltage_class,
        "customers": cust,
        "customer_sites": len(f.site_names),
        "service_transformers": int(len(f.xf_kva)),
        "service_areas": int(f.n_areas),
        "installed_service_kva": round(float(f.xf_kva.sum()), 1),
        "customers_per_service_area_median": float(np.median(area_cust)) if len(area_cust) else None,
        "customers_per_service_area_mean": float(area_cust.mean()) if len(area_cust) else None,
        "installed_service_kva_per_customer": (float(f.xf_kva.sum()) / cust) if cust else None,
        "customer_peak_mw": float(f.site_kw.sum() / 1000.0),
        "primary_reach_km": round(f.reach_km, 3),
        "primary_length_km": round(f.primary_km, 3),
        "rated_primary_lines": int(len(f.ln_off)),
        "unrated_primary_lines": int(len(f.un_off)),
        "unitless_lines": int(f.unitless_lines),
        "longest_unitless_line_in_file_units": round(f.unitless_max_length, 6),
        "sites_without_service_area": int(f.sites_without_area),
        "ev_test": f.cdef.ev_test and f.individual_customers,
        "note": f.cdef.note,
    }


def before_any_ev(f: RealFeeder, base: Baseline) -> dict:
    return {
        "max_service_area_loading": round(float(base.area_max.max()), 4),
        "service_areas_over_nameplate": int(base.area_over.sum()),
        "share_of_service_areas_over_nameplate": round(float(base.area_over.mean()), 4),
        "max_single_unit_loading": round(float(base.unit_max.max()), 4),
        "max_rated_primary_line_loading": (round(float(base.line_max.max()), 4)
                                           if len(base.line_max) else None),
        "max_unrated_line_loading_at_400a": (round(float(base.unrated_max.max()), 4)
                                             if len(base.unrated_max) else None),
        "min_customer_voltage_pu": round(float(base.v_min[base.valid_v].min()), 4),
        "customer_nodes_below_0_95": int(base.v_under.sum()),
        "over_a_limit_before_any_ev": not base.feasible,
        "passes_population_screen": base.passes_population_screen,
        "converged_every_hour": bool(base.converged),
    }


def synthetic_comparator(limit=None) -> dict:
    """The population's EV saturation under the same criteria and strategies."""
    import pandas as pd

    from ..shared.evsessions import EVParams
    from ..shared.feeder_state import FeederState, attach_ev
    from ..shared.feeders import load_population
    from ..shared.saturation_metric import saturation as syn_sat

    specs, _ = load_population(limit)
    stations = load_stations()
    rows = []
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_ev(st, "unmanaged", EVParams())
        row = {"fid": spec.fid, "zone": st.station.zone, "station": spec.station_key,
               "first_unmanaged": syn_sat(st, "ev").penetration,
               "share_unmanaged": syn_sat(st, "ev", criterion="share").penetration}
        attach_ev(st, "tou_timer", EVParams(tou_start_h=21.0))
        row["share_tou_timer"] = syn_sat(st, "ev", criterion="share").penetration
        rng = np.random.default_rng(spec.seed + 1)
        group = rng.integers(0, len(STAGGER_STARTS), len(st.lay.homes))
        stag = np.zeros_like(st.ev_home_kw)
        for g, s in enumerate(STAGGER_STARTS):
            attach_ev(st, "tou_timer", EVParams(tou_start_h=float(s)))
            stag[group == g] = st.ev_home_kw[group == g]
        st.ev_home_kw = stag
        row["share_staggered"] = syn_sat(st, "ev", criterion="share").penetration
        rows.append(row)
    return pd.DataFrame(rows)


def _q(v) -> dict:
    v = np.asarray(v, dtype=float)
    return {"p25": float(np.percentile(v, 25)), "median": float(np.median(v)),
            "p75": float(np.percentile(v, 75)), "n": int(len(v))}


def _circuit_job(job) -> tuple[dict, dict, dict | None]:
    """Everything V.2 computes for one circuit; runs in its own process."""
    key, root, n_draws = job
    cdef = next(c for c in CIRCUITS if c.key == key)
    shape = reference_shape()
    f = RealFeeder(cdef, Path(root))
    base = baseline(f, shape)
    st = structure(f)
    bf = before_any_ev(f, base)
    if not st["ev_test"]:
        return st, bf, None
    return st, bf, ev_tests(f, base, n_draws,
                            lambda prof, ranks, crit: saturation(f, shape, base, prof,
                                                                 ranks, crit))


def ev_tests(f: RealFeeder, base, n_draws: int, sat_fn) -> dict:
    """The V.2 strategy and criterion grid over `n_draws` independent draws.

    `sat_fn(prof, ranks, criterion) -> (level, binding)` is the saturation search; V.3
    passes its own for the native-load run, which uses the same grid.
    """
    draws = {"first_unmanaged": [], "share_unmanaged": [], "share_tou_timer": [],
             "share_staggered": []}
    binding = {"first_unmanaged": [], "share_unmanaged": []}
    for d in range(n_draws):
        for strat in ("unmanaged", "tou_timer", "staggered"):
            prof, ranks = site_ev_profiles(f, d, strat)
            crits = ("first", "share") if strat == "unmanaged" else ("share",)
            for crit in crits:
                sat, why = sat_fn(prof, ranks, crit)
                k = f"{crit}_{strat}"
                draws[k].append(sat)
                if k in binding:
                    binding[k].append(why)
    rec = {}
    for k, vals in draws.items():
        vals = np.asarray(vals)
        rec[k] = {"median": float(np.median(vals)), "min": float(vals.min()),
                  "max": float(vals.max())}
    for k, whys in binding.items():
        u, c = np.unique(whys, return_counts=True)
        rec[k]["binding"] = str(u[np.argmax(c)])
    rec["first_violation_defined"] = bool(base.feasible)
    rec["snapshots"] = int(f.snapshots)
    rec["snapshots_with_controls_held"] = int(f.held_snapshots)
    rec["timer_below_unmanaged"] = bool(rec["share_tou_timer"]["median"]
                                        < rec["share_unmanaged"]["median"])
    rec["staggered_above_timer"] = bool(rec["share_staggered"]["median"]
                                        > rec["share_tou_timer"]["median"])
    return rec


def _figure(syn, z4, ev: dict) -> str:
    """Synthetic ECDF of the 5%-criterion level (unmanaged) above, the real circuits'
    medians and min-max over the draws below, on one x axis."""
    from ..shared.figures import plt, save

    fig, (top, bot) = plt.subplots(2, 1, figsize=(6.4, 4.8), sharex=True,
                                   gridspec_kw={"height_ratios": [2.0, 1.4]})
    for df, label, color in ((syn, f"all synthetic feeders (n={len(syn)})", "0.7"),
                             (z4, f"synthetic zone 4 feeders (n={len(z4)})", "C0")):
        v = np.sort(df.share_unmanaged.to_numpy(dtype=float))
        top.step(v, np.arange(1, len(v) + 1) / len(v), where="post", label=label,
                 color=color)
    top.set_ylabel("cumulative share\nof synthetic feeders")
    top.set_title("Five public circuits vs the synthetic population\n"
                  "EV saturation at >5% of service transformers overloaded, unmanaged",
                  fontsize=9.5)
    top.legend(fontsize=7, loc="lower right")
    q25, q50, q75 = np.percentile(z4.share_unmanaged, [25, 50, 75])
    keys = sorted(ev, key=lambda k: ev[k]["share_unmanaged"]["median"])
    bot.axvspan(q25, q75, color="C0", alpha=0.12, label="synthetic zone 4 IQR")
    bot.axvline(q50, color="C0", lw=1, label="synthetic zone 4 median")
    for i, k in enumerate(keys):
        e = ev[k]["share_unmanaged"]
        bot.errorbar(e["median"], i, xerr=[[e["median"] - e["min"]], [e["max"] - e["median"]]],
                     fmt="o", color="C1", ms=4, capsize=3)
    bot.set_yticks(range(len(keys)), keys, fontsize=7)
    bot.set_ylim(-0.7, len(keys) - 0.3)
    bot.set_xlim(0, 100)
    bot.set_xlabel("EV adoption (% of customers); real circuits: median and range over "
                   f"{N_DRAWS} draws")
    bot.legend(fontsize=6, loc="lower right")
    return save(fig, "v2_real_vs_synthetic")


def track_v2(root=None, limit=None, n_draws: int = N_DRAWS,
             n_workers: int | None = None) -> list[Result]:
    from scipy.stats import percentileofscore

    root = Path(root) if root else DEFAULT_ROOT
    if not (root / CIRCUITS[0].master).exists():
        raise SystemExit(f"feeder models not found under {root}; run "
                         f"python scripts/fetch_data.py --feeders first")
    dataset = (f"EPRI test circuits and IEEE 8500-node feeder, "
               f"dss-extensions/electricdss-tst @ {PINNED_COMMIT[:10]}")

    import concurrent.futures as cf
    import multiprocessing as mp
    import os

    workers = n_workers or max(1, min(2, os.cpu_count() or 1))
    jobs = [(c.key, str(root), n_draws) for c in CIRCUITS]
    if workers > 1:
        with cf.ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as pool:
            done = dict(zip([j[0] for j in jobs], pool.map(_circuit_job, jobs)))
    else:
        done = {j[0]: _circuit_job(j) for j in jobs}
    struct, before, ev = {}, {}, {}
    for cdef in CIRCUITS:                      # fixed order, whatever finished first
        st, bf, rec = done[cdef.key]
        struct[cdef.key], before[cdef.key] = st, bf
        if rec is not None:
            ev[cdef.key] = rec

    syn = synthetic_comparator(limit)
    z4 = syn[syn.zone == 4]

    def _block(df) -> dict:
        out = {k: _q(df[k]) for k in ("first_unmanaged", "share_unmanaged",
                                      "share_tou_timer", "share_staggered")}
        # the same strict per-feeder comparisons the real circuits are scored on
        out["share_of_feeders_timer_below_unmanaged"] = float(
            (df.share_tou_timer < df.share_unmanaged).mean())
        out["share_of_feeders_staggered_above_timer"] = float(
            (df.share_staggered > df.share_tou_timer).mean())
        return out

    comp = {"synthetic_all": _block(syn), "synthetic_zone4": _block(z4), "real": {}}
    for key, rec in ev.items():
        m = rec["share_unmanaged"]["median"]
        q = comp["synthetic_zone4"]["share_unmanaged"]
        comp["real"][key] = {
            "share_unmanaged_median": m,
            "percentile_in_synthetic_zone4": float(percentileofscore(z4.share_unmanaged, m)),
            "percentile_in_synthetic_all": float(percentileofscore(syn.share_unmanaged, m)),
            "inside_synthetic_zone4_iqr": bool(q["p25"] <= m <= q["p75"]),
            "first_unmanaged_median": (rec["first_unmanaged"]["median"]
                                       if rec["first_violation_defined"] else None),
            "first_unmanaged_percentile_in_synthetic_zone4": (
                float(percentileofscore(z4.first_unmanaged, rec["first_unmanaged"]["median"]))
                if rec["first_violation_defined"] else None),
        }
    tested = list(ev)
    defined = [k for k in tested if ev[k]["first_violation_defined"]]
    comp["summary"] = {
        "circuits_with_ev_test": len(tested),
        "over_a_limit_before_any_ev": len(tested) - len(defined),
        "first_violation_defined_for": defined,
        "circuits_passing_population_screen": sum(
            1 for b in before.values() if b["passes_population_screen"]),
        "circuits_over_a_limit_before_any_ev": sum(
            1 for b in before.values() if b["over_a_limit_before_any_ev"]),
        "circuits_total": len(struct),
        "timer_below_unmanaged": sum(1 for k in tested if ev[k]["timer_below_unmanaged"]),
        "staggered_above_timer": sum(1 for k in tested if ev[k]["staggered_above_timer"]),
    }

    _figure(syn, z4, ev)

    pop = None
    try:
        import pandas as pd

        from ..validation import population_stats
        pop = pd.DataFrame(population_stats(limit))
    except Exception:                                       # pragma: no cover
        pop = None
    if pop is not None:
        cols = {"customers": "customers_per_feeder",
                "installed_service_kva_per_customer": "installed_kva_per_customer",
                "customer_peak_mw": "peak_mw", "primary_reach_km": "trunk_length_km"}
        for key, s in struct.items():
            s["percentile_in_population"] = {
                k: (float(percentileofscore(pop[c], s[k])) if s[k] is not None else None)
                for k, c in cols.items()}

    scope_common = ("Seven public circuits are not a sample of US feeders. The base load "
                    "is each circuit's own allocated peak with one reference station's "
                    "household profile, so the comparison holds weather and EV behaviour "
                    "fixed and varies only the network.")
    return [
        Result("V.2", "real_feeder_structure", struct, "mixed", MEASURED,
               "Structure of seven public utility-derived circuits, read from the models "
               "themselves (customers, service transformers and service areas, installed "
               "kVA, allocated peak, primary reach), with where each falls in the synthetic "
               "population's spread.",
               scope="Counts are per customer site (a bus carrying customer load), with "
                     "customers taken from each load's NumCust. EPRI Ckt7 gives one load per "
                     "transformer drop and no NumCust, so its customer count and the "
                     "statistics per customer are left empty. Primary lines at OpenDSS's "
                     "default 400 A rating are treated as unrated.",
               inputs={"dataset": dataset, "pinned_commit": PINNED_COMMIT}),
        Result("V.2", "real_feeder_before_any_ev", before, "mixed", MODELED,
               "Each circuit at its own allocated peak, shaped over the two design days, "
               "before any EV: the most loaded service area, rated primary line and lowest "
               "customer voltage, whether it is already over a steady-state limit, and "
               "whether it would pass the synthetic population's screen (every utilization "
               "at most 0.95).",
               scope=scope_common,
               inputs={"reference_station": REFERENCE_STATION, "dataset": dataset}),
        Result("V.2", "real_feeder_ev_saturation", ev, "% of customers with an EV", MODELED,
               "EV saturation on the circuits that model individual customers, median, "
               "minimum and maximum over 12 independent draws: first violation (defined "
               "only for a circuit within every limit before any EV) and the "
               "5%-of-service-areas criterion, which counts only elements that were within "
               "their limit before any EV. Strategies use the same criterion.",
               scope=scope_common,
               inputs={"n_draws": n_draws, "check_hours": CHECK_HOURS,
                       "share_threshold": SHARE_THRESHOLD, "dataset": dataset}),
        Result("V.2", "real_vs_synthetic_ev_saturation", comp, "% of customers with an EV",
               MODELED,
               "The synthetic population's EV saturation under the same criteria and "
               "strategies (all 300 feeders and the zone 4 feeders that share the "
               "reference climate), each real circuit's place in it, how many circuits "
               "reproduce the strategy directions of claims 2 and 7, and how often the "
               "synthetic feeders do under the same criterion.",
               scope=scope_common,
               inputs={"n_synthetic": int(len(syn)), "n_synthetic_zone4": int(len(z4))}),
    ]
