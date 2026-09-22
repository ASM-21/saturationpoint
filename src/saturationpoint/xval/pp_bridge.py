"""Cross-check the fast radial solver against pandapower.

The sweep solver in shared/powerflow.py is a chain-specific backward/forward sweep written
for speed. This module builds the SAME electrical network in pandapower and runs its
Newton-Raphson solver, so the fast path is checked against an independent implementation
rather than trusted. tests/test_powerflow.py pins the agreement.
"""

from __future__ import annotations

import warnings

import numpy as np

from ..shared import powerflow as pf


def solve_with_pandapower(net: pf.Network, s_pu: np.ndarray):
    """Return (|V| per node, branch amps) from pandapower for one time step."""
    warnings.filterwarnings("ignore")
    import pandapower as pp

    s_pu = np.atleast_2d(s_pu)
    if s_pu.shape[0] != 1:
        raise ValueError("pandapower bridge compares one time step at a time")
    n = net.n
    ppnet = pp.create_empty_network(sn_mva=pf.S_BASE_MVA)
    buses = [pp.create_bus(ppnet, vn_kv=pf.V_BASE_KV, name=f"n{i}") for i in range(n + 1)]
    if net.z_src_pu == 0:
        pp.create_ext_grid(ppnet, bus=buses[0], vm_pu=net.v_source)
    else:
        src = pp.create_bus(ppnet, vn_kv=pf.V_BASE_KV, name="src")
        pp.create_ext_grid(ppnet, bus=src, vm_pu=net.v_source)
        pp.create_line_from_parameters(
            ppnet, from_bus=src, to_bus=buses[0], length_km=1.0,
            r_ohm_per_km=net.z_src_pu.real * pf.Z_BASE_OHM,
            x_ohm_per_km=net.z_src_pu.imag * pf.Z_BASE_OHM, c_nf_per_km=0.0, max_i_ka=99.0)
    for i in range(n):
        z = net.z_pu[i] * pf.Z_BASE_OHM
        pp.create_line_from_parameters(
            ppnet, from_bus=buses[i], to_bus=buses[i + 1], length_km=1.0,
            r_ohm_per_km=z.real, x_ohm_per_km=z.imag, c_nf_per_km=0.0,
            max_i_ka=net.amp[i] / 1000.0)
        pp.create_load(ppnet, bus=buses[i + 1], p_mw=float(s_pu[0, i].real),
                       q_mvar=float(s_pu[0, i].imag))
    pp.runpp(ppnet, numba=False)
    vm = ppnet.res_bus.vm_pu.values[1:n + 1]
    amps = ppnet.res_line.i_ka.values[-n:] * 1000.0
    return vm, amps


def compare(net: pf.Network, s_pu: np.ndarray) -> dict:
    v, j, converged = pf.solve(net, s_pu)
    vm_fast = np.abs(v[0])
    amps_fast = pf.branch_amps(j)[0]
    vm_pp, amps_pp = solve_with_pandapower(net, s_pu)
    return {"converged": bool(converged),
            "max_abs_v_diff_pu": float(np.max(np.abs(vm_fast - vm_pp))),
            "max_rel_amp_diff": float(np.max(np.abs(amps_fast - amps_pp)
                                             / np.maximum(amps_pp, 1e-6))),
            "v_fast": vm_fast, "v_pp": vm_pp, "amps_fast": amps_fast, "amps_pp": amps_pp}
