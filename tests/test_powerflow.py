"""The fast radial solver against pandapower, and its own invariants."""
import numpy as np
import pytest

from saturationpoint.shared import powerflow as pf
from saturationpoint.shared.feeders import load_population, network
from saturationpoint.xval.pp_bridge import compare


def _net(z_src=0j):
    z = (np.full(6, 0.2) + 1j * np.full(6, 0.4)) * 1.5 / pf.Z_BASE_OHM
    return pf.Network(z_pu=z, amp=np.full(6, 400.0), v_source=1.03, z_src_pu=z_src)


def test_i_base():
    assert pf.I_BASE_A == pytest.approx(46.30, abs=0.01)


def test_zero_load_is_flat():
    v, j, ok = pf.solve(_net(), np.zeros((3, 6), dtype=complex))
    assert ok and np.allclose(np.abs(v), 1.03) and np.allclose(j, 0)


def test_voltage_monotone_down_a_loaded_chain():
    s = np.full((1, 6), 0.4 + 0.1j)
    v, _, ok = pf.solve(_net(), s)
    assert ok and np.all(np.diff(np.abs(v[0])) < 0)


def test_branch_current_conservation():
    s = np.array([[0.3 + 0.1j, 0.2, 0.5 + 0.2j, 0.1, 0.4, 0.2 + 0.05j]])
    v, j, _ = pf.solve(_net(), s)
    i_load = np.conj(s / v)[0]
    assert np.allclose(j[0, :-1] - j[0, 1:], i_load[:-1])
    assert np.isclose(j[0, -1], i_load[-1])


@pytest.mark.parametrize("z_src", [0j, 0.004 + 0.04j])
def test_matches_pandapower_synthetic(z_src):
    s = np.array([[0.5 + 0.12j, 0.3 + 0.05j, 0.7 + 0.2j, 0.2, 0.4 + 0.1j, 0.6 + 0.15j]])
    c = compare(_net(z_src), s)
    assert c["max_abs_v_diff_pu"] < 1e-4
    assert c["max_rel_amp_diff"] < 2e-3


@pytest.mark.parametrize("idx", [0, 7, 160, 299])
def test_matches_pandapower_on_population_feeders(idx):
    specs, _ = load_population()
    net = network(specs[idx])
    s = (np.linspace(0.1, 0.35, net.n) + 0.05j)[None, :]
    c = compare(net, s)
    assert c["max_abs_v_diff_pu"] < 1e-4 and c["max_rel_amp_diff"] < 2e-3


def test_vectorized_equals_hour_by_hour():
    rng = np.random.default_rng(0)
    s = rng.uniform(0.05, 0.5, (5, 6)) + 1j * rng.uniform(0, 0.1, (5, 6))
    v_all, j_all, _ = pf.solve(_net(0.002 + 0.02j), s)
    for t in range(5):
        v1, j1, _ = pf.solve(_net(0.002 + 0.02j), s[t:t + 1])
        assert np.allclose(v_all[t], v1[0]) and np.allclose(j_all[t], j1[0])
