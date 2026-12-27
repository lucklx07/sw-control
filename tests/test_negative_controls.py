from __future__ import annotations

import copy

from invariants import (
    check_bucket_distance, check_bucket_ids, check_bucket_steps,
    check_cadence, check_checkpoints, check_closure, check_distance,
    check_pace, check_steps_integral, check_stride_identity, check_time_axis,
    haversine, norm_points,
)





def test_swapped_timestamps_are_caught(rec_track):
    pts = norm_points(rec_track.points)
    start, dur = pts[0]["ts"], pts[-1]["ts"] - pts[0]["ts"]
    pts[10]["ts"], pts[11]["ts"] = pts[11]["ts"], pts[10]["ts"]
    errs = check_time_axis(pts, start, dur)
    assert any("递增" in e for e in errs), errs


def test_short_gap_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    start, dur = pts[0]["ts"], pts[-1]["ts"] - pts[0]["ts"]
    pts[5]["ts"] = pts[4]["ts"] + 120          
    errs = check_time_axis(pts, start, dur)
    assert any("间隔" in e for e in errs), errs


def test_wrong_start_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    start, dur = pts[0]["ts"], pts[-1]["ts"] - pts[0]["ts"]
    errs = check_time_axis(pts, start + 5000, dur)
    assert any("首点" in e for e in errs), errs





def test_inflated_declaration_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    errs = check_distance(pts, rec_track.distance_m + 100.0)
    assert any("折线实测" in e for e in errs), errs


def test_non_monotonic_distance_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    declared = rec_track.distance_m
    pts[20]["dist"] = pts[19]["dist"] - 5.0
    errs = check_distance(pts, declared)
    assert any("回退" in e for e in errs), errs


def test_moved_endpoint_breaks_closure(rec_track):
    pts = norm_points(rec_track.points)
    pts[-1]["lat"] += 0.001          
    errs = check_closure(pts, tol_m=1.0)
    assert errs, "端点被挪了 111m 仍未报开口"





def test_missed_checkpoint_is_caught(rec_track):
    cps = [dict(c) for c in rec_track.checkpoints]
    cps[0]["hit"] = False
    cps[0]["hit_dist_m"] = 88.0
    assert check_checkpoints(cps), "未命中的打卡点未被识别"





def test_broken_stride_identity_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    i = len(pts) // 2
    pts[i]["stride_cm"] *= 1.25          
    errs = check_stride_identity(pts)
    assert any("[%d]" % i in e for e in errs), errs


def test_out_of_range_cadence_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    pts[3]["cadence"] = 320.0
    assert check_cadence(pts, 40.0, 300.0), "320 步/分未越界"


def test_too_fast_pace_is_caught():

    assert check_pace(2000.0, 180.0, 120.0, 720.0), "3 分钟跑 2km 未判超速"





def test_inflated_total_steps_is_caught(rec_track):
    pts = norm_points(rec_track.points)
    bad = int(rec_track.total_steps * 1.2)
    assert check_steps_integral(pts, bad), "步数虚报 20% 未被发现"





def test_bucket_step_tamper_is_caught(payload):
    body, _ = payload
    b = copy.deepcopy(body["stepsPerTenSec"])
    b[3]["stepsNum"] += 1
    assert check_bucket_steps(b, body["totalSteps"]), "分桶步数被改 +1 未发现"


def test_bucket_id_offset_is_caught(payload):
    body, _ = payload
    b = copy.deepcopy(body["speedPerTenSec"])
    b[5]["id"] = 60000 + 5           
    assert check_bucket_ids(b, body["startTime"]), "旧 id 规则未被识别"


def test_bucket_queue_num_is_caught(payload):
    body, _ = payload
    b = copy.deepcopy(body["speedPerTenSec"])
    b[4]["queueNum"] = 0             
    assert check_bucket_ids(b, body["startTime"]), "queueNum 退化未发现"


def test_bucket_distance_gap_is_caught(payload):
    body, _ = payload
    assert check_bucket_distance(body["speedPerTenSec"],
                                 body["totalDis"] * 0.90), "10% 缺口未发现"


def test_zero_step_bucket_is_caught(payload):
    body, _ = payload
    b = copy.deepcopy(body["stepsPerTenSec"])
    b[7]["stepsNum"] = 0
    assert check_bucket_steps(b, body["totalSteps"]), "空桶未被发现"
