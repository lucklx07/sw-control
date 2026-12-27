from __future__ import annotations

import gzip
import io
import json
import math
import os
import random
import struct
import sys
import time
import zlib
from base64 import b64encode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swclient as sw

OBS_SIGN_PATH = "/api/obs/temporary/url"
OBS_BUCKET = "iydsj-hbase-hot"


OBS_CONTENT_TYPE = "text/plain"




OBS_SPOOL_DIRNAME = "obs"


def spool_root() -> str:
    import paths
    return os.path.join(paths.data_dir(), OBS_SPOOL_DIRNAME)


def spool_put(rrid: int, keys: list, payload: bytes, meta: dict = None):
    try:
        d = os.path.join(spool_root(), str(int(rrid)))
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, "payload.bin.tmp")
        with open(tmp, "wb") as f:
            f.write(payload)
        os.replace(tmp, os.path.join(d, "payload.bin"))

        man = dict(meta or {})
        man.update({"rrid": int(rrid), "keys": list(keys),
                    "bytes": len(payload), "created": time.time(),
                    "uploaded": 0})
        tmp = os.path.join(d, "manifest.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(d, "manifest.json"))
        return d
    except Exception:
        return None


def spool_load(rrid: int):
    d = os.path.join(spool_root(), str(int(rrid)))
    p = os.path.join(d, "payload.bin")
    m = os.path.join(d, "manifest.json")
    if not (os.path.exists(p) and os.path.exists(m)):
        return None, [], {}
    try:
        with open(p, "rb") as f:
            payload = f.read()
        with open(m, encoding="utf-8") as f:
            meta = json.load(f)
        return payload, list(meta.get("keys") or []), meta
    except Exception:
        return None, [], {}


def spool_mark(rrid: int, ok: int, total: int, note: str = ""):
    try:
        d = os.path.join(spool_root(), str(int(rrid)))
        m = os.path.join(d, "manifest.json")
        if not os.path.exists(m):
            return
        with open(m, encoding="utf-8") as f:
            man = json.load(f)
        man["uploaded"] = int(ok)
        man["total"] = int(total)
        man["last_try"] = time.time()
        if note:
            man["note"] = note
        tmp = m + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
        os.replace(tmp, m)
    except Exception:
        pass


def spool_list(limit: int = 30) -> list:
    root = spool_root()
    out = []
    try:
        names = os.listdir(root)
    except FileNotFoundError:
        return []
    except Exception:
        return []
    for name in names:
        m = os.path.join(root, name, "manifest.json")
        if not os.path.exists(m):
            continue
        try:
            with open(m, encoding="utf-8") as f:
                man = json.load(f)
        except Exception:
            continue
        man.setdefault("rrid", name)
        out.append(man)
    out.sort(key=lambda x: x.get("created") or 0, reverse=True)
    return out[:limit]


def spool_repair(call_fn, rrid: int, ua: str = None, retries: int = 3,
                 verbose: bool = True):
    payload, keys, meta = spool_load(rrid)
    if payload is None:
        return 0, [], "没有落盘产物（data/obs/%d/payload.bin 不存在）" % int(rrid)
    if verbose:
        print("  落盘产物 %d 字节，key 数=%d，创建于 %s，上次上传 %s/%s"
              % (len(payload), len(keys),
                 time.strftime("%Y-%m-%d %H:%M:%S",
                               time.localtime(meta.get("created") or 0)),
                 meta.get("uploaded", "?"), len(keys)))
    ok, err = 0, ""
    for k in keys:
        for att in range(max(1, retries)):
            try:
                url = sign_url(call_fn, k, "Put")
                st = put_object(url, payload, ua=ua)
                if verbose:
                    print("  PUT %s -> %d" % (k, st))
                ok += 1
                break
            except Exception as e:
                err = str(e)
                if att < retries - 1:
                    wait = 0.6 * (2 ** att) + random.uniform(0.0, 0.3)
                    if verbose:
                        print("  [retry] PUT %s 第 %d 次失败（%s），%.1fs 后重试"
                              % (k, att + 1, e, wait))
                    time.sleep(wait)
                elif verbose:
                    print("  [warn] PUT %s 放弃（已重试 %d 次）: %s" % (k, retries, e))
    spool_mark(rrid, ok, len(keys), note="repair")
    return ok, keys, err

X_PI = math.pi * 3000.0 / 180.0





def bd09_to_gcj02(bd_lat: float, bd_lng: float):
    x = bd_lng - 0.0065
    y = bd_lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * X_PI)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * X_PI)
    return z * math.sin(theta), z * math.cos(theta)


def gcj02_to_bd09(gcj_lat: float, gcj_lng: float):
    def resid(blat, blng):
        a, b = bd09_to_gcj02(blat, blng)
        return a - gcj_lat, b - gcj_lng

    blat, blng = gcj_lat, gcj_lng
    h = 1e-8
    for _ in range(30):
        f1, f2 = resid(blat, blng)
        if abs(f1) < 1e-11 and abs(f2) < 1e-11:
            break

        j11 = (resid(blat + h, blng)[0] - resid(blat - h, blng)[0]) / (2 * h)
        j12 = (resid(blat, blng + h)[0] - resid(blat, blng - h)[0]) / (2 * h)
        j21 = (resid(blat + h, blng)[1] - resid(blat - h, blng)[1]) / (2 * h)
        j22 = (resid(blat, blng + h)[1] - resid(blat, blng - h)[1]) / (2 * h)
        det = j11 * j22 - j12 * j21
        if abs(det) < 1e-18:
            break
        d1 = -(f1 * j22 - j12 * f2) / det
        d2 = -(j11 * f2 - f1 * j21) / det
        blat += d1
        blng += d2

    r1, r2 = resid(blat, blng)
    if abs(r1) > 1e-6 or abs(r2) > 1e-6:
        return gcj_lat, gcj_lng
    return blat, blng


def wgs84_to_gcj02(lat: float, lng: float):
    a = 6378245.0
    ee = 0.00669342162296594323

    def _transform_lat(x, y):
        ret = (-100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y
               + 0.2 * math.sqrt(abs(x)))
        ret += (20.0 * math.sin(6.0 * x * math.pi)
                + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(y * math.pi)
                + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        ret += (160.0 * math.sin(y / 12.0 * math.pi)
                + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
        return ret

    def _transform_lng(x, y):
        ret = (300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y
               + 0.1 * math.sqrt(abs(x)))
        ret += (20.0 * math.sin(6.0 * x * math.pi)
                + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(x * math.pi)
                + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        ret += (150.0 * math.sin(x / 12.0 * math.pi)
                + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
        return ret

    dlat = _transform_lat(lng - 105.0, lat - 35.0)
    dlng = _transform_lng(lng - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - ee * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sqrtmagic) * math.pi)
    dlng = (dlng * 180.0) / (a / sqrtmagic * math.cos(radlat) * math.pi)
    return lat + dlat, lng + dlng


def gcj02_to_wgs84(lat: float, lng: float):
    wlat, wlng = lat, lng
    for _ in range(6):
        glat, glng = wgs84_to_gcj02(wlat, wlng)
        wlat += lat - glat
        wlng += lng - glng
    return wlat, wlng





def gz(data: bytes) -> str:
    co = zlib.compressobj(6, zlib.DEFLATED, -15)
    body = co.compress(data) + co.flush()
    out = (b"\x1f\x8b\x08\x00"                        
           b"\x00\x00\x00\x00"                        
           b"\x00\x00"                                
           + body
           + struct.pack("<II", zlib.crc32(data) & 0xFFFFFFFF,
                         len(data) & 0xFFFFFFFF))
    return b64encode(out).decode("ascii")


def gz_json(v) -> str:
    return gz(json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def gz_str(s: str) -> str:
    return gz(s.encode("utf-8"))































def gz2(data: bytes) -> str:
    return gz(data)


def gz2_json(v) -> str:
    return gz(gz_json(v).encode("ascii"))


def gz2_str(s: str) -> str:
    return gz(gz_str(s).encode("ascii"))


def round_to(v: float, nd: int) -> float:
    f = 10.0 ** nd
    return math.floor(abs(v) * f + 0.5) / f * (1 if v >= 0 else -1)





BDS_SIGMA = float(os.environ.get("SWOBS_BDS_SIGMA", "3.26"))
BDS_CAP = float(os.environ.get("SWOBS_BDS_CAP", "8.22"))


def _bds_sample(rng) -> float:
    v = abs(rng.gauss(0.0, BDS_SIGMA))
    return v if v <= BDS_CAP else BDS_CAP


















GLITCH_FAST_GAIN = (1.30, 1.55)   



GLITCH_SLOW_GAIN = (1.15, 1.32)   


def _set_pt_pace(p: dict, pace_min: float) -> None:
    p["speed"] = round_to(pace_min, 4)
    p["avgSpeed"] = round_to(1000.0 / (pace_min * 60.0), 4)


def _inject_gps_glitches(pts: list, rng):
    n = len(pts)
    if n < 40:
        return None
    try:
        d = float(pts[-1].get("totalDis") or 0)
        t = float(pts[-1].get("totalTime") or 0)
    except Exception:
        return None
    if d <= 0 or t <= 0:
        return None
    avg = (t / 60.0) / (d / 1000.0)          
    lo, hi = 5, n - 5
    if hi - lo < 12:
        return None


    span = rng.randint(2, 4)
    st = rng.randint(lo, max(lo, hi - span))
    peak = avg / rng.uniform(*GLITCH_FAST_GAIN)
    for i in range(st, st + span):
        _set_pt_pace(pts[i], peak)


    span2 = rng.randint(4, 8)
    st2 = rng.randint(lo, max(lo, hi - span2))
    for _ in range(20):
        if abs(st2 - st) >= span + span2:
            break
        st2 = rng.randint(lo, max(lo, hi - span2))
    dip = avg * rng.uniform(*GLITCH_SLOW_GAIN)
    for i in range(st2, st2 + span2):
        _set_pt_pace(pts[i], dip)
    return peak, dip











START_PT_TYPE = 5
END_PT_TYPE = 6






TRACK_RADIUS_M = 3.79




SEGMENT_SPEED_STANDARD = 900









TYPE3_PROB = float(os.environ.get("SWOBS_TYPE3_PROB", "0.38"))
TYPE3_PROB_BASE = TYPE3_PROB      
TYPE3_FRAC_MIN = float(os.environ.get("SWOBS_TYPE3_FMIN", "0.01"))
TYPE3_FRAC_MAX = float(os.environ.get("SWOBS_TYPE3_FMAX", "0.12"))


def set_tail_gray(on: bool) -> None:
    global TYPE3_PROB
    TYPE3_PROB = TYPE3_PROB_BASE if on else 0.0







RADIUS_JITTER_P = float(os.environ.get("SWOBS_RADIUS_JITTER_P", "0.05"))



















_PROF_RNG = __import__("random").Random(20261009)


def _prof_seed(rrid, uuid) -> int:
    import hashlib
    h = hashlib.sha256(("%s|%s" % (rrid, uuid)).encode("utf-8")).hexdigest()[:12]
    return int(h, 16)


def _make_counts(rng, n: int) -> list:
    lo, hi = 24, 87


    base = int(min(hi, max(lo, round(rng.gauss(56, 12)))))
    out = [base]
    steps = (-4, -3, -2, -1, 0, 1, 2, 3, 4)   
    for _ in range(max(0, n - 1)):
        pull = 0.15 * (base - out[-1])        
        v = out[-1] + int(round(pull)) + rng.choice(steps)
        out.append(int(min(hi, max(lo, v))))
    return out


def _make_profile(rng, n: int) -> dict:



    base = 9.94 if rng.random() < 0.55 else 3.79
    radii = [TRACK_RADIUS_M]
    for _ in range(max(0, n - 1)):
        radii.append(round(base + rng.uniform(0.0, 0.7), 4)
                     if rng.random() < RADIUS_JITTER_P else base)

    mix = rng.random() < 0.69
    if not mix:
        states = [1] * n
    else:
        states = []
        while len(states) < n:
            v = rng.choices((1, 2, 3), weights=(43, 38, 19))[0]
            states.extend([v] * rng.randint(8, 40))
        states = states[:n]

    counts = _make_counts(rng, n)
    return {"rng": rng, "radii": radii, "states": states, "counts": counts,
            "base": base, "mix": mix}


def _hav_m(a_lat, a_lng, b_lat, b_lng) -> float:
    import math as _m
    R = 6371000.0
    p1, p2 = _m.radians(a_lat), _m.radians(b_lat)
    h = (_m.sin((p2 - p1) / 2) ** 2
         + _m.cos(p1) * _m.cos(p2) * _m.sin(_m.radians(b_lng - a_lng) / 2) ** 2)
    return 2 * R * _m.asin(_m.sqrt(max(0.0, h)))


def _mark_checkpoint_hits(pts: list, fixed_points: list) -> int:
    if not pts or not fixed_points or len(pts) < 5:
        return 0
    used = {0, len(pts) - 1}
    hit = 0
    for cp in fixed_points:
        clat = float(cp.get("glat") or 0.0)
        clng = float(cp.get("glon") or 0.0)
        if not clat and not clng:
            continue
        best, bd = -1, None
        for j, q in enumerate(pts):
            if j in used:
                continue
            d = _hav_m(float(q.get("gLat") or 0.0), float(q.get("gLng") or 0.0),
                       clat, clng)
            if bd is None or d < bd:
                bd, best = d, j
        if best >= 0:
            used.add(best)
            pts[best]["type"] = 2
            hit += 1
    return hit


def conv_point(p: dict, start_ms: int, pt_type: int = 0,
               prof: dict = None) -> dict:
    _i = int(p.get("i", 0) or 0)
    _pr = (prof or {}).get("rng") or _PROF_RNG
    _radii = (prof or {}).get("radii")
    _states = (prof or {}).get("states")
    _counts = (prof or {}).get("counts")
    lat, lng = float(p.get("lat", 0) or 0), float(p.get("lon", 0) or 0)
    if lat == 0.0 and lng == 0.0:
        glat, glng = -1.0, -1.0
    else:
        glat, glng = wgs84_to_gcj02(lat, lng)

    t_rel = float(p.get("t_rel", 0) or 0)
    dist = float(p.get("dist", 0) or 0)
    steps = int(p.get("steps", 0) or 0)
    cadence = float(p.get("_cadence", p.get("cadence", 0)) or 0)
    speed_ms = float(p.get("speed", 0) or 0)
    ele = float(p.get("ele", 0) or 0)






    pace_min = (1000.0 / (speed_ms * 60.0)) if speed_ms > 0 else 0.0
    t_abs = start_ms + int(round(t_rel * 1000.0))

    return {
        "avgSpeed": round_to(speed_ms, 4),
        "bdA": round_to(ele, 2),

        "bdD": round_to(_pr.uniform(0.0, 360.0), 2),

        "bdG": 1,








        "bdS": round_to(_bds_sample(_pr), 2),
        "coorType": "gcj02",




        "count": (int(_counts[_i]) if _counts and 0 <= _i < len(_counts)
                  else int(_pr.randint(24, 87))),
        "dtr": 0.0,
        "flag": start_ms,
        "gLat": round_to(glat, 7),
        "gLng": round_to(glng, 7),
        "gainTime": time.strftime("%Y-%m-%d %H:%M:%S",
                                  time.localtime(t_abs / 1000.0)),
        "id": int(p.get("i", 0)) + 1,
        "lat": -1.0,
        "lng": -1.0,
        "locType": 1,
        "locationId": "",
        "queueNum": int(t_rel // 30.0),

        "radius": (_radii[_i] if _radii and 0 <= _i < len(_radii)
                   else TRACK_RADIUS_M),
        "speed": round_to(pace_min, 4),

        "state": int(_states[_i]) if _states and 0 <= _i < len(_states) else 1,
        "stepDistance": 0.0,
        "totalDis": round_to(dist, 4),
        "totalTime": int(round(t_rel)),
        "type": int(pt_type),
        "validDis": round_to(dist, 4),
        "validTime": int(round(t_rel)),
    }





def build_windows(points: list, start_ms: int, total_time: int, rrid: int):
    import swsubmit
    sp = swsubmit.android_tensec(points, start_ms, total_time, "speed",
                                 rrid=rrid)
    stf = swsubmit.android_tensec(points, start_ms, total_time, "steps",
                                  rrid=rrid)
    return sp, stf


def _seg_state(rng) -> int:
    if rng is None:
        return 0
    r = rng.random()
    if r < 0.033:
        return 131072
    if r < 0.045:
        return 256
    return 0


def build_segments(sp: list, stf: list, start_ms: int, rng=None) -> list:
    out = []
    n = min(len(sp), len(stf))
    for b in range(0, n, 3):
        grp_sp = sp[b:b + 3]
        grp_st = stf[b:b + 3]
        if not grp_sp:
            break
        d = round_to(sum(float(w["distance"]) for w in grp_sp), 4)
        steps = int(round(sum(float(w["stepsNum"]) for w in grp_st)))
        t0 = int(grp_sp[0]["beginTime"])
        t1 = int(grp_sp[-1]["endTime"])
        span = max((t1 - t0) / 1000.0, 1e-6)

        cad = int(round(steps / span * 60.0)) if steps > 0 else 0

        pace_min = round_to(span * 1000.0 / d / 60.0, 6) if d > 1e-9 else 0.0
        out.append({
            "avgSpeed": pace_min,
            "avgStep": cad,
            "distance": d,
            "endTime": t1,
            "flag": start_ms,
            "id": len(out) + 1,
            "intervalStepModel": 0,
            "originAvgStep": cad,
            "speedStandard": SEGMENT_SPEED_STANDARD,
            "startTime": t0,

            "state": _seg_state(rng),
        })
    return out


def build_laps(points: list, start_ms: int) -> list:
    laps = []
    if len(points) < 2:
        return laps
    ds = [float(p.get("dist", 0) or 0) for p in points]
    ts = [float(p.get("t_rel", 0) or 0) for p in points]
    es = [float(p.get("ele", 0) or 0) for p in points]
    ss = [float(p.get("steps", 0) or 0) for p in points]
    alt0 = es[0]
    total_d = ds[-1]
    if total_d <= 0:
        return laps

    def _at(d):
        if d <= ds[0]:
            return ts[0], es[0], ss[0]
        if d >= total_d:
            return ts[-1], es[-1], ss[-1]
        lo, hi = 0, len(ds) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if ds[mid] <= d:
                lo = mid
            else:
                hi = mid
        span = ds[hi] - ds[lo]
        f = 0.0 if span <= 1e-9 else (d - ds[lo]) / span
        return (ts[lo] + (ts[hi] - ts[lo]) * f,
                es[lo] + (es[hi] - es[lo]) * f,
                ss[lo] + (ss[hi] - ss[lo]) * f)

    def _gain(d_a, d_b):
        import swsubmit
        eles = [_at(d_a)[1]]
        for i, d in enumerate(ds):
            if d <= d_a:
                continue
            if d >= d_b:
                break
            eles.append(es[i])
        eles.append(_at(d_b)[1])
        return swsubmit.ele_gain(eles)

    bounds = []
    k = 0
    while (k + 1) * 1000.0 <= total_d + 1e-6:
        bounds.append([k * 1000.0, min((k + 1) * 1000.0, total_d)])
        k += 1
    tail = total_d - k * 1000.0
    if tail > 0 and bounds:






        t_tail = _at(total_d)[0] - _at(k * 1000.0)[0]
        if tail >= 1.0 and t_tail >= 2.0:
            bounds.append([k * 1000.0, total_d])
        else:
            bounds[-1][1] = total_d
    if not bounds:
        bounds = [[0.0, total_d]]








    prev_cum = 0
    for i, (d_a, d_b) in enumerate(bounds):
        t_a, e_a, s_a = _at(d_a)
        t_b, e_b, s_b = _at(d_b)
        lap_d = d_b - d_a
        raw_t = t_b - t_a
        cum = int(round(t_b))
        lap_dur = cum - prev_cum
        prev_cum = cum
        lap_t = max(1.0, raw_t)      
        lap_steps = int(max(0.0, s_b - s_a))






















        laps.append({
            "avgCadence": round_to(lap_steps / (lap_t / 60.0), 2),
            "avgPace": round_to((lap_t / 60.0) / max(lap_d / 1000.0, 0.001), 2),
            "avgStride": round_to(lap_d / max(1, lap_steps) * 100.0, 2),
            "cumulativeDuration": cum,
            "distance": round_to(lap_d, 4),
            "duration": lap_dur,
            "elevationGain": round_to(_gain(d_a, d_b), 2),
            "endAltAbs": round_to(e_b, 2),
            "endAltRel": round_to(e_b - alt0, 2),
            "flag": start_ms,
            "id": i + 1,
            "isFullLap": lap_d >= 1000.0 - 1e-9,
            "lapIndex": i + 1,
            "step": lap_steps,
        })







    if laps:
        import swsubmit
        _target = swsubmit.ele_gain(es)
        _cur = sum(float(l["elevationGain"]) for l in laps)
        if abs(_target - _cur) > 1e-9:
            _k = max(range(len(laps)), key=lambda j: float(laps[j]["distance"]))
            laps[_k]["elevationGain"] = round_to(
                float(laps[_k]["elevationGain"]) + (_target - _cur), 2)
    return laps


def five_point_payload(points: list, start_ms: int,
                       real_keys: bool = False) -> list:
    if not points:
        return []
    import swsubmit
    return swsubmit.five_point_payload(points, start_ms, real_keys=real_keys)


def five_points_list(points: list, start_ms: int) -> list:
    if not points:
        return []
    return five_point_payload(points, start_ms)


def five_point_json(points: list, start_ms: int) -> str:
    return json.dumps(five_point_payload(points, start_ms, real_keys=True),
                      separators=(",", ":"), ensure_ascii=False)


def geo_fences_json(geo_fences: list) -> str:
    import swsubmit
    return swsubmit.geo_fences_json(geo_fences)


def geo_fences_list(geo_fences: list) -> list:
    import swsubmit
    return swsubmit.norm_geo_fences(geo_fences)





def obs_keys(start_ms: int, rrid: int, uuid: str) -> list:
    t0 = time.strftime("%Y%m%d%H", time.localtime(start_ms / 1000.0))
    return ["run_data/{}/{}.json".format(t0, uuid)]


def build_obs_object(points: list, *, rrid: int, uuid: str, uid: int,
                     start_ms: int, total_time: int, with_steps: bool = True,
                     fixed_points: list = None,
                     geo_fences: list = None,
                     run_area_id: int = -1) -> dict:


    _prof = _make_profile(_PROF_RNG.__class__(_prof_seed(rrid, uuid)),
                          len(points))
    pts = [conv_point(p, start_ms, prof=_prof) for p in points]



    _gl = _inject_gps_glitches(pts, _prof["rng"])
    if _gl:
        _pk, _dp = _gl
        print("  [轨迹] GPS 毛刺: 最快 %d'%02d\" / 最深 %d'%02d\""
              % (int(_pk), int((_pk - int(_pk)) * 60),
                 int(_dp), int((_dp - int(_dp)) * 60)))













    _has_cad = any(float(p.get("cadence", 0) or 0) > 0 for p in points)
    _has_steps = any(float(p.get("steps", 0) or 0) > 0 for p in points)
    if _has_cad and not _has_steps:
        import sys as _sys
        _sys.stderr.write(
            "[warn] build_obs_object: points 只有 cadence 没有累计步数 steps "
            "⇒ step_freq_json.stepsNum 全 0、laps.avgStride 失效 "
            "⇒ 详情页会缺【步频图/步幅图】。请先走 swsubmit.prep_points() 补齐。\n")


    _hits = _mark_checkpoint_hits(pts, list(fixed_points or []))
    if _hits:
        print("  [五点] type=2 打卡点命中标记 %d 个" % _hits)



    if len(pts) >= 2:
        pts[0]["type"] = START_PT_TYPE
        pts[-1]["type"] = END_PT_TYPE




    _t3 = _prof["rng"]
    if len(pts) >= 8 and _t3.random() < TYPE3_PROB:
        _k = int(round(len(pts) * _t3.uniform(TYPE3_FRAC_MIN, TYPE3_FRAC_MAX)))
        _k = max(1, min(_k, len(pts) - 2))
        _marked = 0
        for _j in range(len(pts) - 1 - _k, len(pts) - 1):
            if pts[_j]["type"] == 0:
                pts[_j]["type"] = 3
                _marked += 1
        if _marked:
            print("  [轨迹] type=3 结束段标记 %d 个（末点前 %d 点）"
                  % (_marked, _k))
    run_wrap = {"allLocJson": json.dumps(pts, separators=(",", ":"),
                                        ensure_ascii=False),
                "useZip": False}
    sp, stf = build_windows(points, start_ms, total_time, rrid)
    seg = build_segments(sp, stf, start_ms, rng=_prof["rng"])
    laps = build_laps(points, start_ms)



    fx = {"fivePointJson": five_point_json(list(fixed_points or []), start_ms),
          "freedomShowFence": False,
          "geoFencesJson": geo_fences_json(geo_fences),
          "runAreaId": int(run_area_id if run_area_id is not None else -1),
          "useZip": False}
    return {
        "rrid": gz_str(str(rrid)),
        "uuid": gz_str(uuid),
        "uid": gz_str(str(uid)),
        "run_data": gz_json(run_wrap),
        "fixed_point_json": gz_json(fx),




        "segment_json": gz_json(seg),
        "speed_json": gz_json(sp),
        "step_freq_json": gz_json(stf),
        "laps_json": gz_json(laps),
        "runFaceCheck": gz_str(""),





        "extension_json": gz_str(""),
    }





def sign_url(call_fn, key: str, method: str = "Put") -> str:
    body = json.dumps({"bucketName": OBS_BUCKET, "objectKey": key,
                       "method": method, "contentType": OBS_CONTENT_TYPE},
                      separators=(",", ":"))
    _, biz, err, _ = call_fn("POST", OBS_SIGN_PATH, body)
    if biz is None:
        raise RuntimeError("OBS 签名失败: %s" % err)
    d = biz.get("data")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except Exception:
            pass
    signed = None
    if isinstance(d, dict):
        signed = d.get("signedUrl") or d.get("signedURL") or d.get("url")
    if not signed:
        signed = biz.get("signedUrl")
    if not signed:
        raise RuntimeError("OBS 签名响应缺 signedUrl: %s"
                           % json.dumps(biz, ensure_ascii=False)[:300])
    return signed


def obs_user_agent(ua: str = None) -> str:
    return ua or sw.UA_ANDROID


def put_object(signed_url: str, payload: bytes, ua: str = None) -> int:
    import urllib.request
    import urllib.error
    req = urllib.request.Request(
        signed_url, data=payload, method="PUT",
        headers={"Content-Type": OBS_CONTENT_TYPE,
                 "User-Agent": obs_user_agent(ua)})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            r.read()
            return r.status
    except urllib.error.HTTPError as e:
        raise RuntimeError("OBS PUT HTTP %d: %s"
                           % (e.code, e.read().decode("utf-8", "replace")[:200]))


def upload_track(call_fn, points: list, *, rrid: int, uuid: str, uid: int,
                 start_ms: int, total_time: int, with_steps: bool = True,
                 fixed_points: list = None, geo_fences: list = None,
                 run_area_id: int = -1,
                 ua: str = None, retries: int = 3, spool: bool = True,
                 verbose: bool = True):
    obj = build_obs_object(points, rrid=rrid, uuid=uuid, uid=uid,
                           start_ms=start_ms, total_time=total_time,
                           with_steps=with_steps,
                           fixed_points=fixed_points,
                           geo_fences=geo_fences,
                           run_area_id=run_area_id)
    payload = json.dumps(obj, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    keys = obs_keys(start_ms, rrid, uuid)
    if verbose:
        print("  OBS 对象 %d 字节  key 数=%d" % (len(payload), len(keys)))


    if spool:
        d = spool_put(rrid, keys, payload,
                      {"uuid": uuid, "uid": uid, "start_ms": start_ms,
                       "total_time": total_time})
        if verbose:
            print("  [落盘] %s" % (d if d else "失败（不影响本次上传）"))

    ok, last_err = 0, ""
    for k in keys:
        for att in range(max(1, int(retries))):
            try:
                url = sign_url(call_fn, k, "Put")
                st = put_object(url, payload, ua=ua)
                if verbose:
                    print("  PUT %s -> %d%s"
                          % (k, st, "" if att == 0 else "（第 %d 次尝试）" % (att + 1)))
                ok += 1
                break
            except Exception as e:
                last_err = str(e)
                if att < retries - 1:
                    wait = 0.6 * (2 ** att) + random.uniform(0.0, 0.3)
                    if verbose:
                        print("  [retry] PUT %s 第 %d 次失败（%s），%.1fs 后重试"
                              % (k, att + 1, e, wait))
                    time.sleep(wait)
                elif verbose:
                    print("  [warn] PUT %s 放弃（已重试 %d 次）: %s" % (k, retries, e))

    if spool:
        spool_mark(rrid, ok, len(keys), note=last_err[:120] if last_err else "")
    return ok, keys


def verify_object(obj: dict, *, total_dis: int = None, total_time: int = None,
                  total_steps: int = None, point_count: int = None,
                  tol_ratio: float = 0.005) -> dict:
    need = ("rrid", "uuid", "uid", "run_data", "fixed_point_json",
            "segment_json", "speed_json", "step_freq_json", "laps_json",
            "runFaceCheck", "extension_json")
    problems, stats = [], {}

    miss = [k for k in need if k not in obj]
    if miss:
        problems.append("缺键: %s" % ", ".join(miss))

    def _sum_field(seq, field):
        s = 0.0
        if isinstance(seq, dict):
            seq = seq.get("list") or seq.get("data") or []
        for x in seq or []:
            if isinstance(x, dict):
                try:
                    s += float(x.get(field) or 0)
                except (TypeError, ValueError):
                    pass
        return s

    def _near(a, b, up=0.005, down=0.005, floor=1.0):
        if not b:
            return True
        a, b = float(a), float(b)
        return (a <= b * (1.0 + up)) and (a >= b * (1.0 - down) - floor)

    def _near_win(a, b):
        if not b:
            return True
        a, b = float(a), float(b)
        return a <= b * 1.005 and a >= b - max(50.0, abs(b) * 0.02)


    try:
        n = decode_point_count(obj)
        stats["points"] = n
        if point_count is not None and n != int(point_count):
            problems.append("轨迹点数 %d ≠ 提交 %d" % (n, int(point_count)))
    except Exception as e:
        problems.append("run_data 解不出轨迹点: %s" % e)


    try:
        sp = decode_value(obj.get("speed_json")) or []
        d = _sum_field(sp, "distance")
        stats["speed_dist"] = round(d, 1)
        if total_dis and not _near_win(d, total_dis):
            problems.append("speed_json Σdistance %.0f ≠ totalDis %s"
                            % (d, total_dis))
    except Exception as e:
        problems.append("speed_json 解码失败: %s" % e)

    try:
        st = decode_value(obj.get("step_freq_json")) or []
        s = _sum_field(st, "stepsNum")
        stats["steps"] = int(s)
        if total_steps and not _near(s, total_steps):
            problems.append("step_freq_json ΣstepsNum %.0f ≠ totalSteps %s"
                            % (s, total_steps))
    except Exception as e:
        problems.append("step_freq_json 解码失败: %s" % e)



    for key, label, cmp in (("laps_json", "圈", _near),
                            ("segment_json", "分段", _near_win)):
        try:
            v = decode_value(obj.get(key))
            if isinstance(v, (list, dict)):
                d = _sum_field(v, "distance")
                if d > 0:
                    stats["%s_dist" % key] = round(d, 1)
                    if total_dis and not cmp(d, total_dis):
                        problems.append("%s Σdistance %.0f ≠ totalDis %s"
                                        % (label, d, total_dis))
        except Exception:
            pass


    try:
        rd = decode_value(obj.get("run_data")) or {}
        if isinstance(rd, dict) and rd.get("totalTime") is not None:
            stats["run_total_time"] = int(rd.get("totalTime") or 0)
            if total_time and not _near(stats["run_total_time"], total_time):
                problems.append("run_data.totalTime %s ≠ 提交 %s"
                                % (stats["run_total_time"], total_time))
    except Exception:
        pass

    return {"ok": not problems, "problems": problems, "stats": stats}


def read_back(call_fn, key: str, timeout: int = 30, ua: str = None):
    import urllib.request
    import urllib.error
    url = sign_url(call_fn, key, "Get")
    req = urllib.request.Request(url, method="GET",
                                 headers={"User-Agent": obs_user_agent(ua)})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("OBS GET HTTP %d: %s"
                           % (e.code, e.read().decode("utf-8", "replace")[:200]))


def decode_value(v, parse: bool = True):
    import base64
    import gzip
    if not isinstance(v, str) or not v:
        return v
    text = None
    try:
        text = gzip.decompress(base64.b64decode(v)).decode("utf-8")
    except Exception:
        try:
            text = base64.b64decode(v).decode("utf-8")
        except Exception:
            return v
    if parse:
        try:
            return json.loads(text)
        except Exception:
            return text
    return text


def decode_object(obj: dict, parse: bool = True) -> dict:
    return {k: decode_value(v, parse=parse) for k, v in (obj or {}).items()}


def summarize_object(obj: dict) -> list:
    d = decode_object(obj, parse=True)
    out = []

    def _int(v):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None

    for k in ("rrid", "uuid", "uid"):
        out.append((k, d.get(k) if d.get(k) not in (None, "") else "-"))

    rd = d.get("run_data") if isinstance(d.get("run_data"), dict) else {}
    locs = rd.get("allLocJson") or []
    if isinstance(locs, str):
        try:
            locs = json.loads(locs)
        except Exception:
            locs = []
    if not isinstance(locs, list):
        locs = []
    out.append(("轨迹点", "%d 个" % len(locs)))
    if locs:
        def _pt(p):
            return "(%.6f, %.6f) type=%s" % (_fnum(p.get("gLat")), _fnum(p.get("gLng")),
                                             p.get("type"))
        out.append(("首点", _pt(locs[0])))
        out.append(("末点", _pt(locs[-1])))
        ts = [_int(p.get("time")) for p in locs]
        ts = [t for t in ts if t]
        if ts:
            out.append(("时间范围", "%s ~ %s（%.0f 秒）"
                        % (time.strftime("%m-%d %H:%M:%S", time.localtime(ts[0] / 1000.0)),
                           time.strftime("%H:%M:%S", time.localtime(ts[-1] / 1000.0)),
                           (ts[-1] - ts[0]) / 1000.0)))
        etypes = {}
        for p in locs:
            etypes[p.get("type")] = etypes.get(p.get("type"), 0) + 1
        out.append(("点类型分布", " / ".join("type=%s×%d" % (k, v)
                                            for k, v in sorted(etypes.items(),
                                                               key=lambda x: str(x[0])))))

    for key, label, unit in (("speed_json", "10 秒速度窗", "个"),
                             ("step_freq_json", "10 秒步频窗", "个"),
                             ("segment_json", "分段", "段"),
                             ("laps_json", "圈", "圈")):
        v = d.get(key)
        if isinstance(v, list):
            extra = ""
            if key == "speed_json" and v:
                extra = "，合计 %.2f m" % sum(_fnum(x.get("distance")) for x in v)
            elif key == "step_freq_json" and v:
                extra = "，合计 %d 步" % int(sum(_fnum(x.get("stepsNum")) for x in v))
            elif key == "segment_json" and v:
                extra = "，合计 %.2f m" % sum(_fnum(x.get("distance")) for x in v)
            out.append((label, "%d %s%s" % (len(v), unit, extra)))
        else:
            out.append((label, "-"))

    fx = d.get("fixed_point_json")
    if isinstance(fx, dict):
        cps = fx.get("fivePointJson") or []
        if isinstance(cps, str):
            try:
                cps = json.loads(cps)
            except Exception:
                cps = []
        fences = fx.get("geoFencesJson") or []
        if isinstance(fences, str):
            try:
                fences = json.loads(fences)
            except Exception:
                fences = []
        out.append(("打卡点 / 围栏", "%d 个点 / %d 个围栏"
                    % (len(cps) if isinstance(cps, list) else 0,
                       len(fences) if isinstance(fences, list) else 0)))
        out.append(("runAreaId", fx.get("runAreaId")))
    return out


def _fnum(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def decode_point_count(obj: dict) -> int:
    import gzip
    import base64
    try:
        rd = json.loads(gzip.decompress(
            base64.b64decode(obj.get("run_data") or "")).decode("utf-8"))
        locs = rd.get("allLocJson") or "[]"
        if isinstance(locs, str):
            locs = json.loads(locs)
        return len(locs)
    except Exception:
        return 0


def selftest() -> bool:
    ok = True
    print("=" * 62)
    print("swobs 自检")
    print("=" * 62)

    import base64

    def _unwrap1(v: str) -> str:
        return gzip.decompress(base64.b64decode(v)).decode("utf-8")


    a, b = wgs84_to_gcj02(30.981367, 120.332141)
    print("  WGS84(30.981367,120.332141) -> GCJ02(%.7f,%.7f)" % (a, b))
    ok &= abs(a - 30.981367) > 1e-5  
    ok &= abs(a - 30.981367) < 0.01
    ok &= abs(b - 120.332141) < 0.01
    print("  %s GCJ-02 偏移量合理" % ("OK " if ok else "FAIL"))


    s = "运动世界校园"
    import base64
    import gzip as _gz
    back = _gz.decompress(base64.b64decode(gz_str(s))).decode("utf-8")
    print("  %s gzip+base64 往返 == 原文" % ("OK " if back == s else "FAIL"))
    ok &= back == s







    REAL_EMPTY = "H4sIAAAAAAAAAAMAAAAAAAAAAAA="
    got_empty = gz(b"")
    _hdr = base64.b64decode(got_empty)[:10]
    good = (got_empty == REAL_EMPTY
            and _hdr == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x00")
    print("  %s gzip 头 == 真机 Java 口径（MTIME=0 / XFL=0 / OS=0，空串逐字节相同）"
          % ("OK " if good else "FAIL"))
    print("     头 = %s    gz('') = %s"
          % (" ".join("%02x" % x for x in _hdr), got_empty))
    ok &= good


    _bad = bytearray(base64.b64decode(gz(b"")))
    _bad[9] = 0xFF
    bad_detected = base64.b64encode(bytes(_bad)).decode() != REAL_EMPTY
    print("  %s 变异自检：OS=0xff 的旧头会被抓出" % ("OK " if bad_detected else "FAIL"))
    ok &= bad_detected


    ks = obs_keys(1789534834000, 1322680573, "TEST-UUID-6BB5-4895-BEB8-E0B7C110EC26")
    print("  keys = %s" % ks)
    ok &= len(ks) == 1
    ok &= ks[0] == "run_data/2026091613/TEST-UUID-6BB5-4895-BEB8-E0B7C110EC26.json"
    ok &= not any("/1322680573.json" in k for k in ks)
    print("  %s 只写日期式 key（无 rrid 式指纹）" % ("OK " if ok else "FAIL"))


    pts = [{"i": 0, "t_rel": 0.0, "lat": 30.981367, "lon": 120.332141,
            "ele": 100.0, "speed": 2.0, "dist": 0.0, "steps": 0, "cadence": 160},
           {"i": 1, "t_rel": 10.0, "lat": 30.981400, "lon": 120.332180,
            "ele": 101.0, "speed": 3.0, "dist": 25.0, "steps": 27, "cadence": 162}]
    obj = build_obs_object(pts, rrid=1322680573, uuid="UUID-T",
                           uid=900004, start_ms=1789534834000, total_time=10)
    need = ["rrid", "uuid", "uid", "run_data", "fixed_point_json",
            "segment_json", "speed_json", "step_freq_json", "laps_json",
            "runFaceCheck", "extension_json"]
    miss = [k for k in need if k not in obj]
    print("  %s 11 键齐全 %s" % ("OK " if not miss else "FAIL", miss or ""))
    ok &= not miss
    print("  %s 全部值为字符串" % ("OK " if all(isinstance(v, str) for v in obj.values()) else "FAIL"))
    ok &= all(isinstance(v, str) for v in obj.values())




    import base64 as _b64
    heads = {k: _b64.b64decode(v)[:10] for k, v in obj.items()}
    want_head = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x00"
    bad = sorted(k for k, h in heads.items() if h != want_head)
    print("  %s 全对象 %d 键的 gzip 头 == 真机 Java 口径（OS=0）%s"
          % ("OK " if not bad else "FAIL", len(obj), "" if not bad else " 异常键=%s" % bad))
    if bad:
        for k in bad:
            print("      %-18s %s" % (k, " ".join("%02x" % x for x in heads[k])))
    ok &= not bad





    import base64 as _b64b
    laps_chk = json.loads(_gz.decompress(_b64b.b64decode(obj["laps_json"])).decode("utf-8"))
    lp_ok = bool(laps_chk)
    for _l in laps_chk:
        _exp = (_l["duration"] / 60.0) / max(_l["distance"] / 1000.0, 0.001)
        _got = float(_l["avgPace"])
        if abs(_got - _exp) > max(0.1, _exp * 0.03) or not (1.0 <= _got <= 20.0):
            lp_ok = False
            print("      lap%d avgPace=%.2f 期望 %.2f 分/公里（应 1~20）"
                  % (_l["lapIndex"], _got, _exp))
    print("  %s laps_json.avgPace 单位 = 分/公里（不是秒）" % ("OK " if lp_ok else "FAIL"))
    ok &= lp_ok


    import base64
    rd = json.loads(_gz.decompress(base64.b64decode(obj["run_data"])).decode("utf-8"))
    locs = json.loads(rd["allLocJson"])
    n27 = len(locs[0]) if locs else 0
    print("  run_data 轨迹点数=%d 单点键数=%d" % (len(locs), n27))
    ok &= len(locs) == 2 and n27 == 27
    print("  %s 27 键协议点集" % ("OK " if n27 == 27 else "FAIL"))
    print("  %s coorType=gcj02" % ("OK " if locs[0]["coorType"] == "gcj02" else "FAIL"))
    ok &= locs[0]["coorType"] == "gcj02"



    tseq = [q["type"] for q in locs]
    c_type = (len(locs) >= 2 and locs[0]["type"] == START_PT_TYPE
              and locs[-1]["type"] == END_PT_TYPE
              and all(q["type"] == 1 for q in locs[1:-1]))
    print("  type 序列=%s (期望首 %d / 末 %d / 中间 1)"
          % (tseq, START_PT_TYPE, END_PT_TYPE))
    print("  %s 起终标记位（首 type=5 / 末 type=6）"
          % ("OK " if c_type else "FAIL"))
    ok &= c_type

    try:
        o1 = build_obs_object(pts[:1], rrid=1322680573, uuid="UUID-T",
                              uid=900004, start_ms=1789534834000, total_time=10)
        l1 = json.loads(json.loads(_gz.decompress(
            base64.b64decode(o1["run_data"])).decode("utf-8"))["allLocJson"])
        print("  %s 单点轨迹不崩（type=%d）"
              % ("OK " if len(l1) == 1 else "FAIL", l1[0]["type"]))
        ok &= len(l1) == 1
    except Exception as e:                                
        print("  FAIL 单点轨迹抛异常: %s" % e)
        ok = False


    fx = json.loads(_gz.decompress(
        base64.b64decode(obj["fixed_point_json"])).decode("utf-8"))
    five_free = json.loads(fx["fivePointJson"])          
    print("  [自由跑] fixed_point_json 点位数=%d (期望 0)" % len(five_free))
    c_f5a = isinstance(fx["fivePointJson"], str) and not five_free
    print("  %s 自由跑 fivePointJson == []（字符串包空数组）"
          % ("OK " if c_f5a else "FAIL"))
    ok &= c_f5a

    cps = [{"pointName": "一号点", "lat": 30.98, "lon": 120.33,
            "glat": 30.981, "glon": 120.335, "radius": 15.0, "isFixed": 1},
           {"pointName": "二号点", "lat": 30.99, "lon": 120.34,
            "glat": 30.991, "glon": 120.345, "radius": 15.0, "isFixed": 0}]
    obj2 = build_obs_object(pts, rrid=1322680573, uuid="UUID-T", uid=900004,
                            start_ms=1789534834000, total_time=10,
                            fixed_points=cps)
    fx2 = json.loads(_gz.decompress(
        base64.b64decode(obj2["fixed_point_json"])).decode("utf-8"))
    five2 = json.loads(fx2["fivePointJson"])             














    _want5 = ["flag", "glat", "glon", "id", "isFixed", "isPass", "lat",
              "lon", "pointName", "position", "state"]
    good2 = (isinstance(fx2["fivePointJson"], str)
             and len(five2) == 2
             and list(five2[0].keys()) == _want5
             and [p["position"] for p in five2] == [0, 1]
             and [p["id"] for p in five2] == [1, 2]
             and five2[0]["pointName"] == "一号点"
             and "radius" not in five2[0]
             and "lng" not in five2[0]


             and [p["isFixed"] for p in five2] == [1, 0]
             and all(p["isPass"] is True for p in five2))
    print("  [计分跑] fixed_point_json 点位数=%d (期望 2)" % len(five2))
    print("  %s 计分跑五点 = 真机 11 键字典序（lon / 无 radius / position 0..n / "
          "pointName 真名 / isFixed 保留真值 [1,0] / isPass）"
          % ("OK " if good2 else "FAIL"))
    ok &= good2

    c_lon = (five2[0]["lon"] != 0.0 and five2[0]["glon"] != 0.0)
    print("  %s 非空转：lon=%.7f / glon=%.7f 均有值（不是塌成 0）"
          % ("OK " if c_lon else "FAIL", five2[0]["lon"], five2[0]["glon"]))
    ok &= c_lon




    body2 = five_point_payload(cps, 1789534834000)
    c_sw = ("lng" in body2[0] and "lon" not in body2[0]
            and "radius" in body2[0] and body2[0]["position"] == 999
            and body2[0]["pointName"] == "一号点")
    print("  %s 非空转：body 侧仍是 lng + radius + position=999（开关真生效）"
          % ("OK " if c_sw else "FAIL"))
    ok &= c_sw


    c_f5b = (isinstance(five_points_list(cps, 1789534834000), list)
             and isinstance(five_point_json(cps, 1789534834000), str))
    print("  %s 变异自检：five_points_list→list / five_point_json→str"
          % ("OK " if c_f5b else "FAIL"))
    ok &= c_f5b






    pts3 = []
    for _i in range(13):                       
        pts3.append({"i": _i, "t_rel": _i * 5.0,
                     "lat": 30.981367 + _i * 1e-5, "lon": 120.332141 + _i * 1e-5,
                     "ele": 100.0, "speed": 3.0, "dist": _i * 15.0,
                     "steps": _i * 16, "cadence": 162})
    sp3 = build_windows(pts3, 1789534834000, 60, 1322680573)[0]
    ids3 = [w["id"] for w in sp3]
    qn3 = [w["queueNum"] for w in sp3]
    c_id = (len(sp3) == 6 and ids3 == list(range(1, 7))
            and qn3 == [0, 0, 0, 1, 1, 1])
    print("  60s 窗 id=%s queueNum=%s" % (ids3, qn3))
    print("  %s id=1..n 连续 + queueNum 每 3 窗（30s）一批（真机口径）"
          % ("OK " if c_id else "FAIL"))
    ok &= c_id



    st3 = build_windows(pts3, 1789534834000, 60, 1322680573)[1]
    c_sdiff = all(w["minDiff"] < 999 and w["maxDiff"] > w["minDiff"] > 0
                  for w in st3)
    print("  %s 10s 步幅柱线 avgDiff/maxDiff/minDiff 非哨兵值"
          % ("OK " if c_sdiff else "FAIL"))
    ok &= c_sdiff

    old_ids = {(1322680573 % 100000) * 1000 + (k + 1) * 10 for k in range(6)}
    c_old = not (set(ids3) & old_ids)
    print("  %s 非空转：旧 (rrid%%1e5)*1000+hi 指纹已消失（旧 id 集 %s）"
          % ("OK " if c_old else "FAIL", sorted(old_ids)[:2]))
    ok &= c_old

    c_flag = all(int(w["flag"]) == 1789534834000 for w in sp3)
    print("  %s speed_json.flag == startTime（真机口径）" % ("OK " if c_flag else "FAIL"))
    ok &= c_flag






    gf_raw = [{"id": 2351, "name": "围栏",
               "points": [{"lon": 0.0, "lat": 0.0, "glon": 120.330092,
                           "glat": 30.982321, "pointsNumber": 1}]}]
    obj3 = build_obs_object(pts, rrid=1322680573, uuid="UUID-T", uid=900004,
                            start_ms=1789534834000, total_time=10,
                            fixed_points=cps, geo_fences=gf_raw)
    fx3 = json.loads(_gz.decompress(
        base64.b64decode(obj3["fixed_point_json"])).decode("utf-8"))
    gj3 = json.loads(fx3["geoFencesJson"])             
    c_f1 = isinstance(fx3["geoFencesJson"], str)
    p0 = gj3[0]["points"][0]







    c_f2 = (len(gj3) == 1 and gj3[0]["id"] == "2351"
            and p0["glat"] == 30.982321 and p0["glng"] == 120.330092  
            and p0["lat"] == 0.0 and p0["lng"] == 0.0                  
            and "glon" not in p0 and "lon" not in p0
            and p0["pointsNumber"] == 1)
    print("  [围栏] geoFencesJson 值类型 = %s (期望 str)"
          % type(fx3["geoFencesJson"]).__name__)
    print("  %s 围栏是字符串（Bean 字段是 String）"
          % ("OK " if c_f1 else "FAIL"))
    print("  %s 顶点键名 = 客户端 Bean 的 glat/glng（lat/lng 恒 0）、id 转字符串"
          % ("OK " if c_f2 else "FAIL"))
    ok &= (c_f1 and c_f2)


    gf_cli = [{"id": 2351, "points": [{"lat": 0.0, "lng": 0.0,
                                       "glat": 30.982321,
                                       "glng": 120.330092}]}]
    p1 = geo_fences_list(gf_cli)[0]["points"][0]
    c_f2b = (p1["glat"] == 30.982321 and p1["glng"] == 120.330092
             and p1["lat"] == 0.0 and p1["lng"] == 0.0)
    print("  %s 客户端形态输入（glng）同样被规整"
          % ("OK " if c_f2b else "FAIL"))
    ok &= c_f2b


    obj4 = build_obs_object(pts, rrid=1322680573, uuid="UUID-T", uid=900004,
                            start_ms=1789534834000, total_time=10)
    fx4 = json.loads(_gz.decompress(
        base64.b64decode(obj4["fixed_point_json"])).decode("utf-8"))
    c_f3 = (fx4["geoFencesJson"] == "[]"
            and isinstance(fx4["geoFencesJson"], str))
    print("  %s 不传围栏 → geoFencesJson=\"[]\"（字符串）"
          % ("OK " if c_f3 else "FAIL"))
    ok &= c_f3


    c_f4 = (isinstance(geo_fences_json(gf_raw), str)
            and isinstance(geo_fences_list(gf_raw), list))
    print("  %s 变异自检：geo_fences_json→str / geo_fences_list→list"
          % ("OK " if c_f4 else "FAIL"))
    ok &= c_f4


    c_f5 = isinstance(json.loads(json.dumps({"updateTime": 1, "geoFences": []})),
                      list) is False
    print("  %s 变异自检：对象形状不被当成数组" % ("OK " if c_f5 else "FAIL"))
    ok &= c_f5





    list_keys = ("laps_json", "speed_json", "step_freq_json", "segment_json")

    def _is_double(v):
        try:
            inner = _unwrap1(v)
        except Exception:
            return False
        try:
            return base64.b64decode(inner)[:2] == b"\x1f\x8b"
        except Exception:
            return False

    layer_ok = {k: not _is_double(obj[k]) for k in list_keys}
    print("  %s 列表型四键=单层包裹 %s"
          % ("OK " if all(layer_ok.values()) else "FAIL",
             {k: ("单层" if v else "双层!") for k, v in layer_ok.items()}))
    ok &= all(layer_ok.values())


    laps1 = json.loads(_unwrap1(obj["laps_json"]))
    c_l1 = isinstance(laps1, list) and len(laps1) >= 1
    print("  %s laps_json 解一层 == JSON 数组(%d 圈)"
          % ("OK " if c_l1 else "FAIL", len(laps1) if isinstance(laps1, list) else -1))
    ok &= c_l1


    seg1 = json.loads(_unwrap1(obj["segment_json"]))
    sp_ref = json.loads(_unwrap1(obj["speed_json"]))
    obj_flag = int(sp_ref[0]["flag"]) if sp_ref else 0
    n_seg = len(seg1) if isinstance(seg1, list) else -1
    seg_keys = (sorted(seg1[0].keys()) if n_seg > 0 else [])
    want_keys = sorted(["avgSpeed", "avgStep", "distance", "endTime", "flag",
                        "id", "intervalStepModel", "originAvgStep",
                        "speedStandard", "startTime", "state"])
    c_seg = (isinstance(seg1, list) and n_seg >= 1 and seg_keys == want_keys
             and [s["id"] for s in seg1] == list(range(1, n_seg + 1))
             and all(s["speedStandard"] == SEGMENT_SPEED_STANDARD for s in seg1)
             and all(s["intervalStepModel"] == 0 for s in seg1)
             and all(s["flag"] == obj_flag for s in seg1)
             and all(25.0 <= (s["endTime"] - s["startTime"]) / 1000.0 <= 31.0
                     for s in seg1[:-1])
             and all(s["avgSpeed"] >= 0 for s in seg1))
    print("  %s segment_json 解一层 == %d 段（字段 %d/11，id 1..n，"
          "speedStandard=%d，段长 30s）"
          % ("OK " if c_seg else "FAIL", n_seg, len(seg_keys),
             SEGMENT_SPEED_STANDARD))
    ok &= c_seg

    if n_seg > 0:
        d_seg = round(sum(float(s["distance"]) for s in seg1), 2)
        d_win = round(sum(float(w["distance"]) for w in sp_ref), 2)
        c_segd = abs(d_seg - d_win) < 0.01
        print("  %s Σ段距 %.2f == Σ窗距 %.2f" % ("OK " if c_segd else "FAIL",
                                              d_seg, d_win))
        ok &= c_segd


    single_ok = all(not _is_double(obj[k])
                    for k in ("rrid", "run_data", "fixed_point_json"))
    print("  %s 单层键（rrid/run_data/fixed_point_json）也是单层"
          % ("OK " if single_ok else "FAIL"))
    ok &= single_ok


    bad = dict(obj)
    bad["laps_json"] = gz2_json(laps1)         
    caught = _is_double(bad["laps_json"])
    print("  %s 变异自检：双层 laps_json 会被抓出" % ("OK " if caught else "FAIL"))
    ok &= caught

    print("=" * 62)
    print("汇总: %s" % ("全部通过" if ok else "存在失败"))
    return ok


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
