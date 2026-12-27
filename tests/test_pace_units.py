from __future__ import annotations

import pytest

import pace_units as pu


def test_baogai_bounds_min_km():
    f, s, unit, note = pu.resolve(4.0, 10.0)
    assert unit == "min_km"
    assert note == ""
    assert round(f) == 240 and round(s) == 600


def test_ms_campus_auto_switch():
    f, s, unit, note = pu.resolve(2.17, 10.0)
    assert unit == "m_s", "2'10\"/km 不可能，必须改读 m/s"
    assert (round(f), round(s)) == (100, 461)
    assert "m/s" in note


def test_ms_campus_rejects_746():
    f, s, _unit, _ = pu.resolve(2.17, 10.0)
    assert s < 466 < 600


def test_seconds_form_passthrough():
    f, s, unit, _ = pu.resolve(240, 600)
    assert (round(f), round(s)) == (240, 600) and unit == "min_km"


def test_real_account_20261109():
    f, s, unit, note = pu.resolve(2.0, 100.0)
    assert unit == "m_s" and note
    assert (round(f), round(s)) == (10, 500)
    assert s < 540, "9'00\"/km 必须被判超限，否则会静默放行"


def test_hundred_is_unlimited_not_100s():
    assert pu.bounds(4.0, 100.0) == (240.0, 6000.0)
    assert pu.resolve(4.0, 100.0)[2] == "min_km"


def test_bounds_order_insensitive():
    assert pu.bounds(10.0, 4.0) == pu.bounds(4.0, 10.0)


def test_fmt_pace():
    assert pu.fmt_pace(339.5) == "5'40\""
    assert pu.fmt_pace(600) == "10'00\""
    assert pu.fmt_pace(0) == "-"
    assert pu.fmt_pace(None) == "-"


@pytest.mark.parametrize("lo,hi", [(None, None), ("", "x"), (0, 0), (-4, 10)])
def test_bad_input(lo, hi):
    assert pu.resolve(lo, hi)[0] is None
