"""The measured layer: weather, queue and charging data, and the ingest traps."""
import json

import numpy as np
import pandas as pd
import pytest

from saturationpoint.paths import DERIVED
from saturationpoint.shared import queue as q
from saturationpoint.shared.weather import degree_days, load_stations, zone_of


def test_nineteen_stations_with_full_years():
    st = load_stations()
    assert len(st) == 19
    assert all(s.temp_c.shape == (8760,) for s in st.values())


@pytest.mark.parametrize("key,zone", [("duluth", 7), ("helena", 6), ("denver", 5),
                                      ("baltimore_washington", 4), ("portland", 4),
                                      ("charlotte_douglas", 3), ("houston_bush", 2),
                                      ("miami", 1)])
def test_zone_assignment(key, zone):
    assert load_stations()[key].zone == zone


def test_zone_3_threshold_is_cdd50_4500():
    # ASHRAE 169: 2500 CDD10C = 4500 CDD50F. A 3600 threshold puts Baltimore in zone 3.
    assert zone_of(4735, 4027) == 4
    assert zone_of(3308, 4972) == 3


def test_degree_days_hourly_method():
    t = np.full(8760, (55 - 32) * 5 / 9)
    assert degree_days(t, 65, "hdd") == pytest.approx(3650.0, rel=1e-6)
    assert degree_days(t, 65, "cdd") == 0.0


def test_queue_rows_and_dates_parsed():
    df = q.load_queue()
    assert len(df) == 36441
    # the Excel-serial trap: parsed with origin 1899-12-30 dates land in the right era
    yrs = df.q_date.dropna().dt.year
    assert yrs.between(1970, 2025).all() and yrs.median() >= 2015


def test_excel_serial_origin():
    s = pd.to_datetime(pd.Series([45000.0]), unit="D", origin="1899-12-30")
    assert str(s.iloc[0].date()) == "2023-03-15"


def test_status_not_dates_classifies_withdrawal():
    df = q.load_queue()
    wd = df.q_status.astype(str).str.lower().eq("withdrawn")
    dated = df.wd_date.notna() & wd
    # most withdrawn requests carry no withdrawal date, so classifying by date undercounts
    assert dated.sum() / wd.sum() < 0.5


def test_no_load_requests_in_lbnl():
    df = q.load_queue()
    assert not df.project_type.astype(str).str.lower().str.contains("load").any()


def test_km_and_incidence_basics():
    t = np.array([1, 2, 3, 4, 5, 6.0])
    e = np.array([1, 0, 1, 2, 1, 0])
    times, s = q.kaplan_meier(t, e == 1)
    assert np.all(np.diff(s) <= 0) and s[0] == pytest.approx(5 / 6)
    ci_t, ci = q.cumulative_incidence(t, e, cause=1)
    assert np.all(np.diff(ci) >= 0) and ci[-1] <= 1.0
    assert q.incidence_at(t, e, 5.0, hazard_multiplier=2.0) <= q.incidence_at(t, e, 5.0)


def test_acn_summary_is_the_full_extract():
    s = json.loads((DERIVED / "acn_session_stats.json").read_text())
    assert s["n_sessions"] == 49864
    assert set(s["sites"]) == {"caltech", "jpl", "office_01"}
    qs = np.array(s["energy_kwh_quantiles"])
    assert np.all(np.diff(qs) >= 0) and len(qs) == 101


def test_538_cross_check_file():
    d = pd.read_csv(DERIVED / "weather_538.csv")
    assert d.station.nunique() == 10 and len(d) == 3650
