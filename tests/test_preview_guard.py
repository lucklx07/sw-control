from __future__ import annotations

import math
import os
import random
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "generator"))

LAT0, LON0 = 41.7, 80.2


def _mix(n_near=5, n_far=5):
    rng = random.Random(7)
    pts = []
    for i in range(n_near):
        a = rng.random() * 2 * math.pi
        r = rng.random() * 0.002
        pts.append({"pointName": "near%d" % i,
                    "lat": LAT0 + r * math.sin(a), "lon": LON0 + r * math.cos(a),
                    "glat": LAT0 + r * math.sin(a), "glon": LON0 + r * math.cos(a),
                    "radius": 15.0})
    for i in range(n_far):
        pts.append({"pointName": "far%d" % i,
                    "lat": 24.72 + i * 0.001, "lon": 118.67 + i * 0.001,
                    "glat": 24.72 + i * 0.001, "glon": 118.67 + i * 0.001,
                    "radius": 15.0})
    return pts



def test_drop_far_points_filters_outliers():
    pytest.importorskip("Crypto", reason="swmode 依赖 pycryptodome")
    import swmode
    pts = _mix()
    wps = swmode.to_wgs_points(pts)
    kept = swmode._drop_far_points(wps)
    assert len(kept) == 5, "本校 5 个点应该全留下，实际 %d" % len(kept)
    for p in kept:
        la = p["lat"] if isinstance(p, dict) else p[0]
        assert abs(la - LAT0) < 0.05


def test_drop_far_points_keeps_small_sets():
    pytest.importorskip("Crypto", reason="swmode 依赖 pycryptodome")
    import swmode
    wps = [(LAT0, LON0), (LAT0 + 0.001, LON0), (24.72, 118.67)]
    assert swmode._drop_far_points(wps) == wps



def test_stadium_ring_vertex_cap():
    import rungen.route as R

    wps = [(LAT0, LON0), (LAT0 + 10.0, LON0 + 10.0), (LAT0 + 20.0, LON0 + 20.0)]
    t0 = time.time()
    ring = R._stadium_ring((LAT0, LON0), wps, straight_m=0.0, max_len=5000.0)
    assert time.time() - t0 < 2.0
    assert len(ring) <= 4001, "顶点数必须有硬上限，实际 %d" % len(ring)



def test_resolve_deliver_does_not_inflate():
    import rungen.route as R
    wps = [(LAT0, LON0), (LAT0 + 0.002, LON0), (LAT0, LON0 + 0.002), (24.72, 118.67)]
    deliver, laps, ring = R.resolve_deliver(5370.0, wps, quantize=True)
    assert deliver <= 5370.0 * 1.5, "交付被放大到 %.0f m" % deliver
    assert ring <= 5370.0 * 1.5



def test_prepare_with_dirty_points_is_fast(monkeypatch, tmp_path):
    pytest.importorskip("Crypto", reason="swmode 依赖 pycryptodome")
    import swmode

    pts = _mix()
    monkeypatch.setattr(swmode, "get_points", lambda *a, **k: (pts, "cache"))
    monkeypatch.setattr(swmode, "pool_points",
                        lambda raw, unid, area_id=-1: raw)   

    class _C:
        session = {"unid": 900001}

    t0 = time.time()
    res = swmode.prepare(_C(), "score", 5.37, campus_lat=LAT0, campus_lon=LON0,
                         unid=900001, pace="7:21", shape="track",
                         outdir=str(tmp_path), verbose=False)
    dt = time.time() - t0
    assert dt < 15.0, "生成耗时 %.1fs，脏点又把它拖回去了" % dt
    assert res.get("track") and os.path.exists(res["track"])
    assert "11174" not in str(res.get("warn") or "")



def test_parse_cp_arg_pipe_format():
    sys.path.insert(0, os.path.join(ROOT, "generator"))
    import run_gen
    name, la, lo, r = run_gen.parse_cp_arg("田径场16|40.551710|81.314190|15")
    assert name == "田径场16"
    assert abs(la - 40.55171) < 1e-9 and abs(lo - 81.31419) < 1e-9 and r == 15.0

    _n, la2, lo2, r2 = run_gen.parse_cp_arg("点A|40.5|81.3")
    assert (round(la2, 3), round(lo2, 3), r2) == (40.5, 81.3, 30.0)


def test_western_longitude_track_stays_near_campus(monkeypatch, tmp_path):
    pytest.importorskip("Crypto", reason="swmode 依赖 pycryptodome")
    import swmode

    lat, lon = 40.5519, 81.3138            
    pts = []
    for i in range(5):
        a = i * 2 * math.pi / 5
        pts.append({"pointName": "田径场%d" % (15 + i),
                    "lat": lat + 0.0005 * math.sin(a),
                    "lon": lon + 0.0006 * math.cos(a),
                    "glat": lat, "glon": lon, "radius": 15.0})
    monkeypatch.setattr(swmode, "get_points", lambda *a, **k: (pts, "cache"))
    monkeypatch.setattr(swmode, "pool_points", lambda raw, unid, area_id=-1: raw)

    class _C:
        session = {"unid": 92001}

    res = swmode.prepare(_C(), "score", 6.02, campus_lat=lat, campus_lon=lon,
                         unid=92001, pace="7:21", shape="track",
                         outdir=str(tmp_path), verbose=False)
    import json as _json
    track = _json.load(open(res["track"], encoding="utf-8"))
    for p in track["points"]:
        assert abs(p["lat"] - lat) < 0.02, "纬度跑到 %.3f 去了" % p["lat"]
        assert abs(p["lon"] - lon) < 0.02, "经度跑到 %.3f 去了" % p["lon"]
