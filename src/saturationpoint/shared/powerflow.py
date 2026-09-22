"""Radial (chain) distribution power flow, vectorized over time steps.

Why not pandapower for the sweeps: the program runs O(10^5) power flows across 300
feeders x penetration grids x scenarios on one core. This solver does a backward/forward
sweep over a chain in numpy, all hours at once, and is ~3 orders of magnitude faster than
calling a general Newton-Raphson solver per hour. `pp_bridge.py` builds the *same* feeder
in pandapower and `tests/test_powerflow.py` pins agreement to 1e-4 pu on voltage and 0.2%
on branch current, so the fast path is checked against an independent implementation
rather than trusted.

Conventions
-----------
* Balanced three-phase, positive sequence, per-unit on S_BASE_MVA / V_BASE_KV.
* Node 0 is the substation bus. Node i (1..n) is fed by branch i.
* Loads are constant-power (the conservative choice for a load-growth study: constant
  impedance would let voltage collapse relieve its own cause).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

S_BASE_MVA = 1.0
V_BASE_KV = 12.47
Z_BASE_OHM = V_BASE_KV**2 / S_BASE_MVA
I_BASE_A = S_BASE_MVA * 1e6 / (np.sqrt(3.0) * V_BASE_KV * 1e3)


@dataclass
class Network:
    """A radial chain: branch i connects node i-1 to node i."""

    z_pu: np.ndarray            # (n,) complex, series impedance of each branch
    amp: np.ndarray             # (n,) conductor ampacity, A
    v_source: float             # pu: regulated set point, or open-circuit EMF behind z_src
    z_src_pu: complex = 0j      # 0 for a regulated (ideal LTC) substation

    @property
    def n(self) -> int:
        return len(self.z_pu)


def solve(net: Network, s_pu: np.ndarray, tol: float = 1e-9, max_iter: int = 60):
    """Solve for node voltages and branch currents.

    Parameters
    ----------
    s_pu : (T, n) complex
        Per-unit complex power drawn at nodes 1..n for each of T time steps.

    Returns
    -------
    v : (T, n) complex node voltages (pu), j : (T, n) complex branch currents (pu),
    converged : bool
    """
    s_pu = np.atleast_2d(s_pu)
    t, n = s_pu.shape
    if n != net.n:
        raise ValueError(f"s_pu has {n} nodes, network has {net.n}")
    z = net.z_pu[None, :]
    v = np.full((t, n), net.v_source, dtype=complex)
    v_src = np.full(t, net.v_source, dtype=complex)
    converged = False
    for _ in range(max_iter):
        i_load = np.conj(s_pu / v)
        j = np.cumsum(i_load[:, ::-1], axis=1)[:, ::-1]          # backward sweep
        if net.z_src_pu != 0:
            v_src = net.v_source - net.z_src_pu * j[:, 0]
        v_new = v_src[:, None] - np.cumsum(z * j, axis=1)        # forward sweep
        if np.max(np.abs(v_new - v)) < tol:
            v = v_new
            converged = True
            break
        v = v_new
    i_load = np.conj(s_pu / v)
    j = np.cumsum(i_load[:, ::-1], axis=1)[:, ::-1]
    return v, j, converged


def branch_amps(j_pu: np.ndarray) -> np.ndarray:
    return np.abs(j_pu) * I_BASE_A
