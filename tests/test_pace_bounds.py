from __future__ import annotations

import swsubmit
from conftest import make_generator


BOUND = (240.0, 600.0)


def _windows(pace_s, **kw):
    rec = make_generator(distance_km=2.15, profile=__import__(
        "rungen").RunnerProfile(base_pace_s_per_km=float(pace_s)),
        sample_interval_s=5.0, seed=20261108, pace_bounds=kw.pop("bounds", BOUND),
        **kw).generate()
    body, _meta = swsubmit.build_record_body(
        rec.to_dict(), uid=1, unid=1, policy=1, policy_ts=0,
        min_distance=100, weight=62.0)
    return rec, [10.0 / (w["distance"] / 1000.0)
                 for w in body["speedPerTenSec"] if w["distance"] > 0.5]


def test_no_window_outside_bounds_near_edges():
    for pace in (240, 245, 590, 598):
        _rec, wp = _windows(pace)
        assert min(wp) >= BOUND[0] - 0.5, "速度 %s 出现快于下限的窗：%s" % (pace, min(wp))
        assert max(wp) <= BOUND[1] + 0.5, "速度 %s 出现慢于上限的窗：%s" % (pace, max(wp))


def test_bounds_do_not_shift_average():
    for pace in (300, 340, 420, 540):
        rec, wp = _windows(pace)
        avg = 1000.0 / (rec.distance_m / rec.duration_s)
        assert abs(avg - pace) <= 1.0, "平均配速跑偏：目标 %s 实际 %.1f" % (pace, avg)


def test_out_of_range_target_raises():
    for bad in (230, 610):
        try:
            _windows(bad)
        except ValueError as e:
            assert "不在学校允许区间" in str(e)
        else:
            raise AssertionError("目标配速 %s 越界却没有报错" % bad)


def test_no_bounds_keeps_old_behaviour():
    rec, wp = _windows(340, bounds=None)
    assert max(wp) - min(wp) > 5, "不约束时应该有可见的配速波动"
    assert 320 <= min(wp) and max(wp) <= 365
