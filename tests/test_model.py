"""Feeder population, household loads, EV sessions, saturation metric, provenance."""
import numpy as np
import pytest

from saturationpoint.provenance import BLOCKED, MEASURED, MODELED, Result, dump
from saturationpoint.shared import evsessions as evs
from saturationpoint.shared.feeder_state import (FeederState, attach_ev, attach_hp,
                                                 evaluate, feeder_base_kw)
from saturationpoint.shared.feeders import (STANDARD_KVA, load_population,
                                            next_standard_kva)
from saturationpoint.shared.loads import (HomeParams, _SCHED, hp_capacity_ratio, hp_cop,
                                          nonhvac_shape)
from saturationpoint.shared.saturation_metric import firm_headroom_kw, saturation
from saturationpoint.shared.weather import load_stations


@pytest.fixture(scope="module")
def st():
    specs, _ = load_population()
    s = FeederState.build(specs[5], load_stations()[specs[5].station_key], HomeParams())
    attach_hp(s)
    attach_ev(s, "unmanaged")
    return s


# ---------------------------------------------------------------- population
def test_population_size_and_modes():
    specs, meta = load_population()
    assert len(specs) == 300
    assert sum(s.mode == "regulated" for s in specs) == 150
    assert 0.5 < meta["acceptance_rate"]["source_z"] < meta["acceptance_rate"]["regulated"] < 1


def test_every_zone_represented():
    _, meta = load_population()
    assert set(int(k) for k in meta["zone_counts"]) == {1, 2, 3, 4, 5, 6, 7}


def test_next_standard_kva():
    assert next_standard_kva(24.0) == 25.0
    assert next_standard_kva(25.0) == 25.0
    assert next_standard_kva(25.1) == 37.5
    assert next_standard_kva(600.0) == 600.0
    assert set(np.atleast_1d(next_standard_kva([1, 16, 60]))) <= set(STANDARD_KVA)


def test_transformers_sized_to_standard_ratings(st):
    assert np.isin(st.xfmr_cap_kva, STANDARD_KVA).mean() > 0.95


def test_baseline_feasible_spot_check():
    specs, _ = load_population()
    stations = load_stations()
    for spec in specs[::30]:
        e = evaluate(FeederState.build(spec, stations[spec.station_key], HomeParams()))
        assert e.u_max <= 0.95 and e.converged


def test_layout_aggregation_conserves_energy(st):
    p, _ = st.home_kw(0, 0)
    assert np.isclose(st._node_sum(st._xfmr_sum(p)).sum(), p.sum())


def test_build_is_deterministic():
    specs, _ = load_population()
    stn = load_stations()
    a = FeederState.build(specs[9], stn[specs[9].station_key], HomeParams())
    b = FeederState.build(specs[9], stn[specs[9].station_key], HomeParams())
    assert np.array_equal(a.base_home_kw, b.base_home_kw)
    assert np.array_equal(a.lay.rank_ev, b.lay.rank_ev)


# ---------------------------------------------------------------- loads
def test_ansi301_schedules_sum_to_one():
    for k, v in _SCHED.items():
        assert sum(v) == pytest.approx(1.0, abs=0.01), k


def test_nonhvac_energy_matches_assumed_annual_kwh():
    assert nonhvac_shape(True).sum() * 365 == pytest.approx(7760.0, rel=0.01)


def test_staffell_cop_points():
    p = HomeParams(defrost_penalty=1.0)
    assert hp_cop(np.array([7.0]), p)[0] == pytest.approx(3.503, abs=0.01)
    assert hp_cop(np.array([-10.0]), p)[0] == pytest.approx(2.335, abs=0.01)


def test_capacity_ratio_anchor_points():
    p = HomeParams(cap_ratio_5f=0.7)
    assert hp_capacity_ratio(np.array([8.33]), p)[0] == pytest.approx(1.0)
    assert hp_capacity_ratio(np.array([-15.0]), p)[0] == pytest.approx(0.7)
    assert hp_capacity_ratio(np.array([-30.0]), p)[0] == 0.0     # below lockout


# ---------------------------------------------------------------- EV sessions
def test_charging_conserves_energy():
    rng = np.random.default_rng(1)
    p = evs.EVParams()
    f = evs.sample_fleet(200, rng, p)
    for strat in ("unmanaged", "tou_timer", "tou_random"):
        prof = evs.charging_profiles(f, strat, p, rng=rng)
        want = (f.energy_kwh * f.plugged).sum()
        assert prof.sum() == pytest.approx(want, rel=1e-6), strat


def test_tou_timer_waits_for_boundary():
    rng = np.random.default_rng(2)
    p = evs.EVParams(arrival_mean_h=17.0, arrival_sd_h=0.5)
    f = evs.sample_fleet(100, rng, p)
    prof = evs.charging_profiles(f, "tou_timer", p, rng=rng)
    assert prof[:, 17:21].sum() == 0.0 and prof[:, 21].sum() > 0


def test_valley_fill_respects_power_and_energy():
    rng = np.random.default_rng(3)
    p = evs.EVParams()
    f = evs.sample_fleet(150, rng, p)
    base = np.tile(np.linspace(500, 1500, 24), 2)
    prof = evs.charging_profiles(f, "managed", p, base_kw=base, rng=rng)
    assert np.all(prof <= f.power_kw[:, None] + 1e-9)
    assert prof.sum() == pytest.approx((f.energy_kwh * f.plugged).sum(), rel=1e-6)


def test_ev_energy_level_set_by_daily_driving_assumption():
    rng = np.random.default_rng(4)
    p = evs.EVParams()
    f = evs.sample_fleet(20000, rng, p)
    per_day = (f.energy_kwh[:, 1] * f.plugged[:, 1]).mean()
    assert per_day == pytest.approx(p.daily_kwh_per_ev, rel=0.05)


def test_acn_winter_multiplier_is_measured_not_assumed():
    assert evs.acn_winter_multiplier() == pytest.approx(1.0101, abs=1e-3)


# ---------------------------------------------------------------- saturation metric
def test_saturation_is_monotone_in_penetration(st):
    u = [evaluate(st, ev_pen=x).u_max for x in (0, 20, 40, 60, 80, 100)]
    assert all(b >= a - 1e-12 for a, b in zip(u, u[1:]))


def test_saturation_point_brackets_the_violation(st):
    s = saturation(st, "hp")
    if not s.censored and not s.baseline_infeasible:
        assert evaluate(st, hp_pen=s.penetration).u_max <= 1.0
        assert evaluate(st, hp_pen=s.penetration + 1.0).u_max > 1.0


def test_dc_units_are_mw_and_percent_of_peak(st):
    s = saturation(st, "dc")
    assert s.penetration == pytest.approx(100 * s.raw / s.peak_mw, rel=1e-6)


def test_firm_headroom_matches_dc_saturation(st):
    s = saturation(st, "dc")
    assert firm_headroom_kw(st) / 1000 == pytest.approx(s.raw, abs=0.03)


def test_share_criterion_never_tighter_than_first(st):
    a = saturation(st, "ev")
    b = saturation(st, "ev", criterion="share")
    assert b.penetration >= a.penetration - 0.5


def test_background_load_only_reduces_capacity(st):
    a = saturation(st, "hp")
    b = saturation(st, "hp", background={"ev_pen": 20.0})
    assert b.penetration <= a.penetration + 0.5


# ---------------------------------------------------------------- provenance schema
def test_measured_requires_dataset():
    with pytest.raises(ValueError):
        Result("x", "a", 1.0, "u", MEASURED, "w")
    Result("x", "a", 1.0, "u", MEASURED, "w", inputs={"dataset": "d"})


def test_blocked_requires_blocker_and_no_value():
    with pytest.raises(ValueError):
        Result("x", "a", None, "", BLOCKED, "w")
    with pytest.raises(ValueError):
        Result("x", "a", 3.0, "", BLOCKED, "w", blocker="b")
    Result("x", "a", None, "", BLOCKED, "w", blocker="b")


def test_unknown_provenance_rejected():
    with pytest.raises(ValueError):
        Result("x", "a", 1.0, "u", "estimated", "w")


def test_duplicate_names_rejected(tmp_path):
    r = Result("x", "a", 1.0, "u", MODELED, "w")
    with pytest.raises(ValueError):
        dump([r, r], tmp_path / "x.json")
