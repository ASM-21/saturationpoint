"""Every headline number is pinned. If a code change moves one, this fails first, and the
fix is to update the number here, in results/, and in the prose, in the same commit."""
import json
from pathlib import Path

import numpy as np
import pytest

from saturationpoint.provenance import Result
from saturationpoint.shared.feeder_state import evaluate
from saturationpoint.shared.feeders import load_population
from saturationpoint.shared.weather import load_stations
from saturationpoint.ch4_combined import build_state
from saturationpoint.xval.stacking_xval import recompute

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


def test_every_record_validates_against_the_schema():
    for name, rec in R.items():
        Result(**rec)          # raises if provenance, value and blocker disagree


def test_counts_and_blocked_tracks():
    blocked = sorted(n for n, r in R.items() if r["provenance"] == "blocked")
    assert blocked == ["announced_capacity_cross_check", "announced_capacity_vs_forecast",
                       "dc_vs_generation_queue_timeline", "ev_forecast_vs_irp",
                       "h2_empirical_version"]
    assert len(R) >= 75


def test_measured_records_name_a_dataset():
    for rec in R.values():
        if rec["provenance"] == "measured":
            assert rec["inputs"].get("dataset")


PINS = [
    (("ev_saturation_median_by_strategy", "unmanaged"), 22.4609375, 0.01),
    (("ev_saturation_median_by_strategy", "tou_timer"), 15.234375, 0.01),
    (("ev_saturation_median_by_strategy", "managed"), 38.18359375, 0.01),
    (("tou_timer_worse_than_unmanaged_share",), 0.62667, 0.001),
    (("peak_ratio_vs_unmanaged", "tou_timer"), 1.13942, 0.001),
    (("rebound_peak_ratio_under_heterogeneity", "30pct_respond"), 0.97060, 0.001),
    (("intra_hour_sharpening", "tou_timer", "sharpening"), 1.2007, 0.001),
    (("breakeven_elec_price_by_zone", "5"), 0.1438, 0.0005),
    (("hp_saturation_by_zone", "7"), 0.390625, 0.01),
    (("dc_hosting_capacity_mw", "median"), 3.134765625, 0.01),
    (("dc_hosting_capacity_mw", "max"), 12.7734375, 0.01),
    (("share_of_feeders_hosting_size", "25MW"), 0.0, 1e-9),
    (("generation_completion_probability", "within_5_years"), 0.0629, 0.0001),
    (("baseline_scenario_already_violated_share",), 0.69333, 0.001),
    (("saturation_alone_vs_stacked", "joint_trajectory_median"), 8.203125, 0.01),
    (("h1_spillover_to_point_load_headroom", "median_diff"), 331.4208984375, 0.5),
    (("h1_spillover_to_heat_pump_capacity", "share_positive"), 0.35667, 0.001),
    (("h2_panel_regression", "coef"), 0.43306, 0.001),
    (("h2_panel_regression", "ci_low"), 0.26794, 0.001),
    (("staggered_vs_single_boundary_tou", "median_saturation_staggered_pct"), 25.87890625, 0.01),
    (("firm_headroom_gain_kw", "managed_charging"), 394.86, 0.5),
    (("cost_per_kw_firm_year", "tou_randomized_start"), 2.5, 0.05),
]


@pytest.mark.parametrize("path,want,tol", PINS, ids=[".".join(p[0]) for p in PINS])
def test_headline_pinned(path, want, tol):
    assert v(*path) == pytest.approx(want, abs=tol)


def test_every_headline_direction_survives_every_analyst_choice():
    verdicts = v("robustness_direction_verdicts")
    assert set(verdicts) == {"timer_below_unmanaged", "no_feeder_hosts_25mw",
                             "h1_point_load_positive", "staggering_beats_single_boundary"}
    for d in verdicts.values():
        assert d["failed_in"] == [] and d["held_in"] == d["of"] == 10


def test_transformer_limit_is_the_choice_that_moves_ev_saturation_most():
    s = v("robustness_by_variant")
    base = s["base"]["ev_unmanaged_median"]
    moves = {k: abs(x["ev_unmanaged_median"] - base) for k, x in s.items()}
    assert max(moves, key=moves.get) == "xfmr_limit_1.2"
    assert s["xfmr_limit_1.2"]["ev_unmanaged_median"] == pytest.approx(52.9296875, abs=0.01)


def test_h2_is_never_reported_without_its_interval():
    fit = v("h2_panel_regression")
    assert fit["ci_low"] < fit["coef"] < fit["ci_high"] and fit["ci_low"] > 0


def test_curtailment_uplift_is_the_identity_it_claims_to_be():
    cap = v("dc_hosting_capacity_by_flexibility")
    assert cap["f30"] / cap["f0"] == pytest.approx(1 / 0.7, rel=0.02)


def test_stacking_xval_on_negative_voltage_utilization_feeders():
    # the first version of 4.6 blew up where u_volt < 0 (service voltage above 1.0 pu)
    specs, _ = load_population()
    st = load_stations()
    seen_negative = False
    for spec in specs[:25]:
        s = build_state(spec, st)
        a = recompute(s, 20.0, 20.0, 0.5)
        b = evaluate(s, ev_pen=20.0, hp_pen=20.0, dc_mw=0.5)
        seen_negative |= b.u_volt < 0
        assert abs(a["u_volt"] - b.u_volt) < 1e-6 and abs(a["u_xfmr"] - b.u_xfmr) < 1e-6
    assert seen_negative
