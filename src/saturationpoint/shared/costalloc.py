"""Network-upgrade cost allocation, applied to load as well as generation.

This is a re-implementation of the allocation mechanics used in the author's `queuetax`
repo (public at https://github.com/ASM-21/queuetax; it is a separate package, so nothing
is imported): DC shift factors, a distribution-factor threshold, and pro-rata cost sharing
among the requests that contribute to a constraint.

What is real and what is not, stated here so chapter 6 cannot blur it:
  * the *mechanics* (DFAX threshold, MW-impact pro-rata, cost causation) follow published
    RTO tariff practice;
  * the *network* is the IEEE 118-bus test system as shipped with pandapower, not any
    real system, and its branch ratings and upgrade unit costs are ASSUMED here because
    project-level interconnection cost data (LBNL's cost files) is not reachable from
    this environment and no large-load cost data exists publicly at all;
  * therefore every cost-per-MW number chapter 6 reports is MODELED. The empirical
    version of H2 is blocked, and chapter 6 says so rather than dressing the model up.

Balancing convention: by default a new generator is balanced against the load fleet and a
new load against the generation fleet ("counterparty"), the convention H2 was
pre-registered under. `shift_factors` also supports three common conventions under which a
load is the exact mirror image of a same-bus generator. Track 6.1b found that H2's
asymmetry survives all four, so it does not come from the counterparty difference; it
concentrates at buses without generation, where a new load adds to flows the base dispatch
already imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class GridModel:
    ptdf: np.ndarray                 # (n_branch, n_bus)
    base_flow_mw: np.ndarray         # (n_branch,)
    rating_mw: np.ndarray            # (n_branch,)
    miles: np.ndarray                # (n_branch,) proxy length
    load_weights: np.ndarray         # (n_bus,)
    gen_weights: np.ndarray          # (n_bus,)
    meta: dict = field(default_factory=dict)

    def shift_factors(self, bus: int, kind: str, convention: str = "counterparty") -> np.ndarray:
        """Flow change per MW injected (generation) or withdrawn (load) at `bus`.

        `convention` is what the new MW is balanced against:
          counterparty       generator vs the load fleet, load vs the generation fleet
                             (the default, and the convention H2 was pre-registered under)
          common_load_fleet  both vs the load fleet
          common_gen_fleet   both vs the generation fleet
          single_slack       both vs the model's single slack bus
        A request's DFAX is only defined relative to a balancing sink, so track 6.1b reports
        H2 under all four. Under the three common conventions a load and a generator at the
        same bus are exact mirror images, and any remaining asymmetry comes from the
        direction of the existing flows rather than from the convention.
        """
        if convention == "counterparty":
            w = self.load_weights if kind == "gen" else self.gen_weights
        elif convention == "common_load_fleet":
            w = self.load_weights
        elif convention == "common_gen_fleet":
            w = self.gen_weights
        elif convention == "single_slack":
            w = None
        else:
            raise ValueError(f"unknown convention {convention!r}")
        sf = self.ptdf[:, bus] - (self.ptdf @ w if w is not None else 0.0)
        return sf if kind == "gen" else -sf


def build_118(rating_headroom: float = 1.30, rating_floor_mw: float = 100.0,
              miles_ref: float = 50.0) -> GridModel:
    """IEEE 118-bus DC model with ASSUMED branch ratings and length proxy."""
    import warnings

    warnings.filterwarnings("ignore")
    import pandapower as pp
    import pandapower.networks as pn
    from pandapower.pypower.makePTDF import makePTDF

    net = pn.case118()
    pp.rundcpp(net)
    ppc = net._ppc
    ptdf = makePTDF(ppc["baseMVA"], ppc["bus"], ppc["branch"])
    n_bus = ptdf.shape[1]

    flows = np.concatenate([net.res_line.p_from_mw.values, net.res_trafo.p_hv_mw.values])
    x_pu = np.abs(ppc["branch"][:, 3].real)
    miles = miles_ref * x_pu / np.median(x_pu)
    rating = np.maximum(rating_headroom * np.abs(flows), rating_floor_mw)

    load_w = np.zeros(n_bus)
    for b, p in zip(net.load.bus.values, net.load.p_mw.values):
        load_w[int(b)] += max(p, 0.0)
    load_w = load_w / load_w.sum()
    gen_w = np.zeros(n_bus)
    for b, p in zip(net.gen.bus.values, net.gen.p_mw.values):
        gen_w[int(b)] += max(p, 0.0)
    for b, p in zip(net.ext_grid.bus.values, np.full(len(net.ext_grid), 100.0)):
        gen_w[int(b)] += p
    gen_w = gen_w / gen_w.sum()
    return GridModel(ptdf=ptdf, base_flow_mw=flows, rating_mw=rating, miles=miles,
                     load_weights=load_w, gen_weights=gen_w,
                     meta={"n_bus": n_bus, "n_branch": len(flows),
                           "rating_headroom": rating_headroom,
                           "rating_floor_mw": rating_floor_mw, "miles_ref": miles_ref})


@dataclass
class Request:
    bus: int
    mw: float
    kind: str            # "gen" | "load"
    rid: str = ""


def triggered_upgrades(grid: GridModel, reqs: list[Request], dfax_threshold: float = 0.05,
                       abs_dfax: bool = False, convention: str = "counterparty") -> dict:
    """Which branches overload with all requests in service, and by how much."""
    sf = np.stack([grid.shift_factors(r.bus, r.kind, convention) for r in reqs])
    delta = (sf * np.array([r.mw for r in reqs])[:, None]).sum(axis=0)
    new_flow = grid.base_flow_mw + delta
    over = np.abs(new_flow) - grid.rating_mw
    idx = np.where(over > 0)[0]
    contrib = sf[:, idx] * np.array([r.mw for r in reqs])[:, None]
    direction = np.sign(new_flow[idx])
    signed = contrib * direction[None, :]                                # >0 = worsens
    use = np.abs(signed) if abs_dfax else np.maximum(signed, 0.0)
    dfax = np.abs(sf[:, idx]) if abs_dfax else sf[:, idx] * direction[None, :]
    use = np.where(dfax >= dfax_threshold, use, 0.0)
    return {"branches": idx, "over_mw": over[idx], "contribution": use,
            "shift_factors": sf, "new_flow": new_flow}


def upgrade_cost(grid: GridModel, branches, over_mw, unit_cost_per_mw_mile: float = 1500.0,
                 fixed_per_branch: float = 2.0e6) -> np.ndarray:
    """ASSUMED cost function: a fixed terminal cost plus $/MW-mile of new capacity."""
    return fixed_per_branch + unit_cost_per_mw_mile * np.asarray(over_mw) * grid.miles[branches]


def allocate(grid: GridModel, reqs: list[Request], dfax_threshold: float = 0.05,
             abs_dfax: bool = False, unit_cost_per_mw_mile: float = 1500.0,
             fixed_per_branch: float = 2.0e6, convention: str = "counterparty") -> dict:
    """Allocate triggered upgrade cost across requests, MW-impact pro-rata."""
    trig = triggered_upgrades(grid, reqs, dfax_threshold, abs_dfax, convention)
    idx, over = trig["branches"], trig["over_mw"]
    cost = upgrade_cost(grid, idx, over, unit_cost_per_mw_mile, fixed_per_branch)
    contrib = trig["contribution"]
    totals = contrib.sum(axis=0)
    share = np.zeros_like(contrib)
    good = totals > 0
    share[:, good] = contrib[:, good] / totals[good]
    alloc = share @ np.where(good, cost, 0.0)
    return {
        "allocated_usd": alloc,
        "cost_per_mw": alloc / np.array([r.mw for r in reqs]),
        "total_cost_usd": float(np.where(good, cost, 0.0).sum()),
        "n_upgrades": int(len(idx)),
        "branches": idx, "over_mw": over, "unallocated_usd": float(cost[~good].sum()),
    }
