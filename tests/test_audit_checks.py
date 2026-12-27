from __future__ import annotations

import copy

import pytest

swaudit = pytest.importorskip("swaudit")


def _fails(body, meta):
    rep = swaudit.audit(body, meta)
    return [c["name"] for c in rep["fails"]]


@pytest.mark.parametrize("mutate", [
    lambda b, m: b.__setitem__("stopTime", b["stopTime"] + 1000),
    lambda b, m: m["points"][-1].__setitem__("t_rel", m["points"][-1]["t_rel"] + 2),
    lambda b, m: m["points"][5].__setitem__("t_rel", m["points"][4]["t_rel"]),
    lambda b, m: b.__setitem__("totalDis", int(b["totalDis"] * 1.05)),
    lambda b, m: m["points"][10].update({"lat": 0.0, "lon": 0.0}),
    lambda b, m: m["points"][12].__setitem__("lat", m["points"][12]["lat"] + 0.01),
], ids=["time_axis", "edge", "dup_ts", "distance_lie", "zero_coord", "jump"])
def test_audit_catches_tampering(payload, mutate):
    body, meta = payload
    b, m = copy.deepcopy(body), copy.deepcopy(meta)
    mutate(b, m)
    fails = _fails(b, m)
    assert fails, "篡改后自检仍然全绿：%s" % mutate


def test_audit_passes_on_healthy_record(payload):
    body, meta = payload
    rep = swaudit.audit(body, meta)
    assert rep["fails"] == [], "正常记录被误杀：%s" % [c["name"] for c in rep["fails"]]

    names = {c["name"] for c in rep["checks"]}
    for want in ("报文时间轴", "首末点时间边界", "时间戳递增",
                 "路径长度/声明距离", "坐标合法性", "相邻点最大跳变"):
        assert want in names, "自检项缺失：%s" % want


def test_audit_threshold_has_margin(payload):
    body, meta = payload
    rep = {c["name"]: c for c in swaudit.audit(body, meta)["checks"]}

    assert rep["路径长度/声明距离"]["value"] <= 0.5

    assert rep["相邻点最大跳变"]["value"] <= 60
