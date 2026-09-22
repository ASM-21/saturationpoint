"""Track 4.6: an independent recomputation of one stacked scenario.

Deliberately written the slow, obvious way: per-hour loops, explicit per-transformer sums,
a fresh implementation of the voltage drop, and no import of feeder_state.evaluate. If the
two disagree beyond tolerance, tests/test_xval.py fails and chapter 4 is wrong.
"""

from __future__ import annotations

import numpy as np

from ..shared import powerflow as pf
from ..shared.feeders import COMMERCIAL_SHAPE, network


def recompute(state, ev_pen: float, hp_pen: float, dc_mw: float = 0.0) -> dict:
    spec, lay = state.spec, state.lay
    n_homes = len(lay.homes)
    ev_mask = lay.rank_ev < ev_pen / 100.0
    hp_mask = (lay.rank_hp < hp_pen / 100.0) & lay.homes.gas_heated
    tan_base = np.tan(np.arccos(state.hp.base_pf))
    tan_hp = np.tan(np.arccos(state.hp.hp_pf))
    tan_ev = np.tan(np.arccos(state.hp.ev_pf))
    tan_dc = np.tan(np.arccos(state.hp.dc_pf))

    n_x = len(state.xfmr_cap_kva)
    xfmr_of_home = np.zeros(n_homes, dtype=int)
    for k, start in enumerate(lay.home_xfmr_start):
        end = lay.home_xfmr_start[k + 1] if k + 1 < n_x else n_homes
        xfmr_of_home[start:end] = k

    net = network(spec)
    u_line = u_x = u_v = -np.inf     # not 0: u_volt is negative whenever V > 1 pu
    for t in range(48):
        p_x, q_x = np.zeros(n_x), np.zeros(n_x)
        for i in range(n_homes):
            p = state.base_home_kw[i, t]
            q = p * tan_base
            if hp_mask[i]:
                p += state.hp_home_kw[i, t]
                q += state.hp_home_kw[i, t] * tan_hp
            if ev_mask[i]:
                p += state.ev_home_kw[i, t]
                q += state.ev_home_kw[i, t] * tan_ev
            p_x[xfmr_of_home[i]] += p
            q_x[xfmr_of_home[i]] += q
        load_x = np.sqrt(p_x**2 + q_x**2) / state.xfmr_cap_kva

        p_node, q_node = np.zeros(spec.n_nodes), np.zeros(spec.n_nodes)
        for k in range(n_x):
            p_node[lay.xfmr_node[k] - 1] += p_x[k]
            q_node[lay.xfmr_node[k] - 1] += q_x[k]
        c = spec.comm_peak_kw * COMMERCIAL_SHAPE[t % 24]
        p_node[spec.comm_node - 1] += c
        q_node[spec.comm_node - 1] += c * tan_base
        if dc_mw:
            p_node[spec.dc_node - 1] += dc_mw * 1000.0
            q_node[spec.dc_node - 1] += dc_mw * 1000.0 * tan_dc

        s = (p_node + 1j * q_node) / 1000.0
        v = np.full(spec.n_nodes, net.v_source, dtype=complex)
        j = np.zeros(spec.n_nodes, dtype=complex)
        for _ in range(80):
            i_load = np.conj(s / v)
            j = np.array([i_load[k:].sum() for k in range(spec.n_nodes)])
            prev = net.v_source - net.z_src_pu * j[0]
            v_new = np.empty(spec.n_nodes, dtype=complex)
            for k in range(spec.n_nodes):
                prev = prev - net.z_pu[k] * j[k]
                v_new[k] = prev
            if np.max(np.abs(v_new - v)) < 1e-10:
                v = v_new
                break
            v = v_new
        amps = np.abs(j) * pf.I_BASE_A
        u_line = max(u_line, float(np.max(amps / net.amp)))
        u_x = max(u_x, float(load_x.max() / state.xfmr_limit))
        v_serv = np.abs(v)[lay.xfmr_node - 1] - spec.lv_drop_pu * load_x
        u_v = max(u_v, float(((1 - v_serv) / (1 - state.v_min_service)).max()))
    return {"u_line": u_line, "u_xfmr": u_x, "u_volt": u_v, "u_max": max(u_line, u_x, u_v)}
