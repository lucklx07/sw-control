from __future__ import annotations

import argparse
import contextlib
import io
import json
import os




os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import paths
import swcli
import swclient as sw
import swmode            


PLATFORMS = {"android": "安卓", "ios": "苹果"}





_log_lines = []
_log_seq = 0
_log_lock = threading.Lock()


_RUN_LOCK = threading.Lock()


def log_write(msg: str, level: str = "info"):
    global _log_seq
    with _log_lock:
        line = (_log_seq, time.strftime("%H:%M:%S"), level, str(msg))
        _log_lines.append(line)
        _log_seq += 1
        if len(_log_lines) > 600:
            del _log_lines[:len(_log_lines) - 600]
        print("[gui:%s] %s" % (level, msg))
    return _log_seq


def log_snapshot(since: int):
    with _log_lock:
        out = [(seq, ts, level, msg) for seq, ts, level, msg in _log_lines if seq > since]
        return out, _log_seq





def _fresh_alias(platform: str) -> str:
    devs = swcli.load_devices()
    tag = PLATFORMS.get(platform, platform)
    i = 1
    while True:
        name = "设备%d-%s" % (i, tag)
        if name not in devs:
            return name
        i += 1


def ensure_device(name: str, platform: str):
    if (platform or "").lower() == "ios":
        log_write("iOS 指纹已停用，'%s' 改按安卓建立（模拟苹果设备易被识别）"
                  % name, "warn")
        platform = "android"
    devs = swcli.load_devices()
    if name in devs:
        entry = devs[name]
    else:
        ident = sw.Identity(platform=platform)
        entry = ident.to_dict()
        entry["_note"] = "GUI 新建"
        devs[name] = entry
        swcli.save_devices(devs)
        log_write("生成新设备档案 '%s'（%s）：device_id=%s"
                  % (name, PLATFORMS.get(platform, platform), entry["device_id"]))

    swcli.set_active_name(name)
    ident = sw.Identity.from_dict(devs[name])
    swcli.save_identity(ident)
    return ident, name


def do_switch_device(name: str, platform: str) -> dict:
    devs = swcli.load_devices()
    if name in devs:
        entry = devs[name]
        if platform and entry.get("platform") != platform:

            entry["platform"] = platform
            swcli.save_devices(devs)
    ident = sw.Identity.from_dict(devs[name] if name in devs else
                                  {"platform": platform or "android"})
    if name not in devs:




        ident, fixed = ensure_device(name, platform or "android")
        return {"ok": True, "created": True, "name": fixed,
                "device_id": ident.device_id,
                "platform": ident.platform,
                "platform_label": PLATFORMS.get(ident.platform, "安卓"),
                "msg": "已新建设备并切换：%s" % fixed}, True
    swcli.set_active_name(name)
    swcli.save_identity(ident)
    log_write("切换设备 '%s'（%s）：device_id=%s"
              % (name, PLATFORMS.get(ident.platform, ident.platform), ident.device_id))
    return {"ok": True, "msg": "已切换到 %s" % name}, False


def bound_device(username: str) -> dict:
    alias = swcli.get_bind_alias(username or "")
    if not alias:
        return {}
    d = swcli.load_devices().get(alias)
    if not d:
        return {"alias": alias, "missing": True, "in_pool": False,
                "platform": "", "platform_label": "", "model": ""}
    plat = d.get("platform", "android")
    return {"alias": alias, "missing": False, "in_pool": True,
            "platform": plat, "platform_label": PLATFORMS.get(plat, "安卓"),
            "model": d.get("device_name", "")}


def effective_device(c) -> dict:
    devs = swcli.load_devices()
    did = getattr(c.identity, "device_id", "") or ""
    alias = ""
    for name, d in devs.items():
        if d.get("device_id") == did:
            alias = name
            break
    plat = getattr(c.identity, "platform", "android")
    return {"alias": alias, "device_id": did, "in_pool": bool(alias),
            "model": getattr(c.identity, "device_name", ""),
            "platform": plat, "platform_label": PLATFORMS.get(plat, "安卓")}


def device_list(c=None) -> list:
    if c is None:
        c = swcli.Client()
    swcli.seed_devices_from_identity()
    eff = effective_device(c)
    if not eff["alias"]:
        return []
    uname = c.session.get("username", "")
    return [{"name": eff["alias"],
             "platform": eff["platform"],
             "platform_label": eff["platform_label"],
             "model": eff["model"],
             "active": True,
             "bound": bool(uname) and swcli.get_bind_alias(uname) == eff["alias"]}]


def device_info(name: str) -> dict:
    swcli.seed_devices_from_identity()
    devs = swcli.load_devices()
    if name not in devs:
        return {"ok": False, "msg": "设备不存在"}
    d = devs[name]
    return {"ok": True, "name": name,
            "device_id": d.get("device_id", ""),
            "model": d.get("device_name", ""),
            "platform": d.get("platform", "android"),
            "platform_label": PLATFORMS.get(d.get("platform", "android"), "安卓")}


def random_run_time(dist: float, pace: str, prefer_hour: float = None,
                    slots: list = None) -> dict:
    import run_all
    import random as _rnd
    try:
        dur = run_all._pace_to_sec(pace or "5:40", dist or 2.0)
    except Exception:
        dur = 780

    win = run_all.get_window()
    day_slots = run_all.slots_from_policy(slots) if slots else []
    if not day_slots:
        day_slots = win["slots"]
    per_day_cap = int(win["per_day"])
    min_gap = int(win["min_gap"])

    try:
        c0 = swcli.Client()
        if not (c0.uid and c0.token):
            existing = []          
        else:
            existing = run_all.fetch_existing_records(verbose=False)
    except Exception:
        existing = []
    byday = {}
    for r in existing:
        byday.setdefault(r["date"], []).append(r["start_min"])

    now = time.time()

    for off in range(0, 3):
        base = time.localtime(now - off * 86400)
        y, m, d = base.tm_year, base.tm_mon, base.tm_mday
        day0 = time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))

        intervals = []
        for (o, c) in day_slots:
            lo = day0 + o * 60
            hi = day0 + c * 60 - dur
            if off <= 0:
                hi = min(hi, now - 60)
            if hi > lo:
                intervals.append((lo, hi))
        if not intervals:
            continue
        date0 = time.strftime("%Y-%m-%d", base)
        day_hits = byday.get(date0, [])
        if len(day_hits) >= per_day_cap and off < 2:




            continue


        pool = list(intervals)
        if prefer_hour is not None:
            plo = day0 + (int(prefer_hour) - 1) * 3600 + 1800
            phi = day0 + (int(prefer_hour) + 1) * 3600 + 1800
            prefs = []
            for lo, hi in intervals:
                a, b = max(lo, plo), min(hi, phi)
                if b > a:
                    prefs.append((a, b))
            if prefs:
                pool = prefs


        chosen = None
        for _ in range(60):
            lo, hi = _rnd.choice(pool)
            cand = _rnd.uniform(lo, hi)
            lt = time.localtime(cand)
            st_min = lt.tm_hour * 60 + lt.tm_min
            ok = True
            for m0 in day_hits:
                if abs(st_min - m0) * 60 < dur + min_gap * 60:
                    ok = False
                    break
            if ok:
                chosen = cand
                break
        if chosen is None:
            continue



        ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chosen))

        if chosen > now - 30:
            chosen = now - 60
            ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chosen))
        return {"ok": True, "time": ts_str,
                "note": "已避开当日 %d 条记录" % len(day_hits)}

    fallback = run_all._fmt_start(0, None, dur)

    try:
        fb_ts = time.mktime(time.strptime(fallback, "%Y-%m-%d %H:%M:%S"))
        if fb_ts > now - 30:
            fallback = time.strftime("%Y-%m-%d %H:%M:%S",
                                     time.localtime(now - 60))
    except Exception:
        fallback = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now - 60))
    return {"ok": True, "time": fallback, "note": "未对账（未登录或规则宽松）"}


def auto_config() -> dict:
    snap = get_snapshot()
    recs = snap.get("records") or []
    valid = []
    for r in recs:
        dd = float(r.get("dist") or 0)
        tt = float(r.get("time") or 0)
        if dd > 0 and tt > 0:
            valid.append({"dist": dd, "time": tt,
                          "start": r.get("start_ms") or 0})
    if not valid:
        return {"ok": False, "msg": "没有可参考的历史跑步记录（请先登录并跑过至少一次）"}

    n = len(valid)

    avg_dist_m = sum(v["dist"] for v in valid) / n
    dist_km = round(avg_dist_m / 1000.0, 2)


    sum_t = sum(v["time"] for v in valid)
    sum_d = sum(v["dist"] for v in valid)
    pace_sec = (sum_t / sum_d) * 1000.0 if sum_d else 340.0
    pace_sec = max(240, min(600, pace_sec))   
    mm = int(pace_sec // 60)
    ss = int(round(pace_sec % 60))
    if ss == 60:
        mm += 1
        ss = 0
    pace = "%d:%02d" % (mm, ss)


    hours = [(v["start"] / 1000.0) for v in valid if v["start"]]
    prefer = None
    if hours:
        import time as _t
        hh = sum(_t.localtime(h).tm_hour + _t.localtime(h).tm_min / 60.0
                 for h in hours) / len(hours)
        prefer = hh

    rt = random_run_time(dist_km, pace, prefer_hour=prefer)
    start = rt.get("time", "")


    username = snap.get("username", "")
    devs = swcli.load_devices()
    bind_alias = swcli.get_bind_alias(username) if username else ""
    device = None
    if bind_alias and bind_alias in devs:
        device = bind_alias
        platform = devs[bind_alias].get("platform", "android")
    else:


        device = snap.get("device", "") or ""
        platform = snap.get("platform", "android")
    return {"ok": True, "dist_km": dist_km, "pace": pace, "start": start,
            "platform": platform, "device": device,
            "platform_label": PLATFORMS.get(platform, "安卓"),
            "prefer_hour": round(prefer, 1) if prefer is not None else None,
            "note": "基于 %d 条历史记录平均" % n}





def load_autologin():
    src = open(os.path.join(paths.res_dir(), "auto_login.py"), encoding="utf-8").read()
    head = src.split("# ============================================================\n# MAIN")[0]
    ns = {"__name__": "autologin"}
    exec(compile(head, "auto_login", "exec"), ns)
    return ns


def do_login(username: str, password: str, auto_slide: bool = True,
             slide_picker=None) -> dict:
    username = (username or "").strip()
    if not username or not password:
        log_write("登录：请先输入手机号和密码", "err")
        return {"ok": False, "msg": "请输入手机号和密码"}

    log_write("登录 %s …（加载加密链 + checkGeeUse）" % username)
    def _dep_msg(e):
        miss = getattr(e, "name", None) or str(e)

        if sys.platform.startswith("win"):
            return ("缺少登录依赖 %s —— 请在命令行执行："
                    "pip install pillow numpy，然后重启本工具" % miss)
        return ("缺少登录依赖 %s —— 请在 Termux 里执行："
                "pkg install -y python-numpy python-pillow"
                "（或重新运行 bash install.sh）" % miss)

    buf = io.StringIO()
    info = {}                      
    try:



        ns = load_autologin()

        ident = swcli.ensure_account_device(username)
        with contextlib.redirect_stdout(buf):
            result = ns["login"](username, password, identity=ident,
                                 auto_slide=bool(auto_slide),
                                 slide_picker=slide_picker, info=info)
        for line in buf.getvalue().splitlines():
            line = line.rstrip()
            if line:
                log_write(line)
    except ModuleNotFoundError as e:
        msg = _dep_msg(e)
        log_write(msg, "err")
        return {"ok": False, "msg": msg}
    except Exception as e:

        if info.get("slide_failed"):
            msg = ("滑块的 3 次机会都没对上，这次没有登录。再试一次：把拼图块的边缘"
                   "和缺口完全重合（方向键可 1px 微调）。")
            log_write(msg, "err")
            return {"ok": False, "msg": msg}
        log_write("登录异常：%s" % str(e)[:160], "err")
        return {"ok": False, "msg": "登录异常：%s" % str(e)[:160]}

    if not result:

        if info.get("cancel_captcha"):
            msg = "已取消手动过滑块，这次没登录"
            log_write(msg)
            return {"ok": False, "msg": msg, "cancelled": True}
        if info.get("need_captcha"):
            msg = ("这次登录需要滑块验证，但「登录自动过滑块」是关闭的"
                   "（且当前没有可用的手动窗口）。到 设置 → 通用设置 打开它再试。")
            log_write(msg, "err")
            return {"ok": False, "msg": msg}
        log_write("登录失败（账号密码错误或滑块校验未过）", "err")
        return {"ok": False, "msg": "登录失败（账号密码错误或滑块校验未过）"}

    sess = swcli.load_session()
    sess.update({"uid": result["uid"], "token": result["token"],
                 "unid": result.get("unid", ""), "name": result.get("name", ""),
                 "username": username})
    swcli.save_session(sess)

    try:
        binds = swcli.load_binds()
        if username in binds:
            binds[username]["uid"] = int(result.get("uid", 0) or 0)
            swcli.save_binds(binds)
    except Exception:
        pass
    log_write("登录成功：uid=%s name=%s 绑定设备=%s"
              % (result["uid"], result.get("name", ""),
                 bound_device(username).get("alias") or "本地默认设备"), "ok")
    return {"ok": True, "msg": "登录成功", "data": result}


def _http_err(biz):
    if not isinstance(biz, dict):
        return ""
    st = biz.get("status")
    try:
        if st and int(st) != 200:
            return "HTTP %s %s" % (st, biz.get("message") or biz.get("error") or "")
    except Exception:
        pass
    code = biz.get("error")
    if code is None:
        return ""
    try:
        if int(code) == 10000:
            return ""
    except (TypeError, ValueError):
        pass
    if str(code) == "401":
        return "登录已失效（token 过期），请重新登录后重试"
    return "error=%s %s" % (code, biz.get("errorMsg") or biz.get("message") or "")


def _pick_num(d, *keys, skip_zero=False):
    if not isinstance(d, dict):
        return None
    zero = None
    for k in keys:
        v = d.get(k)
        if v in (None, "", "-", []):
            continue
        try:
            n = float(v)
        except Exception:
            continue
        if n == 0 and skip_zero:
            if zero is None:
                zero = n
            continue
        return n
    return zero


def _pick_str(d, *keys):
    if not isinstance(d, dict):
        return ""
    for k in keys:
        v = d.get(k)
        if v not in (None, "", "-", []):
            return str(v)
    return ""


def _sem_date(v):
    if v in (None, "", 0, "0", "-"):
        return ""
    s = str(v).strip()
    if s.isdigit():
        n = float(s)
        if n > 1e12:
            n /= 1000.0
        try:
            return time.strftime("%Y-%m-%d", time.localtime(n))
        except Exception:
            return s
    return s.replace("/", "-")[:10]


def _first_dict(v):
    if isinstance(v, dict):
        return v
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return v[0]
    return {}


def semester_snapshot(c) -> dict:
    out = {"ok": False, "name": "", "start": "", "end": "",
           "done": None, "goal": None, "dist_km": None, "week_km": None,
           "src": "", "errors": [], "keys": {}, "school": "", "total": None,

           "unit": "count", "goal_count": None, "goal_dis_m": None,
           "done_dis_m": None, "goal_method": None}
    hits = []

    def _merge(d, tag):
        if not isinstance(d, dict) or not d:
            return False

        out["keys"][tag] = ",".join(str(k) for k in list(d.keys())[:26])
        before = (out["done"], out["goal"], out["name"])
        if not out["name"]:
            out["name"] = _pick_str(d, "sname", "semesterName", "semeterName",
                                    "semester", "termName", "name")
        if not out["start"]:
            out["start"] = _sem_date(d.get("startDate") or d.get("semesterStart")
                                     or d.get("startTime") or d.get("beginDate"))
        if not out["end"]:
            out["end"] = _sem_date(d.get("endDate") or d.get("semesterEnd")
                                   or d.get("endTime") or d.get("finishDate"))
        if not out["done"]:          
            out["done"] = _pick_num(d, "validTotalCount", "semesterValidCount",
                                    "semesterValid", "semesterCount", "validCount",
                                    "runCount", "validNum", "validTimes",
                                    "finishCount", "finishNum", "finishTimes",
                                    "completeCount", skip_zero=True)
        if not out["goal"]:
            out["goal"] = _pick_num(d, "semesterGoalCount", "semesterCountGoal",
                                    "targetCount", "targetNum", "goalCount",
                                    "goalNum", "semesterTarget", "targetTimes",
                                    "semesterGoal", "goal", skip_zero=True)
        if not out["dist_km"]:
            km = _pick_num(d, "semesterDis", "semesterDistance",
                           "semesterRunLength", "validTotalDis",
                           "totalDistance", "distance", "totalDis", skip_zero=True)
            if km:

                out["dist_km"] = round(km / 1000.0, 2) if km > 1000 else round(km, 2)
        if out["total"] is None:
            out["total"] = _pick_num(d, "totalCount", "semesterCount",
                                     "runCountTotal", skip_zero=True)
        if not out["week_km"]:
            wk = _pick_num(d, "weekRunLength", "weekDistance", "weekDis",
                           skip_zero=True)
            if wk:
                out["week_km"] = round(wk / 1000.0, 2) if wk > 1000 else round(wk, 2)




        if not out["goal_count"]:
            out["goal_count"] = _pick_num(d, "semesterGoalCount",
                                          "morningSemesterGoalCount", skip_zero=True)
        if not out["goal_dis_m"]:
            out["goal_dis_m"] = _pick_num(d, "semesterGoal", "morningSemesterGoal",
                                          "semesterTargetDis", "targetDis",
                                          skip_zero=True)
        if not out["done_dis_m"]:
            out["done_dis_m"] = _pick_num(d, "validTotalDis", "semesterValidDis",
                                          "validDis", "semesterValidDistance",
                                          skip_zero=True)
        if out["goal_method"] is None:

            out["goal_method"] = _pick_num(d, "goalMethod", "morningGoalMethod")
        changed = (out["done"], out["goal"], out["name"]) != before
        if changed:
            hits.append(tag)
        return changed








    try:
        _, biz, err, _ = c.call("POST", "/api/v77/home/page", "{}",
                                verbose=False, timeout=8,
                                host="https://discovery.gxapp.iydsj.com")
        if biz is None:
            out["errors"].append("v77:%s" % err)
        else:
            if _http_err(biz):
                out["errors"].append("v77:%s" % _http_err(biz))
            _d = (biz or {}).get("data") or {}
            _si = _d.get("semesterInfoModel") or {}
            _rm = _d.get("runModel") or {}
            flat = {}
            for _src in (_si, _rm):
                if isinstance(_src, dict):
                    flat.update(_src)
            if flat:
                out["keys"]["v77"] = ",".join(str(k) for k in list(flat)[:26])
                _merge(flat, "v77")

            _sn = (_d.get("schoolInfoModel") or {}).get("name")
            if _sn:
                out["school"] = str(_sn)
    except Exception as e:
        out["errors"].append("v77:%s" % e)





    try:
        _, biz, err, _ = c.call("POST", "/api/v41/running/getPersonalSemesterInfo",
                                '{"runMode":1}', verbose=False, timeout=8)
        if biz is None:
            out["errors"].append("v41:%s" % err)
        elif _http_err(biz):
            out["errors"].append("v41:%s" % _http_err(biz))
        _merge(_first_dict((biz or {}).get("data")), "v41")
    except Exception as e:
        out["errors"].append("v41:%s" % e)


    try:
        _, biz, err, _ = c.call("POST", "/api/v55/runnings/recordssummary/semester",
                                '{"sid":0}', verbose=False, timeout=8)
        if biz is None:
            out["errors"].append("v55:%s" % err)
        elif _http_err(biz):
            out["errors"].append("v55:%s" % _http_err(biz))
        _merge(_first_dict((biz or {}).get("data")), "v55")
    except Exception as e:
        out["errors"].append("v55:%s" % e)


    try:
        _, biz, err, _ = c.call("POST", "/api/run/goals/v70260/query",
                                "{}", verbose=False, timeout=8)
        if biz is None:
            out["errors"].append("goals:%s" % err)
        elif _http_err(biz):
            out["errors"].append("goals:%s" % _http_err(biz))
        d = (biz or {}).get("data")
        _merge(_first_dict(d), "goals")
        if isinstance(d, list):
            for item in d[:4]:
                _merge(_first_dict(item), "goals")
    except Exception as e:
        out["errors"].append("goals:%s" % e)















    gc = out["goal_count"]
    gd = out["goal_dis_m"]
    dd = out["done_dis_m"]
    _done, _goal = out["done"], out["goal"]
    _km = False
    try:
        if gc and float(gc) > 500:
            _km = True                                  
        elif gd and gc and float(gd) > 500 \
                and abs(float(gd) - float(gc)) <= max(1.0, float(gd) * 0.01):
            _km = True                                  
        elif dd and _done and float(dd) > 500 \
                and abs(float(dd) - float(_done)) <= max(2.0, float(dd) * 0.02):
            _km = True                                  
        elif gd and float(gd) > 500 and not gc:
            _km = True                                  
    except (TypeError, ValueError):
        _km = False

    if _km:






        def _to_km(v):
            try:
                f = float(v)
            except (TypeError, ValueError):
                return None
            if f <= 0:
                return None
            return f if f < 1000 else f / 1000.0


        g_km = _to_km(gd)
        if g_km is None and _goal and float(_goal) > 500:
            g_km = _to_km(_goal)

        d_km = _to_km(dd)
        if d_km is None and _done and float(_done) > 500:
            d_km = _to_km(_done)
        if not g_km and not d_km:
            _km = False                   
        else:
            if g_km:
                out["goal"] = round(g_km, 2)
            if d_km:
                out["done"] = round(d_km, 2)
    out["unit"] = "km" if _km else "count"

    out["src"] = "+".join(dict.fromkeys(hits))
    out["ok"] = bool(out["done"] is not None or out["goal"] is not None
                     or out["name"])
    return out












_POLICY_CACHE = {"ts": 0.0, "uid": 0, "data": None}


def policy_snapshot(c, ttl: float = 30.0) -> dict:
    now = time.time()
    uid = int(getattr(c, "uid", 0) or 0)
    hit = _POLICY_CACHE
    if hit["data"] and hit["uid"] == uid and now - hit["ts"] < ttl:
        return dict(hit["data"])

    out = {"ok": False, "face": {}, "valid_times": [], "err": "",
           "speed_top": None, "speed_bottom": None,
           "step_top": None, "step_bottom": None,
           "min_distance": 0, "day_goal": 0}
    try:
        unid = int(c.session.get("unid", 0) or 0)
        body = json.dumps({"runMode": 1, "ruleUpdateTime": 0,
                           "geoFenceUpdateTime": 0, "selectUnid": unid,
                           "operateType": swcli.POLICY_OPERATE_TYPE}, separators=(",", ":"))
        _, biz, err, _ = c.call("POST", "/api/v70103/runModePolicy", body,
                                verbose=False, timeout=8)
        if biz is None:
            out["err"] = str(err or "接口无响应")
            return out
        _e = _http_err(biz)
        if _e:
            out["err"] = _e
            return out





        try:
            _p = os.path.join(paths.data_dir(), "policy_dump.json")
            with open(_p, "w", encoding="utf-8") as _f:
                json.dump(biz, _f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        pol = swcli.parse_run_policy((biz or {}).get("data") or {})
        pol["ok"] = True
        pol["err"] = ""



        try:
            import run_all as _ra


            _ra.reset_window()
            _ra.set_window(slots=_ra.slots_from_policy(pol.get("valid_times")),
                           per_day=(int(pol.get("day_goal") or 0) or None),
                           source="本校策略 validTime")
        except Exception:
            pass
        _POLICY_CACHE.update({"ts": now, "uid": uid, "data": pol})
        return dict(pol)
    except Exception as e:
        out["err"] = repr(e)[:120]
        return out


def get_snapshot() -> dict:
    c = swcli.Client()
    uname = c.session.get("username", "")
    eff = effective_device(c)
    snap = {"logged": bool(c.uid and c.token), "uid": c.uid,
            "name": c.session.get("name", ""), "unid": c.session.get("unid", ""),
            "username": uname,



            "device": eff["alias"],
            "device_model": eff["model"],
            "bound": bound_device(uname),
            "platform": c.identity.platform,
            "platform_label": PLATFORMS.get(c.identity.platform, "安卓"),
            "devices": device_list(c),
            "stats": None, "records": []}

    if not snap["logged"]:
        return snap

    try:
        _, biz, _, _ = c.call("POST", "/api/v70300/user/info", "{}", verbose=False)
        if biz and isinstance(biz, dict):
            d = biz.get("data") or {}
            snap["name"] = d.get("name") or snap["name"]
            snap["campus"] = d.get("campusName", "")
    except Exception:
        pass










    snap["profile"] = {}
    _uid = c.uid

    try:
        _, biz, _, _ = c.call("GET",
                              "/api/v76/user/homePageBaseUserInfo?uid=%s" % _uid,
                              "", verbose=False, timeout=8)
        if biz and isinstance(biz, dict):
            d = biz.get("data") or {}
            snap["profile"]["avatar"] = (d.get("avatar") or d.get("icon")
                                         or d.get("avatarUrl") or "")
            snap["profile"]["student_id"] = (d.get("studentNo")
                                             or d.get("studentId")
                                             or d.get("campusId")
                                             or d.get("studentNo_") or "")
            snap["profile"]["depart"] = (d.get("departmentName")
                                         or d.get("depart")
                                         or d.get("department") or "")
    except Exception:
        pass

    try:
        _, biz, _, _ = c.call("GET", "/api/v70390/user/info", "",
                              verbose=False, timeout=8)
        if biz and isinstance(biz, dict):
            d = biz.get("data") or {}
            _sex = {1: "男", 2: "女", 0: "未知"}.get(d.get("sex"), "未知")
            _p = snap["profile"]
            _p["grade_class"] = (d.get("gradeClass") or d.get("className")
                                 or d.get("class") or "")
            _p["major"] = (d.get("major") or d.get("specialty")
                           or d.get("profession") or "")


            if not _p["major"] and _p["grade_class"]:
                import re as _re
                _m = _re.sub(r"^\d{2,4}级?", "", _p["grade_class"])
                _m = _re.sub(r"\d*班$", "", _m)
                if _m and _m != _p["grade_class"]:
                    _p["major"] = _m
            _p["sex"] = _sex
            _p["phone"] = d.get("phone") or d.get("mobile") or ""

            _p["credit_score"] = d.get("creditScore")
            _p["show_credit"] = bool(d.get("showCreditScore"))

            if not _p.get("student_id"):
                _p["student_id"] = (d.get("studentId") or d.get("studentNo")
                                    or d.get("campusId") or "")
            if not _p.get("avatar"):
                _p["avatar"] = d.get("avatar") or d.get("icon") or ""
    except Exception:
        pass







    try:
        _, biz, _, _ = c.call("GET",
                              "/api/v70370/user/homePageExtendedInfo?uid=%s" % _uid,
                              "", verbose=False, timeout=8,
                              host="https://discovery.gxapp.iydsj.com")
        if biz and isinstance(biz, dict):
            d = biz.get("data") or {}
            if isinstance(d, dict) and d:
                _p = snap["profile"]
                _p["rank_name"] = d.get("rankName") or ""
                _p["point"] = d.get("point")
                _p["total_times"] = d.get("totalTimes")

                _p["burn_kcal"] = d.get("runCountConsume")
                _p["ext_len_m"] = d.get("runCountLength")
                _p["ext_time_s"] = d.get("runCountTime")
    except Exception:
        pass


    try:
        import campus
        cname = snap.get("campus", "") or ""
        camp = campus.pick_campus(c, int(snap["unid"] or 0),
                                  campus_name=cname, verbose=False)
        if camp.get("lat") is not None and camp.get("lon") is not None:
            snap["campus_lat"] = camp["lat"]
            snap["campus_lon"] = camp["lon"]
        snap["campus_src"] = camp.get("source", "?")
        snap["city"] = camp.get("city", "")
        snap["city_src"] = camp.get("city_src", "")
        if not snap.get("campus"):
            snap["campus"] = camp.get("name", snap.get("campus", ""))
    except Exception:
        pass

    try:
        _, biz, _, _ = c.call("GET", "/api/v70100/run/data/index?type=1", "",
                              verbose=False)
        if biz and isinstance(biz, dict):
            d = biz.get("data") or {}
            snap["stats"] = {
                "runCountLength": d.get("runCountLength"),
                "weekRunLength": d.get("weekRunLength"),
                "longestDistance": d.get("longestDistance"),
                "longestTime": d.get("longestTime"),
                "bestSpeed": d.get("bestSpeed"),
            }
    except Exception:
        pass



    try:
        sem = semester_snapshot(c)
        st0 = snap.get("stats") or {}



        if not sem.get("dist_km") and st0.get("runCountLength"):
            try:
                sem["dist_km"] = round(float(st0["runCountLength"]) / 1000.0, 2)
            except Exception:
                pass
        if not sem.get("week_km") and st0.get("weekRunLength"):
            try:
                sem["week_km"] = round(float(st0["weekRunLength"]) / 1000.0, 2)
            except Exception:
                pass
        snap["semester"] = sem
    except Exception as e:
        snap["semester"] = {"ok": False, "errors": [repr(e)]}


    try:
        snap["policy"] = policy_snapshot(c)
    except Exception as e:
        snap["policy"] = {"ok": False, "face": {}, "valid_times": [],
                          "err": repr(e)[:120]}

    try:
        unid = int(c.session.get("unid", 0) or 0)




        recs = []
        _page = 1
        while _page <= 20:
            body = json.dumps({"pageNum": _page, "pageSize": 50,
                               "selectedUnid": unid, "uid": c.uid},
                              separators=(",", ":"))
            _, biz, _, _ = c.call("POST", "/api/v70230/runnings/records", body,
                                  verbose=False)
            d = (biz or {}).get("data")
            batch = d if isinstance(d, list) else ((d or {}).get("list") or [])
            if not batch:
                break
            recs.extend(batch)
            if len(batch) < 50:
                break
            _page += 1

        _seen = set()
        _uniq = []
        for r in recs:
            k = r.get("rrid")
            if k in _seen:
                continue
            _seen.add(k)
            _uniq.append(r)
        _uniq.sort(key=lambda x: int(x.get("startTime") or 0), reverse=True)
        recs = _uniq
        byday = {}
        for r in recs:
            st = int(r.get("startTime") or 0)
            date0 = time.strftime("%Y-%m-%d", time.localtime(st / 1000.0)) if st else "?"
            byday[date0] = byday.get(date0, 0) + 1
            snap["records"].append({
                "rrid": r.get("rrid"),
                "uuid": r.get("uuid"),
                "date": date0,
                "start_ms": st,
                "stop_ms": r.get("stopTime"),
                "dist": r.get("totalDis"),
                "time": r.get("totalTime"),
                "start": time.strftime("%H:%M", time.localtime(st / 1000.0)) if st else "",
                "complete": bool(r.get("complete")),
                "validDis": r.get("validDis"),
                "validTime": r.get("validTime"),
                "avgStepFreq": r.get("avgStepFreq"),
                "sportType": r.get("sportType"),
            })
        snap["records_by_day"] = byday
        snap["records_total"] = len(snap["records"])
    except Exception:
        pass

    return snap



























INDOOR_POLICY_PATH = "/api/v59/indoorRunModePolicy"
INDOOR_SAVE_PATH = "/api/v68/indoor/save/record"
INDOOR_RECORDS_PATH = "/api/v74/runnings/indoor/findForPage"
INDOOR_SPORT_TYPE = 5


def _indoor_policy_raw(body: str):
    c = swcli.Client()
    if not (c.uid and c.token):
        return None, "未登录", None
    try:
        _, biz, err, _ = c.call("POST", INDOOR_POLICY_PATH, body,
                                verbose=False, timeout=10)
    except Exception as e:
        return None, str(e)[:160], None
    if not isinstance(biz, dict):
        return None, (err or "无业务体")[:160], None
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        return None, str(biz.get("message") or code)[:160], code
    return biz.get("data") or {}, "", code


def indoor_policy_snapshot() -> dict:
    out = {"ok": False, "available": False, "reason": "", "policy": None,
           "min_steps": None, "min_time": None, "max_time": None,
           "day_goal": None, "week_goal": None, "valid_times": [],
           "face": False, "bluetooth": False, "err": ""}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["err"] = "未登录"
        return out

    try:
        _unid = int(c.session.get("unid") or 0)
    except (TypeError, ValueError):
        _unid = 0


    import json as _json
    probe = _json.dumps({"runMode": INDOOR_SPORT_TYPE, "ruleUpdateTime": 0,
                         "geoFenceUpdateTime": 0, "selectUnid": _unid,
                         "operateType": 0}, separators=(",", ":"))
    data, msg, code = _indoor_policy_raw(probe)
    if data:
        out["available"] = True
    else:
        out["reason"] = msg or "无法开启"
        if code == 11016:


            out["available"] = False
        else:
            out["available"] = False


    if not data:
        data, msg2, _ = _indoor_policy_raw("{}")
        if not data:
            out["err"] = msg2 or msg or "未取到室内规则"
            return out

    rule = data.get("runRuleModel") or {}
    out["ok"] = True
    out["policy"] = data.get("policy")
    out["min_steps"] = _as_int_safe(rule.get("minSteps"))

    _mt = [_as_int_safe(rule.get(k)) for k in ("minRunTime", "minRunningTime")]
    _mt = [x for x in _mt if x]
    out["min_time"] = max(_mt) if _mt else None
    out["max_time"] = _as_int_safe(rule.get("maxRunTime"))
    out["day_goal"] = rule.get("dayGoal")
    out["week_goal"] = _as_int_safe(rule.get("weekCountGoal"))
    out["face"] = bool(rule.get("faceVerify"))
    out["bluetooth"] = bool(rule.get("bluetoothVerify"))
    out["valid_times"] = swcli.parse_run_policy(
        {"runRuleModel": rule}).get("valid_times") or []
    return out


def _as_int_safe(v):
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def indoor_records_snapshot(page=1, size=20) -> dict:
    out = {"ok": False, "rows": [], "total": 0, "err": ""}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["err"] = "未登录"
        return out
    import json as _json
    try:
        _, biz, err, _ = c.call(
            "POST", INDOOR_RECORDS_PATH,
            _json.dumps({"pageNum": int(page), "pageSize": int(size)},
                        separators=(",", ":")),
            verbose=False, timeout=12)
    except Exception as e:
        out["err"] = str(e)[:160]
        return out
    if isinstance(biz, str):
        out["err"] = biz[:160]
        return out
    if not isinstance(biz, dict):
        out["err"] = (err or "无业务体")[:160]
        return out
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        out["err"] = str(biz.get("message") or code)[:160]
        return out
    d = biz.get("data")
    rows = []
    if isinstance(d, list):
        rows = d
    elif isinstance(d, dict):
        rows = d.get("list") or d.get("records") or []
    for r in rows:
        if not isinstance(r, dict):
            continue



        _st = r.get("startTime")
        _date = ""
        try:
            if _st:
                _date = time.strftime("%Y-%m-%d",
                                      time.localtime(float(_st) / 1000.0))
        except (TypeError, ValueError, OSError):
            _date = ""
        out["rows"].append({
            "indoor_id": r.get("indoorId") or r.get("id"),
            "date": _date,
            "start_ms": _st,
            "steps": r.get("totalStep") or r.get("totalSteps"),
            "time": r.get("totalTime"),
            "calorie": r.get("calorie"),        
            "complete": r.get("complete"),
            "min_steps": r.get("minSteps"),
            "min_time": r.get("minRunTime"),
            "uuid": r.get("uuid"),
        })
    out["ok"] = True
    out["total"] = len(out["rows"])
    return out


def _indoor_sign(sign_map: dict) -> str:
    import swsubmit
    import swclient as _sw
    items = []
    for k, v in sign_map.items():
        if v is None or k.lower() == "signature":
            continue
        if isinstance(v, bool):
            s = "true" if v else "false"
        elif isinstance(v, float):
            s = ("%.1f" % v) if (v == int(v) and abs(v) < 1e15) else repr(v)
        else:
            s = str(v)
        items.append((k, s))
    items.sort(key=lambda kv: (kv[0].lower(), kv[0]))
    q = "&".join("%s=%s" % kv for kv in items)
    return _sw.md5_hex((q + swsubmit.SIGN_SALT).encode("utf-8"))


def indoor_submit(total_steps: int, total_time_sec: int, calorie: int,
                  min_steps: int | None = None,
                  min_time: int | None = None,
                  start_ms: int | None = None) -> dict:
    import uuid as _uuid
    import swobs
    import swclient as _sw
    import json as _json

    out = {"ok": False, "msg": "", "rrid": None,
           "complete": False, "reason": 0}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["msg"] = "未登录"
        return out

    uid = int(c.uid or 0)
    try:
        unid = int(c.session.get("unid") or 0)
    except (TypeError, ValueError):
        unid = 0
    ms = _as_int_safe(min_steps) or 2000
    mt = _as_int_safe(min_time) or 1200

    stop_ms = int(start_ms + total_time_sec * 1000) if start_ms else \
        int(time.time() * 1000)
    start_ms = int(stop_ms - total_time_sec * 1000)

    complete = (total_time_sec >= mt) and (total_steps >= ms)
    if complete:
        reason = 0
    elif total_time_sec < mt:
        reason = 10          
    else:
        reason = 11          

    avg_freq = int(round(total_steps * 60.0 / total_time_sec)) \
        if total_time_sec > 0 else 0

    uuid_str = str(_uuid.uuid4())


    buckets = []
    n_b = max(1, total_time_sec // 10)
    per = total_steps // n_b
    for i in range(n_b):
        b0 = start_ms + i * 10000
        b1 = min(stop_ms, b0 + 10000)
        buckets.append({"stepsNum": per, "beginTime": b0, "endTime": b1,
                        "flag": 0, "maxDiff": 0.0, "minDiff": 0.0,
                        "avgDiff": 0.0, "state": 0, "queueNum": i + 1})

    sign_map = {
        "avgStepFreq": avg_freq, "complete": complete,
        "latitude": 0.0, "longitude": 0.0, "maxRunTime": 7200,
        "minSteps": ms, "policy": 1, "selRunTime": mt,
        "selectedUnid": unid, "sportType": INDOOR_SPORT_TYPE,
        "startTime": start_ms, "stopTime": stop_ms,
        "totalSteps": int(total_steps), "totalTime": int(total_time_sec),
        "unCompleteReason": reason, "uuid": uuid_str,
    }
    sig = _indoor_sign(sign_map)

    save_body = {
        "address": "", "allLocJson": "", "avgPower": 0,
        "avgStepFreq": avg_freq, "calorie": int(calorie),
        "complete": complete, "errorCode": 0, "faceCheck": 0,
        "fivePointJson": "", "geeToken": "", "getPrize": False,
        "goalId": None, "isUpload": False,
        "latitude": 0.0, "longitude": 0.0, "maxRunTime": 7200,
        "minSteps": ms, "policy": 1, "recordUrl": "", "roomId": 0,
        "segmentJson": "", "selDistance": 0, "selRunTime": mt,
        "selectedUnid": unid, "signature": sig, "speed": 0,
        "speedPerTenSec": [], "sportType": INDOOR_SPORT_TYPE,
        "startTime": start_ms, "status": 1,
        "stepsPerTenSec": buckets, "stopTime": stop_ms,
        "themeId": 0, "totalAscent": 0, "totalDis": 0,
        "totalSteps": int(total_steps), "totalTime": int(total_time_sec),
        "uid": uid, "unCompleteReason": reason, "unauthorized": 0,
        "useMobilityTools": 0, "uuid": uuid_str, "validDis": 0,
        "validTime": int(total_time_sec),
    }


    steps_json = _json.dumps(buckets, separators=(",", ":"))
    payload = _json.dumps({
        "uid": swobs.gz(str(uid).encode("utf-8")),
        "uuid": swobs.gz(uuid_str.encode("utf-8")),
        "step_json": swobs.gz(steps_json.encode("utf-8")),
    }, separators=(",", ":"))
    hour = time.strftime("%Y%m%d%H", time.localtime(start_ms / 1000.0))
    key = "indoor_json/%s/%s.json" % (hour, uuid_str)
    try:
        signed = swobs.sign_url(c.call, key)
        swobs.put_object(signed, payload.encode("utf-8"))
    except Exception as e:
        out["msg"] = "OBS 上传失败：%s" % str(e)[:140]
        return out


    try:
        _, biz, err, _ = c.call("POST", INDOOR_SAVE_PATH,
                                _json.dumps(save_body, separators=(",", ":")),
                                verbose=False, timeout=25)
    except Exception as e:
        out["msg"] = "提交异常：%s" % str(e)[:140]
        return out
    if not isinstance(biz, dict):
        out["msg"] = (err or "无业务体")[:160]
        return out
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        out["msg"] = str(biz.get("message") or code)[:160]
        return out
    d = biz.get("data") or {}
    out["ok"] = True
    out["complete"] = complete
    out["reason"] = reason
    out["rrid"] = d.get("rrid") if isinstance(d, dict) else None
    if complete:
        out["msg"] = "提交成功（已计入成绩）"
    else:
        out["msg"] = ("提交成功，但**不达标**：" +
                      ("时长不足 %d 秒" % mt if reason == 10
                       else "步数不足 %d 步" % ms))
    return out

















AI_TASK_PATH = "/api/v592/sport/ai/aiTask"
AI_TASK_LIST_PATH = "/api/v592/sport/ai/aiTask/list"
AI_SCORE_PATH = "/api/v1/ai/sport/score/info"
AI_RECORDS_PATH = "/api/v66/sport/ai/record/infos"
AI_SPORT_LIST_PATH = "/api/v1/sport/ai/list"


def _ai_ms_date(ms):
    try:
        return time.strftime("%Y-%m-%d", time.localtime(float(ms) / 1000.0))
    except (TypeError, ValueError, OSError):
        return ""


def _ai_biz(c, method, path, body=""):
    try:
        _, biz, err, _ = c.call(method, path, body, verbose=False, timeout=15)
    except Exception as e:
        return None, str(e)[:160]
    if isinstance(biz, str):
        return None, biz[:160]
    if not isinstance(biz, dict):
        return None, (err or "无业务体")[:160]
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        return None, str(biz.get("message") or code)[:160]
    return biz.get("data"), ""


def ai_sport_snapshot() -> dict:
    out = {"ok": False, "err": "", "task": {}, "goal": {},
           "sports": [], "days": [], "records": [], "total": 0}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["err"] = "未登录"
        return out


    task = {}
    d, err = _ai_biz(c, "GET", AI_TASK_PATH)
    if isinstance(d, dict):

        task = d.get("task") if isinstance(d.get("task"), dict) else d
    elif isinstance(d, list) and d and isinstance(d[0], dict):
        task = d[0]                       
    if not (task.get("id") or task.get("taskId")):
        d2, err2 = _ai_biz(c, "POST", AI_TASK_LIST_PATH, "{}")

        lst = None
        if isinstance(d2, dict):
            lst = d2.get("list") or d2.get("records") or d2.get("taskList")
            if lst is None and isinstance(d2.get("data"), dict):
                lst = d2["data"].get("list")
        elif isinstance(d2, list):
            lst = d2
        if isinstance(lst, list) and lst and isinstance(lst[0], dict):
            task = lst[0]
        elif not task:

            out["err"] = err or err2 or (
                "本校没有下发 AI 运动任务（该账号不在任务范围内）")
            return out
    tid = task.get("id") or task.get("taskId")

    out["task"] = {
        "id": tid,
        "name": task.get("name") or "AI 运动",
        "start_ms": task.get("taskStartTime"),
        "end_ms": task.get("taskEndTime"),
        "start": _ai_ms_date(task.get("taskStartTime")),
        "end": _ai_ms_date(task.get("taskEndTime")),
        "left_days": task.get("leftDate"),
        "all_date": task.get("allDate"),
        "success_date": task.get("successDate"),
        "has_finish": task.get("hasFinish"),
        "status": task.get("status"),
    }


    if tid:
        d, err = _ai_biz(c, "GET", "%s?taskId=%s" % (AI_SCORE_PATH, tid))
        if isinstance(d, dict):
            out["goal"] = {
                "finish": d.get("finishCount"),
                "goal": d.get("goalCount"),
                "per_time": d.get("goalSportCount"),
                "stu_code": d.get("stuCode"),
                "stu_name": d.get("stuName"),
                "server_ms": d.get("systemDate"),
            }
            for s in (d.get("scoreList") or []):
                if not isinstance(s, dict):
                    continue
                out["sports"].append({
                    "id": s.get("sportId"),
                    "name": s.get("sportName") or "-",
                    "goal": s.get("goalCount"),
                    "finish": s.get("finishCount"),
                    "status": s.get("status"),
                })
            for x in (d.get("calendarList") or []):
                if isinstance(x, dict) and x.get("scoreDate"):
                    out["days"].append({"ms": x.get("scoreDate"),
                                        "date": _ai_ms_date(x.get("scoreDate")),
                                        "status": x.get("status")})
        else:
            out["err"] = err


    if tid:
        d, err = _ai_biz(c, "GET",
                         "%s?taskId=%s&pageNo=1&pageSize=30" % (AI_RECORDS_PATH, tid))
        groups = (d or {}).get("list") if isinstance(d, dict) else None
        for g in (groups or []):
            if not isinstance(g, dict):
                continue
            items = []
            for r in (g.get("recordInfos") or []):
                if not isinstance(r, dict):
                    continue
                items.append({
                    "id": r.get("id"),
                    "name": r.get("name") or "-",
                    "score": r.get("score"),
                    "time_ms": r.get("timeConsume"),
                    "score_ms": r.get("scoreDate"),
                    "upload_ms": r.get("uploadTime"),
                    "status": r.get("status"),
                    "media": r.get("mediaUrl"),
                    "uuid": r.get("uuid"),




                    "type": r.get("type"),
                    "consume_srv": r.get("consume"),
                    "kcal": ai_calorie(r.get("name"), r.get("score"),
                                       r.get("timeConsume"), r.get("type")),
                })
            out["records"].append({"ms": g.get("scoreDate"),
                                   "date": _ai_ms_date(g.get("scoreDate")),
                                   "freq": g.get("frequency"),
                                   "items": items})
            out["total"] += len(items)
    out["ok"] = True
    return out
































AI_ONLY_TIME_WORDS = ("平板支撑", "平板支撐", "坐位体前屈", "坐位體前屈")



AI_SPORT_ORDINAL = (
    ("开合跳", 0), ("脉冲", 1), ("俯卧撑", 2), ("仰卧起坐", 3), ("深蹲", 4),
    ("跳绳", 5), ("臀桥", 6), ("单脚跳", 7), ("半蹲跳", 8), ("深蹲跳", 9),
    ("高抬腿", 10), ("双腿跳", 11), ("双臂绕环", 12), ("腹", 13),
    ("踩单车", 14), ("直腿抬高", 15), ("体前屈", 16), ("卷腹", 17),
    ("波比", 18), ("平板支撑", 19),
)


def _half_up(v, nd=1):
    from decimal import Decimal, ROUND_HALF_UP
    try:
        return float(Decimal(v).quantize(Decimal(1).scaleb(-nd),
                                         rounding=ROUND_HALF_UP))
    except Exception:
        return round(v, nd)


def ai_sport_ordinal(name, fallback=None):
    nm = str(name or "")
    for k, v in sorted(AI_SPORT_ORDINAL, key=lambda x: -len(x[0])):
        if k in nm:
            return v
    return fallback


def ai_calorie(name, score, time_ms, type_hint=None) -> float:
    nm = str(name or "")
    only_time = any(w in nm for w in AI_ONLY_TIME_WORDS)
    try:
        sec = float(time_ms or 0) / 1000.0
    except (TypeError, ValueError):
        sec = 0.0
    if only_time:
        amount = sec
    else:
        try:
            amount = float(score or 0)
        except (TypeError, ValueError):
            amount = 0.0

    t = ai_sport_ordinal(nm)
    if t is None and isinstance(type_hint, int):
        t = type_hint
    if t == 16:                 
        return 0.0
    if t == 2:                  
        k = 0.2
    elif t == 19:               
        k = 0.15
    else:
        k = 0.285714
    return _half_up(amount * k, 1)

AI_UPLOAD_PATH = "/api/v65/sport/ai/record/upload"
AI_DELETE_PATH = "/api/sport/ai/record/del"


def ai_submit(task_id, sport_id, sport_name, score, minutes=1, when_ms=None) -> dict:
    import uuid as _uuid

    out = {"ok": False, "msg": "", "rec": None}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["msg"] = "未登录"
        return out
    if not task_id:
        out["msg"] = "没有 AI 运动任务，先刷新一次"
        return out
    try:
        score = int(round(float(score)))
        minutes = max(1, int(minutes))
    except (TypeError, ValueError):
        out["msg"] = "个数/时长不是数字"
        return out
    if score <= 0:
        out["msg"] = "个数必须大于 0"
        return out

    now = int(time.time() * 1000)
    ts = int(when_ms or now)
    _name = "%s%d分钟" % (sport_name or "AI运动", minutes)
    _ms = int(minutes) * 60000
    body = {
        "sportId": int(sport_id),
        "taskId": int(task_id),
        "name": _name,



        "type": ai_sport_ordinal(sport_name, 1),
        "score": score,
        "timeConsume": _ms,
        "scoreDate": ts,
        "timeStamp": ts,
        "uuid": str(_uuid.uuid4()),
        "speed": 0,


        "consume": "%.1f" % ai_calorie(sport_name, score, _ms),
    }
    import json as _json
    try:
        _, biz, err, _ = c.call("POST", AI_UPLOAD_PATH,
                                _json.dumps(body, ensure_ascii=False,
                                            separators=(",", ":")),
                                verbose=False, timeout=25)
    except Exception as e:
        out["msg"] = "提交异常：%s" % str(e)[:140]
        return out
    if not isinstance(biz, dict):
        out["msg"] = (err or "无业务体")[:160]
        return out
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        out["msg"] = str(biz.get("message") or biz.get("data") or code)[:160]
        return out
    d = biz.get("data")
    out["ok"] = True
    out["rec"] = d if isinstance(d, dict) else None
    out["msg"] = "提交成功：%s %s 个" % (sport_name or "", score)
    return out


def ai_delete(record_id) -> dict:
    out = {"ok": False, "msg": ""}
    c = swcli.Client()
    if not (c.uid and c.token):
        out["msg"] = "未登录"
        return out
    try:
        rid = int(record_id)
    except (TypeError, ValueError):
        out["msg"] = "记录 id 不对"
        return out
    import json as _json
    try:
        _, biz, err, _ = c.call("POST", AI_DELETE_PATH,
                                _json.dumps({"id": rid}, separators=(",", ":")),
                                verbose=False, timeout=20)
    except Exception as e:
        out["msg"] = "删除异常：%s" % str(e)[:140]
        return out
    if not isinstance(biz, dict):
        out["msg"] = (err or "无业务体")[:160]
        return out
    code = biz.get("error")
    if code is not None and code not in (0, 10000):
        out["msg"] = str(biz.get("message") or biz.get("data") or code)[:160]
        return out
    out["ok"] = True
    out["msg"] = "已删除"
    return out


def ai_submit_batch(task_id, items, when_ms=None, progress=None) -> dict:
    out = {"ok": True, "done": [], "fails": [], "msgs": []}
    total = len(items)
    for i, it in enumerate(items):
        sid, name, score = it[0], it[1], it[2]
        ts = it[3] if len(it) > 3 and it[3] else when_ms
        r = ai_submit(task_id, sid, name, score, 1, ts)
        if r.get("ok"):
            out["done"].append((name, score, r.get("rec")))
            out["msgs"].append("%s %s 个：成功" % (name, score))
        else:
            out["ok"] = False
            out["fails"].append((name, r.get("msg") or "失败"))
            out["msgs"].append("%s：%s" % (name, r.get("msg") or "失败"))
        if progress is not None:
            try:
                progress(i + 1, total, name, bool(r.get("ok")))
            except Exception:
                pass
        time.sleep(0.6)          
    return out


def audit_records(rrids, delay: float = 0.15, progress=None) -> dict:
    import audit
    try:
        c = swcli.Client()
    except Exception as e:
        return {"ok": False, "msg": "初始化失败：%s" % e, "results": {}, "errors": []}
    if not (c.uid and c.token):
        return {"ok": False, "msg": "未登录", "results": {}, "errors": []}
    results, errors = audit.audit_many(c, list(rrids or []), delay=delay,
                                       progress=progress)
    return {"ok": True, "results": results, "errors": errors}



_TRACK_CACHE = {}
_TRACK_CACHE_MAX = 12


def record_track(rrid, uuid=None, start_ms=None, ua=None) -> dict:
    import swobs


    _ck = str(rrid)
    _hit = _TRACK_CACHE.get(_ck)
    if _hit:
        return _hit
    try:
        c = swcli.Client()
    except Exception as e:
        return {"ok": False, "msg": "初始化失败：%s" % e}
    if not (c.uid and c.token):
        return {"ok": False, "msg": "未登录"}


    if not uuid or not start_ms:
        try:
            import audit
            rec, err = audit.fetch_one(c, rrid)
        except Exception as e:
            rec, err = None, "详情接口异常：%s" % e
        if not rec:
            return {"ok": False, "msg": err or "详情接口没有返回该记录"}
        uuid = uuid or rec.get("uuid")
        start_ms = start_ms or rec.get("startTime")
    if not uuid or not start_ms:
        return {"ok": False, "msg": "这条记录没有 uuid / 开始时间，无法定位轨迹文件"}


    try:
        key = swobs.obs_keys(int(start_ms), int(rrid), str(uuid))[0]
    except Exception as e:
        return {"ok": False, "msg": "拼接 objectKey 失败：%s" % e}


    try:
        raw = swobs.read_back(c.call, key, ua=ua)
    except Exception as e:
        return {"ok": False, "msg": "下载轨迹失败：%s" % str(e)[:200], "key": key}
    if not raw:
        return {"ok": False, "msg": "服务端没有这份轨迹文件（可能已过期）", "key": key}


    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception as e:
        return {"ok": False, "msg": "轨迹文件不是 JSON：%s" % str(e)[:120], "key": key}
    try:
        rd = swobs.decode_value(obj.get("run_data"), parse=True)
        if isinstance(rd, str):
            rd = json.loads(rd)
        text = (rd or {}).get("allLocJson") or "[]"
        pts = json.loads(text) if isinstance(text, str) else list(text or [])
    except Exception as e:
        return {"ok": False, "msg": "解析 allLocJson 失败：%s" % str(e)[:120], "key": key}

    out = []

    def _f(d, *names):
        for n in names:
            if n in d and d[n] is not None:
                return d[n]
        low = {str(k).lower(): v for k, v in d.items()}
        for n in names:
            v = low.get(n.lower())
            if v is not None:
                return v
        return None

    for p in pts:
        if not isinstance(p, dict):
            continue



        try:
            if int(p.get("type") or 0) == -1:
                continue
        except (TypeError, ValueError):
            pass
        try:
            lat = float(_f(p, "lat") or 0)
            lon = float(_f(p, "lng", "lon") or 0)
        except (TypeError, ValueError):
            continue


        if lat <= 0 or lon <= 0:
            try:
                glat = float(_f(p, "glat") or 0)
                glng = float(_f(p, "glng", "glon") or 0)
            except (TypeError, ValueError):
                continue
            if glat <= 0 or glng <= 0:
                continue
            try:
                lat, lon = swobs.gcj02_to_wgs84(glat, glng)
            except Exception:
                continue
        out.append([round(lat, 7), round(lon, 7)])

    if len(out) < 2:
        return {"ok": False, "msg": "轨迹文件里的有效点不足 2 个", "key": key}
    res = {"ok": True, "points": out, "n": len(out), "key": key,
           "date": time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(int(start_ms) / 1000.0))}

    try:
        if len(_TRACK_CACHE) >= _TRACK_CACHE_MAX:
            _TRACK_CACHE.pop(next(iter(_TRACK_CACHE)), None)
        _TRACK_CACHE[_ck] = res
    except Exception:
        pass
    return res



_DETAIL_CACHE = {}
_DETAIL_CACHE_MAX = 8


def record_detail(rrid, uuid=None, start_ms=None) -> dict:
    import swobs
    ck = str(rrid)
    hit = _DETAIL_CACHE.get(ck)
    if hit:
        return hit
    try:
        c = swcli.Client()
    except Exception as e:
        return {"ok": False, "msg": "初始化失败：%s" % e}
    if not (c.uid and c.token):
        return {"ok": False, "msg": "未登录"}

    def _num(d, *names, default=0.0):
        for n in names:
            v = (d or {}).get(n)
            if v is None or v == "":
                continue
            try:
                return float(v)
            except (TypeError, ValueError):
                continue
        return default


    rec = None
    err = ""
    try:
        import audit
        rec, err = audit.fetch_one(c, rrid)
    except Exception as e:
        err = "详情接口异常：%s" % e
    if not rec:
        return {"ok": False, "msg": err or "详情接口没有返回该记录"}

    uuid = uuid or rec.get("uuid")
    start_ms = start_ms or rec.get("startTime") or 0
    dist_m = _num(rec, "totalDis", "validDis")
    dur_s = _num(rec, "totalTime", "validTime")
    steps = _num(rec, "totalSteps")
    cad = _num(rec, "avgStepFreq")

    stride = (dist_m / steps * 100.0) if steps > 0 else 0.0
    out = {
        "ok": True, "msg": "", "has_obs": False,

        "uid": int(getattr(c, "uid", 0) or 0),
        "sum": {
            "rrid": int(rrid),
            "dist_m": round(dist_m, 1),
            "dur_s": int(dur_s),
            "pace_s": int(round(dur_s / (dist_m / 1000.0))) if dist_m > 0 else 0,
            "kcal": int(_num(rec, "calorie")),
            "steps": int(steps),
            "cadence": int(cad),
            "stride_cm": round(stride, 1),
            "ascent": int(_num(rec, "totalAscent")),
            "power": int(_num(rec, "avgPower")),
            "start_ms": int(start_ms),
            "sport_type": int(_num(rec, "sportType")),
            "complete": rec.get("complete") is not False,
        },
        "laps": [], "series": {"pace": [], "cad": [], "str": [], "ele": []},
        "track": [], "coord": "wgs",
    }

    if not (uuid and start_ms):
        return out


    try:
        key = swobs.obs_keys(int(start_ms), int(rrid), str(uuid))[0]
        raw = swobs.read_back(c.call, key)
    except Exception as e:
        out["msg"] = "轨迹下载失败：%s" % str(e)[:120]
        return out
    if not raw:
        out["msg"] = "服务端没有这份轨迹文件（可能已过期）"
        return out
    try:
        obj = json.loads(raw.decode("utf-8"))
        dec = swobs.decode_object(obj, parse=True)
    except Exception as e:
        out["msg"] = "轨迹文件解析失败：%s" % str(e)[:120]
        return out

    rd = dec.get("run_data")
    if isinstance(rd, str):
        try:
            rd = json.loads(rd)
        except Exception:
            rd = {}
    locs = (rd or {}).get("allLocJson") or []
    if isinstance(locs, str):
        try:
            locs = json.loads(locs)
        except Exception:
            locs = []


    pts, gcj = [], False
    for p in locs:
        if not isinstance(p, dict):
            continue



        try:
            if int(p.get("type") or 0) == -1:
                continue
        except (TypeError, ValueError):
            pass
        try:
            la = float(p.get("gLat") if p.get("gLat") is not None else p.get("glat") or 0)
            lo = float(p.get("gLng") if p.get("gLng") is not None else p.get("glng") or 0)
        except (TypeError, ValueError):
            la = lo = 0.0
        if la > 0 and lo > 0:
            gcj = True
        else:
            try:
                la = float(p.get("lat") or 0)
                lo = float(p.get("lng") or p.get("lon") or 0)
            except (TypeError, ValueError):
                continue
        if la <= 0 or lo <= 0:
            continue
        pts.append([round(la, 7), round(lo, 7)])
    out["track"] = pts
    out["coord"] = "gcj" if gcj else "wgs"


    laps = dec.get("laps_json") or []
    if isinstance(laps, str):
        try:
            laps = json.loads(laps)
        except Exception:
            laps = []

    sp = dec.get("speed_json") or []
    if isinstance(sp, str):
        try:
            sp = json.loads(sp)
        except Exception:
            sp = []
    win = []
    for w in sp if isinstance(sp, list) else []:
        try:
            d = float(w.get("distance") or 0)
            b = int(w.get("beginTime") or 0)
        except (TypeError, ValueError):
            continue
        if d > 0 and b > 0:
            win.append((b, 10000.0 / (d * 60.0)))      
    for L in (laps if isinstance(laps, list) else []):
        try:
            cum = int(L.get("cumulativeDuration") or 0)
            dur = int(L.get("duration") or 0)
            km = float(L.get("distance") or 0) / 1000.0
            t0 = int(start_ms) + (cum - dur) * 1000
            t1 = int(start_ms) + cum * 1000
            seg = [p for (b, p) in win if t0 <= b < t1]
            out["laps"].append({
                "i": int(L.get("lapIndex") or L.get("id") or 0),
                "km": round(km, 2),
                "dur_s": dur,
                "cum_s": cum,
                "pace_s": int(round(float(L.get("avgPace") or 0) * 60)),
                "slow_s": int(round(max(seg) * 60)) if seg else 0,
                "fast_s": int(round(min(seg) * 60)) if seg else 0,
                "cad": int(round(float(L.get("avgCadence") or 0))),
                "str_cm": round(float(L.get("avgStride") or 0), 1),
                "gain": round(float(L.get("elevationGain") or 0), 1),
            })
        except (TypeError, ValueError):
            continue


    def _t(ms):
        try:
            return max(0, int(round((int(ms) - int(start_ms)) / 1000.0)))
        except (TypeError, ValueError):
            return 0

    for b, p in win:
        out["series"]["pace"].append([_t(b), round(p, 2)])
    stf = dec.get("step_freq_json") or []
    if isinstance(stf, str):
        try:
            stf = json.loads(stf)
        except Exception:
            stf = []
    for w in stf if isinstance(stf, list) else []:
        try:
            n = float(w.get("stepsNum") or 0)
            b = int(w.get("beginTime") or 0)
        except (TypeError, ValueError):
            continue
        if b > 0 and n > 0:
            out["series"]["cad"].append([_t(b), round(n * 6.0, 1)])   
            sd = float(w.get("avgDiff") or 0)
            if sd > 0:
                out["series"]["str"].append([_t(b), round(sd, 1)])
    for p in locs if isinstance(locs, list) else []:
        try:
            ele = float(p.get("bdA") or 0)
            t = p.get("totalTime")
            if t is None:
                t = p.get("validTime")
            if t is None:
                continue
            out["series"]["ele"].append([int(float(t)), round(ele, 1)])
        except (TypeError, ValueError):
            continue

    out["has_obs"] = True
    try:
        if len(_DETAIL_CACHE) >= _DETAIL_CACHE_MAX:
            _DETAIL_CACHE.pop(next(iter(_DETAIL_CACHE)), None)
        _DETAIL_CACHE[ck] = out
    except Exception:
        pass
    return out


def do_run(mode: str, dist: float, start: str, device: str,
           pace: str, weight: float, force: bool, platform: str,
           q_lat: float = None, q_lon: float = None,
           shape: str = "track", route: str = None,
           points_json: str = None, route_dist: float = None,
           ele_base: float = None, snap: bool = True,
           preview_out: str = None, resume: str = None) -> dict:
    out = []
    def log(s, lv="info"):
        out.append(s)
        log_write(s, lv)

    c0 = swcli.Client()
    if not (c0.uid and c0.token):
        log_write("提交被拒绝：未登录（请先登录）", "err")
        return {"ok": False, "log": out + ["未登录：请先登录再提交"]}


    if not _RUN_LOCK.acquire(blocking=False):
        log_write("提交被拒绝：已有提交在进行中，请稍候", "warn")
        return {"ok": False, "log": out + ["已有提交进行中，请等待当前完成再试"]}
    try:
        return _do_run_locked(mode, dist, start, device, pace, weight,
                              force, platform, q_lat, q_lon, out, shape,
                              route, points_json, route_dist, ele_base, snap,
                              preview_out, resume)
    finally:
        _RUN_LOCK.release()


def _do_run_locked(mode, dist, start, device, pace, weight, force, platform,
                   q_lat, q_lon, out, shape="track", route=None,
                   points_json=None, route_dist=None, ele_base=None,
                   snap=True, preview_out=None, resume=None):
    c0 = swcli.Client()
    def log(s, lv="info"):
        out.append(s)
        log_write(s, lv)


    if device:
        ident, _ = ensure_device(device, platform or "android")
        log("设备：%s（%s）device_id=%s"
            % (device, PLATFORMS.get(ident.platform, ident.platform), ident.device_id))

    import run_all
    import campus

    if q_lat is not None and q_lon is not None:
        camp = {"name": "手动指定", "lat": float(q_lat), "lon": float(q_lon),
                "unid": int(c0.session.get("unid", 0) or 0)}
    else:
        camp = campus.pick_campus(c0, int(c0.session.get("unid", 0) or 0))
    if camp.get("lat") is None or camp.get("lon") is None:
        log("校区坐标未收录（%s）：在软件里点「地图选点」定一下校区位置即可"
            % camp.get("name", "?"), "err")
        return {"ok": False, "log": out + [
            "校区坐标未收录，无法提交。请在跑步页点「地图选点」，"
            "在地图上点一下 %s 的位置并保存（保存一次，所有账号通用）。"
            % camp.get("name", "?")]}
    clat, clon = camp["lat"], camp["lon"]
    log("校区：%s (%.6f, %.6f) 来源=%s"
        % (camp["name"], clat, clon, camp.get("source", "?")))
    cli = ["submit", "--mode", mode,
           "--campus-lat", "%.6f" % clat,
           "--campus-lon", "%.6f" % clon,
           "--pace", pace, "--weight", "%.1f" % weight]


    try:
        if ele_base is not None and float(ele_base) >= 0:
            cli += ["--ele-base", "%g" % float(ele_base)]
            log("海拔基线：%g m（GPS 读数口径）" % float(ele_base))
    except (TypeError, ValueError):
        pass
    if route:


        cli += ["--route", route]
        if route_dist:
            cli += ["--route-dist", "%.2f" % float(route_dist)]
        log("使用自定义绘制路线：%s%s"
            % (route, ("（拉伸到 %.2fkm）" % route_dist) if route_dist else ""))
        if points_json:
            cli += ["--points-json", points_json]
            log("打卡点用快照：%s（不再重新拉点）" % points_json)
        if not snap:
            cli += ["--no-snap"]
            log("打卡点吸附：已关闭 —— 完全按画的线跑（打不到点会被拦，需强制提交）")
    else:
        cli += ["--dist", "%.2f" % dist]

        cli += ["--shape", shape or "track"]
        log("轨迹形状：%s" % ("标准跑道（两个半圆 + 两条直道，按校区完整点池拟合）"
                          if (shape or "track") == "track" else "椭圆（圆润闭合环）"))
    if start:
        cli += ["--start", start]
    if force:
        cli += ["--force"]








    if mode == "score" and not route:
        cli += ["--force-points"]


    if preview_out:
        cli += ["--dry-run", "--preview-out", preview_out]
        log("预演模式：只生成轨迹与报文，不发送")
    if resume:
        cli += ["--resume", resume]
        log("复用预演产物：%s" % os.path.basename(resume))



    date0 = start[:10] if start else time.strftime("%Y-%m-%d")
    today_before = 0
    try:
        existing = run_all.fetch_existing_records(verbose=False)
        byday = {}
        for x in existing:
            byday[x["date"]] = byday.get(x["date"], 0) + 1
        today_before = byday.get(date0, 0)
        if today_before >= 2 and not force:



            log_write("对账提示：%s 已有 %d 条记录（服务端可能判重复，仍继续提交）"
                      % (date0, byday[date0]), "warn")
        log("对账通过：%s 已有 %d 条" % (date0, byday.get(date0, 0)))
    except Exception as e:
        log("对账警告：%s" % str(e)[:120], "warn")




    buf = io.StringIO()
    rc = 0
    try:
        args = swcli.build_parser().parse_args(cli)
    except SystemExit:
        log("参数解析失败：%s" % " ".join(cli), "err")
        return {"ok": False, "log": out + ["参数解析失败"]}
    try:
        with contextlib.redirect_stdout(buf):
            try:
                rc = swcli.cmd_submit(args)
            except SystemExit as e:
                rc = int(e.code or 0)
    except Exception as e:
        buf.write("\n[EXC] %s" % e)
        rc = 2
    r_out = buf.getvalue()
    log("退出码 %d" % rc)
    if rc == 0:
        log(r_out[-2000:], "ok")
    else:
        log(r_out[-2000:], "err")
    log("提交流程结束，结果=%s" % ("成功" if rc == 0 else "失败"),
        "ok" if rc == 0 else "err")
    res = {"ok": rc == 0, "log": out,
           "date": date0, "today_before": today_before}


    for _ln in r_out.splitlines():
        if "[判定]" in _ln:
            _parts = _ln.split("[判定]", 1)[1].strip().split()
            if _parts:
                res["verdict"] = _parts[0]
            break


    if rc == 7:
        res["msg"] = ("账号处于跑步冻结期，已拦下这次提交"
                      "（真实 App 冻结期内无法开始跑步）。"
                      "确实要提交：设置 → 通用设置 → 勾选「冻结期允许提交」。")

    elif rc == 8:
        res["msg"] = ("提交前自检没通过，已拦下这次提交（发出去大概率被判无效）。"
                      "确实要提交：设置 → 通用设置 → 关掉「提交前自检」，"
                      "或提交时勾选“强制提交”。")
    if preview_out and rc == 0:

        try:
            with open(preview_out, encoding="utf-8") as fp:
                res["preview"] = json.load(fp)
        except Exception as e:
            log("预演结果读取失败：%s" % str(e)[:100], "warn")
    return res





def campus_state() -> dict:
    import campus
    c = swcli.Client()
    logged = bool(c.uid and c.token)
    if not logged:
        return {"ok": True, "logged": False, "unid": 0,
                "campus": "", "lat": None, "lon": None,
                "city": "", "source": "none",
                "overrides": campus.load_campus_overrides(),
                "library": campus.library_list()}
    unid = int(c.session.get("unid", 0) or 0)
    camp = campus.pick_campus(c, unid, verbose=False)
    return {"ok": True, "logged": True, "unid": unid,
            "campus": camp.get("name", ""),
            "lat": camp.get("lat"), "lon": camp.get("lon"),
            "city": camp.get("city", ""),
            "city_src": camp.get("city_src", ""),
            "source": camp.get("source", ""),
            "overrides": campus.load_campus_overrides(),
            "library": campus.library_list()}


def save_campus(q: dict) -> dict:
    import campus
    try:
        lat = float(q.get("lat"))
        lon = float(q.get("lon"))
    except (TypeError, ValueError):
        return {"ok": False, "msg": "坐标无效"}
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        return {"ok": False, "msg": "坐标越界"}
    c = swcli.Client()
    if not (c.uid and c.token):
        return {"ok": False, "msg": "未登录"}
    try:
        unid = int(q.get("unid") or c.session.get("unid") or 0)
    except (TypeError, ValueError):
        unid = 0
    if not unid:
        return {"ok": False, "msg": "缺少 unid，请重新登录"}
    name = str(q.get("name") or "").strip() or ("校区%d" % unid)
    city = str(q.get("city") or "").strip()



    acc = campus.account_of(c)
    try:
        res = campus.save_campus_entry(unid, acc, name, city, lat, lon)
    except Exception as e:
        return {"ok": False, "msg": "保存失败：%s" % str(e)[:120]}



    try:
        _POINTS_PREVIEW["ts"], _POINTS_PREVIEW["data"] = 0, None
    except Exception:
        pass
    log_write("校区已保存：unid=%s %s (%.6f, %.6f) 城市=%s（已写入共享校区库）"
              % (unid, name, lat, lon, city or "-"), "ok")
    return {"ok": True, "unid": unid, "saved": res["saved"],
            "lib": res.get("lib"), "library": campus.library_list()}





_POINTS_PREVIEW = {"ts": 0, "data": None, "unid": 0}   
_POINTS_PREVIEW_TTL = 300                   


_POINTS_LOCK = None


def points_preview(force: bool = False, verbose: bool = False) -> dict:
    global _POINTS_LOCK
    import threading as _threading
    if _POINTS_LOCK is None:
        _POINTS_LOCK = _threading.Lock()
    if not _POINTS_LOCK.acquire(timeout=45):
        return {"ok": False, "msg": "正在获取打卡点，请稍候再试"}
    try:
        return _points_preview(force=force, verbose=verbose)
    finally:
        _POINTS_LOCK.release()


def _points_preview(force: bool = False, verbose: bool = False) -> dict:
    import json as _json
    import os as _os
    import time as _time
    import paths as _paths
    import swmode as _swmode

    now = int(_time.time())



    try:
        _cur_unid = int(swcli.Client().session.get("unid", 0) or 0)
    except Exception:
        _cur_unid = 0
    if (not force and _POINTS_PREVIEW["data"] is not None
            and now - _POINTS_PREVIEW["ts"] < _POINTS_PREVIEW_TTL
            and int(_POINTS_PREVIEW.get("unid") or 0) == _cur_unid):
        d = dict(_POINTS_PREVIEW["data"])
        d["cached"] = True
        return d

    st = campus_state()
    if not st.get("logged"):

        return {"ok": False, "msg": "未登录（登录后才能拉取）"}
    lat, lon = st.get("lat"), st.get("lon")
    if lat is None or lon is None:
        return {"ok": False, "msg": "校区坐标未收录：请先用“地图选点”校准校区"}
    unid = int(st.get("unid") or 0)
    try:
        c = swcli.Client()
        pf = _swmode.prefetch_points(c, float(lat), float(lon), unid,
                                     pool=True, force=force, verbose=verbose)
    except Exception as e:
        return {"ok": False, "msg": "打卡点获取失败：%s" % e}
    if not pf.get("points"):
        return {"ok": False, "msg": "没取到打卡点（可能被限流），稍后再试"}


    glob_pts, seen = [], set()

    cur_names = set(str(q.get("pointName") or "")
                    for q in (pf.get("points") or []))










    _cur_pts = list(pf.get("points") or [])
    _ids = [q.get("id") for q in _cur_pts]
    _ids_ok = (bool(_ids) and all(isinstance(x, int) for x in _ids)
               and sorted(_ids) == list(range(1, len(_ids) + 1)))
    _seq_src = "id" if _ids_ok else "arr"
    cur_seq = {}
    for _i, _q in enumerate(_cur_pts):
        _nm = str(_q.get("pointName") or "")
        if _nm and _nm not in cur_seq:
            cur_seq[_nm] = _i + 1
    for q in (pf.get("pool_wgs") or pf.get("wgs") or []):
        nm = str(q.get("pointName") or "")
        if nm in seen:
            continue
        seen.add(nm)
        glob_pts.append({
            "name": nm,
            "lat": float(q.get("lat")), "lon": float(q.get("lon")),
            "glat": q.get("gcj_lat"), "glon": q.get("gcj_lon"),
            "radius": float(q.get("radius") or 15.0),
            "isFixed": int(q.get("isFixed") or 0),
            "cur": nm in cur_names,
            "seq": int(cur_seq.get(nm) or 0),
            "seq_src": _seq_src if nm in cur_names else "",
        })
    snap = {"points": pf.get("points") or [], "ts": now}
    fp = _os.path.join(_paths.data_dir(), "points_snapshot.json")
    try:
        with open(fp, "w", encoding="utf-8") as f:
            _json.dump(snap, f, ensure_ascii=False, indent=1)
    except Exception:
        fp = ""
    out = {"ok": True, "unid": unid, "campus": st.get("campus") or "",
           "lat": lat, "lon": lon,
           "points": glob_pts,
           "count": int(pf.get("count") or len(cur_names)),
           "pool_count": int(pf.get("pool_count") or len(glob_pts)),
           "source": pf.get("source"), "stale": bool(pf.get("stale")),
           "file": fp, "ts": now, "cached": False, "msg": ""}
    _POINTS_PREVIEW["ts"], _POINTS_PREVIEW["data"] = now, out
    _POINTS_PREVIEW["unid"] = int(out.get("unid") or 0)
    log_write("打卡点预取：%d 个（来源 %s%s）"
              % (len(glob_pts), pf.get("source"),
                 "，可能过期" if out["stale"] else ""), "ok")
    return out


def points_reset(all_: bool = False) -> dict:
    import swmode as _swmode
    try:
        st = campus_state()
        unid = int(st.get("unid") or 0)
        n = _swmode.reset_points_pool(unid, all_=bool(all_))
        _POINTS_PREVIEW["ts"], _POINTS_PREVIEW["data"] = 0, None
        log_write("打卡点池已清空：%d 个（%s）"
                  % (n, "全部" if all_ else ("unid=%s" % unid)), "warn")
        return {"ok": True, "removed": n}
    except Exception as e:
        return {"ok": False, "msg": str(e)}


def points_snapshot_file() -> str:
    import os as _os
    import paths as _paths
    p = _os.path.join(_paths.data_dir(), "points_snapshot.json")
    return p if _os.path.isfile(p) else ""


def route_save(name: str, points, closed: bool = True, meta: dict = None) -> dict:
    import swmode as _swmode
    try:
        p = _swmode.save_route(name, points, closed=bool(closed), meta=meta)
    except Exception as e:
        return {"ok": False, "msg": str(e)}
    log_write("路线已保存：%s（%s）" % (name, p), "ok")
    return {"ok": True, "file": p, "name": name}


def routes_list() -> dict:
    import swmode as _swmode
    try:
        return {"ok": True, "items": _swmode.list_routes()}
    except Exception as e:
        return {"ok": False, "msg": str(e), "items": []}


def route_load(key: str) -> dict:
    import swmode as _swmode
    try:
        d = _swmode.load_route(key)
        return {"ok": True, "name": d["name"], "closed": d["closed"],
                "points": d["points"], "file": d["file"],
                "meta": d.get("meta") or {}}
    except Exception as e:
        return {"ok": False, "msg": str(e)}


def route_remove(key: str) -> dict:
    import os as _os
    import swmode as _swmode
    try:
        d = _swmode.load_route(key)
    except Exception as e:
        return {"ok": False, "msg": str(e)}
    try:
        _os.remove(d["file"])
    except Exception as e:
        return {"ok": False, "msg": "删除失败：%s" % e}
    log_write("路线已删除：%s" % d["name"], "warn")
    return {"ok": True}







def run_selftest() -> bool:
    import contextlib
    import io
    import tempfile
    import swcli
    import swmode
    import paths

    ok = True

    try:
        cmd = swmode._gen_cmd() + [
            "--dist", "0.5", "--start", "2026-10-13 08:00",
            "--lat", "30.9825", "--lon", "120.3213",
            "--outdir", tempfile.gettempdir()]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            p = swmode._run_gen(cmd, tempfile.gettempdir(), False)
        good = bool(p and os.path.exists(p))
        print("gen: %s %s" % ("OK" if good else "FAIL", p if good else buf.getvalue()[-300:]))
        ok = ok and good
    except Exception as e:
        print("gen: FAIL %s" % e)
        ok = False

    try:
        try:
            args = swcli.build_parser().parse_args(
                ["submit", "--mode", "free", "--dist", "2.2", "--dry-run",
                 "--campus-lat", "30.9825", "--campus-lon", "120.3213"])
        except SystemExit as e:
            print("submit: FAIL 参数解析 SystemExit(%s)" % e.code)
            ok = False
        else:
            buf = io.StringIO()
            rc = 0
            with contextlib.redirect_stdout(buf):
                try:
                    rc = swcli.cmd_submit(args)
                except SystemExit as e:
                    rc = int(e.code or 0)
            print("submit: OK rc=%d" % rc)
            ok = ok and rc in (0, 2)
    except Exception as e:
        print("submit: FAIL %s" % e)
        ok = False

    print("paths.data_dir=%s" % paths.data_dir())

    try:
        import PIL.Image  
        import numpy  
        print("login-deps: OK (PIL + numpy)")
    except Exception as e:
        print("login-deps: FAIL %s" % e)
        ok = False
    try:
        src = open(os.path.join(paths.res_dir(), "auto_login.py"),
                   encoding="utf-8").read()
        head = src.split("# ============================================================\n# MAIN")[0]
        ns = {"__name__": "autologin"}
        exec(compile(head, "auto_login", "exec"), ns)
        print("autologin-head: OK")
    except Exception as e:
        print("autologin-head: FAIL %s" % e)
        ok = False
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return ok







def main():
    ap = argparse.ArgumentParser(description="sw-control 后端模块（桌面版复用）")
    ap.add_argument("--selftest", action="store_true", help="进程内依赖与调用链自检")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if run_selftest() else 1)
    print("本文件是后端模块，不提供网页版控制台。")
    print("桌面版请运行 gui_qt.py；后端自检用 python gui.py --selftest")
    sys.exit(0)


if __name__ == "__main__":
    main()
