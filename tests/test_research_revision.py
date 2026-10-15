"""Tests for what the October 2026 literature review added: balancing conventions for H2,
the randomized-delay track, payback by displaced fuel, the LBNL replication, the H1
mechanism diagnostic, the published-benchmark comparison and the real-feeder harness."""
import json
from pathlib import Path

import numpy as np
import pytest

from saturationpoint.shared import costalloc as ca

ROOT = Path(__file__).resolve().parents[1]
R = {}
for p in sorted((ROOT / "results").glob("*.json")):
    if p.name != "run_meta.json":
        R.update(json.loads(p.read_text()))


def v(name, *path):
    x = R[name]["value"]
    for k in path:
        x = x[k]
    return x


# ------------------------------------------------------------------ H2 conventions
@pytest.fixture(scope="module")
def grid():
    return ca.build_118()


@pytest.mark.parametrize("conv", ["common_load_fleet", "common_gen_fleet", "single_slack"])
def test_common_conventions_make_load_the_mirror_of_generation(grid, conv):
    for bus in (5, 40, 90):
        assert np.allclose(grid.shift_factors(bus, "load", conv),
                           -grid.shift_factors(bus, "gen", conv))


def test_counterparty_convention_is_not_a_mirror(grid):
    assert not np.allclose(grid.shift_factors(40, "load", "counterparty"),
                           -grid.shift_factors(40, "gen", "counterparty"))


def test_unknown_convention_rejected(grid):
    with pytest.raises(ValueError):
        grid.shift_factors(1, "gen", "nearest_plant")


def test_counterparty_reproduces_the_preregistered_estimate():
    assert v("h2_by_balancing_convention", "counterparty", "coef") == pytest.approx(
        v("h2_panel_regression", "coef"), abs=1e-4)


def test_h2_direction_survives_every_convention_and_rating_rule():
    for rec in v("h2_by_balancing_convention").values():
        assert rec["coef"] > 0 and rec["ci_low"] > 0
    for by_conv in v("h2_by_rating_headroom").values():
        for rec in by_conv.values():
            assert rec["coef"] > 0 and rec["ci_low"] > 0


def test_h2_asymmetry_sits_at_buses_without_generation():
    cell = v("h2_by_bus_type", "counterparty")
    assert cell["at_buses_without_generation"]["ci_low"] > 0
    assert cell["at_generation_buses"]["ci_low"] < 0 < cell["at_generation_buses"]["ci_high"]
    assert cell["at_buses_without_generation"]["coef"] == pytest.approx(0.4903, abs=1e-3)


# ------------------------------------------------------------------ chapters 1-4
def test_short_random_delay_cuts_the_ramp_not_the_plateau():
    assert v("randomized_delay_ramp_ratio", "delay_600s") < 0.2
    assert v("randomized_delay_peak_ratio", "delay_600s") > 1.15
    assert v("randomized_delay_peak_ratio", "delay_600s") == pytest.approx(1.1897, abs=1e-3)
    assert v("randomized_delay_needed_for_parity") == 10800


def test_delay_peak_ratio_falls_with_delay_length():
    r = v("randomized_delay_peak_ratio")
    seq = [r[f"delay_{d}s"] for d in (0, 600, 1800, 3600, 10800)]
    assert all(b <= a + 1e-9 for a, b in zip(seq, seq[1:]))


def test_heat_pumps_pay_back_against_every_fuel_but_gas():
    fuel = v("payback_by_displaced_fuel")
    for f in ("propane", "fuel_oil", "electric_resistance"):
        assert fuel[f]["share_of_stations_never_paying_back"] == 0.0
    gas = fuel["natural_gas"]["median_payback_yr_by_zone"]
    assert all(gas[z] is None for z in ("4", "5", "6", "7"))
    assert fuel["propane"]["median_payback_yr_by_zone"]["5"] == pytest.approx(5.5, abs=0.05)


def test_lbnl_headline_replicates_within_a_point():
    rep = v("lbnl_headline_replication")
    pub = rep["lbnl_published_share_of_capacity"]
    assert rep["operational_share_of_capacity"] == pytest.approx(pub["operational"], abs=0.01)
    assert rep["withdrawn_share_of_capacity"] == pytest.approx(pub["withdrawn"], abs=0.01)
    assert rep["active_share_of_capacity"] == pytest.approx(pub["active"], abs=0.01)
    assert R["lbnl_headline_replication"]["provenance"] == "measured"


def test_h1_mechanism_diagnostic_points_the_way_the_review_proposed():
    m = v("h1_mechanism_ev_energy_in_heat_pump_peak_hours")
    assert m["median_share_managed"] > 2 * m["median_share_unmanaged"]
    assert m["share_hp_binding_overnight_managed"] > m["share_hp_binding_overnight_unmanaged"]
    assert m["median_share_managed"] == pytest.approx(0.3847, abs=1e-3)


# ------------------------------------------------------------------ V.1
def test_population_is_lighter_than_smart_ds_but_inside_pnnl():
    b = v("population_vs_published_feeder_benchmarks")
    assert b["peak_mw"]["share_below"] > 0.5
    assert b["peak_mw_vs_pnnl_1247kv"]["share_inside_published_range"] > 0.95
    assert b["customers_per_feeder"]["share_inside_published_range"] == 1.0


def test_trunk_planning_limits_never_bind_on_existing_load():
    t = v("population_peak_vs_trunk_planning_limits")
    assert t["share_of_feeders_whose_peak_exceeds_400a"] == 0.0


def test_trunk_caps_leave_ev_numbers_unchanged():
    s = v("robustness_by_variant")
    for cap in ("trunk_limit_400a", "trunk_limit_600a"):
        assert s[cap]["ev_unmanaged_median"] == s["base"]["ev_unmanaged_median"]
        assert s[cap]["ev_timer_median"] == s["base"]["ev_timer_median"]
    assert s["trunk_limit_400a"]["dc_median_mw"] < s["base"]["dc_median_mw"]


# ------------------------------------------------------------------ V.2 harness
# OpenDSS resets a line's length unit to "none" when impedances are given after `units`,
# so every `units=` below comes last (the real circuits use line codes and are unaffected).
TINY = """
clear
new circuit.tiny basekv=12.47 pu=1.0 phases=3 bus1=sourcebus
new line.l1 bus1=sourcebus bus2=b1 phases=3 length=2 r1=0.3 x1=0.6 r0=0.6 x0=1.8 c1=0 c0=0 normamps=200 units=km
new transformer.reg phases=3 windings=2 buses=[b1 b1r] conns=[wye wye] kvs=[12.47 12.47] kvas=[10000 10000] xhl=0.1 %loadloss=0.001
new line.l2 bus1=b1r bus2=b2 phases=3 length=3 r1=0.1 x1=0.2 r0=0.2 x0=0.6 c1=0 c0=0 normamps=250
new line.l3 bus1=b2 bus2=b3 phases=3 length=0.5 r1=0.3 x1=0.6 r0=0.6 x0=1.8 c1=0 c0=0 units=km
new transformer.t1a phases=1 windings=2 buses=[b2.1 s1.1] conns=[wye wye] kvs=[7.2 0.24] kvas=[25 25] xhl=2 %loadloss=1
new transformer.t1b phases=1 windings=2 buses=[b2.2 s1.2] conns=[wye wye] kvs=[7.2 0.24] kvas=[25 25] xhl=2 %loadloss=1
new transformer.t2 phases=1 windings=2 buses=[b3.1 s2.1] conns=[wye wye] kvs=[7.2 0.24] kvas=[25 25] xhl=2 %loadloss=1
new line.sv1 bus1=s1.1 bus2=s1b.1 phases=1 length=30 r1=0.0005 x1=0.0001 r0=0.0005 x0=0.0001 c1=0 c0=0 units=m
new load.c1a bus1=s1.1 phases=1 kv=0.24 kw=3 pf=0.95
new load.c1b bus1=s1.2 phases=1 kv=0.24 kw=3 pf=0.95
new load.c2 bus1=s1b.1 phases=1 kv=0.24 kw=4 pf=0.95
new load.c3 bus1=s2.1 phases=1 kv=0.24 kw=5 pf=0.95
set voltagebases=[12.47, 0.4157]
calcvoltagebases
"""


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    pytest.importorskip("opendssdirect")
    from saturationpoint.xval import real_feeders as rf

    d = tmp_path_factory.mktemp("tiny")
    (d / "master.dss").write_text(TINY)
    cdef = rf.CircuitDef("tiny", "master.dss", "12.47 kV", True, unitless_length="kft")
    return rf, rf.RealFeeder(cdef, d)


def test_units_of_shared_secondary_form_one_service_area(tiny):
    rf, f = tiny
    assert f.n_areas == 2
    assert sorted(f.area_kva.tolist()) == [25.0, 50.0]
    assert sorted(f.area_customers.tolist()) == [1.0, 2.0]


def test_two_half_loads_on_one_bus_are_one_customer(tiny):
    rf, f = tiny
    assert int(f.site_customers.sum()) == 3
    assert len(f.site_names) == 3


def test_default_rated_line_is_treated_as_unrated(tiny):
    rf, f = tiny
    assert len(f.un_off) == 1 and len(f.ln_off) == 2


def test_reach_crosses_the_series_regulator_and_reads_unitless_as_kft(tiny):
    rf, f = tiny
    assert f.unitless_lines == 1
    assert f.reach_km == pytest.approx(2.0 + 3 * 0.3048 + 0.5, abs=1e-6)


def test_snapshot_loading_and_voltage_are_sane(tiny):
    rf, f = tiny
    snap = f.snapshot(*f.loads_at(1.0, np.zeros(len(f.site_names))))
    assert snap.converged
    assert 0.1 < snap.area_u.max() < 0.4
    assert 0.95 < snap.v.min() <= 1.0 + 1e-9


# ------------------------------------------------------------------ V.2 results
def test_real_feeder_structure_is_measured_at_the_pinned_commit():
    from saturationpoint.xval import real_feeders as rf
    rec = R["real_feeder_structure"]
    assert rec["provenance"] == "measured"
    assert rec["inputs"]["pinned_commit"] == rf.PINNED_COMMIT
    assert set(rec["value"]) == {c.key for c in rf.CIRCUITS}
    tested = {k for k, s in rec["value"].items() if s["ev_test"]}
    assert tested == {"EPRI Ckt5", "EPRI Ckt24", "EPRI J1", "EPRI M1", "IEEE 8500-node"}


def test_real_circuits_start_closer_to_their_limits_than_the_population():
    before = v("real_feeder_before_any_ev")
    assert all(b["converged_every_hour"] for b in before.values())
    assert not any(b["passes_population_screen"] for b in before.values())
    over = {k for k, b in before.items() if b["over_a_limit_before_any_ev"]}
    assert over == set(before) - {"EPRI J1"}
    assert 0.95 < before["EPRI J1"]["max_service_area_loading"] <= 1.0


def test_first_violation_is_defined_only_on_j1_and_far_below_the_population():
    ev = v("real_feeder_ev_saturation")
    assert [k for k, e in ev.items() if e["first_violation_defined"]] == ["EPRI J1"]
    j1 = ev["EPRI J1"]["first_unmanaged"]
    assert j1["median"] == pytest.approx(0.5859, abs=1e-3)
    assert j1["median"] < v("real_vs_synthetic_ev_saturation", "synthetic_zone4",
                            "first_unmanaged", "p25")


def test_every_real_circuit_saturates_below_the_synthetic_median():
    comp = v("real_vs_synthetic_ev_saturation")
    z4 = comp["synthetic_zone4"]["share_unmanaged"]["median"]
    for k, e in v("real_feeder_ev_saturation").items():
        assert e["share_unmanaged"]["median"] < z4, k
    assert v("real_feeder_ev_saturation", "EPRI J1", "share_unmanaged", "median") == \
        pytest.approx(47.46, abs=0.01)


def test_timer_direction_fails_only_where_unmanaged_charging_breaks_voltage_at_once():
    ev = v("real_feeder_ev_saturation")
    fails = {k for k, e in ev.items() if not e["timer_below_unmanaged"]}
    assert fails == {"EPRI Ckt5", "IEEE 8500-node"}
    for k in fails:
        e = ev[k]
        assert e["share_unmanaged"]["binding"] == "voltage"
        assert e["share_unmanaged"]["median"] < 5.0
    # since the midnight-boundary fix (v1.2.0) staggering beats the timer on all five
    s = v("real_vs_synthetic_ev_saturation", "summary")
    assert (s["timer_below_unmanaged"], s["staggered_above_timer"]) == (3, 5)


def test_synthetic_directions_are_scored_under_the_same_criterion():
    z4 = v("real_vs_synthetic_ev_saturation", "synthetic_zone4")
    assert z4["share_of_feeders_timer_below_unmanaged"] == pytest.approx(0.8939, abs=1e-3)
    assert z4["share_of_feeders_staggered_above_timer"] == pytest.approx(0.9394, abs=1e-3)


def test_controls_were_held_on_a_negligible_share_of_power_flows():
    ev = v("real_feeder_ev_saturation")
    held = sum(e["snapshots_with_controls_held"] for e in ev.values())
    total = sum(e["snapshots"] for e in ev.values())
    assert held / total < 0.002          # 12 of 9,228 in v1.2.0


def test_unitless_lines_outside_m1_are_stubs_or_the_ckt24_tie():
    st = v("real_feeder_structure")
    for k, s in st.items():
        if k not in ("EPRI M1", "EPRI Ckt24"):
            assert s["longest_unitless_line_in_file_units"] <= 0.001, k
    assert st["EPRI Ckt24"]["unitless_lines"] == 1


def test_ckt7_customer_statistics_are_left_empty():
    ckt7 = v("real_feeder_structure", "EPRI Ckt7")
    assert ckt7["customers"] is None
    assert ckt7["installed_service_kva_per_customer"] is None
    assert ckt7["percentile_in_population"]["customers"] is None
    assert ckt7["installed_service_kva"] > 0 and ckt7["customer_sites"] > 0


def test_ckt5_installed_kva_per_customer_matches_the_published_derived_value():
    # V.1's upper benchmark bound is EPRI Ckt5's value derived from Postigo Marcos et al.
    published = v("population_vs_published_feeder_benchmarks", "installed_kva_per_customer",
                  "published_range")[1]
    measured = v("real_feeder_structure", "EPRI Ckt5", "installed_service_kva_per_customer")
    assert measured == pytest.approx(published, rel=0.03)


# ------------------------------------------------------------------ round 3 literature
def test_ev_model_diversity_and_dwell_agree_with_uk_trials():
    ev = v("ev_model_vs_field_trials")
    pub = R["ev_model_vs_field_trials"]["inputs"]["published"]
    assert ev["after_diversity_ratio_to_charger_kw"]["n_2000"] < pub["after_diversity_ratio_max"]["value"]
    assert ev["mean_plugged_hours"] > pub["plugged_hours_mean_min"]["value"]
    # diversity improves with fleet size
    r = ev["after_diversity_ratio_to_charger_kw"]
    assert r["n_50"] >= r["n_200"] >= r["n_2000"]


def test_no_federal_incentive_for_gas_switching_after_may_2026():
    reg = v("payback_by_incentive_regime")
    assert reg["from_june_2026_gas_to_heat_pump"]["incremental_usd"] == \
        reg["pre_ira_no_credit"]["incremental_usd"]
    assert "heehr_income_qualified_fuel_switch_until_may_2026" in reg
    assert "Program Notice 26-2" in R["payback_by_incentive_regime"]["inputs"]["source"]
