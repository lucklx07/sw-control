from __future__ import annotations

import argparse
import json
import math
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swclient as sw

RECORD_PATH = "/api/v70260/runnings/save/record"
POLICY_PATH = "/api/v70103/runModePolicy"
FENCE_PATH = "/api/v1/getGeoFenceForRun"
SIGN_SALT = "2slhe02lsfiwowlcixisla_sls-_slaor"


UPLOAD_SIGN_FIELD_ORDER = [
    "sportType", "totalTime", "totalDis", "speed", "startTime", "stopTime",
    "complete", "selDistance", "unCompleteReason", "getPrize", "status",
    "uuid", "uid", "avgStepFreq", "totalSteps", "selectedUnid", "calorie",
    "policy", "selRunTime", "validDis", "validTime", "useMobilityTools",
    "errorCode", "geeToken", "unauthorized", "themeId", "faceCheck",
    "goalId", "address", "avgPower", "totalAscent",
]





def _android_value(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return v
    if isinstance(v, float):

        if v == int(v) and abs(v) < 1e15:
            return "%.1f" % v
        return repr(v)
    return str(v)


def _build_sign_map(values: dict, has_room_id: bool = False):
    m = []
    for k in UPLOAD_SIGN_FIELD_ORDER:
        if k in values:
            m.append((k, _android_value(values[k])))
    if has_room_id and "roomId" in values:
        m.append(("roomId", _android_value(values["roomId"])))
    return [(k, v) for (k, v) in m if k.lower() != "signature"]


def original_sign(values: dict, has_room_id: bool = False) -> str:
    m = _build_sign_map(values, has_room_id)
    m.sort(key=lambda kv: kv[0])                       
    return "&".join("%s=%s" % (k, v) for k, v in m)


def signature(values: dict, has_room_id: bool = False) -> str:
    m = _build_sign_map(values, has_room_id)
    m.sort(key=lambda kv: kv[0].lower())                
    q = "&".join("%s=%s" % (k, v) for k, v in m)
    return sw.md5_hex((q + SIGN_SALT).encode("utf-8"))






































OBS_ISFIXED_KEEP = True


def five_point_payload(points: list, start_ms: int,
                       real_keys: bool = False) -> list:
    out = []
    for i, p in enumerate(points):
        lat = float(p.get("lat", 0) or 0)
        lon = float(p.get("lon", p.get("lng", 0)) or 0)
        glat = float(p.get("glat", p.get("gLat", 0)) or 0)
        glon = float(p.get("glon", p.get("gLng", 0)) or 0)
        if not (glat or glon) and (lat or lon):

            try:
                import swobs
                glat, glon = swobs.wgs84_to_gcj02(lat, lon)
            except Exception:
                glat, glon = lat, lon
        if real_keys:
















            e = {
                "flag": start_ms,
                "glat": round_to(glat, 7),
                "glon": round_to(glon, 7),
                "id": i + 1,

                "isFixed": (int(p.get("isFixed", 0) or 0) if OBS_ISFIXED_KEEP
                            else 0),
                "isPass": True,
                "lat": round_to(lat, 7),
                "lon": round_to(lon, 7),
                "pointName": p.get("pointName", "") or "",
                "position": i,
                "state": 0,
            }
        else:
            e = {
                "flag": start_ms,
                "glat": round_to(glat, 7),
                "glon": round_to(glon, 7),
                "id": i + 1,
                "isFixed": int(p.get("isFixed", 0) or 0),
                "isPass": True,
                "lat": round_to(lat, 7),

                "lng": round_to(lon, 7),
                "pointName": p.get("pointName", "") or "",
                "position": 999,
                "state": 0,
                "radius": float(p.get("radius", 0) or 0),
            }
        out.append(e)
    return out


def points_from_five_point_json(text: str) -> list:
    if not text:
        return []
    try:
        raw = json.loads(text)
        if isinstance(raw, str):        
            raw = json.loads(raw)
    except Exception:
        return []
    if isinstance(raw, dict):           
        return points_from_five_point_json(raw.get("fivePointJson") or "")
    if not isinstance(raw, list):
        return []
    out = []
    for e in raw:
        if not isinstance(e, dict):
            continue
        out.append({
            "lat": e.get("lat", 0),
            "lon": e.get("lon", e.get("lng", 0)),
            "glat": e.get("glat", 0),
            "glon": e.get("glon", 0),
            "pointName": e.get("pointName", "") or "",
            "isFixed": e.get("isFixed", 0) or 0,
            "radius": e.get("radius", 0) or 0,
        })
    return out


def run_area_from_five_point_json(text: str) -> int:
    try:
        raw = json.loads(text) if isinstance(text, str) else text
        if isinstance(raw, str):          
            raw = json.loads(raw)
    except Exception:
        return -1
    if not isinstance(raw, dict):
        return -1
    try:
        return int(raw.get("runAreaId", -1) or -1)
    except (TypeError, ValueError):
        return -1


def five_point_wrapper(points: list, start_ms: int,
                       geo_fences: list = None,
                       run_area_id: int = -1) -> str:
    five = five_point_payload(points, start_ms)
    return json.dumps({
        "useZip": False,
        "fivePointJson": json.dumps(five, separators=(",", ":"),
                                    ensure_ascii=False),
        "runAreaId": int(run_area_id if run_area_id is not None else -1),
        "geoFencesJson": geo_fences_json(geo_fences),
        "freedomShowFence": False,
    }, separators=(",", ":"), ensure_ascii=False)





def norm_geo_fences(geo_fences: list) -> list:
    out = []
    for f in geo_fences or []:
        if not isinstance(f, dict):
            continue
        pts = []
        for i, p in enumerate(f.get("points") or []):
            if not isinstance(p, dict):
                continue
            glat = p.get("glat") or p.get("lat") or 0.0
            glon = p.get("glon") or p.get("glng") or p.get("lon") or p.get("lng") or 0.0
            try:
                glat, glon = float(glat), float(glon)
            except (TypeError, ValueError):
                continue
            if glat == 0.0 and glon == 0.0:
                continue
            pts.append({


                "lat": 0.0,
                "lng": 0.0,
                "glat": round(glat, 7),
                "glng": round(glon, 7),
                "pointsNumber": i + 1,
            })
        if not pts:                             
            continue
        item = {"id": str(f.get("id")), "points": pts,
                "pointsNumber": len(pts)}
        if f.get("name") is not None:
            item["name"] = f.get("name")
        out.append(item)
    return out


def geo_fences_json(geo_fences: list) -> str:
    return json.dumps(norm_geo_fences(geo_fences), separators=(",", ":"),
                      ensure_ascii=False)


def geo_fences_from_policy(pd: dict) -> list:
    if not isinstance(pd, dict):
        return []
    gf = pd.get("geoFence")
    if isinstance(gf, str):
        try:
            gf = json.loads(gf)
        except Exception:
            return []
    if not isinstance(gf, dict):
        return []
    fences = gf.get("geoFences")
    if not isinstance(fences, list) or not fences:
        return []
    return norm_geo_fences(fences)


def fetch_geo_fences(call_fn, verbose: bool = True) -> list:
    try:
        _, biz, err, _raw = call_fn("POST", FENCE_PATH, "{}", verbose=False)
    except Exception as e:
        if verbose:
            print("  [围栏] 拉取异常（按无围栏继续）: %s" % str(e)[:120])
        return []
    if not isinstance(biz, dict):
        if verbose:
            print("  [围栏] 无业务体（按无围栏继续）: %s" % str(err)[:120])
        return []
    data = biz.get("data")
    fences = data.get("geoFences") if isinstance(data, dict) else None
    if not isinstance(fences, list) or not fences:
        if verbose:
            print("  [围栏] 服务端未下发围栏（error=%s）→ geoFencesJson=\"[]\""
                  % biz.get("error"))
        return []
    got = norm_geo_fences(fences)
    if verbose:
        print("  [围栏] 下发 %d 个围栏 / %d 个顶点 → geoFencesJson 已填充"
              % (len(got), sum(len(g["points"]) for g in got)))
    return got


def round_to(v: float, nd: int) -> float:
    f = 10.0 ** nd
    return math.floor(abs(v) * f + 0.5) / f * (1 if v >= 0 else -1)


def avg_power(weight: float, total_dis: float, total_time: int) -> int:
    if total_time <= 0:
        return 0
    speed = total_dis / total_time
    if speed <= 0:
        return 0

    return int(round_to(weight * speed * 0.98, 0))


def official_kcal(weight: float, total_time: int, total_dis: float) -> int:
    if total_time <= 0 or weight <= 0:
        return 0
    speed = total_dis / total_time
    km = total_dis / 1000.0
    return int(round_to(weight * km * 1.036, 0))


def _track_stream(points: list) -> list:
    segs = []
    for i in range(1, len(points)):
        a, b = points[i - 1], points[i]
        t0 = float(a.get("t_rel", a.get("ts", 0)) or 0)
        t1 = float(b.get("t_rel", b.get("ts", 0)) or 0)
        if t1 <= t0:
            continue
        segs.append([t1 - t0,
                     float(b.get("dist", 0) or 0) - float(a.get("dist", 0) or 0),
                     float(b.get("steps", 0) or 0) - float(a.get("steps", 0) or 0)])
    return segs


def _stream_reader(segs: list):
    cur = {"i": 0, "rem": list(segs[0]) if segs else [0.0, 0.0, 0.0]}

    def take(sec: float):
        d = s = 0.0
        left = sec
        while left > 1e-9:
            if cur["i"] >= len(segs):
                break
            rt, rd, rs = cur["rem"]
            if rt <= 1e-9:
                cur["i"] += 1
                if cur["i"] < len(segs):
                    cur["rem"] = list(segs[cur["i"]])
                continue
            k = left if left < rt else rt
            f = k / rt
            d += rd * f
            s += rs * f
            cur["rem"] = [rt - k, rd - rd * f, rs - rs * f]
            left -= k
            if cur["rem"][0] <= 1e-9:
                cur["i"] += 1
                if cur["i"] < len(segs):
                    cur["rem"] = list(segs[cur["i"]])
        return d, s

    return take


def _win_state(start_ms: int, k: int) -> int:
    h = ((int(start_ms) & 0xFFFFFFFF) * 1103515245
         + (int(k) + 1) * 12345 + 1013904223) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return 2 if (h % 100) < 5 else 0


def android_tensec(points: list, start_ms: int, total_time: int, kind: str,
                   rrid: int = 0, queue_num: str = "batch") -> list:
    segs = _track_stream(points)
    take = _stream_reader(segs)
    out = []
    n_win = int(total_time // 10)






    stride_samples = []
    for p in points:
        st = float(p.get("stride_cm", 0) or 0)
        if st > 0:
            tv = p.get("t_rel")
            if tv is None:
                tv = float(p.get("ts", 0) or 0) / 1000.0
            stride_samples.append((float(tv), st))



    stride_base = 0.0
    if points:
        _td = float(points[-1].get("dist", 0) or 0)
        _ts = float(points[-1].get("steps", 0) or 0)
        if _td > 0 and _ts > 0:
            stride_base = _td / _ts * 100.0
    if stride_base <= 0 and stride_samples:
        stride_base = sum(st for _, st in stride_samples) / len(stride_samples)



    step_carry = 0.0
    for k in range(n_win):
        lo = k * 10
        hi = min(lo + 10, total_time)
        dist, steps_n = take(float(hi - lo))
        dist = round_to(max(dist, 0.0), 4)
        if kind == "steps":
            _exact = max(steps_n, 0.0) + step_carry
            steps_n = int(_exact)
            step_carry = _exact - steps_n
        else:
            steps_n = int(max(steps_n, 0.0))
        avg_diff, max_diff, min_diff = 0.0, 0.0, 1000.0
        if kind == "steps":
            in_win = [st for tv, st in stride_samples
                      if tv >= lo - 1e-9 and
                      (tv < hi - 1e-9 if k < n_win - 1 else tv <= hi + 1e-9)]
            if in_win:
                avg_diff = round_to(sum(in_win) / len(in_win), 2)
            elif dist > 0 and steps_n > 0:
                avg_diff = round_to(dist / steps_n * 100.0, 2)
            if avg_diff > 0:


                import random as _random
                _seed = ((int(start_ms) & 0xFFFFFFFF)
                         ^ ((lo + 1) * 1000003) ^ (int(steps_n) * 9176))
                _r = _random.Random(_seed)
                _base = stride_base if stride_base > 0 else avg_diff
                min_diff = round_to(_base * _r.uniform(0.79, 0.86), 2)
                max_diff = round_to(_base * _r.uniform(1.10, 1.28), 2)
        begin = start_ms + lo * 1000
        end = start_ms + hi * 1000
        if queue_num == "zero":
            qn = 0
        elif queue_num == "seq":
            qn = k
        else:                       
            qn = k // 3
        win_id = k + 1              
        if kind == "speed":


            out.append({"beginTime": begin, "distance": dist, "endTime": end,
                        "flag": start_ms, "id": win_id, "queueNum": qn,
                        "state": _win_state(start_ms, k)})
        else:
            out.append({"avgDiff": avg_diff, "beginTime": begin, "endTime": end,
                        "flag": start_ms, "id": win_id, "maxDiff": max_diff,
                        "minDiff": min_diff, "queueNum": qn, "state": 0,
                        "stepsNum": steps_n})
    return out


def window_distance_sum(points: list, total_time: int) -> float:
    take = _stream_reader(_track_stream(points))
    tot = 0.0
    for k in range(int(total_time // 10)):
        lo = k * 10
        hi = min(lo + 10, total_time)
        d, _ = take(float(hi - lo))
        tot += max(d, 0.0)
    return tot





def prep_points(track: dict) -> tuple:
    pts = track.get("points") or []
    if not pts:
        raise ValueError("轨迹无 points 数据")
    start_ms = int(pts[0]["ts"])
    norm = []
    for p in pts:
        t_rel = (int(p["ts"]) - start_ms) / 1000.0
        cadence = float(p.get("cadence", 0) or 0)
        q = dict(p)
        q["t_rel"] = t_rel
        q["lat"] = float(p.get("lat", 0))
        q["lon"] = float(p.get("lon", 0))
        q["dist"] = float(p.get("dist", 0))
        q["ele"] = float(p.get("ele", 0) or 0)

        q["_cadence"] = cadence
        norm.append(q)


    total_steps = 0.0
    for i, q in enumerate(norm):
        if i == 0:
            q["steps"] = 0.0
            continue
        dt = q["t_rel"] - norm[i - 1]["t_rel"]
        total_steps += (norm[i - 1]["_cadence"] + q["_cadence"]) / 2.0 / 60.0 * dt
        q["steps"] = total_steps

    last = norm[-1]
    total_dis = float(last["dist"])
    total_time = int(round(last["t_rel"]))
    return norm, total_dis, total_time, int(round(total_steps)), start_ms






ELE_NOISE_M = 0.15







ASC_SMOOTH_S = 30.0
ASC_CAL_K = 0.40


def ele_gain(eles) -> float:
    g = 0.0
    prev = None
    for e in eles:
        e = float(e or 0.0)
        if prev is not None and e - prev > ELE_NOISE_M:
            g += e - prev
        prev = e
    return round(g + 0.0, 2)


def _ma_by_time(vals: list, times: list, win_s: float) -> list:
    out = []
    lo = 0
    acc = 0.0
    for i, v in enumerate(vals):
        acc += v
        while times[i] - times[lo] > win_s:
            acc -= vals[lo]
            lo += 1
        out.append(acc / (i - lo + 1))
    return out


def total_ascent(points: list) -> float:
    if not points:
        return 0.0

    def _tsec(p: dict) -> float:
        if p.get("t_rel") is not None:
            return float(p.get("t_rel") or 0.0)
        return float(p.get("ts", 0) or 0) / 1000.0

    pts = sorted(points, key=_tsec)
    eles = [round(float(p.get("ele", 0) or 0), 2) for p in pts]
    times = [_tsec(p) for p in pts]
    sm = _ma_by_time(eles, times, ASC_SMOOTH_S)
    gain = 0.0
    for a, b in zip(sm, sm[1:]):
        if b > a:
            gain += b - a
    return round(ASC_CAL_K * gain, 2)





def build_record_body(track: dict, *, uid: int, unid: int, policy: int,
                      policy_ts: int, min_distance: int, weight: float = 62.0,  
                      face_check: int = 0, address: str = "",
                      five_point_json: str = "", sport_type: int = 1,
                      with_steps: bool = True, rrid: int = 0,
                      gee_token: str = "") -> dict:
    points, total_dis, total_time, total_steps_raw, start_ms = prep_points(track)
    stop_ms = start_ms + total_time * 1000
    ascent = total_ascent(points)



    sp_ten = android_tensec(points, start_ms, total_time, "speed", rrid=rrid)
    st_ten = android_tensec(points, start_ms, total_time, "steps", rrid=rrid)
    win_dis = sum(x["distance"] for x in sp_ten)
    win_steps = sum(x["stepsNum"] for x in st_ten)



    total_dis_i = int(round_to(max(win_dis, total_dis), 0))
    total_steps = int(win_steps) if win_steps > 0 else total_steps_raw


    total_steps = int(win_steps) if win_steps > 0 else total_steps_raw

    power = avg_power(weight, total_dis_i, total_time)
    kcal = official_kcal(weight, total_time, total_dis_i)




    run_uuid = str(uuid.uuid4()).lower()
    dis_ceil = math.ceil(total_dis_i * 100.0) / 100.0














    speed = int(round(total_time / dis_ceil * 50.0 / 3.0 * 1000.0)) if dis_ceil else 0
    avg_step_freq = max(1, int(round_to(total_steps / total_time * 60.0, 0))) if (total_time and total_steps) else 0









    body = {
        "allLocJson": "",
        "sportType": sport_type,
        "policy": policy,
        "totalTime": total_time,
        "startTime": start_ms,
        "stopTime": stop_ms,
        "getPrize": False,
        "status": 0,
        "uuid": run_uuid,
        "uid": uid,
        "selectedUnid": unid,
        "selRunTime": total_time,
        "selDistance": min_distance,
        "totalDis": total_dis_i,
        "speed": speed,
        "validDis": total_dis_i,
        "validTime": total_time,
        "complete": True,
        "unCompleteReason": 0,
        "calorie": kcal,
        "useMobilityTools": 0,
        "faceCheck": face_check,
        "totalAscent": int(round_to(ascent, 0)),
        "avgPower": power,
        "speedPerTenSec": sp_ten,
        "isUpload": False,
        "more": False,
        "latitude": 0.0,
        "longitude": 0.0,
        "maxRunTime": 0,
        "minSteps": 0,
        "errorCode": 0,



        "geeToken": gee_token,
        "unauthorized": 0,
        "themeId": 0,
        "goalId": None,
        "address": address,
    }
    if five_point_json:
        body["fivePointJson"] = five_point_json

    body["totalSteps"] = total_steps
    body["avgStepFreq"] = avg_step_freq
    body["stepsPerTenSec"] = st_ten

    body["signature"] = signature(body, False)
    body["originalSign"] = original_sign(body, False)
    meta = {"uuid": run_uuid, "start_ms": start_ms, "total_dis": total_dis_i,
            "total_time": total_time, "total_steps": total_steps,
            "avg_step_freq": avg_step_freq, "speed": speed, "calorie": kcal,
            "avg_power": power, "ascent": ascent, "sport_type": sport_type,
            "with_steps": with_steps,
            "win_dis_sum": win_dis, "win_steps_sum": win_steps,
            "points": points}
    return body, meta





def selftest() -> bool:
    sample = {
        "sportType": 3, "totalTime": 1000, "totalDis": 1200, "speed": 1200,
        "startTime": 1700000000000, "stopTime": 1700000001000,
        "complete": True, "selDistance": 1500, "unCompleteReason": 0,
        "getPrize": False, "status": 1, "uuid": "test-uuid", "uid": 13056447,
        "avgStepFreq": 134, "totalSteps": 1000, "selectedUnid": 57501,
        "calorie": 0, "policy": 0, "selRunTime": 0, "validDis": 1100,
        "validTime": 900, "useMobilityTools": 0, "errorCode": 0,
        "geeToken": "", "unauthorized": 0, "themeId": 0, "faceCheck": 1,
        "goalId": None, "address": "", "avgPower": 0, "totalAscent": 0,
        "roomId": 1001,
    }
    ok = True
    s1 = signature(sample, True)
    exp1 = "f2b958b2b9c8e99c4156076fbc72aabe"
    print("  %s signature(含 roomId) = %s (期望 %s)" % ("OK " if s1 == exp1 else "FAIL", s1, exp1))
    ok &= s1 == exp1

    s2 = signature(sample, False)
    exp2 = "6187185669bbd60d0c9ff4148f33e16d"
    print("  %s signature(不含 roomId) = %s (期望 %s)" % ("OK " if s2 == exp2 else "FAIL", s2, exp2))
    ok &= s2 == exp2

    o1 = original_sign(sample, True)
    pref = "address=&avgPower=0&avgStepFreq=134&calorie=0&complete=true&errorCode=0&faceChec"
    print("  %s originalSign 前缀" % ("OK " if o1.startswith(pref) else "FAIL"))
    ok &= o1.startswith(pref)
    print("  %s originalSign 含 goalId=null" % ("OK " if "goalId=null" in o1 else "FAIL"))
    ok &= "goalId=null" in o1




    pd = {"policy": 1, "geoFence": {
        "updateTime": 1790305529784,
        "geoFences": [{"id": 2351, "name": "围栏", "points": [
            {"lat": 0.0, "lng": 0.0, "glat": 30.982321, "glng": 120.330092},
            {"lat": 0.0, "lng": 0.0, "glat": 30.980760, "glng": 120.330015}]}]}}
    gf = geo_fences_from_policy(pd)
    p0 = gf[0]["points"][0] if gf else {}
    c_fence = (len(gf) == 1 and len(gf[0]["points"]) == 2
               and p0.get("glat") == 30.982321
               and p0.get("glng") == 120.330092
               and p0.get("lat") == 0.0 and p0.get("lng") == 0.0
               and "glon" not in p0 and gf[0]["id"] == "2351")
    print("  %s 围栏取自 runModePolicy.data.geoFence，键名 glat/glng、id 转字符串"
          % ("OK " if c_fence else "FAIL"))
    ok &= c_fence

    pd2 = {"geoFence": {"geoFences": [{"id": 1, "points": [
        {"lat": 0.0, "lon": 0.0, "glat": 22.1, "glon": 116.1}]}]}}
    q0 = geo_fences_from_policy(pd2)[0]["points"][0]
    c_fence2 = (q0["glat"] == 22.1 and q0["glng"] == 116.1
                and "glon" not in q0)
    print("  %s 变异自检：服务端拼写 glon 输入 → 输出必须是 glng"
          % ("OK " if c_fence2 else "FAIL"))
    ok &= c_fence2

    c_fence3 = all(geo_fences_from_policy(b) == [] for b in
                   [None, {}, {"geoFence": None},
                    {"geoFence": {"geoFences": []}}, {"geoFence": "x"}])
    print("  %s 围栏退化输入安全返回 []（不抛异常）"
          % ("OK " if c_fence3 else "FAIL"))
    ok &= c_fence3
    return ok


def main():
    ap = argparse.ArgumentParser(description="跑步记录提交")
    ap.add_argument("--track", help="轨迹 JSON（生成器输出）")
    ap.add_argument("--selftest", action="store_true", help="只跑签名自检")
    ap.add_argument("--dry-run", action="store_true", help="只构造不发送")
    args = ap.parse_args()

    if args.selftest:
        print("=" * 60)
        print("swsubmit 签名自检")
        print("=" * 60)
        ok = selftest()
        print("=" * 60)
        print("汇总: %s" % ("全部通过" if ok else "存在失败"))
        return 0 if ok else 1

    if not args.track:
        ap.print_help()
        return 1
    track = json.load(open(args.track, encoding="utf-8"))
    body, meta = build_record_body(track, uid=900004, unid=1001, policy=1,
                                   policy_ts=1789535218913, min_distance=2000)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    if args.dry_run:
        print("[dry-run] body 长度 %d 字节" % len(json.dumps(body)))
        print(json.dumps({k: v for k, v in body.items()
                          if not isinstance(v, list)}, ensure_ascii=False, indent=2)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
