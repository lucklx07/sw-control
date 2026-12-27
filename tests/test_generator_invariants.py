from __future__ import annotations

import math

from invariants import (
    check_cadence, check_checkpoints, check_closure, check_distance,
    check_pace, check_steps_integral, check_stride_identity, check_time_axis,
    haversine, norm_points,
)


def _ok(errors, label: str) -> None:
    assert errors == [], "%s 存在 %d 个问题：\n  - %s" % (
        label, len(errors), "\n  - ".join(errors[:10]))





def test_time_axis_exact(rec_track):
    pts = norm_points(rec_track.points)
    start = pts[0]["ts"]
    dur_ms = int(round(rec_track.duration_s * 1000))
    _ok(check_time_axis(pts, start, dur_ms), "时间轴")


def test_time_axis_duration_driven(rec_duration):
    pts = norm_points(rec_duration.points)
    span = pts[-1]["ts"] - pts[0]["ts"]
    assert abs(span - 600_000) <= 1, (
        "时长驱动生成的总跨度 %dms，应为 600000ms" % span)


def test_timestamps_are_not_all_on_5s_grid(rec_track):
    pts = norm_points(rec_track.points)
    dts = [pts[i]["ts"] - pts[i - 1]["ts"] for i in range(1, len(pts))]
    off_grid = sum(1 for d in dts if d % 5000 != 0)
    assert off_grid >= len(dts) * 0.05, (
        "%d/%d 个间隔都在 5 秒网格上，采样过于规整" % (len(dts) - off_grid, len(dts)))





def test_distance_conservation(rec_track):
    pts = norm_points(rec_track.points)
    _ok(check_distance(pts, rec_track.distance_m), "里程守恒")


def test_loop_is_closed(rec_track):
    pts = norm_points(rec_track.points)
    _ok(check_closure(pts, tol_m=0.5), "闭环")


def test_free_run_is_closed_and_has_no_checkpoints(rec_free):
    pts = norm_points(rec_free.points)
    _ok(check_closure(pts, tol_m=0.5), "自由跑闭环")
    assert rec_free.checkpoints == [], "自由跑不应带打卡点"
    _ok(check_distance(pts, rec_free.distance_m), "自由跑里程")





def test_all_checkpoints_hit(rec_track):
    assert rec_track.checkpoints, "计分跑应带打卡点结果"
    _ok(check_checkpoints(rec_track.checkpoints), "打卡点")


def test_checkpoint_near_miss_would_be_caught(rec_track):
    cps = [dict(c) for c in rec_track.checkpoints]
    cps[0]["hit_dist_m"] = float(cps[0]["radius_m"]) + 5.0
    assert check_checkpoints(cps), "超出半径的打卡点未被识别"





def test_stride_identity_holds(rec_track):
    pts = norm_points(rec_track.points)
    _ok(check_stride_identity(pts, tol_mps=0.02), "步态恒等式")


def test_stride_identity_is_tight(rec_track):
    pts = norm_points(rec_track.points)
    worst = max(abs(p["cadence"] / 60.0 * p["stride_cm"] / 100.0 - p["speed"])
                for p in pts if p["cadence"] > 0)
    assert worst < 0.005, "最大步态重建误差 %.4f m/s 偏大" % worst





def test_pace_within_rule(rec_track):

    _ok(check_pace(rec_track.distance_m, rec_track.duration_s, 120.0, 720.0), "配速")


def test_cadence_within_envelope(rec_track):
    pts = norm_points(rec_track.points)

    _ok(check_cadence(pts, 40.0, 300.0), "步频（服务端）")
    _ok(check_cadence(pts, 98.0, 208.0), "步频（生理包络）")


def test_avg_cadence_matches_total_steps(rec_track):
    avg = rec_track.total_steps * 60.0 / rec_track.duration_s
    assert abs(avg - rec_track.avg_cadence) <= 2.0, (
        "平均步频 %.1f 与 totalSteps/duration 推出的 %.1f 不一致"
        % (rec_track.avg_cadence, avg))





def test_total_steps_matches_integral(rec_track):
    pts = norm_points(rec_track.points)
    _ok(check_steps_integral(pts, rec_track.total_steps, tol_rel=0.015), "步数积分")





def test_same_seed_is_reproducible():
    from conftest import make_generator
    a = make_generator().generate()
    b = make_generator().generate()
    assert len(a.points) == len(b.points)
    for pa, pb in zip(a.points, b.points):
        assert (pa.ts_ms, round(pa.lat, 7), round(pa.lon, 7)) == \
               (pb.ts_ms, round(pb.lat, 7), round(pb.lon, 7)), "同种子结果不一致"


def test_geometry_avoids_absurd_jumps(rec_track):
    pts = norm_points(rec_track.points)
    worst = max(haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                          pts[i]["lat"], pts[i]["lon"])
                for i in range(1, len(pts)))
    assert worst < 60.0, "存在 %.1fm 的单段跳变" % worst


def test_no_nan_or_out_of_range(rec_track):
    for p in rec_track.points:
        assert math.isfinite(p.lat) and math.isfinite(p.lon)
        assert -90 <= p.lat <= 90 and -180 <= p.lon <= 180
        assert not (p.lat == 0.0 and p.lon == 0.0), "出现 (0,0) 脏坐标"
