from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)



try:
    sys.stdout.reconfigure(line_buffering=True, errors="replace")
    sys.stderr.reconfigure(line_buffering=True, errors="replace")
except Exception:
    pass

PY = sys.executable
CLI = os.path.join(HERE, "swcli.py")

import campus as _campus










_GEN_DIR = os.path.join(HERE, "generator")
if os.path.isdir(_GEN_DIR) and _GEN_DIR not in sys.path:
    sys.path.append(_GEN_DIR)
try:
    from rungen.core import parse_pace as _parse_pace
except Exception:                      
    def _parse_pace(text: str) -> float:
        t = str(text).strip().replace('"', '').replace("'", ':')
        if ':' in t:
            mm, ss = t.split(':')[:2]
            return float(mm) * 60 + float(ss)
        return float(t)









VALID_START_H = 6            
VALID_END_H = 22             
VALID_END_M = 30
DEFAULT_BACKFILL = 3         
MAX_PER_DAY = 2              
MIN_GAP_MIN = 60             

WINDOW = {

    "slots": [[VALID_START_H * 60, VALID_END_H * 60 + VALID_END_M]],
    "per_day": MAX_PER_DAY,
    "min_gap": MIN_GAP_MIN,
    "source": "内置兜底（%02d:00~%02d:%02d）"
              % (VALID_START_H, VALID_END_H, VALID_END_M),
}


def _hhmm_min(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return max(0, min(1439, int(v)))
    try:
        parts = str(v).strip().split(":")
        hh = int(parts[0])
        mm = int(parts[1]) if len(parts) > 1 else 0
        return max(0, min(1439, hh * 60 + mm))
    except (ValueError, IndexError):
        return None


def _min_hhmm(m):
    m = max(0, min(1439, int(round(m))))
    return "%02d:%02d" % (m // 60, m % 60)


def slots_from_policy(valid_times: list) -> list:
    out = []
    for s in valid_times or []:
        if not isinstance(s, dict):
            continue
        if s.get("all_day"):
            out.append([0, 1439])
            continue
        a = _hhmm_min(s.get("start"))
        b = _hhmm_min(s.get("end"))
        if a is None or b is None:
            continue
        if a == b:
            out.append([0, 1439])
        elif a < b:
            out.append([a, b])
        else:
            out.append([a, 1439])
            out.append([0, b])
    out.sort()
    return out


def set_window(slots=None, per_day=None, min_gap=None, source=None):
    if slots:
        WINDOW["slots"] = [[int(a), int(b)] for a, b in slots if b > a]
    if per_day is not None:
        WINDOW["per_day"] = max(1, int(per_day))
    if min_gap is not None:
        WINDOW["min_gap"] = max(0, int(min_gap))
    if source:
        WINDOW["source"] = str(source)
    return get_window()


def reset_window():
    return set_window(slots=[[VALID_START_H * 60, VALID_END_H * 60 + VALID_END_M]],
                      per_day=MAX_PER_DAY, min_gap=MIN_GAP_MIN,
                      source="内置兜底（%02d:00~%02d:%02d）"
                             % (VALID_START_H, VALID_END_H, VALID_END_M))


def get_window() -> dict:
    return {"slots": [list(x) for x in WINDOW["slots"]],
            "per_day": int(WINDOW["per_day"]),
            "min_gap": int(WINDOW["min_gap"]),
            "source": str(WINDOW["source"])}


def fmt_window(slots=None) -> str:
    sl = slots if slots is not None else WINDOW["slots"]
    if not sl:
        return "不限"
    if len(sl) == 1 and sl[0][0] <= 0 and sl[0][1] >= 1439:
        return "全天"
    return "、".join("%s~%s" % (_min_hhmm(a), _min_hhmm(b)) for a, b in sl)


def fetch_policy_window(verbose: bool = True):
    try:
        import swcli
        c = swcli.Client()
        if not (c.uid and c.token):
            return None
        unid = int(c.session.get("unid", 0) or 0)
        body = json.dumps({"runMode": 1, "ruleUpdateTime": 0,
                           "geoFenceUpdateTime": 0, "selectUnid": unid,
                           "operateType": getattr(swcli, "POLICY_OPERATE_TYPE", 1)},
                          separators=(",", ":"))
        _, biz, err, _ = c.call("POST", "/api/v70103/runModePolicy", body,
                                verbose=False)
        if biz is None:
            if verbose:
                print("  [窗口] 拉取 runModePolicy 失败：%s" % str(err)[:100])
            return None
        d = biz.get("data") or {}
        pol = swcli.parse_run_policy(d)
        slots = slots_from_policy(pol.get("valid_times"))
        per_day = int(pol.get("day_goal") or 0) or None
        return {"slots": slots or None, "per_day": per_day,
                "face": bool((pol.get("face") or {}).get("enable")),
                "valid_times": pol.get("valid_times") or []}
    except Exception as e:
        if verbose:
            print("  [窗口] 解析本校策略异常：%s" % str(e)[:120])
        return None


def apply_window(args, verbose: bool = True) -> bool:
    slots = None
    per_day = None
    source = ""


    if getattr(args, "open_time", None) or getattr(args, "close_time", None):
        a = _hhmm_min(getattr(args, "open_time", None) or "06:00")
        b = _hhmm_min(getattr(args, "close_time", None) or "22:30")
        if a is None or b is None or b <= a:
            print("[ERR] --open/--close 需为 HH:MM 且结束晚于开始")
            return False
        slots = [[a, b]]
        source = "命令行 --open/--close"


    used_policy = False
    if not getattr(args, "no_policy", False) and slots is None:
        pol = fetch_policy_window(verbose)
        if pol:
            used_policy = True
            if pol.get("slots"):
                slots = pol["slots"]
                source = "本校策略 validTime"
            if pol.get("per_day"):

                v = int(pol["per_day"])
                if 0 < v <= 5:
                    per_day = v
                    source = (source + " + " if source else "") + "本校策略 dayGoal"
                elif verbose:
                    print("  [窗口] dayGoal=%d 不像每日次数，忽略" % v)
            if pol.get("face") and verbose:
                print("  [窗口] 注意：本校开启人脸抽查，提交后需在 App 内验证")

    set_window(slots=slots, per_day=per_day,
               source=source or WINDOW["source"])
    if verbose:
        print("  [窗口] %s | 每天最多 %d 条 | 来源：%s"
              % (fmt_window(), WINDOW["per_day"], WINDOW["source"]))
    return True



def _run_cli(args: list, verbose: bool = True) -> int:
    cmd = [PY, CLI] + args
    r = subprocess.run(cmd, capture_output=False, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode


def audit_schedule(runs: list, duration_s: int, verbose: bool = True) -> bool:
    now = time.time()
    ok = True
    per_day_cap = int(WINDOW["per_day"])
    slots = WINDOW["slots"]
    if verbose:
        print("--- 时间合规自检（窗口 %s，每天 %d 条）---"
              % (fmt_window(slots), per_day_cap))

    by_day = {}
    for s in runs:
        by_day.setdefault(s[:10], []).append(s)

    for day in sorted(by_day):
        n = len(by_day[day])
        if n > per_day_cap:
            print("  [X] %s 共 %d 条，超过每日上限 %d" % (day, n, per_day_cap))
            ok = False
        elif verbose:
            print("  OK %s  %d 条（上限 %d）" % (day, n, per_day_cap))

    for s in runs:
        ts = time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))
        lt = time.localtime(ts)
        start_min = lt.tm_hour * 60 + lt.tm_min
        end_ts = ts + duration_s
        et = time.localtime(end_ts)
        end_min = et.tm_hour * 60 + et.tm_min
        same_day = (et.tm_year, et.tm_yday) == (lt.tm_year, lt.tm_yday)

        hit = False
        for (o, c) in slots:
            if same_day and o <= start_min and end_min <= c:
                hit = True
                break
        if not hit and not same_day:
            start_in = any(o <= start_min <= c for o, c in slots)
            end_in = any(o <= end_min <= c for o, c in slots)
            if start_in and end_in:
                hit = True

        if (not hit and not same_day
                and len(slots) == 1 and slots[0][0] <= 0 and slots[0][1] >= 1439):
            hit = True
        if not hit:
            print("  [X] %s 起跑/结束不在有效时段 %s 内（%s → %s）"
                  % (s, fmt_window(slots), s[11:16],
                     time.strftime("%H:%M:%S", et)))
            ok = False
        if ts > now:
            print("  [X] %s 起跑在未来" % s)
            ok = False


    for day in sorted(by_day):
        lst = sorted(by_day[day])
        for i in range(1, len(lst)):
            t0 = time.mktime(time.strptime(lst[i-1], "%Y-%m-%d %H:%M:%S"))
            t1 = time.mktime(time.strptime(lst[i], "%Y-%m-%d %H:%M:%S"))
            need = duration_s + int(WINDOW["min_gap"]) * 60
            if t1 - t0 < need:
                print("  [X] %s 与 %s 间隔 %d 分钟 < 需要的 %d 分钟"
                      % (lst[i-1][11:16], lst[i][11:16],
                         (t1 - t0) // 60, need // 60))
                ok = False

    if verbose:
        print("  => %s" % ("全部合规" if ok else "★存在越界，已阻止提交★"))
    return ok


def fetch_existing_records(verbose: bool = True) -> list:
    try:
        import swcli
        c = swcli.Client()
        unid = int(c.session.get("unid", 0) or 0)
        body = json.dumps({"pageNum": 1, "pageSize": 100,
                           "selectedUnid": unid, "uid": c.uid},
                          separators=(",", ":"))
        _, biz, err, _ = c.call("POST", "/api/v70230/runnings/records",
                                body, verbose=False)
        if biz is None:
            if verbose:
                print("  [warn] 查询已有记录失败: %s" % (err or "")[:100])
            return []
        d = biz.get("data")
        recs = d if isinstance(d, list) else ((d or {}).get("list") or [])
        out = []
        for r in recs:
            st = int(r.get("startTime") or 0)
            if not st:
                continue
            lt = time.localtime(st / 1000.0)
            out.append({
                "rrid": r.get("rrid"),
                "start_ms": st,
                "totalDis": float(r.get("totalDis") or 0),
                "totalTime": int(r.get("totalTime") or 0),
                "date": time.strftime("%Y-%m-%d", lt),
                "start_min": lt.tm_hour * 60 + lt.tm_min,
            })
        if verbose:
            print("  [对账] 服务端已有 %d 条记录" % len(out))
            byday = {}
            for x in out:
                byday[x["date"]] = byday.get(x["date"], 0) + 1
            for d0 in sorted(byday):
                print("         %s  %d 条" % (d0, byday[d0]))
        return out
    except Exception as e:
        if verbose:
            print("  [warn] 查询已有记录异常: %s" % (str(e)[:100]))
        return []


def reconcile(runs_a: list, dur_s: int, existing: list, per_day: int,
              verbose: bool = True) -> list:
    if not existing:
        return runs_a
    byday = {}
    for r in existing:
        byday.setdefault(r["date"], []).append(r["start_min"])

    out = []
    skipped = 0
    for s in runs_a:
        date0, hhmm = s[:10], s[11:16]
        hh, mm = int(hhmm[:2]), int(hhmm[3:5])
        st_min = hh * 60 + mm
        cur = byday.get(date0, [])
        if len(cur) >= per_day:
            skipped += 1
            if verbose:
                print("  [跳过] %s 已有 %d 条记录（达上限 %d）"
                      % (date0, len(cur), per_day))
            continue

        gap_ok = True
        for m0 in cur:
            diff = abs(st_min - m0) * 60
            if diff < dur_s + int(WINDOW["min_gap"]) * 60:
                gap_ok = False
                break
        if not gap_ok:
            skipped += 1
            if verbose:
                print("  [跳过] %s %s 与已有记录时间冲突（间隔不足）"
                      % (date0, hhmm))
            continue
        out.append(s)
    if verbose and skipped:
        print("  [对账] 剔除 %d 条与已有记录冲突的时间点，保留 %d 条"
              % (skipped, len(out)))
    return out


def _pace_to_sec(pace: str, dist_km: float) -> int:
    try:
        p = _parse_pace(pace)
        if not p or p <= 0:
            raise ValueError("配速必须为正数")
    except Exception as e:

        print("[警告] 配速 %r 无法解析（%s），已按默认 5:40/km 估算用时"
              % (pace, e), file=sys.stderr)
        p = 340.0
    return max(300, int(p * dist_km))


def _day_intervals(y, m, d, duration_s: int, offset_days: int, now: float):
    day0 = time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))
    slots = [list(x) for x in WINDOW["slots"]]


    late = [s for s in slots if s[1] >= 1439]
    early = [s for s in slots if s[0] <= 0]
    if late and early:
        late_start = min(s[0] for s in late)
        early_end = max(s[1] for s in early)
        slots = [s for s in slots if s[1] < 1439 and s[0] > 0]
        slots.append([late_start, 1440 + early_end])
    out = []
    for (o, c) in slots:
        lo = day0 + o * 60
        hi = day0 + c * 60 - duration_s
        if offset_days <= 0:
            hi = min(hi, now - 60)
        if hi > lo:
            out.append((lo, hi))
    return out


def _clamp_to_valid_window(ts: float, duration_s: int = 0) -> float:
    lt = time.localtime(ts)
    ints = _day_intervals(lt.tm_year, lt.tm_mon, lt.tm_mday,
                          max(0, int(duration_s)), 1, time.time())
    if not ints:
        return ts
    for lo, hi in ints:
        if lo <= ts <= hi:
            return ts
    lo, hi = min(ints, key=lambda x: min(abs(ts - x[0]), abs(ts - x[1])))
    return min(max(ts, lo), hi)


def _fmt_start(offset_days: int = 0, at: str = None,
               duration_s: int = 780) -> str:
    now = time.time()
    base_day = time.localtime(now - offset_days * 86400)
    y, m, d = base_day.tm_year, base_day.tm_mon, base_day.tm_mday

    intervals = _day_intervals(y, m, d, duration_s, offset_days, now)
    if not intervals:

        ts = min(now - 60, now)
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))

    if at:
        parts = str(at).split(":")
        hh, mm = int(parts[0]), int(parts[1])


        ss = int(parts[2]) if len(parts) > 2 else random.randint(0, 59)
        ts = time.mktime((y, m, d, hh, mm, ss, 0, 0, -1))
        for lo, hi in intervals:
            if lo <= ts <= hi:
                break
        else:
            lo, hi = min(intervals,
                         key=lambda x: min(abs(ts - x[0]), abs(ts - x[1])))
            ts = min(max(ts, lo), hi)
    else:

        day0 = time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))
        prefs = []
        for (h0, h1) in ((6, 9), (17, 21)):
            plo, phi = day0 + h0 * 3600, day0 + h1 * 3600
            for lo, hi in intervals:
                a, b = max(lo, plo), min(hi, phi)
                if b > a:
                    prefs.append((a, b))
        pool = prefs or intervals
        weights = [b - a for a, b in pool]
        lo, hi = random.choices(pool, weights=weights, k=1)[0]
        ts = random.uniform(lo, hi)



    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def _day_has_slot(offset_days: int, duration_s: int) -> bool:
    now = time.time()
    base = time.localtime(now - offset_days * 86400)
    return bool(_day_intervals(base.tm_year, base.tm_mon, base.tm_mday,
                               duration_s, offset_days, now))


def plan_schedule(offset_days: int, per_day: int, duration_s: int,
                  times: list = None) -> list:
    per_day = max(0, min(per_day, int(WINDOW["per_day"])))
    if per_day == 0:
        return []
    if not _day_has_slot(offset_days, duration_s):
        return []
    if times:
        picked = list(times)[:per_day]
    else:



        slots = [s for s in WINDOW["slots"] if s[1] > s[0]]
        if per_day >= 2 and slots:
            if len(slots) >= 2:
                s1, s2 = slots[0], slots[-1]
            else:
                s1 = s2 = slots[0]
            m1 = s1[0] + (s1[1] - s1[0]) * 0.30 + random.uniform(-10, 10)
            m2 = s2[0] + (s2[1] - s2[0]) * 0.70 + random.uniform(-10, 10)
            picked = [_min_hhmm(m1), _min_hhmm(m2)]
        else:
            picked = [None]

    out = []
    for t in picked:
        out.append(_fmt_start(offset_days, at=t, duration_s=duration_s))

    if len(out) >= 2:
        out.sort()
        t0 = time.mktime(time.strptime(out[0], "%Y-%m-%d %H:%M:%S"))
        t1 = time.mktime(time.strptime(out[1], "%Y-%m-%d %H:%M:%S"))
        need = duration_s + int(WINDOW["min_gap"]) * 60
        if t1 - t0 < need:

            nt = t0 + need
            lt = time.localtime(nt)
            day0 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday,
                                0, 0, 0, 0, 0, -1))
            end_limit = day0 + WINDOW["slots"][-1][1] * 60 - duration_s
            if nt <= end_limit:
                out[1] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(nt))
            else:

                out = out[:1]
    return out


def one_run(args, *, start: str = None, dist: float = None,
            verbose: bool = True) -> int:
    cli = ["submit", "--mode", args.mode,
           "--dist", "%.2f" % (dist or args.dist),
           "--campus-lat", "%.6f" % args.campus_lat,
           "--campus-lon", "%.6f" % args.campus_lon,
           "--pace", args.pace]

    if getattr(args, "shape", "track"):
        cli += ["--shape", args.shape]
    if getattr(args, "track_straight", 0.0):
        cli += ["--track-straight", "%g" % args.track_straight]
    if start:
        cli += ["--start", start]
    if args.weight:
        cli += ["--weight", "%.1f" % args.weight]

    if getattr(args, "ele_base", None) is not None:
        cli += ["--ele-base", "%g" % float(args.ele_base)]







    if args.force_points or (args.mode == "score" and args.fresh_points):
        cli += ["--force-points"]
    if args.force:
        cli += ["--force"]

    if getattr(args, "policy", None) is not None:
        cli += ["--policy", str(int(args.policy))]
    if args.dry_run:
        cli += ["--dry-run"]
    if args.no_obs:
        cli += ["--no-obs"]
    if args.no_verify:
        cli += ["--no-verify"]
    return _run_cli(cli, verbose)


def _ele_base_arg(s: str) -> float:
    try:
        v = float(s)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("海拔基线必须是数字（米），收到: %r" % (s,))
    if not (-500.0 <= v <= 9000.0):
        raise argparse.ArgumentTypeError(
            "海拔基线应在 -500~9000 米之间（地球陆地范围），收到: %g" % v)
    return v


def main():
    ap = argparse.ArgumentParser(
        description="运动世界校园 · 一键跑步（自由跑 / 计分跑）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    ap.add_argument("--mode", choices=["free", "score"], default="free",
                    help="free=自由跑(校园范围内,无需打卡点) / score=计分跑(必须过打卡点)")
    ap.add_argument("--dist", type=float, default=2.2, help="目标距离 km（默认 2.2）")
    ap.add_argument("--campus-lat", type=float, default=None,
                    help="校区纬度（不传则登录后按学生所属学校自动获取）")
    ap.add_argument("--campus-lon", type=float, default=None,
                    help="校区经度（不传则登录后按学生所属学校自动获取）")
    ap.add_argument("--pace", default="5:40", help="目标配速（默认 5:40）")
    ap.add_argument("--shape", choices=["ellipse", "track"], default="track",
                    help="轨迹形状：ellipse=椭圆（默认，最稳）；"
                         "track=标准跑道（两个半圆 + 两条直道）")
    ap.add_argument("--track-straight", type=float, default=0.0,
                    help="跑道形状的直道长度（米）；0=按打卡点自适应")
    ap.add_argument("--weight", type=float, default=62.0)
    ap.add_argument("--ele-base", type=_ele_base_arg, default=None, metavar="M",
                    help="海拔基线（米，GPS 读数口径），如 昆明 1900 / 拉萨 3660；"
                         "不给=真机默认 29~45m（高海拔校区会明显失真）")

    g = ap.add_argument_group("时间安排")
    g.add_argument("--days", type=int, default=DEFAULT_BACKFILL,
                   help="往前补几天（默认 %d，最多 3 天防被查）" % DEFAULT_BACKFILL)
    g.add_argument("--per-day", type=int, default=1,
                   help="每天几条（默认 1；上限读本校 dayGoal，取不到才用 2）")
    g.add_argument("--open", dest="open_time", default=None, metavar="HH:MM",
                   help="有效时段开始（默认读本校 validTime，取不到才用 06:00）")
    g.add_argument("--close", dest="close_time", default=None, metavar="HH:MM",
                   help="有效时段结束（默认读本校 validTime，取不到才用 22:30）")
    g.add_argument("--no-policy", action="store_true",
                   help="不拉 runModePolicy，直接用 --open/--close 或内置兜底")
    g.add_argument("--times", default=None,
                   help="显式指定时刻，逗号分隔，如 '07:30,19:00'（配 --per-day 用）")
    g.add_argument("--today", action="store_true",
                   help="只跑今天（等价 --days 1 且从今天算起）")
    g.add_argument("--start", default=None,
                   help="完全手动指定开始时间 'YYYY-MM-DD HH:MM:SS'（只提交 1 条）")

    ap.add_argument("--gap", type=int, default=90,
                    help="连续提交之间的间隔秒数（防风控，默认 90）")

    dg = ap.add_argument_group("设备")
    dg.add_argument("--device", default=None,
                    help="设备别名（见 python swcli.py devices list）。默认沿用当前")

    ap.add_argument("--dry-run", action="store_true", help="只预览不提交")
    ap.add_argument("--force-points", action="store_true",
                    help="强制重拉打卡点（**所有**记录都重拉）")
    ap.add_argument("--fresh-points", dest="fresh_points", action="store_true", default=True,
                    help="计分跑时**每条记录**各自重新抽样打卡点组合（默认开）")
    ap.add_argument("--reuse-points", dest="fresh_points", action="store_false",
                    help="所有记录复用同一组打卡点（30 分钟内走缓存，省接口调用）")
    ap.add_argument("--force", action="store_true", help="打卡点不可达仍提交")
    ap.add_argument("--policy", type=int, default=None,
                    help="提交体 policy 覆盖（默认 None ⇒ score 模式用 1；0=橙点 1=全绿）")
    ap.add_argument("--no-obs", action="store_true", help="跳过轨迹上传")
    ap.add_argument("--no-verify", action="store_true", help="跳过回读校验")
    ap.add_argument("--seed", type=int, default=None, help="随机种子（可复现）")
    a = ap.parse_args()


    if a.campus_lat is None or a.campus_lon is None:
        if not (a.campus_lat is None and a.campus_lon is None):
            print("[ERR] --campus-lat 与 --campus-lon 必须成对提供")
            return 2
        import swcli as _swcli
        _c = _swcli.Client()
        if not (_c.uid and _c.token):
            print("[ERR] 未指定校区坐标且未登录：请登录后重试，"
                  "或显式传 --campus-lat --campus-lon")
            return 2
        _unid = int(_c.session.get("unid", 0) or 0)
        _camp = _campus.pick_campus(_c, _unid)
        if _camp.get("lat") is None or _camp.get("lon") is None:
            print("[ERR] 校区坐标未收录（%s）：先在软件里点「地图选点」保存一次，"
                  "或传 --campus-lat --campus-lon" % _camp.get("name", "?"))
            return 2
        a.campus_lat = _camp["lat"]
        a.campus_lon = _camp["lon"]
        print("校区：%s (%.6f, %.6f) 来源=%s"
              % (_camp["name"], _camp["lat"], _camp["lon"], _camp.get("source", "?")))

    if a.seed is not None:
        random.seed(a.seed)


    if a.device:
        r = subprocess.run(
            [sys.executable, CLI, "use", a.device],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout.rstrip())
        if r.returncode != 0:
            print("[ERR] 切换设备失败")
            return 2


    dur = _pace_to_sec(a.pace, a.dist)


    print("=" * 62)
    print("-- 时间窗口 --")
    if not apply_window(a, verbose=True):
        return 2


    if a.start:
        runs = [a.start]
        plan_desc = "手动指定"
    elif a.today:
        days = 1
        times = [t.strip() for t in a.times.split(",")] if a.times else None
        runs = plan_schedule(0, a.per_day, dur, times)
        plan_desc = "今天"
    else:
        days = a.days
        if days > 3:
            print("[warn] --days %d 超过 3 天，已夹到 3 天（时间太远的记录容易被查）" % days)
            days = 3
        times = [t.strip() for t in a.times.split(",")] if a.times else None
        runs = []

        for off in range(0, days):
            runs += plan_schedule(off, a.per_day, dur, times)
        plan_desc = "最近 %d 天" % days

    if not runs:
        print("[ERR] 没有可执行的时间安排")
        return 1


    runs = sorted(set(runs))


    print("=" * 62)
    print("-- 服务端记录对账 --")
    existing = fetch_existing_records(verbose=True)
    if existing:
        per_day_cap = min(int(a.per_day), int(WINDOW["per_day"]))
        runs = reconcile(runs, dur, existing, per_day_cap, verbose=True)
        if not runs:
            print("[stop] 所有计划时间点都与已有记录冲突/超限，本次无提交")
            return 0

    print("=" * 62)
    print("运动世界校园 · 一键跑步")
    print("=" * 62)
    print("模式   : %s" % ("自由跑（校园范围内即可）" if a.mode == "free"
                          else "计分跑（必须经过打卡点）"))
    print("距离   : %.2f km    配速: %s（约 %d 分 %d 秒）"
          % (a.dist, a.pace, dur // 60, dur % 60))
    print("校区   : (%.6f, %.6f)" % (a.campus_lat, a.campus_lon))
    print("时间表 : %s，共 %d 条" % (plan_desc, len(runs)))
    print("限制   : 每天最多 %d 条 / 起跑及结束须在 %s 内"
          % (min(int(a.per_day), int(WINDOW["per_day"])), fmt_window()))
    for i, s in enumerate(runs, 1):
        print("         %2d) %s" % (i, s))
    print("=" * 62)


    if not audit_schedule(runs, dur):
        print("[stop] 时间越界，已阻止提交")
        return 6

    rc_all = 0
    for idx, start in enumerate(runs, 1):
        print()
        print("#" * 62)
        print("# 第 %d/%d 条   开始时间 %s" % (idx, len(runs), start))
        print("#" * 62)
        rc = one_run(a, start=start)
        rc_all |= rc
        if rc == 5:
            print("[stop] 已阻止（打卡点不可达）。改用 --mode free 或加 --force")
            break
        if rc != 0:
            print("[warn] 第 %d 条返回码 %d" % (idx, rc))
        if idx < len(runs) and not a.dry_run:
            print("[wait] 间隔 %ds 后继续…" % a.gap)
            time.sleep(a.gap)

    print()
    print("=" * 62)
    print("全部完成，返回码汇总 = %d" % rc_all)
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
