from __future__ import annotations

import json
import re

import pytest

from invariants import (
    check_bucket_count, check_bucket_distance, check_bucket_ids,
    check_bucket_steps,
)


def test_bucket_count(payload):
    body, _ = payload
    _ok = check_bucket_count(body["speedPerTenSec"], body["stepsPerTenSec"],
                             body["totalTime"])
    assert _ok == [], _ok


def test_bucket_steps_sum_equals_total(payload):
    body, _ = payload
    errs = check_bucket_steps(body["stepsPerTenSec"], body["totalSteps"])
    assert errs == [], errs


def test_bucket_distance_matches_total(payload):
    body, _ = payload
    errs = check_bucket_distance(body["speedPerTenSec"], body["totalDis"])
    assert errs == [], errs


def test_bucket_ids_follow_real_device(payload):
    body, _ = payload
    for key in ("speedPerTenSec", "stepsPerTenSec"):
        errs = check_bucket_ids(body[key], body["startTime"])
        assert errs == [], "%s: %s" % (key, errs)


def test_no_zero_step_buckets(payload):
    body, _ = payload
    zeros = [i for i, b in enumerate(body["stepsPerTenSec"])
             if int(b["stepsNum"]) <= 0]
    assert zeros == [], "第 %s 个窗口步数为 0" % zeros[:5]





def test_time_fields_are_consistent(payload):
    body, _ = payload
    assert body["stopTime"] - body["startTime"] == body["totalTime"] * 1000
    assert body["selRunTime"] == body["totalTime"]
    assert body["validTime"] == body["totalTime"]


def test_distance_fields_are_consistent(payload):
    body, _ = payload
    assert body["totalDis"] == body["validDis"]
    assert body["totalDis"] > 0


def test_speed_field_is_pace_x1000(payload):
    body, _ = payload
    expect = round(body["totalTime"] / body["totalDis"] * 50.0 / 3.0 * 1000.0)
    assert body["speed"] == expect, (
        "speed=%s，按 pace×1000 应为 %s（差 %.3f%%）"
        % (body["speed"], expect,
           (body["speed"] - expect) / expect * 100.0))

    wrong = round(body["totalTime"] / body["totalDis"] * 50.0 / 3.0 * 1024.0)
    assert body["speed"] != wrong or expect == wrong


def test_avg_step_freq_derived_from_total(payload):
    body, _ = payload
    expect = max(1, round(body["totalSteps"] / body["totalTime"] * 60.0))
    assert body["avgStepFreq"] == expect, (
        "avgStepFreq=%s，按 totalSteps/totalTime 应为 %s"
        % (body["avgStepFreq"], expect))





def test_required_fields_present(payload):
    swsubmit = pytest.importorskip("swsubmit")
    body, _ = payload
    missing = [k for k in swsubmit.UPLOAD_SIGN_FIELD_ORDER if k not in body]
    assert missing == [], "提交体缺字段：%s" % missing


def test_no_heart_rate_fields(payload):
    body, _ = payload
    forbidden = ("heartRate", "heartRates", "hrData",
                 "avgHeartRate", "maxHeartRate", "bodySensors")
    hit = [k for k in forbidden if k in body]
    assert hit == [], "报文里出现心率字段：%s" % hit

    for key in ("speedPerTenSec", "stepsPerTenSec"):
        for b in body[key]:
            assert not any("heart" in str(k).lower() for k in b), key


def test_signature_shape(payload):
    body, _ = payload
    assert re.fullmatch(r"[0-9a-fA-F]{32}", body["signature"]), body["signature"]
    assert len(body["originalSign"]) > 100


def test_body_is_json_serializable(payload):
    body, _ = payload
    s = json.dumps(body, ensure_ascii=False)
    assert len(s) > 1000
    assert "NaN" not in s and "Infinity" not in s


def test_all_loc_json_is_empty_string(payload):
    body, _ = payload
    assert body["allLocJson"] == ""
