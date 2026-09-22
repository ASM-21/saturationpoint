"""Cross-validation modules, the cost allocation engine and the statistics."""
import numpy as np
import pandas as pd
import pytest

from saturationpoint.shared import costalloc as ca
from saturationpoint.shared.feeder_state import evaluate
from saturationpoint.shared.feeders import load_population
from saturationpoint.shared.stats import mde_dz, panel_cost_regression, wilcoxon_paired
from saturationpoint.shared.weather import load_stations
from saturationpoint.ch4_combined import build_state
from saturationpoint.xval.ev_des import hourly_from_minutes, sharpening, simulate_day
from saturationpoint.xval.stacking_xval import recompute


@pytest.mark.parametrize("idx", [2, 151])
def test_independent_stacking_matches_evaluator(idx):
    specs, _ = load_population()
    st = build_state(specs[idx], load_stations())
    a = recompute(st, 20.0, 20.0, 0.5)
    b = evaluate(st, ev_pen=20.0, hp_pen=20.0, dc_mw=0.5)
    for k, v in (("u_line", b.u_line), ("u_xfmr", b.u_xfmr), ("u_volt", b.u_volt)):
        assert a[k] == pytest.approx(v, rel=1e-6)


def test_des_conserves_energy_and_sharpens():
    rng = np.random.default_rng(0)
    arr = np.clip(rng.normal(18, 2, 300), 13, 23.5)
    en = rng.lognormal(np.log(10), 0.5, 300)
    pw = np.full(300, 7.2)
    m = simulate_day(arr, en, pw, "tou_timer")
    assert m.sum() / 60 == pytest.approx(en.sum(), rel=0.02)
    assert sharpening(m) >= 1.0
    assert hourly_from_minutes(m).shape == (24,)


@pytest.fixture(scope="module")
def grid():
    return ca.build_118()


def test_ptdf_shape(grid):
    assert grid.ptdf.shape == (186, 118)


def test_load_and_generation_are_not_mirror_images(grid):
    g = grid.shift_factors(20, "gen")
    ld = grid.shift_factors(20, "load")
    assert not np.allclose(g, -ld)


def test_allocation_sums_to_allocated_cost(grid):
    reqs = [ca.Request(10, 300, "gen"), ca.Request(45, 250, "load"), ca.Request(80, 200, "gen")]
    a = ca.allocate(grid, reqs)
    assert a["allocated_usd"].sum() + a["unallocated_usd"] == pytest.approx(
        a["total_cost_usd"] + a["unallocated_usd"], rel=1e-9)
    assert np.all(a["allocated_usd"] >= 0)


def test_dfax_threshold_excludes_small_contributors(grid):
    reqs = [ca.Request(10, 400, "gen")]
    lo = ca.allocate(grid, reqs, dfax_threshold=0.0)["allocated_usd"].sum()
    hi = ca.allocate(grid, reqs, dfax_threshold=0.9)["allocated_usd"].sum()
    assert hi <= lo


def test_mde_formula():
    # (1.96 + 0.8416) / sqrt(n * 3/pi)
    assert mde_dz(300) == pytest.approx(2.8016 / np.sqrt(300 * 3 / np.pi), rel=1e-3)


def test_wilcoxon_all_ties_is_null():
    t = wilcoxon_paired(np.ones(20), np.ones(20))
    assert t.p_value == 1.0 and t.n_nonzero == 0


def test_panel_regression_recovers_planted_effect():
    rng = np.random.default_rng(5)
    n = 600
    df = pd.DataFrame({"is_load": rng.integers(0, 2, n).astype(bool),
                       "mw": rng.choice([20, 50, 100, 200], n),
                       "region": rng.choice(["a", "b", "c"], n)})
    df["bus"] = rng.integers(0, 60, n)
    df["cost_per_mw"] = np.exp(8 + 0.4 * df.is_load + 0.5 * np.log(df.mw)
                               + rng.normal(0, 0.2, n))
    fit = panel_cost_regression(df, cluster="bus")
    assert fit.ci_low < 0.4 < fit.ci_high and fit.coef == pytest.approx(0.4, abs=0.05)
