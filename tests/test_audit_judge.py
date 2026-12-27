import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))

import audit  


def _rec(**kw):
    base = {"rrid": 1, "totalDis": 2000.0, "totalTime": 700.0,
            "reasonList": [{"type": 1, "complete": True, "reason": "最少要跑0.10公里"}]}
    base.update(kw)
    return base



def test_clean_record_is_ok():
    j = audit.judge(_rec(complete=True, isCheat=0, status=0))
    assert j["verdict"] == "达标" and j["ok"] and not j["cheat"]


def test_distance_fail_record_is_not_cheat():
    j = audit.judge(_rec(complete=False, isCheat=0, status=0))
    assert j["verdict"] == "不达标" and j["cheat"] is False



def test_cheat_record_keeps_complete_true():
    rec = _rec(complete=True, isCheat=1, status=1, appealStatus=4,
               reasonList=[{"type": 1, "complete": True, "reason": "最少要跑0.10公里"},
                           {"type": 0, "complete": False, "reason": "运动数据有问题"}])
    j = audit.judge(rec)
    assert j["verdict"] == "达标（异常）"
    assert j["ok"] is True and j["cheat"] is True
    assert any(f["type"] == 0 for f in j["fails"]), "type=0 必须出现在未通过项里"
    assert str(j["appeal"]) == "4"


def test_status_is_fallback_when_ischeat_missing():
    j = audit.judge(_rec(complete=True, status=1))
    assert j["cheat"] is True and j["verdict"] == "达标（异常）"


def test_status_zero_is_not_cheat():
    j = audit.judge(_rec(complete=True, status=0))
    assert j["cheat"] is False


def test_ischeat_wins_over_status():
    j = audit.judge(_rec(complete=True, isCheat=0, status=0))
    assert j["cheat"] is False



def test_pace_not_formatted_as_6_60():
    j = audit.judge(_rec(totalDis=1000.0, totalTime=419.8))
    assert j["pace"] == "7'00\"", j["pace"]
