"""Track 5.6: chapter 5's programs discounted by measured demand response realisation."""
import json
from pathlib import Path

import numpy as np
import pytest

from saturationpoint import ch5_flex as c5
from saturationpoint.shared import evsessions as evs
from saturationpoint.shared.evsessions import EVParams
from saturationpoint.shared.feeder_state import FeederState, attach_ev, attach_hp
from saturationpoint.shared.feeders import load_population
from saturationpoint.shared.loads import HomeParams
from saturationpoint.shared.weather import load_stations

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def states():
    specs, _ = load_population(3)
    stations = load_stations()
    out = []
    for spec in specs:
        st = FeederState.build(spec, stations[spec.station_key], HomeParams())
        attach_hp(st)
        attach_ev(st, "managed", EVParams())
        out.append(st)
    return out


def test_full_response_reproduces_track_5_1():
    sweep = c5.sweep_5_6(3, shares=(1.0,), n_workers=1)
    _, base = c5.track_5_1(3)
    for prog in c5.PROGRAMS_5_6:
        assert np.allclose(sweep[f"{prog}@1.0"], base[f"{prog}_firm_kw"])
    assert np.allclose(sweep.none_firm_kw, base.none_firm_kw)


def test_partial_managed_delivers_the_same_energy(states):
    for st in states:
        full = c5.partial_managed_profile(st, 1.0, 10.0).sum()
        for s in (0.0, 0.429, 0.7):
            assert c5.partial_managed_profile(st, s, 10.0).sum() == pytest.approx(full)


def test_no_responders_is_unmanaged_charging(states):
    for st in states:
        p = EVParams(responder_share=0.0)
        rng = np.random.default_rng(st.spec.seed)
        fleet = evs.sample_fleet(len(st.lay.homes), rng, p)
        mask = st.lay.rank_ev < 0.10
        sub = evs.Fleet(fleet.energy_kwh * mask[:, None], fleet.power_kw * mask,
                        fleet.arrival_h, fleet.dwell_h, fleet.plugged & mask[:, None],
                        fleet.responder)
        want = evs.charging_profiles(sub, "unmanaged", p, rng=rng)
        assert np.allclose(c5.partial_managed_profile(st, 0.0, 10.0), want)


def test_responders_nest_as_the_share_falls():
    rng = np.random.default_rng(7)
    a = evs.sample_fleet(400, rng, EVParams(responder_share=0.6)).responder
    rng = np.random.default_rng(7)
    b = evs.sample_fleet(400, rng, EVParams(responder_share=0.3)).responder
    assert (b <= a).all() and b.sum() < a.sum()


def test_realisation_anchors_follow_their_years():
    real = c5.load_realisation()
    years = {int(k): v for k, v in real["by_year"].items()}
    a = real["anchors"]
    assert a["mean"] == round(sum(years.values()) / len(years), 3)
    assert a["low"] == round(min(years.values()), 3) == round(years[a["low_year"]], 3)
    assert a["high"] == round(max(years.values()), 3) == round(years[a["high_year"]], 3)
    assert len(real["phantomload_commit"]) == 40


def test_crossing_interpolates_and_reports_never():
    assert c5._crossing([0.0, 0.5, 1.0], [0.0, 10.0, 20.0], 15.0) == pytest.approx(0.75)
    assert c5._crossing([0.0, 1.0], [0.0, 1.0], 2.0) is None
    assert c5._crossing([0.0, 1.0], [3.0, 4.0], 1.0) == 0.0


# ---------------------------------------------------------------- pinned results
R = json.loads((ROOT / "results" / "ch5.json").read_text())


def v(name, *path):
    x = R[name]["value"]
    for k in path:
        x = x[k]
    return x


def test_full_response_column_matches_track_5_1_results():
    for prog in c5.PROGRAMS_5_6:
        assert v("firm_gain_by_responder_share", prog, "1.0") == pytest.approx(
            v("firm_headroom_gain_kw", prog))
        assert v("cost_per_kw_firm_year_by_responder_share", prog, "1.0") == pytest.approx(
            v("cost_per_kw_firm_year", prog))


PINS_5_6 = [
    (("retained_gain_at_measured_realisation", "retained", "managed_charging", "0.429"),
     0.3050, 0.001),
    (("retained_gain_at_measured_realisation", "retained", "tou_randomized_start", "0.429"),
     0.4340, 0.001),
    (("cost_per_kw_firm_year_by_responder_share", "managed_charging", "0.429"), 64.3, 0.05),
    (("cost_per_kw_firm_year_by_responder_share", "tou_randomized_start", "0.429"), 5.8, 0.05),
    (("delivered_flexibility_predictions", "managed_share_to_beat_full_tou"), 0.659, 0.001),
]


@pytest.mark.parametrize("path,want,tol", PINS_5_6, ids=[".".join(p[0][-2:]) for p in PINS_5_6])
def test_delivered_flexibility_pinned(path, want, tol):
    assert v(*path) == pytest.approx(want, abs=tol)


def test_predictions_are_scored_by_the_preregistered_rule():
    a = c5.load_realisation()["anchors"]
    m = v("retained_gain_at_measured_realisation", "retained", "managed_charging",
          str(a["mean"]))
    lo = v("retained_gain_at_measured_realisation", "ci95_at_mean",
           "tou_randomized_start")[0]
    p = v("delivered_flexibility_predictions", "predictions")
    assert p["P1_managed_proportional"] == (abs(m - a["mean"]) <= 0.10)
    assert p["P2_tou_less_than_proportional"] == (lo > a["mean"])
    assert p["P3_ordering_holds_at_anchors"] == all(
        v("delivered_flexibility_predictions", "ordering_by_anchor").values())
