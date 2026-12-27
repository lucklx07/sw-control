from __future__ import annotations

import json

PATH_ONE_RECORD = "/api/v70320/runnings/get_one_record"
PATH_RECORDS = "/api/v70230/runnings/records"


REASON_TYPES = {
    1: "距离",
    2: "开始时间",
    3: "结束时间",
    4: "配速",
    5: "步频",
    6: "时长",
    7: "时长",
    8: "打卡点",
    9: "打卡点顺序",
    10: "步数",
    11: "步频",
    12: "配速",
    13: "海拔",
}


def _pick(rec: dict, key: str):
    if not isinstance(rec, dict):
        return None
    if key in rec:
        return rec[key]
    low = key.lower()
    for k, v in rec.items():
        if str(k).lower() == low:
            return v
    return None


def fetch_one(c, rrid: int):
    body = json.dumps({"rrid": int(rrid)}, separators=(",", ":"))
    _, biz, err, _ = c.call("POST", PATH_ONE_RECORD, body, verbose=False)
    if err:
        return None, err
    if not isinstance(biz, dict):
        return None, "响应不是 JSON 对象"
    if biz.get("error") != 10000:
        return None, "error=%s %s" % (biz.get("error"), biz.get("message") or "")
    d = biz.get("data")
    if not isinstance(d, dict) or not d:
        return None, "data 为空"
    return d, None


def fetch_recent(c, n: int = 10, sport_type: int = 1):
    body = json.dumps({"pageNum": 1, "pageSize": int(n), "sid": 0,
                       "type": int(sport_type)}, separators=(",", ":"))
    _, biz, err, _ = c.call("POST", PATH_RECORDS, body, verbose=False)
    if err:
        return [], err
    if not isinstance(biz, dict):
        return [], "响应不是 JSON 对象"
    if biz.get("error") != 10000:
        return [], "error=%s %s" % (biz.get("error"), biz.get("message") or "")

    data = biz.get("data")
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        for key in ("list", "records", "rows", "dataList", "recordList", "items"):
            v = data.get(key)
            if isinstance(v, list):
                return v, None
        if _pick(data, "rrid") is not None:
            return [data], None
    return [], "无法从 data 中取出记录列表（结构未知）"


def judge(rec: dict) -> dict:
    complete = rec.get("complete")
    cheat_raw = _pick(rec, "isCheat")
    try:
        cheat = int(cheat_raw or 0) != 0
    except Exception:
        cheat = bool(cheat_raw)






    status_raw = _pick(rec, "status")
    if cheat_raw is None and str(status_raw).strip() == "1":
        cheat = True


    rules = []
    for x in (rec.get("reasonList") or []):
        if not isinstance(x, dict):
            continue
        t = x.get("type")
        rules.append({
            "type": t,
            "label": REASON_TYPES.get(t, "规则%s" % t),
            "reason": x.get("reason") or "",
            "ok": x.get("complete") is not False,
        })
    fails = [{"type": r["type"], "label": r["label"], "reason": r["reason"]}
             for r in rules if not r["ok"]]


    if complete is None:
        complete = not fails
    ok = bool(complete)

    if ok and not cheat:
        verdict = "达标"
    elif ok and cheat:
        verdict = "达标（异常）"
    elif not ok and cheat:
        verdict = "不达标（异常）"
    else:
        verdict = "不达标"

    dis = float(_pick(rec, "totalDis") or 0)
    sec = float(_pick(rec, "totalTime") or 0)
    pace = "-"
    if dis > 0 and sec > 0:

        spk = int(round(sec / (dis / 1000.0)))
        pace = "%d'%02d\"" % (spk // 60, spk % 60)

    return {
        "verdict": verdict, "ok": ok, "cheat": cheat, "fails": fails,
        "rules": rules,
        "pace": pace, "km": dis / 1000.0, "seconds": int(sec),
        "status_info": (rec.get("statusInfo") or ""),


        "appeal": _pick(rec, "appealStatus"),
        "appeal_info": (rec.get("appealStatusInfo") or ""),
    }


def _fmt_time(ms) -> str:
    try:
        import datetime
        return datetime.datetime.fromtimestamp(int(ms) / 1000).strftime("%m-%d %H:%M")
    except Exception:
        return "-"


def render(records, full: bool = False) -> str:
    if not records:
        return "（无记录）"

    out = []
    out.append("%-12s %-12s %-8s %-7s %-7s %-14s %s"
               % ("rrid", "时间", "距离", "时长", "配速", "判定", "未通过项"))
    out.append("-" * 96)
    bad = 0
    for rec, j in records:
        rrid = _pick(rec, "rrid")
        when = _fmt_time(_pick(rec, "startTime"))
        dur = "%d:%02d" % (j["seconds"] // 60, j["seconds"] % 60)
        fails = "、".join("%s(%s)" % (f["label"], f["reason"][:12])
                         for f in j["fails"]) or "-"
        mark = "" if (j["ok"] and not j["cheat"]) else "  ←"
        if not (j["ok"] and not j["cheat"]):
            bad += 1
        out.append("%-12s %-12s %-8.2f %-7s %-7s %-14s %s%s"
                   % (rrid, when, j["km"], dur, j["pace"],
                      j["verdict"], fails, mark))
        if j["status_info"]:
            out.append("             └ %s" % j["status_info"])

        if str(j.get("appeal") or "") == "4" or j.get("appeal_info"):
            out.append("             └ 申诉: %s"
                       % (j.get("appeal_info") or "状态码 %s" % j.get("appeal")))



        _addr = _pick(rec, "address")
        if _addr is not None:
            _a_txt = str(_addr).strip()
            out.append("             └ 地址: %s" % (_a_txt if _a_txt else "<空>"))
        if full:
            try:
                txt = json.dumps(rec, ensure_ascii=False, indent=2, sort_keys=True)
            except Exception:
                txt = repr(rec)
            for line in txt.splitlines():
                out.append("    " + line)

    out.append("-" * 96)
    out.append("合计 %d 条，其中 %d 条有问题（不达标或存在异常）" % (len(records), bad))
    return "\n".join(out)


def audit_many(c, rrids, delay: float = 0.0, progress=None):
    import time as _time
    results, errors = {}, []
    ids = [r for r in rrids if r]
    total = len(ids)
    for i, rrid in enumerate(ids, 1):
        rec, err = fetch_one(c, rrid)
        if err:
            errors.append((rrid, err))
        else:
            results[int(rrid)] = judge(rec)
        if progress:
            try:
                progress(i, total)
            except Exception:
                pass
        if delay and i < total:
            _time.sleep(delay)
    return results, errors


def summary_hint(records) -> str:
    if not records:
        return ""
    cheat = [str(_pick(r, "rrid")) for r, j in records if j["cheat"]]
    bad = [str(_pick(r, "rrid")) for r, j in records if not j["ok"]]
    lines = []
    if cheat:
        lines.append("⚠️ 存在异常(%d 条)：%s" % (len(cheat), ", ".join(cheat)))
        lines.append("   异常标记来自 isCheat，通常与轨迹/配速/步频的物理合理性有关，")
        lines.append("   这类记录即使达标也可能不计分，建议在 App 里看详情页的原因说明。")
    if bad:
        lines.append("· 不达标(%d 条)：%s" % (len(bad), ", ".join(bad)))
        lines.append("   原因见上表“未通过项”列。")
    if not lines:
        lines.append("✅ 这批记录全部达标且无异常。")
    return "\n".join(lines)
