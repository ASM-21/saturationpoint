"""Version 1.2.0: the thermal criterion, per-transformer coordination, the midnight TOU
boundary, and the SMART-DS preparation step."""
from pathlib import Path

import numpy as np
import pytest


# ---------------------------------------------------------------- thermal (track R.2)

def test_rated_load_at_30c_is_the_110c_reference_and_ages_at_rate_one():
    from saturationpoint.shared.thermal import aging_factor, day_cycle

    hs, _ = day_cycle(np.ones((1, 24)), np.full(24, 30.0))
    assert np.allclose(hs, 110.0, atol=1e-9)
    assert aging_factor(hs).mean() == pytest.approx(1.0, abs=1e-12)


def test_thermal_utilization_crosses_one_exactly_at_the_limits():
    from saturationpoint.shared.thermal import GASSING, NORMAL_LIFE, utilization

    k = np.full((1, 24), 0.5)
    k[0, 18:21] = 1.6                               # a three-hour evening peak
    u_cold, d_cold = utilization(k, np.full(24, -10.0), NORMAL_LIFE)
    u_hot, d_hot = utilization(k, np.full(24, 35.0), NORMAL_LIFE)
    # the same load cycle is harder on a transformer in hot air
    assert u_hot.max() > u_cold.max()
    assert d_hot["peak_hot_spot_c"][0] > d_cold["peak_hot_spot_c"][0]
    for amb in (-10.0, 20.0, 35.0):
        for crit in (NORMAL_LIFE, GASSING):
            u, d = utilization(k, np.full(24, amb), crit)
            over = d["peak_hot_spot_c"][0] > crit.hot_spot_limit_c or (
                crit.aging_limit is not None and d["f_eqa"][0] > crit.aging_limit)
            assert (u.max() > 1.0) == over


def test_thermal_utilization_rises_with_load():
    from saturationpoint.shared.thermal import NORMAL_LIFE, utilization

    amb = np.linspace(-5, 5, 24)
    prev = -np.inf
    for scale in (0.6, 0.9, 1.2, 1.5):
        u, _ = utilization(np.full((1, 24), scale), amb, NORMAL_LIFE)
        assert u.max() > prev
        prev = u.max()


def test_nameplate_column_of_r2_reproduces_chapters_1_and_2():
    """R.2 must change only the transformer test: at nameplate it is chapter 1 and 2."""
    from saturationpoint import thermal_check as tc
    from saturationpoint.shared.evsessions import EVParams
    from saturationpoint.shared.feeder_state import FeederState, attach_ev, attach_hp
    from saturationpoint.shared.feeders import load_population
    from saturationpoint.shared.loads import HomeParams
    from saturationpoint.shared.saturation_metric import saturation
    from saturationpoint.shared.weather import load_stations

    _, df = tc.track_r2(limit=2)
    specs, _ = load_population(2)
    stations = load_stations()
    for spec, row in zip(specs, df.itertuples()):
        st = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_ev(st, "unmanaged", EVParams())
        assert saturation(st, "ev").penetration == row.ev_unmanaged_nameplate
        hp = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_hp(hp)
        assert saturation(hp, "hp").penetration == row.hp_nameplate


# ---------------------------------------------------------------- coordination (4.8)

def _fleet(n=60, seed=3):
    from saturationpoint.shared import evsessions as evs

    return evs.sample_fleet(n, np.random.default_rng(seed), evs.EVParams())


def test_grouped_valley_fill_with_one_group_is_the_feeder_fill():
    from saturationpoint.shared import evsessions as evs

    f = _fleet()
    base = 50 + 20 * np.sin(np.arange(48) / 48 * 4 * np.pi)
    a = evs.charging_profiles(f, "managed", evs.EVParams(), base_kw=base)
    b = evs.valley_fill_grouped(f, evs.EVParams(), base[None, :], np.zeros(len(f.power_kw), int))
    assert np.array_equal(a, b)


def test_per_transformer_fill_conserves_each_vehicles_energy():
    from saturationpoint.shared import evsessions as evs

    f = _fleet()
    group = np.arange(len(f.power_kw)) % 7
    base = np.random.default_rng(1).uniform(5, 30, (7, 48))
    out = evs.valley_fill_grouped(f, evs.EVParams(), base, group)
    want = np.where(f.plugged, f.energy_kwh, 0.0)
    got = np.stack([out[:, :24].sum(axis=1), out[:, 24:].sum(axis=1)], axis=1)
    assert np.allclose(got, want)


def test_heat_pump_saturation_accepts_a_schedule_that_depends_on_heat_pumps():
    from saturationpoint import ch4_combined as c4
    from saturationpoint.shared.feeders import load_population
    from saturationpoint.shared.saturation_metric import saturation
    from saturationpoint.shared.weather import load_stations

    stations = load_stations()
    # a feeder whose heat pump limit falls strictly inside (0, 100), so the search bisects
    for spec in load_population(12)[0]:
        st = c4.build_state(spec, stations, strategy="managed")
        no_ev = saturation(st, "hp")
        if 0.0 < no_ev.penetration < 100.0:
            break
    else:
        pytest.skip("no feeder among the first 12 has an interior heat pump limit")
    seen = []

    def fn(hp_pen):
        seen.append(hp_pen)
        return np.zeros_like(st.ev_home_kw)

    with_zero = saturation(st, "hp", background={"ev_pen": 100.0}, profile_fn=fn)
    assert len(set(seen)) > 2                       # rebuilt at each tested level
    assert with_zero.penetration == no_ev.penetration


def test_track_4_8_reports_each_prediction():
    from saturationpoint import ch4_combined as c4

    out, df = c4.track_4_8(limit=3)
    names = [r.name for r in out]
    assert "h1_aware_coordination_predictions" in names
    pred = next(r for r in out if r.name == "h1_aware_coordination_predictions").value
    assert {type(pred[k]) for k in pred if k.startswith("P")} == {bool}
    # the blind fill inside 4.8 is exactly 4.3's managed schedule
    _, df3 = c4.track_4_3(limit=3)
    assert np.array_equal(df.hp_blind.values, df3.hp_managed.values)
    assert np.array_equal(df.hp_unmanaged.values, df3.hp_unmanaged.values)


# ---------------------------------------------------------------- the midnight boundary

def test_a_midnight_boundary_waits_for_midnight():
    """A boundary at 00:00 used to read as 'any time after 00:00', so that group charged on
    arrival. Every responding vehicle must now start at midnight."""
    from saturationpoint.shared import evsessions as evs

    f = _fleet(400)
    prof = evs.charging_profiles(f, "tou_timer", evs.EVParams(tou_start_h=0.0))
    for day in range(2):
        on = f.plugged[:, day] & (f.energy_kwh[:, day] > 0)
        first = np.minimum(f.power_kw, f.energy_kwh[:, day])
        # every vehicle draws full power in the 00:00 hour...
        assert np.allclose(prof[on, day * 24], first[on])
        # ...and nothing reaches the evening unless the session outlasts 13 hours
        short = on & (f.energy_kwh[:, day] / f.power_kw <= 13.0)
        assert prof[short][:, day * 24 + 13:day * 24 + 24].sum() == 0.0
    want = np.where(f.plugged, f.energy_kwh, 0.0)
    got = np.stack([prof[:, :24].sum(axis=1), prof[:, 24:].sum(axis=1)], axis=1)
    assert np.allclose(got, want)
    # an evening boundary is unchanged: no session short enough not to wrap round the
    # cyclic day draws anything between 13:00 and 21:00
    p21 = evs.charging_profiles(f, "tou_timer", evs.EVParams(tou_start_h=21.0))
    for day in range(2):
        short = f.plugged[:, day] & (f.energy_kwh[:, day] / f.power_kw <= 16.0)
        assert p21[short][:, day * 24 + 13:day * 24 + 21].sum() == 0.0


def test_the_one_minute_simulator_reads_midnight_the_same_way():
    from saturationpoint.xval.ev_des import simulate_day

    rng = np.random.default_rng(0)
    arr = rng.uniform(16, 22, 300)
    m = simulate_day(arr, np.full(300, 10.0), np.full(300, 7.2), "tou_timer", tou_start_h=0.0)
    assert m[13 * 60:24 * 60].sum() == 0.0 and m.sum() > 0


# ---------------------------------------------------------------- SMART-DS (track V.3)

def _mini_smartds(root):
    d = root / "data" / "smartds"
    d.mkdir(parents=True)
    (root / "data" / "profiles").mkdir(parents=True)
    (d / "Master.dss").write_text(
        "Clear\n\nNew Circuit.feeder_x bus1=src pu=1.03 basekV=12.47 R1=1e-05 X1=1e-05\n\n"
        "Redirect LineCodes.dss\nRedirect Lines.dss\nRedirect Transformers.dss\n"
        "Redirect LoadShapes.dss\nRedirect Loads.dss\nRedirect Capacitors.dss\n"
        "new monitor.m1 element=Line.a mode=0\nSet Voltagebases=[0.12, 7.2, 12.47]\n"
        "Calcvoltagebases\nBuscoords Buscoords.dss\nSolve mode=yearly stepsize=15m number=35040\n"
        "Export monitors m1\nPlot Profile Phases=All\n")
    (d / "Loads.dss").write_text(
        "New Load.load_a_1 conn=wye bus1=a.1 kV=0.12 model=1 kW=4.0 kvar=1.0 Phases=1 "
        "yearly=res_kw_1_pu\n\n"
        "New Load.load_b_1 conn=wye bus1=b.1 kV=0.12 model=1 kW=10.0 kvar=2.0 Phases=1 "
        "yearly=res_kw_2_pu\n")
    steps = 31 * 96 + 24
    kw = np.full((2, steps), 0.2, dtype=np.float32)
    kw[0, 100] = 1.0          # load a peaks alone at step 100
    kw[1, 500] = 1.0          # load b peaks alone at step 500 (the feeder peak: 4*0.2+10)
    kvar = kw * 0.5
    np.savez(root / "data" / "profiles" / "smartds_2018_aug.npz",
             kw=kw, kvar=kvar, kw_names=np.array(["res_kw_1_pu", "res_kw_2_pu"]),
             kvar_names=np.array(["res_kvar_1_pu", "res_kvar_2_pu"]),
             kw_ok=np.array([True, True]), kvar_ok=np.array([True, True]),
             load_names=np.array(["load_a_1", "load_b_1"]),
             load_kw=np.array([4.0, 10.0]), load_kvar=np.array([1.0, 2.0]),
             load_shape=np.array([0, 1], dtype=np.int32), load_bus=np.array(["a", "b"]),
             source_t0=np.array("2018-08-01T00:00"), t0=np.array("2026-08-01T00:00"),
             step_minutes=np.array(15, dtype=np.int32))
    return d


def test_smartds_loads_are_allocated_at_the_coincident_peak(tmp_path):
    from saturationpoint.xval import smartds as sd

    d = _mini_smartds(tmp_path)
    peak = sd.prepare(tmp_path, check=False)
    assert peak["step"] == 500
    assert peak["coincident_peak_kw"] == pytest.approx(4.0 * 0.2 + 10.0, rel=1e-6)
    assert peak["coincidence_factor"] == pytest.approx(10.8 / 14.0, rel=1e-6)
    loads = (d / sd.GENERATED_LOADS).read_text()
    assert "yearly=" not in loads
    assert "kW=0.8000000119 " in loads or "kW=0.8 " in loads   # 4 kW x 0.2 (float32)
    assert "kW=10 " in loads and "kvar=1 " in loads              # 2 kvar x 0.5
    master = (tmp_path / sd.GENERATED_MASTER).read_text().lower()
    for gone in ("solve", "plot", "export", "monitor", "loadshapes", "buscoords"):
        assert gone not in master
    assert f"redirect {sd.GENERATED_LOADS.lower()}" in master


def test_smartds_refuses_files_that_do_not_match_the_manifest(tmp_path):
    from saturationpoint.xval import smartds as sd

    _mini_smartds(tmp_path)
    with pytest.raises(RuntimeError, match="missing or changed"):
        sd.verify(tmp_path)
    with pytest.raises(RuntimeError, match="missing or changed"):
        sd.prepare(tmp_path)


# ---------------------------------------------------------------- staggered tariffs

def test_staggered_tariffs_price_a_midnight_start_as_the_next_morning():
    """The tariff helper had the same reading as the charging code: a start of 0 priced the
    whole day off-peak. Off-peak now runs from each start to 07:00."""
    from saturationpoint.shared.tariffs import staggered_tou

    windows = [t.off_peak_hours for t in staggered_tou()]
    assert [len(w) for w in windows] == [10, 9, 8, 7]
    assert windows[-1] == tuple(range(0, 7))
    for t in staggered_tou():
        v = t.rate_vector()
        assert v[19] == 0.28 and v[3] == 0.11          # evening on-peak, small hours off


def test_run_meta_keeps_one_entry_per_target():
    import json

    meta = json.loads((Path(__file__).resolve().parents[1] / "results" / "run_meta.json")
                      .read_text())
    assert set(meta) == {"targets"}
    for name in ("ch1", "ch6", "thermal", "validation", "realfeeders", "smartds"):
        assert name in meta["targets"], name
        assert {"python", "numpy", "matplotlib"} <= set(meta["targets"][name]["environment"])
