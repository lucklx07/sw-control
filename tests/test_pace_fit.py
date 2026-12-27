from __future__ import annotations

import math

import pytest
from conftest import make_generator

from rungen.core import GeoPoint, haversine

BOUND = (240.0, 600.0)          
DLAT = 1.0 / 111320.0


def _mk_points(steps_m, dts_s, start=(30.5, 104.0)):
    la, lo = start
    t = 1_700_000_000_000
    pts = [GeoPoint(lat=la, lon=lo, ts_ms=t, speed=2.0)]
    for d, dt in zip(steps_m, dts_s):
        la += d * DLAT
        t += int(round(dt * 1000))
        pts.append(GeoPoint(lat=la, lon=lo, ts_ms=t, speed=2.0))
    return pts


def _paces(points):
    out = []
    for a, b in zip(points, points[1:]):
        dt = (b.ts_ms - a.ts_ms) / 1000.0
        d = haversine(a.lat, a.lon, b.lat, b.lon)
        if dt > 0 and d > 0:
            out.append(1000.0 * dt / d)
    return out


def _snapshot(points):
    return [(p.lat, p.lon) for p in points]



def test_fit_slow_segment_is_pulled_back():
    g = make_generator(pace_bounds=BOUND)
    pts = _mk_points([9.0] * 6 + [5.6] + [9.0] * 6, [5.0] * 13)
    dur0 = pts[-1].ts_ms - pts[0].ts_ms
    assert _paces(pts)[6] > BOUND[1]          

    moved = g._fit_pace_bounds(pts)
    assert moved >= 1
    assert pts[-1].ts_ms - pts[0].ts_ms == dur0, "总时长必须分毫不差"
    assert all(BOUND[0] <= p <= BOUND[1] for p in _paces(pts)), _paces(pts)



def test_fit_fast_segment_is_pulled_back():
    g = make_generator(pace_bounds=BOUND)
    pts = _mk_points([9.0] * 6 + [30.0] + [9.0] * 6, [5.0] * 13)
    dur0 = pts[-1].ts_ms - pts[0].ts_ms
    assert _paces(pts)[6] < BOUND[0]

    g._fit_pace_bounds(pts)
    assert pts[-1].ts_ms - pts[0].ts_ms == dur0
    assert all(BOUND[0] <= p <= BOUND[1] for p in _paces(pts)), _paces(pts)



def test_fit_never_moves_coordinates():
    g = make_generator(pace_bounds=BOUND)
    pts = _mk_points([9.0] * 5 + [5.2, 21.0] + [9.0] * 5, [5.0] * 12)
    before = _snapshot(pts)
    g._fit_pace_bounds(pts)
    assert _snapshot(pts) == before



def test_fit_is_noop_without_bounds():
    g = make_generator()                       
    pts = _mk_points([9.0] * 6 + [5.6] + [9.0] * 6, [5.0] * 13)
    before = [p.ts_ms for p in pts]
    assert g._fit_pace_bounds(pts) == 0
    assert [p.ts_ms for p in pts] == before


def test_fit_survives_impossible_bounds():
    g = make_generator(pace_bounds=(24.0, 25.0))
    pts = _mk_points([9.0] * 10, [5.0] * 10)
    dur0 = pts[-1].ts_ms - pts[0].ts_ms
    g._fit_pace_bounds(pts)                    
    assert pts[-1].ts_ms - pts[0].ts_ms == dur0



def test_generate_calls_fit_when_bounds_present(monkeypatch):
    from rungen.engine import RunningGenerator

    called = {}

    def spy(self, points):
        called["n"] = len(points)
        return 0

    monkeypatch.setattr(RunningGenerator, "_fit_pace_bounds", spy)
    make_generator(pace_bounds=BOUND).generate()
    assert called.get("n", 0) > 10, "generate() 没调用 _fit_pace_bounds"
