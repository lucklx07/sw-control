from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import time

import paths

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "generator"))   


DATA_DIR = paths.data_dir()
POINTS_CACHE = os.path.join(DATA_DIR, "points_cache.json")
POINTS_CACHE_TTL = 30 * 60          
REACHABLE_KM = 10.0                 

EARTH_R = 6371000.0


def haversine(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(math.sqrt(a))





def _cache_is_credible(points: list, anchor=None) -> bool:
    if not points:
        return False
    if anchor is None:
        return True
    for p in points:
        try:
            d = haversine(float(anchor[0]), float(anchor[1]),
                          float(p["lat"]), float(p["lon"]))
        except (KeyError, TypeError, ValueError):
            return False
        if d / 1000.0 > REACHABLE_KM:
            return False
    return True


def load_cache(force_refresh: bool = False, anchor=None,
               allow_stale: bool = False, verbose: bool = False,
               area_id: int = -1):
    if force_refresh or not os.path.exists(POINTS_CACHE):
        return None
    try:
        obj = json.load(open(POINTS_CACHE, encoding="utf-8"))
        if not isinstance(obj, dict):    
            return None
    except Exception:
        return None
    if time.time() - float(obj.get("_ts", 0)) > POINTS_CACHE_TTL and not allow_stale:
        return None



    if int(area_id if area_id is not None else -1) >= 0:
        cached_area = obj.get("area")
        try:
            cached_area = int(cached_area) if cached_area is not None else -1
        except (TypeError, ValueError):
            cached_area = -1
        if cached_area != int(area_id):
            if verbose:
                print("  [cache] 缓存属于跑区 %s，本次是 %s → 忽略"
                      % (cached_area if cached_area >= 0 else "未指定", area_id))
            return None
    if anchor is not None:
        ca = obj.get("anchor")
        if ca is None or (abs(float(ca[0]) - float(anchor[0])) > 1e-5 or
                          abs(float(ca[1]) - float(anchor[1])) > 1e-5):

            if verbose:
                print("  [cache] 缓存锚点与当前校区不一致，已忽略")
            return None
    pts = obj.get("points") or []
    if not _cache_is_credible(pts, anchor):
        if verbose:
            print("  [cache] 缓存不可信（点位距锚点超出 %.0fkm 或字段异常），已忽略"
                  % REACHABLE_KM)
        return None


    if verbose and int(obj.get("_v") or 1) < 2:
        print("  [cache] 旧缓存没有点位编号，顺序按当时下发顺序（"
              "想重拉一次带 id 的：加 --force-points）")
    return pts


def save_cache(points: list, anchor=None, area_id: int = -1):





    obj = {"_ts": time.time(), "_v": 2, "points": points,
           "area": int(area_id if area_id is not None else -1)}
    if anchor is not None:
        obj["anchor"] = [float(anchor[0]), float(anchor[1])]
    json.dump(obj, open(POINTS_CACHE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def is_ratelimit(err: str) -> bool:
    return "10603" in (err or "")













POOL_FILE = os.path.join(DATA_DIR, "points_pool.json")


def _pool_key(unid: int = 0, area_id: int = -1) -> str:
    u = str(int(unid or 0))
    a = int(area_id if area_id is not None else -1)
    return "%s:%d" % (u, a) if a >= 0 else u


def _pool_load() -> dict:
    if os.path.exists(POOL_FILE):
        try:
            d = json.load(open(POOL_FILE, encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def merge_points_pool(points: list, unid: int = 0, max_km: float = 5.0,
                      area_id: int = -1) -> list:
    if not points:
        return []
    d = _pool_load()
    key = _pool_key(unid, area_id)
    cur = {}
    for p in d.get(key) or []:
        if isinstance(p, dict) and p.get("pointName"):
            cur[p["pointName"]] = p

    new_pts = [p for p in points
               if isinstance(p, dict) and p.get("pointName")]
    if cur and new_pts:
        c_old = _centroid(list(cur.values()))
        c_new = _centroid(new_pts)
        if c_old is not None and c_new is not None:
            dd = haversine(c_old[0], c_old[1], c_new[0], c_new[1]) / 1000.0
            if dd > max_km:
                return list(cur.values())

    for p in new_pts:
        cur[p["pointName"]] = p
    d[key] = order_by_point_id(list(cur.values()), verbose=False)
    try:
        json.dump(d, open(POOL_FILE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    except Exception:
        pass
    return d[key]


def _centroid(points: list):
    pts = [p for p in points if p.get("lat") is not None]
    if not pts:
        return None
    return (sum(float(p["lat"]) for p in pts) / len(pts),
            sum(float(p["lon"]) for p in pts) / len(pts))


def reset_points_pool(unid: int = 0, *, all_: bool = False) -> int:
    d = _pool_load()
    if not d:
        return 0
    if all_:
        n = sum(len(v) for v in d.values() if isinstance(v, list))
        try:
            os.remove(POOL_FILE)
        except Exception:
            pass
        return n
    key = str(int(unid or 0))


    targets = [k for k in list(d.keys())
               if k == key or str(k).startswith(key + ":")]
    n = sum(len(d.get(k) or []) for k in targets)
    for k in targets:
        d.pop(k, None)
    if targets:
        try:
            json.dump(d, open(POOL_FILE, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
        except Exception:
            pass
    return n


def pool_points(points: list, unid: int = 0, max_km: float = 5.0,
                area_id: int = -1) -> list:
    d = _pool_load()
    a = int(area_id if area_id is not None else -1)
    if a >= 0:
        pool = list(d.get(_pool_key(unid, a)) or [])
        if not pool:
            return list(points)
    else:
        pool = list(d.get(str(int(unid or 0))) or [])
        if not pool:
            c = _centroid(points)
            best, best_d = None, float("inf")
            if c is not None:
                for v in d.values():
                    if not isinstance(v, list) or not v:
                        continue
                    cc = _centroid(v)
                    if cc is None:
                        continue
                    dd = haversine(c[0], c[1], cc[0], cc[1]) / 1000.0
                    if dd < best_d:
                        best, best_d = v, dd
            if best is not None and best_d <= max_km:
                pool = list(best)
    if not pool:
        return list(points)

    merged = {}
    for p in pool + list(points):
        if isinstance(p, dict) and p.get("pointName"):
            merged[p["pointName"]] = p


    return order_by_point_id(list(merged.values()), verbose=False)


def get_points(c, lat: float, lon: float, unid: int, *,
               force: bool = False, verbose: bool = True,
               run_area_id: int = -1):
    anchor = (lat, lon) if (lat is not None and lon is not None) else None
    pts = load_cache(force_refresh=force, anchor=anchor, verbose=verbose,
                     area_id=run_area_id)
    if pts:
        if verbose:
            print("  [cache] 复用打卡点缓存 %d 个（30 分钟内有效，锚点一致）" % len(pts))
        return pts, "cache"

    import fetch_points as fp
    if verbose:
        print("--- 拉取打卡点 /api/v560/get/1/distance/1 ---")
    biz, raw_pts, err = fp.fetch_points(c, lat, lon, unid, verbose=verbose,
                                        run_area_id=run_area_id)
    if biz is None:
        if is_ratelimit(err):
            if verbose:
                print("  [限流] 10603：5 分钟内最多 3 次，请稍后再试")

            pts = load_cache(anchor=anchor, allow_stale=True, verbose=verbose,
                             area_id=run_area_id)
            if not pts and verbose:
                print("  [限流] 且无可用缓存（不存在 / 锚点不符 / 点位离校区过远）"
                      " → 本次无法生成计分跑，请 5 分钟后重试或改用 --mode free")
            return (pts or []), "rate-limited"
        return [], "error"


    d = biz.get("data") or {}
    if isinstance(d, dict):
        cand = d.get("pointsResModels") or d.get("list") or []
    elif isinstance(d, list):
        cand = d
    else:
        cand = raw_pts or []

    pts = []
    dropped = 0
    for p in cand:
        try:


            _lat = p.get("lat")
            _lon = p.get("lon", p.get("lng"))
            rec = {
                "pointName": p.get("pointName") or ("点位%d" % (len(pts) + 1)),
                "lat": float(_lat),
                "lon": float(_lon),
                "glat": float(p.get("glat", p.get("gLat", _lat))),
                "glon": float(p.get("glon", p.get("gLng", _lon))),
                "radius": float(p.get("radius") or 15),
                "isFixed": int(p.get("isFixed") or 0),
            }



            _pid = p.get("id", p.get("pointId"))
            if _pid not in (None, ""):
                try:
                    rec["id"] = int(_pid)
                except (TypeError, ValueError):
                    pass
            pts.append(rec)
        except (TypeError, ValueError):
            dropped += 1
            continue


    pts = order_by_point_id(pts, verbose=verbose)




    if cand and not pts:
        raise RuntimeError(
            "打卡点解析失败：服务端返回 %d 个候选点，但字段名与预期不符"
            "（需要 lat/lon）。首个候选点原文：%s"
            % (len(cand), json.dumps(cand[0], ensure_ascii=False)[:200]))
    if dropped and verbose:
        print("  [警告] %d 个点位字段异常已跳过（解析成功 %d 个）" % (dropped, len(pts)))
    if pts:




        if _cache_is_credible(pts, anchor):
            save_cache(pts, anchor=anchor, area_id=run_area_id)


            merged = merge_points_pool(pts, unid, area_id=run_area_id)
            if verbose and len(merged) > len(pts):
                print("  [点池] 本校区累计已知打卡点 %d 个（本次下发 %d 个）"
                      % (len(merged), len(pts)))
        elif verbose:
            print("  [警告] 打卡点距校区超出 %.0fkm（不可达），**不写入缓存**"
                  "（避免把错学校的点位存下来）" % REACHABLE_KM)
        if verbose:
            print("  [OK] 打卡点 %d 个（必经 %d 个）"
                  % (len(pts), sum(1 for x in pts if x["isFixed"] == 1)))
    return pts, "remote"


def reachability(points: list, campus_lat: float, campus_lon: float):
    if not points:
        return None, None, None
    ds = [haversine(campus_lat, campus_lon, p["lat"], p["lon"]) / 1000.0
          for p in points]
    near, far = min(ds), max(ds)
    return (far <= REACHABLE_KM), near, far


def fixed_points(points: list) -> list:
    fx = [p for p in points if p["isFixed"] == 1]
    return fx or points


def route_points(points: list) -> list:
    return list(points) if len(points) > 1 else fixed_points(points)


def order_by_point_id(points: list, verbose: bool = True) -> list:
    if len(points) < 3:
        return points

    if str(os.environ.get("SW_NO_SORT_POINTS") or "").strip() in ("1", "true", "yes"):
        return points
    ids = [p.get("id") for p in points]
    if any(i is None or i == "" for i in ids):
        return points
    try:
        ids = [int(i) for i in ids]
    except (TypeError, ValueError):
        return points
    if len(set(ids)) != len(ids) or sorted(ids) != list(range(1, len(ids) + 1)):
        if verbose:
            print("  [点位] id 不是 1..N 的排列（%s…）→ 保持服务端下发顺序"
                  % ",".join(str(x) for x in ids[:6]))
        return points
    order = sorted(range(len(points)), key=lambda k: ids[k])
    if order == list(range(len(points))):
        if verbose:
            print("  [点位] id 1..%d 与下发顺序一致" % len(ids))
        return points
    if verbose:
        print("  [点位] 按 id 重排：下发 %s → 跑动顺序 %s"
              % (",".join(str(x) for x in ids),
                 ",".join(str(ids[k]) for k in order)))
    return [points[k] for k in order]


def to_wgs_points(points: list) -> list:
    import swobs
    out = []
    for p in points or []:
        q = dict(p)
        if q.get("_crs") == "wgs84":        
            out.append(q)
            continue
        try:
            la, lo = float(p["lat"]), float(p["lon"])
        except (KeyError, TypeError, ValueError):
            la = lo = None
        glat, glon = p.get("glat", p.get("gLat")), p.get("glon", p.get("gLng"))
        try:
            gcj = ((float(glat), float(glon))
                   if glat is not None and glon is not None else None)
        except (TypeError, ValueError):
            gcj = None
        if gcj is None:
            if la is None:
                out.append(q)               
                continue

            gcj = swobs.bd09_to_gcj02(la, lo)
        wlat, wlon = swobs.gcj02_to_wgs84(gcj[0], gcj[1])
        q["lat"], q["lon"] = wlat, wlon
        q["gcj_lat"], q["gcj_lon"] = gcj[0], gcj[1]   
        q["bd09_lat"], q["bd09_lon"] = la, lo         
        q["_crs"] = "wgs84"
        out.append(q)
    return out





def _gen_cmd():



    return ["run_gen"]

















START_MODE_CHOICES = ("tail", "arc")
START_MODE_ENV = "RGEN_TRACK_START_MODE"




START_MODE_SETTING_KEY = "start_mode"
START_MODE_DEFAULT = ""         
_CUR_START_MODE = None          


def pick_start_mode(rng=None) -> str:
    forced = (os.environ.get(START_MODE_ENV) or "").strip().lower()
    if forced in START_MODE_CHOICES:
        return forced
    return (rng or random).choice(START_MODE_CHOICES)


def _track_tail_m(mode: str = None) -> float:
    m = (mode or _CUR_START_MODE or "tail").strip().lower()
    if m == "arc":
        return 0.0
    try:
        gp = os.path.join(HERE, "generator")
        if gp not in sys.path:
            sys.path.insert(0, gp)
        from rungen import route as _rt
        return max(0.0, float(_rt.TRACK_START_TAIL_M))
    except Exception:
        return 0.0













_CLOCK_OFFSET_MS = 0


def set_clock_offset(ms) -> int:
    global _CLOCK_OFFSET_MS
    try:
        _CLOCK_OFFSET_MS = int(ms or 0)
    except (TypeError, ValueError):
        _CLOCK_OFFSET_MS = 0
    return _CLOCK_OFFSET_MS


def clock_offset_ms() -> int:
    return int(_CLOCK_OFFSET_MS)


def calibrated_now() -> float:
    return time.time() + _CLOCK_OFFSET_MS / 1000.0


def _fmt_start(dt=None) -> str:
    if dt is None:
        t = time.localtime(calibrated_now() - 300)
    else:
        t = dt
    return time.strftime("%Y-%m-%d %H:%M:%S", t)


def _cad_range_args(cad_min, cad_max) -> list:
    out = []
    if cad_min and float(cad_min) > 0:
        out += ["--cad-min", "%g" % float(cad_min)]
    if cad_max and float(cad_max) > 0:
        out += ["--cad-max", "%g" % float(cad_max)]
    return out


def _pace_range_args(pace_fast, pace_slow) -> list:
    out = []
    try:
        f, sl = float(pace_fast or 0), float(pace_slow or 0)
    except (TypeError, ValueError):
        return out
    if 0 < f < sl:
        out += ["--pace-fast", "%g" % f, "--pace-slow", "%g" % sl]
    return out


def gen_free_track(campus_lat: float, campus_lon: float, dist_km: float,
                   *, start: str = None, pace: str = "5:40",
                   cadence: int = 0, seed: int = 0, outdir: str = None,
                   ele_base: float = None,
                   cad_min: float = None, cad_max: float = None,
                   pace_fast: float = None, pace_slow: float = None,
                   verbose: bool = True) -> str:
    outdir = outdir or os.path.join(paths.data_dir(), "generator", "output")
    cmd = _gen_cmd() + [
        "--dist", "%.2f" % dist_km,
        "--start", start or _fmt_start(),
        "--lat", "%.6f" % campus_lat,
        "--lon", "%.6f" % campus_lon,
        "--mode", "loop",
        "--pace", pace,
        "--outdir", outdir,
    ]
    if ele_base is not None:
        cmd += ["--ele-base", "%g" % float(ele_base)]
    cmd += _cad_range_args(cad_min, cad_max)
    cmd += _pace_range_args(pace_fast, pace_slow)
    if cadence:
        cmd += ["--cadence", str(cadence)]
    if seed:
        cmd += ["--seed", str(seed)]
    if verbose:
        print("  [生成] 自由跑 环形 %.2fkm @ 校区(%.6f, %.6f)"
              % (dist_km, campus_lat, campus_lon))
    return _run_gen(cmd, outdir, verbose)


ANCHOR_MIN_CLEAR_M = 25.0   
ANCHOR_ON_RING = True       


def _pick_anchor(use: list, verbose: bool = True) -> dict:
    n = len(use)
    if n == 0:
        raise ValueError("打卡点为空")


    lat0 = sum(p["lat"] for p in use) / n
    lon0 = sum(p["lon"] for p in use) / n
    kx = math.cos(math.radians(lat0))

    def _ll2xy(la, lo):
        return (math.radians(lo - lon0) * EARTH_R * kx,
                math.radians(la - lat0) * EARTH_R)

    def _xy2ll(x, y):
        return (lat0 + math.degrees(y / EARTH_R),
                lon0 + math.degrees(x / (EARTH_R * kx)))

    xy = [_ll2xy(p["lat"], p["lon"]) for p in use]
    cx = sum(q[0] for q in xy) / n
    cy = sum(q[1] for q in xy) / n

    if ANCHOR_ON_RING and n >= 3:
        ang = [math.atan2(q[1] - cy, q[0] - cx) for q in xy]
        rad = [math.hypot(q[0] - cx, q[1] - cy) for q in xy]
        idx = sorted(range(n), key=lambda k: ang[k])
        gaps = [(ang[idx[(k + 1) % n]] - ang[idx[k]]) % (2 * math.pi)
                for k in range(n)]
        gi = max(range(n), key=lambda k: gaps[k])
        mid = ang[idx[gi]] + gaps[gi] / 2.0
        i0, i1 = idx[gi], idx[(gi + 1) % n]
        r_loc = (rad[i0] + rad[i1]) / 2.0
        ax, ay = cx + r_loc * math.cos(mid), cy + r_loc * math.sin(mid)
        alat, alon = _xy2ll(ax, ay)
        d = min(haversine(alat, alon, p["lat"], p["lon"]) for p in use)
        if d >= ANCHOR_MIN_CLEAR_M:
            if verbose:
                print("  [起点] 落在闭环上（最大角空隙 %.0f°，距最近打卡点 %.1fm）"
                      % (math.degrees(gaps[gi]), d))
            return {"pointName": "起点", "lat": alat, "lon": alon,
                    "radius": use[0].get("radius", 15.0)}
        if verbose:
            print("  [起点] ⚠ 环上落点距最近打卡点仅 %.1fm（< %.0fm），退回质心"
                  % (d, ANCHOR_MIN_CLEAR_M))


    d = min(haversine(lat0, lon0, p["lat"], p["lon"]) for p in use)
    if d < ANCHOR_MIN_CLEAR_M:
        if verbose:
            print("  [起点] ⚠ 质心距最近打卡点仅 %.1fm（< %.0fm），回退到首个打卡点"
                  % (d, ANCHOR_MIN_CLEAR_M))
        return use[0]
    if verbose:
        print("  [起点] 取打卡点质心，距最近打卡点 %.1fm（避开“起”图钉遮挡）" % d)
    return {"pointName": "起点", "lat": lat0, "lon": lon0,
            "radius": use[0].get("radius", 15.0)}


def fit_wgs_points(points: list, unid: int = 0, shape: str = "track",
                   area_id: int = -1) -> list:
    raw = route_points(points)
    if shape == "track":
        raw = pool_points(raw, unid, area_id=area_id)
    return _drop_far_points(to_wgs_points(raw))



FIT_MAX_SPREAD_M = 5000.0


def _drop_far_points(wps: list, max_m: float = FIT_MAX_SPREAD_M) -> list:
    if len(wps) <= 3:
        return wps

    def _ll(p):
        if isinstance(p, dict):
            return float(p.get("lat")), float(p.get("lon"))
        return float(p[0]), float(p[1])

    try:
        pts = [_ll(p) for p in wps]
    except (TypeError, ValueError, KeyError, IndexError):
        return wps




    mlat, mlon, best = pts[0][0], pts[0][1], float("inf")
    for la, lo in pts:
        s = 0.0
        for la2, lo2 in pts:
            s += haversine(la, lo, la2, lo2)
            if s >= best:
                break
        if s < best:
            best, mlat, mlon = s, la, lo
    keep = [p for p, (la, lo) in zip(wps, pts)
            if haversine(mlat, mlon, la, lo) <= max_m]
    return keep if len(keep) >= 3 else wps


def gen_score_track(points: list, dist_km: float, *,
                    start: str = None, pace: str = "5:40",
                    cadence: int = 0, seed: int = 0, outdir: str = None,
                    shape: str = "track", unid: int = 0,
                    straight_m: float = 0.0,
                    start_mode: str = None,
                    ele_base: float = None,
                    keep_order: bool = False,
                    cad_min: float = None, cad_max: float = None,
                    run_area_id: int = -1,
                    pace_fast: float = None, pace_slow: float = None,
                    verbose: bool = True) -> str:
    global _CUR_START_MODE
    if start_mode not in START_MODE_CHOICES:
        start_mode = pick_start_mode()
    _CUR_START_MODE = start_mode

    raw = route_points(points)
    if not raw:
        raise ValueError("计分跑需要打卡点，但点位列表为空")
    use = to_wgs_points(raw)






    fit_raw = raw
    if shape == "track":
        fit_raw = pool_points(raw, unid, area_id=run_area_id)
        if verbose and len(fit_raw) > len(raw):
            print("  [跑道] 按完整点池拟合（%d 个，其中 %d 个本次未下发，"
                  "轨迹仍会经过）" % (len(fit_raw), len(fit_raw) - len(raw)))


    use_fit = fit_wgs_points(points, unid, shape, area_id=run_area_id)

    outdir = outdir or os.path.join(paths.data_dir(), "generator", "output")
    anchor = _pick_anchor(use_fit, verbose=verbose)
    cmd = _gen_cmd() + [
        "--dist", "%.2f" % dist_km,
        "--start", start or _fmt_start(),
        "--lat", "%.6f" % anchor["lat"],
        "--lon", "%.6f" % anchor["lon"],
        "--mode", "loop",
        "--pace", pace,
        "--outdir", outdir,
        "--shape", shape,
    ]
    if straight_m and straight_m > 0:


        cmd += ["--track-straight", "%g" % straight_m]



    cmd += ["--track-start-mode", start_mode]


    if ele_base is not None:
        cmd += ["--ele-base", "%g" % float(ele_base)]


    if keep_order:
        cmd += ["--keep-order"]
    cmd += _cad_range_args(cad_min, cad_max)
    cmd += _pace_range_args(pace_fast, pace_slow)
    for p in use_fit:
        cmd += ["--cp", "%s|%.6f|%.6f|%g"
                % (p["pointName"], p["lat"], p["lon"], p["radius"])]
    if cadence:
        cmd += ["--cadence", str(cadence)]
    if seed:
        cmd += ["--seed", str(seed)]
    if verbose:
        print("  [生成] 计分跑 过 %d 个打卡点 环形 %.2fkm" % (len(use), dist_km))
        print("  [起点] 方案 = %s（%s）"
              % (start_mode,
                 "环外 40m 水平直线接入南侧半圆最底点" if start_mode == "tail"
                 else "不用直线段，直接落在环上（南侧半圆靠西 1/8 圆处）"))
        print("         坐标链：服务端 lat/lon(BD-09) + glat/glon(GCJ)"
              " -> 喂生成器 WGS-84")
        for p in use:
            print("         · %s GCJ(%.6f, %.6f) -> WGS(%.6f, %.6f) r=%gm%s"
                  % (p["pointName"], p.get("gcj_lat", p["lat"]),
                     p.get("gcj_lon", p["lon"]), p["lat"], p["lon"], p["radius"],
                     "  [必经]" if p["isFixed"] == 1 else ""))
    return _run_gen(cmd, outdir, verbose)


def _run_gen(cmd: list, outdir: str, verbose: bool) -> str:
    os.makedirs(outdir, exist_ok=True)
    import contextlib as _ctx
    import io as _io
    import re
    import run_gen as _rg

    old_argv = sys.argv
    sys.argv = list(cmd)            
    buf = _io.StringIO()
    rc = 0
    try:
        with _ctx.redirect_stdout(buf), _ctx.redirect_stderr(buf):
            try:
                _rg.main()
            except SystemExit as e:     
                rc = int(e.code or 0)
    except Exception as e:
        raise RuntimeError("生成器异常: %s" % e)
    finally:
        sys.argv = old_argv

    r_out = buf.getvalue()
    if rc != 0:
        raise RuntimeError("生成器失败(%d):\n%s" % (rc, r_out[-1500:]))

    for line in (r_out or "").splitlines():
        if "JSON" in line and (".json" in line.lower()):



            clean = re.sub(r"\x1b\[[0-9;]*m", "", line)
            idx = clean.find("JSON")
            if idx >= 0:
                p = clean[idx + len("JSON"):].strip()
                if p.lower().endswith(".json"):
                    if not os.path.isabs(p):
                        p = os.path.join(outdir, p)
                    if os.path.exists(p):
                        if verbose:
                            try:
                                t = json.load(open(p, encoding="utf-8"))
                                mm = t.get("metrics") or {}
                                print("  [OK] %s  距离=%.2fkm 用时=%ds 点=%d"
                                      % (os.path.basename(p),
                                         float(mm.get("distance_m") or 0) / 1000.0,
                                         int(float(mm.get("duration_s") or 0)),
                                         len(t.get("points") or [])))
                            except Exception:
                                print("  [OK] %s" % os.path.basename(p))
                        return p
    raise RuntimeError("生成器未产出 JSON：\n%s" % r_out[-1500:])





def _track_gcj(pts: list) -> list:
    import swobs
    return [swobs.wgs84_to_gcj02(float(q["lat"]), float(q["lon"])) for q in pts]






















LOOP_TAIL_GAP_M = 50.0













LOOP_TAIL_GAP_MAX_M = 110.0


























DELIVER_MODE_ENV = "SW_DELIVER_MODE"          
DELIVER_MODE_DEFAULT = 2
DELIVER_MODE_NAMES = {0: "旧（请求+110，近似）",
                      1: "整数圈·零拉伸",
                      2: "严格等于请求"}
EXACT_DELIVER_ENV = "SW_EXACT_DELIVER"        
EXACT_DELIVER_RETRY = int(os.environ.get("SW_EXACT_RETRY", "10"))













CLEAR_FIRST_ENV = "SW_CLEAR_FIRST_M"
CLEAR_FIRST_DEFAULT_M = 15.0                  
CLEAR_FIRST_SLACK_M = float(os.environ.get("SW_CLEAR_FIRST_SLACK", "40"))





SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")


def load_settings() -> dict:
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except Exception:                                    
        return {}


def save_settings(patch: dict) -> dict:
    s = load_settings()
    s.update(patch or {})
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    return s


def deliver_mode_setting() -> int:
    s = load_settings()
    v = s.get("deliver_mode")
    if isinstance(v, bool):                              
        return 1 if v else 0
    if isinstance(v, int) and v in DELIVER_MODE_NAMES:
        return v
    old = s.get("exact_deliver")
    if isinstance(old, bool):
        return 1 if old else 0
    return DELIVER_MODE_DEFAULT


def deliver_mode() -> int:
    raw = (os.environ.get(DELIVER_MODE_ENV) or "").strip()
    if raw in ("0", "1", "2"):
        mode = int(raw)
    else:
        env = (os.environ.get(EXACT_DELIVER_ENV) or "").strip().lower()
        if env in ("1", "true", "yes", "on"):
            mode = 1
        elif env in ("0", "false", "no", "off"):
            mode = 0
        else:
            mode = deliver_mode_setting()
    os.environ["RGEN_TRACK_EXACT_DELIVER"] = "1" if mode in (1, 2) else "0"
    return mode


def start_mode_setting() -> str:
    s = load_settings()
    v = s.get(START_MODE_SETTING_KEY)
    if isinstance(v, str) and v.strip().lower() in START_MODE_CHOICES:
        return v.strip().lower()
    return START_MODE_DEFAULT


def start_mode_choice(rng=None) -> str:
    forced = (os.environ.get(START_MODE_ENV) or "").strip().lower()
    if forced in START_MODE_CHOICES:
        return forced
    s = start_mode_setting()
    if s in START_MODE_CHOICES:
        return s
    return (rng or random).choice(START_MODE_CHOICES)


def _poly_len_path(track_path: str) -> float:
    t = json.load(open(track_path, encoding="utf-8"))
    pts = t.get("points") or []
    return sum(haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                         pts[i]["lat"], pts[i]["lon"])
               for i in range(1, len(pts)))


def _end_clear_m(track_path: str, wps: list) -> float:
    if not wps:
        return 1e9
    t = json.load(open(track_path, encoding="utf-8"))
    pts = t.get("points") or []
    if not pts:
        return -1.0
    e = pts[-1]
    return min(haversine(e["lat"], e["lon"], q[0], q[1]) for q in wps)


def _point_at_dist(pts: list, seg: list, dist: float):
    if not pts or not seg:
        return None
    if dist <= 0:
        return (pts[0]["lat"], pts[0]["lon"])
    if dist >= seg[-1]:
        return (pts[-1]["lat"], pts[-1]["lon"])
    k = 1
    while k < len(pts) - 1 and seg[k] < dist:
        k += 1
    span = seg[k] - seg[k - 1]
    f = 0.0 if span <= 0 else (dist - seg[k - 1]) / span
    return (float(pts[k - 1]["lat"]) + (float(pts[k]["lat"]) - float(pts[k - 1]["lat"])) * f,
            float(pts[k - 1]["lon"]) + (float(pts[k]["lon"]) - float(pts[k - 1]["lon"])) * f)


def _seg_of_points(pts: list) -> list:
    seg = [0.0] * len(pts)
    for i in range(1, len(pts)):
        seg[i] = seg[i - 1] + haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                                        pts[i]["lat"], pts[i]["lon"])
    return seg


def clear_first_m() -> float:
    env = (os.environ.get(CLEAR_FIRST_ENV) or "").strip()
    if env:
        try:
            return max(0.0, float(env))
        except ValueError:
            pass
    v = load_settings().get("clear_first_m")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return max(0.0, float(v))
    return CLEAR_FIRST_DEFAULT_M


def _cut_clear_m(track_path: str, cut_m: float, wps: list) -> float:
    if not wps:
        return 1e9
    t = json.load(open(track_path, encoding="utf-8"))
    pts = t.get("points") or []
    if len(pts) < 3:
        return _end_clear_m(track_path, wps)
    seg = _seg_of_points(pts)
    e = _point_at_dist(pts, seg, seg[-1] - cut_m)
    if e is None:
        return -1.0
    return min(haversine(e[0], e[1], q[0], q[1]) for q in wps)


def clear_first_cut(track_path: str, cut_m: float, wps: list,
                    want_m: float, slack_m: float,
                    min_deliver_m: float = None, verbose: bool = False):
    if not wps or want_m <= 0 or slack_m <= 0:


        return cut_m, _cut_clear_m(track_path, cut_m, wps), 0.0
    t = json.load(open(track_path, encoding="utf-8"))
    pts = t.get("points") or []
    if len(pts) < 3:
        return cut_m, _cut_clear_m(track_path, cut_m, wps), 0.0
    seg = _seg_of_points(pts)
    total = seg[-1]
    if total - cut_m <= 0:
        return cut_m, _cut_clear_m(track_path, cut_m, wps), 0.0

    def _clear(cut):
        e = _point_at_dist(pts, seg, total - cut)
        if e is None:
            return -1.0
        return min(haversine(e[0], e[1], q[0], q[1]) for q in wps)

    c0 = _clear(cut_m)
    if c0 >= want_m:
        return cut_m, c0, 0.0
    d = 1.0
    while d <= slack_m + 1e-9:
        if total - cut_m - d <= 0:
            break

        if (min_deliver_m is not None
                and total - cut_m - d < float(min_deliver_m) - 1e-6):
            break
        c = _clear(cut_m + d)
        if c >= want_m:
            if verbose:
                print("  [净空优先] “终”距最近打卡点 %.1fm(<%.0fm) ⇒ 切量 "
                      "%.1f→%.1fm（**交付退让 %.0fm**；“终”距最近打卡点 %.1fm）"
                      % (c0, want_m, cut_m, cut_m + d, d, c))
            return cut_m + d, c, d
        d += 1.0
    if verbose:
        print("  [净空优先] ⚠ 切量往后 %.0fm 内仍够不着 %.0fm（当前 %.1fm）"
              "⇒ 保持严格交付，不动" % (slack_m, want_m, c0))
    return cut_m, c0, 0.0


def _fmt_pace(sec: float) -> str:
    if not sec or sec <= 0:
        return "-"
    m = int(sec // 60)
    s = int(round(sec - m * 60))
    if s == 60:
        m, s = m + 1, 0
    return "%d'%02d\"" % (m, s)


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec or 0))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d分%02d秒" % (m, s))


def _pace_seconds(text: str) -> float:
    t = str(text or "").strip().replace('"', "").replace("'", ":")
    if ":" in t:
        a, b = t.split(":", 1)
        return float(a) * 60.0 + float(b)
    try:
        return float(t)
    except ValueError:
        return 0.0






_CAD_ANCHOR_V = 2.893
_CAD_ANCHOR_SPM = 166.0
_CAD_SPEED_EXP = 0.25

CAD_FLOOR_DEFAULT = 100.0
CAD_CEIL_DEFAULT = 206.0





_STRIDE_FLOOR_M = 0.62


def _auto_cadence(pace_s: float) -> float:
    v = 1000.0 / max(60.0, float(pace_s or 330.0))
    spm = _CAD_ANCHOR_SPM * (v / _CAD_ANCHOR_V) ** _CAD_SPEED_EXP
    return max(110.0, min(200.0, spm))


def _steps_est(pace_s: float, dist_m: float,
               step_bottom: float = None, step_top: float = None,
               height_cm: float = 172.0) -> float:
    v = 1000.0 / max(1.0, float(pace_s))
    cad = _auto_cadence(pace_s)
    st_floor = float(height_cm) * 0.34          
    st = v / (cad / 60.0) * 100.0
    if st < st_floor:
        cad = v * 6000.0 / st_floor
    lo = float(step_bottom) if step_bottom and float(step_bottom) > 0 else CAD_FLOOR_DEFAULT
    hi = float(step_top) if step_top and float(step_top) > 0 else CAD_CEIL_DEFAULT
    if hi <= lo:
        lo, hi = CAD_FLOOR_DEFAULT, CAD_CEIL_DEFAULT
    cad = max(lo, min(hi, cad))
    return cad / 60.0 * (float(dist_m) * float(pace_s) / 1000.0)




_RULE_SAFE_K = 1.02


def _fit_pace_to_rule(pace: str, deliver_m: float, *,
                      step_top: float = None, step_bottom: float = None,
                      min_run_time: float = None,
                      min_steps: float = None, verbose: bool = True) -> str:
    cur = _pace_seconds(pace)
    if not deliver_m or deliver_m <= 0 or cur <= 0:
        return pace

    need = cur
    why = ""


    if min_run_time and float(min_run_time) > 0:
        p = float(min_run_time) * _RULE_SAFE_K * 1000.0 / float(deliver_m)
        if p > need:
            need = p
            why = "本校 minRunTime %.0f 秒" % float(min_run_time)


    if min_steps and float(min_steps) > 0:







        max_steps = float(deliver_m) / _STRIDE_FLOOR_M
        if float(min_steps) > max_steps:
            if verbose:
                need_m = float(min_steps) * _STRIDE_FLOOR_M
                print("  [步数下限] ⚠ 本校 minSteps %d 步 > %.0f m 的物理上限 %.0f 步"
                      "（步幅下限 %.2f m）⇒ 怎么放慢都达不到。"
                      % (int(min_steps), float(deliver_m), max_steps, _STRIDE_FLOOR_M))
                print("             建议里程 ≥ %.0f m，或改用里程更长的规则；"
                      "本次按原配速生成，交给自检判断。" % need_m)
            return pace


        target = float(min_steps) * 1.003
        if _steps_est(need, deliver_m, step_bottom, step_top) < target:
            lo, hi = need, max(need * 40.0, 3600.0)     
            if _steps_est(hi, deliver_m, step_bottom, step_top) < target:
                if verbose:
                    print("  [步数下限] ⚠ 本校 minSteps %.0f 步："
                          "%.0f m 即使在 %.0f'%.0f\"/km 也只能跑约 %.0f 步 ⇒ 无解。"
                          "建议加大里程或换短程规则。"
                          % (target, deliver_m, hi // 60, hi % 60,
                             _steps_est(hi, deliver_m, step_bottom, step_top)))
                need = hi
                why = "本校 minSteps %.0f 步（无解，已放慢到极限）" % target
            else:
                for _ in range(40):                     
                    mid = (lo + hi) / 2.0
                    if _steps_est(mid, deliver_m, step_bottom, step_top) >= target:
                        hi = mid
                    else:
                        lo = mid
                    if hi - lo < 0.5:
                        break
                need = hi
                why = "本校 minSteps %.0f 步" % target

    if need <= cur + 1e-9:
        return pace

    out = _fmt_pace(need)
    if verbose:
        cond = []
        if min_run_time:
            cond.append("≥ %.0f 秒" % float(min_run_time))
        if min_steps:
            cond.append("≥ %d 步" % int(min_steps))
        print("  [时长/步数下限] %s ⇒ 配速 %s → %s"
              "（%.0f m 需 %s；原配速只有 %.0f 秒 / 约 %.0f 步）"
              % (why, pace, out, float(deliver_m), "、".join(cond),
                 float(deliver_m) * cur / 1000.0,
                 _steps_est(cur, deliver_m, step_bottom, step_top)))
    return out


def _resync_track_meta(t: dict) -> dict:
    pts = t.get("points") or []
    if len(pts) < 2:
        return t

    dist = 0.0
    for i in range(1, len(pts)):
        dist += haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                          pts[i]["lat"], pts[i]["lon"])
    dur = max(0.0, (float(pts[-1].get("ts") or 0)
                    - float(pts[0].get("ts") or 0)) / 1000.0)

    m = t.get("metrics") or {}
    old_d = float(m.get("distance_m") or 0.0)
    old_dur = float(m.get("duration_s") or 0.0)
    m["distance_m"] = round(dist, 2)
    m["duration_s"] = round(dur, 2)
    if dur > 0:
        m["avg_speed_mps"] = round(dist / dur, 4)
    if dist > 0 and dur > 0:
        m["avg_pace_s_per_km"] = round(dur / (dist / 1000.0), 2)

    if old_d > 0:
        m["calories"] = round(float(m.get("calories") or 0.0) * dist / old_d, 1)

    cads = [float(p.get("cadence") or 0.0) for p in pts]
    if cads:
        m["avg_cadence"] = round(sum(cads) / len(cads), 2)
        stc = [float(p.get("stride_cm") or 0.0) for p in pts]
        if stc:
            m["avg_stride_cm"] = round(sum(stc) / len(stc), 2)

        steps = 0.0
        for i in range(len(pts) - 1):
            dt = (float(pts[i + 1].get("ts") or 0) - float(pts[i].get("ts") or 0)) / 1000.0
            if dt > 0:
                steps += cads[i] / 60.0 * dt
        if steps > 0:
            m["total_steps"] = int(round(steps))
    hrs = [int(p.get("hr") or 0) for p in pts]
    if hrs:
        m["avg_heart_rate"] = int(sum(hrs) / len(hrs))
        m["max_heart_rate"] = max(hrs)




    try:
        import swsubmit as _S
        m["total_ascent_m"] = round(_S.total_ascent(pts), 2)



        eles = [round(float(p.get("ele") or 0.0), 2) for p in pts]
        times = [float(p.get("t_rel")) if p.get("t_rel") is not None
                 else float(p.get("ts") or 0) / 1000.0 for p in pts]
        sm = _S._ma_by_time(eles, times, _S.ASC_SMOOTH_S)
        dsc = 0.0
        prev = None
        for v in sm:
            if prev is not None and prev - v > _S.ELE_NOISE_M:
                dsc += prev - v
            prev = v
        m["total_descent_m"] = round(_S.ASC_CAL_K * dsc, 2)
    except Exception:                              
        pass
    t["metrics"] = m


    sp = t.get("splits")
    if isinstance(sp, list) and sp and dist > 0:
        acc, out_sp = 0.0, []
        for s in sp:
            seg = float(s.get("distance_m") or 0.0)
            if acc >= dist - 0.5:
                break                              
            if acc + seg > dist + 0.5:             
                frac = (dist - acc) / seg if seg > 0 else 0.0
                s = dict(s)
                s["distance_m"] = round(dist - acc, 1)
                if s.get("time_s") is not None:
                    t_s = float(s["time_s"]) * frac
                    s["time_s"] = round(t_s, 1)
                    if t_s > 0:
                        s["pace_s_per_km"] = round(t_s / ((dist - acc) / 1000.0), 2)
                        s["pace"] = _fmt_pace(s["pace_s_per_km"])
                        s["time"] = _fmt_dur(t_s)
                s["partial"] = True
            out_sp.append(s)
            acc += seg
        if out_sp:
            t["splits"] = out_sp


    sm = t.get("summary")
    if isinstance(sm, dict):
        sm["总距离"] = "%.2f km" % (dist / 1000.0)
        sm["总时长"] = _fmt_dur(dur)
        sm["轨迹点数"] = len(pts)
        if dur > 0 and dist > 0:
            sm["平均配速"] = _fmt_pace(dur / (dist / 1000.0)) + " /km"
            sm["平均速度"] = "%.2f m/s (%.1f km/h)" % (dist / dur, dist / dur * 3.6)
        if "总步数" in sm and m.get("total_steps"):
            sm["总步数"] = "%d 步" % int(m["total_steps"])
        if "累计爬升" in sm and m.get("total_ascent_m") is not None:
            sm["累计爬升"] = "%.1f m" % float(m["total_ascent_m"])
        if "累计下降" in sm and m.get("total_descent_m") is not None:
            sm["累计下降"] = "%.1f m" % float(m["total_descent_m"])
        if "消耗热量" in sm and m.get("calories") is not None:
            sm["消耗热量"] = "%.0f kcal" % float(m["calories"])
        if "平均步频" in sm and m.get("avg_cadence") is not None:
            sm["平均步频"] = "%.1f 步/分" % float(m["avg_cadence"])
        if "平均步幅" in sm and m.get("avg_stride_cm") is not None:
            sm["平均步幅"] = "%.1f cm" % float(m["avg_stride_cm"])
        if "平均心率" in sm and m.get("avg_heart_rate") is not None:
            sm["平均心率"] = "%d bpm" % int(m["avg_heart_rate"])
        if "最高心率" in sm and m.get("max_heart_rate") is not None:
            sm["最高心率"] = "%d bpm" % int(m["max_heart_rate"])
        if len(pts) >= 2:
            sm["结束时间"] = time.strftime("%Y-%m-%d %H:%M:%S",
                                           time.localtime(float(pts[-1]["ts"]) / 1000.0))
    return t


def open_loop_tail(path: str, gap_m: float = LOOP_TAIL_GAP_M,
                   clear_points: list = None, verbose: bool = True) -> dict:
    t = json.load(open(path, encoding="utf-8"))
    pts = t.get("points") or []
    rep = {"before_m": None, "after_m": None, "dropped": 0,
           "points": len(pts)}
    if len(pts) < 3:
        return rep
    rep["before_m"] = haversine(pts[0]["lat"], pts[0]["lon"],
                                pts[-1]["lat"], pts[-1]["lon"])
    if rep["before_m"] >= gap_m:
        rep["after_m"] = rep["before_m"]
        return rep


    seg = [0.0] * len(pts)
    for i in range(1, len(pts)):
        seg[i] = seg[i - 1] + haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                                        pts[i]["lat"], pts[i]["lon"])





    if clear_points:
        cand = [c for c in clear_points if "lat" in c and "lon" in c]
        if cand:
            def _clear(pp):
                if pp is None:
                    return -1.0
                return min(haversine(pp[0], pp[1], q["lat"], q["lon"])
                           for q in cand)

            cur_d = _clear(_point_at_dist(pts, seg, seg[-1] - gap_m))
            best_g, best_d = gap_m, cur_d





            gs = []
            g = gap_m + 5.0
            while g <= LOOP_TAIL_GAP_MAX_M - 1e-9:
                gs.append(g)
                g += 5.0
            gs.append(LOOP_TAIL_GAP_MAX_M)
            for g in gs:
                d = _clear(_point_at_dist(pts, seg, seg[-1] - g))
                if d > best_d + 1e-6:
                    best_d, best_g = d, g






            if best_g > gap_m and best_d > cur_d + 1e-6:
                if verbose:
                    tag = "" if best_d >= ANCHOR_MIN_CLEAR_M else "  ⚠ 仍 <%.0fm" % ANCHOR_MIN_CLEAR_M
                    print("  [留口] 终距最近打卡点 %.1fm(<%.0fm) ⇒ 回退 %.0fm→%.0fm"
                          "（终距最近打卡点 %.1fm）%s"
                          % (cur_d, ANCHOR_MIN_CLEAR_M, gap_m, best_g, best_d, tag))
                gap_m = best_g
            elif verbose and cur_d < ANCHOR_MIN_CLEAR_M:
                print("  [留口] ⚠ 扫遍 %.0f~%.0fm 仍找不到让“终”离打卡点"
                      "≥%.0fm 的回退距离（当前 %.1fm）"
                      % (LOOP_TAIL_GAP_M, LOOP_TAIL_GAP_MAX_M,
                         ANCHOR_MIN_CLEAR_M, best_d))

    target = seg[-1] - gap_m
    if target <= 0:

        keep = [pts[0], dict(pts[-1])]
        for i, p in enumerate(keep):
            p["i"] = i
        t["points"] = keep
        _resync_track_meta(t)          
        json.dump(t, open(path, "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        rep["points"] = len(keep)
        rep["dropped"] = len(pts) - len(keep)
        rep["after_m"] = haversine(keep[0]["lat"], keep[0]["lon"],
                                   keep[-1]["lat"], keep[-1]["lon"])
        if verbose:
            print("  [留口] 轨迹总长 %.0fm < %.0fm，只留首末两点"
                  % (seg[-1], gap_m))
        return rep

    k = 1
    while k < len(pts) - 1 and seg[k] < target:
        k += 1
    span = seg[k] - seg[k - 1]
    f = 0.0 if span <= 0 else (target - seg[k - 1]) / span

    def _lerp(a, b):
        return float(a) + (float(b) - float(a)) * f

    tail = dict(pts[k])                     
    tail["lat"] = _lerp(pts[k - 1]["lat"], pts[k]["lat"])
    tail["lon"] = _lerp(pts[k - 1]["lon"], pts[k]["lon"])
    tail["ts"] = int(round(_lerp(pts[k - 1]["ts"], pts[k]["ts"])))
    if "time" in tail:                      
        tail["time"] = time.strftime("%H:%M:%S",
                                     time.localtime(tail["ts"] / 1000.0))
    if "ele" in tail:
        tail["ele"] = _lerp(pts[k - 1].get("ele", 0), pts[k].get("ele", 0))
    if "dist" in tail:
        tail["dist"] = _lerp(pts[k - 1].get("dist", 0), pts[k].get("dist", 0))

    keep = pts[:k] + [tail]                 
    rep["dropped"] = len(pts) - len(keep)
    for i, p in enumerate(keep):            
        p["i"] = i
    t["points"] = keep
    _resync_track_meta(t)              
    json.dump(t, open(path, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    rep["points"] = len(keep)
    rep["after_m"] = haversine(keep[0]["lat"], keep[0]["lon"],
                               keep[-1]["lat"], keep[-1]["lon"])
    if verbose:
        print("  [留口] 闭环末点沿路径回退 %.0fm：首末 %.2fm → %.2fm"
              % (gap_m, rep["before_m"], rep["after_m"]))
    return rep


def _shape_hint(shape: str) -> str:
    if shape == "track":
        return "（该校区点位不是田径场布局，试试 --shape ellipse）"
    return ""


def verify_track(path: str, points: list = None, verbose: bool = True) -> dict:
    t = json.load(open(path, encoding="utf-8"))
    pts = t.get("points") or []
    rep = {"points": len(pts), "hits": [], "closed": False,
           "closed_gap_m": None, "ok": False}
    if pts:
        rep["closed_gap_m"] = haversine(pts[0]["lat"], pts[0]["lon"],
                                        pts[-1]["lat"], pts[-1]["lon"])










        rep["closed"] = rep["closed_gap_m"] < 20.0
    if points:







        need = to_wgs_points(list(points))           
        gcj_pts = _track_gcj(pts) if pts else []
        allok = True
        for p in need:
            d_wgs = (min(haversine(p["lat"], p["lon"], q["lat"], q["lon"])
                         for q in pts) if pts else 1e9)

            gla, glo = p.get("gcj_lat"), p.get("gcj_lon")
            if gcj_pts and gla is not None:
                d = min(haversine(gla, glo, q[0], q[1]) for q in gcj_pts)
            else:
                d = d_wgs
            hit = d <= max(p["radius"], 20)
            allok &= hit
            rep["hits"].append({"name": p["pointName"], "dist_m": round(d, 2),
                                "dist_wgs_m": round(d_wgs, 2), "hit": hit})
        rep["ok"] = allok and rep["closed"]
    else:
        rep["ok"] = rep["closed"]
    if verbose:
        for h in rep["hits"]:
            print("      %s %s  距点(GCJ提交) %.1fm   本地WGS %.1fm"
                  % ("OK " if h["hit"] else "MISS", h["name"], h["dist_m"],
                     h["dist_wgs_m"]))
        print("      闭合: %s (首末相距 %s m)"
              % ("是" if rep["closed"] else "否",
                 "%.1f" % rep["closed_gap_m"] if rep["closed_gap_m"] is not None else "-"))
    return rep





DRAWN_MIN_KM = 2.0            

DRAWN_MAX_KM = 8.0            
DRAWN_PACE_MIN = 150.0        
DRAWN_PACE_MAX = 900.0        
DRAWN_STEP_MAX_M = 120.0      
DRAWN_CLOSED_GAP_M = 20.0     
ROUTE_DIR = os.path.join(DATA_DIR, "routes")


def normalize_route_points(raw, *, closed=None):
    cl = closed
    if isinstance(raw, dict):
        if cl is None and isinstance(raw.get("closed"), bool):
            cl = raw["closed"]
        if str(raw.get("type") or "").lower() == "linestring":

            seq = []
            for c in (raw.get("coordinates") or []):
                try:
                    seq.append([c[1], c[0]])
                except (TypeError, IndexError):
                    continue
            raw = seq
        else:
            seq = None
            for k in ("points", "polyline", "coords", "route", "path", "line"):
                if isinstance(raw.get(k), (list, tuple)):
                    seq = raw[k]
                    break
            raw = seq or []
    pts = []
    for it in raw or []:
        try:
            if isinstance(it, dict):
                la = float(it["lat"] if "lat" in it else it["latitude"])
                lo = it["lon"] if "lon" in it else it.get("lng", it.get("longitude"))
                lo = float(lo)
            elif isinstance(it, (list, tuple)) and len(it) >= 2:
                la, lo = float(it[0]), float(it[1])
            else:
                continue
        except (TypeError, ValueError, KeyError):
            continue
        if not (-90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0):
            continue
        if abs(la) < 1e-9 and abs(lo) < 1e-9:      
            continue
        pts.append((la, lo))
    return pts, cl


def _local_xy(pts):
    la0, lo0 = pts[0][0], pts[0][1]
    kx = math.cos(math.radians(la0))
    k = math.radians(1.0) * EARTH_R
    return [((lo - lo0) * k * kx, (la - la0) * k) for la, lo in pts]


def _self_cross_count(latlon, limit: int = 300) -> int:
    n0 = len(latlon)
    if n0 < 4:
        return 0
    k = max(1, n0 // limit)
    xy = _local_xy([latlon[i] for i in range(0, n0, k)])
    n = len(xy)
    if n < 4:
        return 0

    def _cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def _cross(p1, p2, p3, p4):
        d1, d2 = _cr(p3, p4, p1), _cr(p3, p4, p2)
        d3, d4 = _cr(p1, p2, p3), _cr(p1, p2, p4)
        return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))

    cnt = 0
    for i in range(n - 1):
        for j in range(i + 2, n - 1):
            if i == 0 and j == n - 2:      
                continue
            if _cross(xy[i], xy[i + 1], xy[j], xy[j + 1]):
                cnt += 1
    return cnt


def order_points_by_track(points: list, track_path: str, *,
                          verbose: bool = True) -> list:
    pts = list(points or [])
    if len(pts) < 2 or not track_path:
        return pts
    try:
        with open(track_path, "r", encoding="utf-8") as f:
            t = json.load(f)
    except Exception:
        return pts
    tl = t.get("points") or []
    if len(tl) < 2:
        return pts
    try:
        gcj = _track_gcj(tl)
    except Exception:
        return pts
    need = to_wgs_points(pts)
    scored = []
    for idx, p in enumerate(need):
        try:
            gla = float(p["gcj_lat"])
            glo = float(p["gcj_lon"])
        except (KeyError, TypeError, ValueError):
            scored.append((1, 10 ** 9, idx))
            continue
        thr = max(float(p.get("radius") or 15.0), 20.0)
        hit_at = None
        for j, (qlat, qlon) in enumerate(gcj):
            if haversine(gla, glo, qlat, qlon) <= thr:
                hit_at = j
                break
        scored.append((0 if hit_at is not None else 1,
                       hit_at if hit_at is not None else 10 ** 9, idx))
    scored.sort()
    order = [x[2] for x in scored]
    if order == list(range(len(pts))):
        return pts
    out = [pts[i] for i in order]
    if verbose:
        print("  [顺序·手画] 按实际经过顺序重排提交点位：%s → %s"
              % ("、".join(str(p.get("pointName") or "?") for p in pts),
                 "、".join(str(p.get("pointName") or "?") for p in out)))
    return out


def verify_drawn(path: str, points: list = None, *, closed: bool = None,
                 min_km: float = None, verbose: bool = True) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            t = json.load(f)
    except Exception as e:
        raise RuntimeError("轨迹 JSON 读不了：%s (%s)" % (path, e))
    tl = t.get("points") or []
    mm = t.get("metrics") or {}
    rep = {"points": len(tl),
           "distance_m": float(mm.get("distance_m") or 0.0),
           "duration_s": float(mm.get("duration_s") or 0.0),
           "pace_s_per_km": float(mm.get("avg_pace_s_per_km") or 0.0),
           "closed": bool(closed), "closed_gap_m": None,
           "step_min_m": None, "step_max_m": 0.0, "self_cross": 0,
           "hits": [], "warn": [], "notes": [], "ok": False}

    if len(tl) < 3:
        rep["warn"].append("轨迹点只有 %d 个，生成失败" % len(tl))
        rep["ok"] = False
        return rep

    ll = [(float(p["lat"]), float(p["lon"])) for p in tl]
    dist = rep["distance_m"]
    if dist <= 0:
        dist = sum(haversine(ll[i][0], ll[i][1], ll[i + 1][0], ll[i + 1][1])
                   for i in range(len(ll) - 1))
        rep["distance_m"] = dist
    dur = rep["duration_s"]
    if dur <= 0:
        try:
            dur = (float(tl[-1]["ts"]) - float(tl[0]["ts"])) / 1000.0
            rep["duration_s"] = dur
        except (KeyError, TypeError, ValueError):
            dur = 0.0
    if dur > 0 and dist > 0:
        rep["pace_s_per_km"] = dur / (dist / 1000.0)


    steps = [haversine(ll[i][0], ll[i][1], ll[i + 1][0], ll[i + 1][1])
             for i in range(len(ll) - 1)]
    if steps:
        rep["step_max_m"] = round(max(steps), 2)
        rep["step_min_m"] = round(min(steps), 2)


    gap = haversine(ll[0][0], ll[0][1], ll[-1][0], ll[-1][1])
    rep["closed_gap_m"] = round(gap, 2)
    if rep["closed"] and gap > DRAWN_CLOSED_GAP_M:
        rep["warn"].append("闭环没闭上：首末相距 %.1fm（上限 %.0fm）"
                           % (gap, DRAWN_CLOSED_GAP_M))
    rep["self_cross"] = _self_cross_count(ll)
    if rep["self_cross"]:
        rep["notes"].append("路线自交 %d 处（绕花坛/折返重叠可忽略）" % rep["self_cross"])


    _min_km = DRAWN_MIN_KM if min_km is None else max(0.0, float(min_km))
    if dist < _min_km * 1000.0:
        rep["warn"].append("里程 %.2fkm 少于本校最低里程 %.2fkm，服务端会判定无效"
                           % (dist / 1000.0, _min_km))
    elif dist > DRAWN_MAX_KM * 1000.0:
        rep["warn"].append("里程 %.2fkm 超过 %.1fkm，成绩异常风险高"
                           % (dist / 1000.0, DRAWN_MAX_KM))
    pace = rep["pace_s_per_km"]
    if pace and not (DRAWN_PACE_MIN <= pace <= DRAWN_PACE_MAX):
        rep["warn"].append("平均配速 %s 不合理（允许 2'30\"~15'00\"）" % _fmt_pace(pace))
    if rep["step_max_m"] and rep["step_max_m"] > DRAWN_STEP_MAX_M:
        rep["warn"].append("相邻轨迹点最大间距 %.0fm（>%.0fm），像断档"
                           % (rep["step_max_m"], DRAWN_STEP_MAX_M))
    if rep["step_min_m"] is not None and rep["step_min_m"] < 0.4:
        rep["notes"].append("有相邻点距仅 %.2fm，原地抖动" % rep["step_min_m"])


    if points:
        vr = verify_track(path, points, verbose=False)
        rep["hits"] = vr.get("hits") or []
        miss = [h["name"] for h in rep["hits"] if not h["hit"]]
        if miss:
            rep["warn"].append("打卡点没经过：%s" % "、".join(miss))

    rep["ok"] = not rep["warn"]
    if verbose:
        print("  [校验·手画] %.2fkm / %d 点 / 配速 %s / 闭环 %s(%.1fm) / 自交 %d"
              % (rep["distance_m"] / 1000.0, rep["points"],
                 _fmt_pace(rep["pace_s_per_km"]) if rep["pace_s_per_km"] else "-",
                 "是" if rep["closed"] else "否",
                 rep["closed_gap_m"] if rep["closed_gap_m"] is not None else -1,
                 rep["self_cross"]))
        for h in rep["hits"]:
            print("      %s %s  距点 %.1fm"
                  % ("OK " if h["hit"] else "MISS", h["name"], h["dist_m"]))
        for w in rep["warn"]:
            print("      ✗ %s" % w)
        for w in rep["notes"]:
            print("      · %s" % w)
    return rep


def prefetch_points(c, lat: float, lon: float, unid: int, *,
                    pool: bool = True, force: bool = False,
                    verbose: bool = True, run_area_id: int = -1) -> dict:
    pts, src = get_points(c, lat, lon, unid, force=force, verbose=verbose,
                          run_area_id=run_area_id)
    wgs = to_wgs_points(pts) if pts else []
    mixed = (pool_points(pts, unid, area_id=run_area_id)
             if (pool and pts) else list(pts))
    mixed_wgs = to_wgs_points(mixed) if mixed else []
    rep = {"points": pts, "wgs": wgs, "pool": mixed, "pool_wgs": mixed_wgs,
           "source": src, "ts": int(time.time()),
           "stale": src in ("cache", "rate-limited"),
           "count": len(pts), "pool_count": len(mixed)}
    if verbose:
        print("  [打卡点] %d 个（来源 %s%s）；整池 %d 个"
              % (len(pts), src, "，可能过期" if rep["stale"] else "",
                 len(mixed)))
    return rep


def prep_drawn(c, mode: str, route_path: str = None, *,
               route_points=None, dist_km: float = None,
               campus_lat: float = None, campus_lon: float = None,
               unid: int = 0, start: str = None, pace: str = "5:40",
               cadence: int = 0, seed: int = 0, outdir: str = None,
               force_points: bool = False, points_snapshot: list = None,
               closed: bool = None, ele_base: float = None,
               snap: bool = True, min_deliver_m: float = None,
               step_bottom: float = None, step_top: float = None,
               min_run_time: float = None, min_steps: float = None,
               run_area_id: int = -1,
               pace_fast: float = None, pace_slow: float = None,
               verbose: bool = True) -> dict:
    mode = (mode or "free").lower()
    if mode not in ("free", "score"):
        raise ValueError("mode 必须是 free 或 score")
    outdir = outdir or os.path.join(DATA_DIR, "generator", "output")
    os.makedirs(outdir, exist_ok=True)
    res = {"mode": mode, "track": None, "points": [], "warn": None, "drawn": {}}


    if route_points is None:
        if not route_path:
            raise RuntimeError("没给路线：需要 route_path 或 route_points")
        if not os.path.isfile(route_path):
            raise RuntimeError("路线文件不存在：%s" % route_path)
        try:
            with open(route_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            raise RuntimeError("路线文件解析失败：%s (%s)" % (route_path, e))
        route_points, closed = normalize_route_points(raw, closed=closed)
    else:
        route_points, closed = normalize_route_points(route_points, closed=closed)
    if len(route_points) < 3:
        raise RuntimeError("手画路线至少需要 3 个点（收到 %d 个）" % len(route_points))


    dedup = [route_points[0]]
    for p in route_points[1:]:
        if haversine(p[0], p[1], dedup[-1][0], dedup[-1][1]) >= 1.0:
            dedup.append(p)
    need_closed = haversine(dedup[0][0], dedup[0][1],
                            dedup[-1][0], dedup[-1][1]) <= DRAWN_CLOSED_GAP_M
    if closed is None:
        closed = need_closed if len(dedup) >= 3 else True
    if len(dedup) < 3:
        raise RuntimeError("手画路线去重后只剩 %d 个点，请画大一点" % len(dedup))
    route_points = dedup

    if verbose:
        print("--- 模式: %s（自定义绘制路线）---"
              % ("计分跑" if mode == "score" else "自由跑"))
        print("  路线 %d 点，%s" % (len(route_points),
                                   "闭环" if closed else "开放（点到点）"))


    rp = os.path.join(outdir, "drawn_route.json")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump({"closed": bool(closed),
                   "points": [[round(a, 7), round(b, 7)] for a, b in route_points]},
                  f, ensure_ascii=False, indent=1)
    la0, lo0 = route_points[0]


    cps = []
    if mode == "score":
        pts = list(points_snapshot or [])
        if not pts:
            if campus_lat is None or campus_lon is None:
                raise ValueError("计分跑需要打卡点：请先预取，或给 --campus-lat/--campus-lon")
            pts, src = get_points(c, campus_lat, campus_lon, unid,
                                  force=force_points, verbose=verbose,
                                  run_area_id=run_area_id)
            if verbose:
                print("  打卡点来源 %s（本次下发 %d 个）" % (src, len(pts)))
        if not pts:
            raise RuntimeError("没取到打卡点 —— 计分跑无法提交，建议 --mode free")
        res["points"] = pts                       
        cps = to_wgs_points(pool_points(pts, unid, area_id=run_area_id))   
        if verbose:
            print(("  按整池吸附：%d 个打卡点" if snap
                   else "  已关闭打卡点吸附：%d 个点只做校验，不改线") % len(cps))


    cmd = _gen_cmd() + [
        "--route", rp,
        "--start", start or _fmt_start(),
        "--lat", "%.6f" % la0,
        "--lon", "%.6f" % lo0,
        "--pace", pace,
        "--outdir", outdir,
    ]
    if closed:
        cmd += ["--route-closed", "--mode", "loop"]
    else:
        cmd += ["--route-open", "--mode", "p2p",
                "--end-lat", "%.6f" % route_points[-1][0],
                "--end-lon", "%.6f" % route_points[-1][1]]
    if dist_km:

        cmd += ["--dist", "%.2f" % float(dist_km)]
    for q in cps:
        cmd += ["--cp", "%s|%.7f|%.7f|%.0f"
                % (q["pointName"], q["lat"], q["lon"], float(q.get("radius") or 15))]
    if not snap:

        cmd += ["--no-snap"]



    cmd += _cad_range_args(step_bottom, step_top)



    cmd += _pace_range_args(pace_fast, pace_slow)
    if cadence:
        cmd += ["--cadence", str(int(cadence))]
    if seed:
        cmd += ["--seed", str(int(seed))]
    if ele_base is not None:
        cmd += ["--ele-base", "%g" % float(ele_base)]
    res["track"] = _run_gen(cmd, outdir, verbose)





    if mode == "score" and res.get("points"):
        res["points"] = order_points_by_track(res["points"], res["track"],
                                              verbose=verbose)


    rep = verify_drawn(
        res["track"], res["points"] or None, closed=closed,
        min_km=(float(min_deliver_m) / 1000.0 if min_deliver_m else None),
        verbose=verbose)
    res["drawn"] = rep
    res["warn"] = "；".join(rep["warn"]) if rep["warn"] else None
    return res


_WIN_RESERVED = ({"CON", "PRN", "AUX", "NUL"}
                 | {"COM%d" % i for i in range(1, 10)}
                 | {"LPT%d" % i for i in range(1, 10)})


def _route_fname(name: str) -> str:
    s = "".join(ch for ch in str(name or "").strip()
                if ch not in '\\/:*?"<>|\r\n\t' and ord(ch) >= 32)
    s = s.strip(" .")[:60].strip(" .") or "route"
    if s.split(".")[0].upper() in _WIN_RESERVED:
        s = "_" + s
    return s + ".json"


def _route_root() -> str:
    return os.path.realpath(ROUTE_DIR)


def _confine_route(p: str) -> str:
    ap = os.path.realpath(os.path.abspath(str(p or "")))
    root = _route_root()
    try:
        inside = (ap == root) or (os.path.commonpath([root, ap]) == root)
    except ValueError:            
        inside = False
    if not inside or not ap.lower().endswith(".json"):
        raise RuntimeError("路线只能来自路线库（%s）：%s" % (root, p))
    return ap


def save_route(name: str, points, *, closed: bool = True,
               meta: dict = None) -> str:
    os.makedirs(ROUTE_DIR, exist_ok=True)
    pts, _ = normalize_route_points(points, closed=closed)
    if len(pts) < 3:
        raise RuntimeError("路线至少需要 3 个点（收到 %d 个）" % len(pts))
    p = os.path.join(ROUTE_DIR, _route_fname(name))
    doc = {"name": str(name or "").strip() or "route",
           "closed": bool(closed),
           "ts": int(time.time()),
           "points": [[round(a, 7), round(b, 7)] for a, b in pts]}
    _meta = _clean_route_meta(meta)
    if _meta:
        doc["meta"] = _meta
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return p


def route_length_m(points, closed: bool = True) -> float:
    pts = [(float(p[0]), float(p[1])) for p in (points or [])]
    if len(pts) < 2:
        return 0.0
    d = 0.0
    for i in range(1, len(pts)):
        d += haversine(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1])
    if closed and len(pts) > 2:
        d += haversine(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1])
    return d


def _clean_route_meta(meta) -> dict:
    if not isinstance(meta, dict):
        return {}

    def _pts(seq, limit=4000):
        out = []
        try:
            items = list(seq or [])[:limit]
        except TypeError:
            return []
        for p in items:
            try:
                if not isinstance(p, (list, tuple)) or len(p) < 2:
                    continue
                a, b = float(p[0]), float(p[1])
            except (TypeError, ValueError):
                continue
            if -90.0 <= a <= 90.0 and -180.0 <= b <= 180.0:
                out.append([round(a, 7), round(b, 7)])
        return out

    out = {}
    kind = str(meta.get("kind") or "").strip().lower()
    if kind:
        out["kind"] = kind[:24]
    head = _pts(meta.get("head"))
    tail = _pts(meta.get("tail"))
    if head:
        out["head"] = head
    if tail:
        out["tail"] = tail
    trk = meta.get("trk")
    if isinstance(trk, dict):
        t = {}


        sp = trk.get("spec")
        if sp is not None:
            sp = str(sp).strip()[:8]
            if sp:
                t["spec"] = sp
        try:
            for k in ("radius", "dir", "lane", "laps", "startFrac"):
                if trk.get(k) is not None:
                    t[k] = float(trk[k])
            if trk.get("cw") is not None:
                t["cw"] = bool(trk["cw"])
            lat, lon = trk.get("lat"), trk.get("lon")
            if lat is not None and -90.0 <= float(lat) <= 90.0:
                t["lat"] = float(lat)
            if lon is not None and -180.0 <= float(lon) <= 180.0:
                t["lon"] = float(lon)
        except (TypeError, ValueError):
            t.pop("radius", None)
        if t:
            out["trk"] = t
    return out


def list_routes() -> list:
    out = []
    if not os.path.isdir(ROUTE_DIR):
        return out
    for fn in os.listdir(ROUTE_DIR):
        if not fn.lower().endswith(".json"):
            continue
        p = os.path.join(ROUTE_DIR, fn)
        try:
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)



            if isinstance(d, dict):
                closed0 = d.get("closed")
                nm = d.get("name") or os.path.splitext(fn)[0]
                ts = int(d.get("ts") or 0)
                _mk = _clean_route_meta(d.get("meta")).get("kind") or ""
            else:
                closed0, nm, ts, _mk = None, os.path.splitext(fn)[0], 0, ""
            pts, cl = normalize_route_points(d, closed=closed0)
        except Exception:
            continue
        out.append({"name": nm, "file": p, "closed": bool(cl),
                    "ts": ts, "count": len(pts), "kind": _mk,
                    "distance_m": round(route_length_m(pts, bool(cl)), 1)})
    out.sort(key=lambda x: (-x["ts"], x["name"]))
    return out


def load_route(key: str) -> dict:
    p = str(key or "")
    if p and os.path.isfile(p):
        p = _confine_route(p)
    else:
        p = _confine_route(os.path.join(ROUTE_DIR, _route_fname(key)))
    if not os.path.isfile(p):
        raise RuntimeError("路线不存在：%s" % key)
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    pts, cl = normalize_route_points(d, closed=d.get("closed") if isinstance(d, dict) else None)
    return {"name": (d.get("name") if isinstance(d, dict) else None) or key,
            "closed": bool(cl), "points": pts, "file": p,
            "meta": _clean_route_meta(d.get("meta") if isinstance(d, dict) else None)}





def _ensure_track_near(res: dict, lat, lon, max_km: float = 50.0) -> None:
    if lat is None or lon is None:
        return
    path = res.get("track")
    if not path or not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            first = (json.load(f).get("points") or [{}])[0]
        la, lo = float(first["lat"]), float(first["lon"])
    except Exception:
        return
    d_km = haversine(float(lat), float(lon), la, lo) / 1000.0
    if d_km > float(max_km):
        raise RuntimeError(
            "生成的轨迹距校区 %.0f km（坐标可能被解析错，检查打卡点经纬度）" % d_km)


def prepare(c, mode: str, dist_km: float, *, campus_lat: float = None,
            campus_lon: float = None, unid: int = 0, start: str = None,
            pace: str = "5:40", cadence: int = 0, seed: int = 0,
            outdir: str = None, force_points: bool = False,
            shape: str = "track", straight_m: float = 0.0,
            ele_base: float = None, keep_order: bool = False,
            min_deliver_m: float = None,
            step_bottom: float = None, step_top: float = None,
            min_run_time: float = None, min_steps: float = None,
            run_area_id: int = -1,
            pace_fast: float = None, pace_slow: float = None,
            verbose: bool = True) -> dict:
    mode = (mode or "free").lower()
    if mode not in ("free", "score"):
        raise ValueError("mode 必须是 free 或 score")

    campus_lat = campus_lat if campus_lat is not None else getattr(c, "campus_lat", None)
    campus_lon = campus_lon if campus_lon is not None else getattr(c, "campus_lon", None)
    res = {"mode": mode, "track": None, "points": [], "warn": None}








    gap_budget = (LOOP_TAIL_GAP_MAX_M if mode == "score" else LOOP_TAIL_GAP_M)
    gen_km = dist_km + gap_budget / 1000.0



    if min_deliver_m and gen_km * 1000.0 < float(min_deliver_m) + gap_budget:
        gen_km = (float(min_deliver_m) + gap_budget) / 1000.0
        if verbose:
            print("  [最低里程] 本校 minDistance %.0f m ⇒ 生成里程抬到 %.3fkm"
                  % (float(min_deliver_m), gen_km))
    if verbose and gap_budget:
        print("  [留口补偿] 目标 %.3fkm + 留口 %.0fm ⇒ 生成 %.3fkm"
              % (dist_km, gap_budget, gen_km))



    _deliver_m = max(float(dist_km) * 1000.0,
                     float(min_deliver_m) if min_deliver_m else 0.0)
    pace = _fit_pace_to_rule(pace, _deliver_m, step_top=step_top,
                             step_bottom=step_bottom,
                             min_run_time=min_run_time, min_steps=min_steps,
                             verbose=verbose)

    if mode == "free":
        if campus_lat is None or campus_lon is None:
            raise ValueError("自由跑需要校区坐标 --campus-lat/--campus-lon")
        if verbose:
            print("--- 模式: 自由跑（校园范围内，无需打卡点）---")
        res["track"] = gen_free_track(campus_lat, campus_lon, gen_km,
                                      start=start, pace=pace,
                                      cadence=cadence, seed=seed,
                                      outdir=outdir, ele_base=ele_base,
                                      cad_min=step_bottom, cad_max=step_top,
                                      pace_fast=pace_fast, pace_slow=pace_slow,
                                      verbose=verbose)
        if verbose:
            print("  [校验] 闭合性")

        verify_track(res["track"], None, verbose=verbose)
        open_loop_tail(res["track"], verbose=verbose)
        return res


    if verbose:
        print("--- 模式: 计分跑（必须经过打卡点）---")
    pts, src = get_points(c, campus_lat, campus_lon, unid,
                          force=force_points, verbose=verbose,
                          run_area_id=run_area_id)
    if not pts:
        raise RuntimeError("未能获取打卡点（限流或接口异常），请改用 --mode free")

    if campus_lat is not None and campus_lon is not None:


        ok, near, far = reachability(to_wgs_points(pts), campus_lat, campus_lon)
        if verbose:
            print("  [可达性] 最近 %.2fkm 最远 %.2fkm  (阈值 %.0fkm)"
                  % (near, far, REACHABLE_KM))
        if not ok:
            msg = ("打卡点距校区 %.1fkm（最近 %.1fkm），明显不可达 —— "
                   "计分跑无法完成，建议改用 --mode free" % (far, near))
            res["warn"] = msg
            if verbose:
                print("  [!!] %s" % msg)
    if src == "rate-limited":
        res["warn"] = (res["warn"] or "") + " [打卡点接口限流，使用旧缓存]"

    res["points"] = pts




    start_mode = start_mode_choice()
    res["start_mode"] = start_mode
    res["start_mode_setting"] = start_mode_setting()















    if keep_order and shape == "track" and verbose:
        print("  [顺序] 跑道形状按位置排点，--keep-order 对它无效；"
              "要严格按顺序请再加 --shape ellipse")
    dlv_mode = deliver_mode()
    if dlv_mode in (1, 2) and shape == "track":
        gp = os.path.join(HERE, "generator")
        if gp not in sys.path:
            sys.path.insert(0, gp)
        from rungen.route import resolve_deliver, track_gap_floor



        wps = [(q["lat"], q["lon"])
               for q in fit_wgs_points(pts, unid, shape, area_id=run_area_id)]

        gap_floor = track_gap_floor(start_mode)
        deliver_m, laps, ring_m = resolve_deliver(dist_km * 1000.0, wps,
                                                  start_mode=start_mode,
                                                  gap_m=gap_floor,
                                                  quantize=(dlv_mode == 1),
                                                  min_deliver_m=min_deliver_m)
        gen_km = deliver_m / 1000.0          




        _cap_km = max(float(dist_km) * 1.8, float(dist_km) + 0.5)
        if gen_km > _cap_km:
            res["warn"] = (res["warn"] or "") + (
                " [打卡点跨度异常：交付里程被夹回 %.2fkm]" % _cap_km)
            gen_km = _cap_km
            deliver_m = gen_km * 1000.0
        res["deliver_mode"] = dlv_mode
        res["exact_deliver"] = {"mode": dlv_mode,
                                "deliver_m": deliver_m, "laps": laps,
                                "ring_target_m": ring_m, "ring_m": None,
                                "cut_m": None, "gap_floor_m": gap_floor,
                                "min_deliver_m": min_deliver_m}
        if verbose:
            print("  [E1 严格交付] 方案 %d（%s）；请求 %.3fkm ⇒ 交付 %.1f m（%d 圈）"
                  "＝**生成器输入**；目标环长 %.0f m（切量 = %s 留口下限 %.0f m）"
                  % (dlv_mode, DELIVER_MODE_NAMES.get(dlv_mode, "?"),
                     dist_km, deliver_m, laps, ring_m, start_mode, gap_floor))
            if min_deliver_m:
                print("  [E1 严格交付] 交付下限 = 本校 minDistance %.0f m"
                      % float(min_deliver_m))

        want_clear = clear_first_m()
        base_deliver = deliver_m            
        rep, clear, clear_slack, cut_m = None, -1.0, 0.0, 0.0
        for attempt in range(EXACT_DELIVER_RETRY):
            s = seed if (seed or attempt == 0) else random.randrange(1, 2 ** 31 - 1)
            res["track"] = gen_score_track(pts, gen_km, start=start, pace=pace,
                                           cadence=cadence, seed=s,
                                           outdir=outdir, shape=shape, unid=unid,
                                           straight_m=straight_m,
                                           start_mode=start_mode,
                                           ele_base=ele_base,
                                           keep_order=keep_order,
                                           cad_min=step_bottom, cad_max=step_top,
                                           run_area_id=run_area_id,
                                           pace_fast=pace_fast, pace_slow=pace_slow,
                                           verbose=bool(verbose) and attempt == 0)
            rep = verify_track(res["track"], pts,
                               verbose=bool(verbose) and attempt == 0)


            seg_total = _poly_len_path(res["track"])
            cut_m = round(seg_total - base_deliver, 3)
            c0 = _cut_clear_m(res["track"], cut_m, wps)      
            if c0 >= ANCHOR_MIN_CLEAR_M or attempt == EXACT_DELIVER_RETRY - 1:




                cut_m, clear, clear_slack = clear_first_cut(
                    res["track"], cut_m, wps, want_clear, CLEAR_FIRST_SLACK_M,
                    min_deliver_m=min_deliver_m,
                    verbose=bool(verbose))
                deliver_m = base_deliver - clear_slack
                break
            if verbose:
                print("  [E1] 第 %d 次：“终”距最近打卡点 %.1fm < %.0fm ⇒ 换种子重生成"
                      % (attempt + 1, c0, ANCHOR_MIN_CLEAR_M))
        open_loop_tail(res["track"], gap_m=cut_m, clear_points=None, verbose=False)
        res["exact_deliver"]["ring_m"] = round(seg_total, 3)   
        res["exact_deliver"]["cut_m"] = cut_m
        res["exact_deliver"]["clear_m"] = round(clear, 2)
        res["exact_deliver"]["clear_slack_m"] = round(clear_slack, 2)
        res["exact_deliver"]["deliver_m"] = round(deliver_m, 3)
        res["exact_deliver"]["want_clear_m"] = want_clear
        if verbose:
            print("  [E1] 环长 %.1f m − 切量 %.1f m ⇒ 交付 %.1f m（请求 %.1f m，"
                  "净空退让 %.0f m）；“终”距最近打卡点 %.1fm%s"
                  % (res["exact_deliver"]["ring_m"], cut_m,
                     _poly_len_path(res["track"]), dist_km * 1000.0,
                     clear_slack, clear,
                     "" if clear >= want_clear else "  ⚠ 仍 <%.0fm" % want_clear))
        if not rep["ok"]:
            res["warn"] = (res["warn"] or "") + " [轨迹未完全通过必经点/未闭合]" + \
                _shape_hint(shape)
        _ensure_track_near(res, campus_lat, campus_lon)
        return res

    res["track"] = gen_score_track(pts, gen_km, start=start, pace=pace,
                                   cadence=cadence, seed=seed,
                                   outdir=outdir, shape=shape, unid=unid,
                                   straight_m=straight_m,
                                   start_mode=start_mode,
                                   ele_base=ele_base,
                                   keep_order=keep_order,
                                   run_area_id=run_area_id,
                                   pace_fast=pace_fast, pace_slow=pace_slow,
                                   verbose=verbose)
    if verbose:
        print("  [校验] 必经点命中 & 闭合性")

    rep = verify_track(res["track"], pts, verbose=verbose)



    gap_floor = LOOP_TAIL_GAP_M
    if shape == "track":
        gap_floor = min(LOOP_TAIL_GAP_MAX_M,
                        LOOP_TAIL_GAP_M + _track_tail_m(start_mode))

    open_loop_tail(res["track"], gap_m=gap_floor,
                   clear_points=to_wgs_points(pts),
                   verbose=verbose)
    if not rep["ok"]:
        res["warn"] = (res["warn"] or "") + " [轨迹未完全通过必经点/未闭合]" + \
            _shape_hint(shape)
    _ensure_track_near(res, campus_lat, campus_lon)
    return res


def track_start_ms(path: str) -> int:
    t = json.load(open(path, encoding="utf-8"))
    pts = t.get("points") or []
    return int(pts[0]["ts"]) if pts else 0


if __name__ == "__main__":
    import swcli
    ap = __import__("argparse").ArgumentParser(description="双模式轨迹准备")
    ap.add_argument("mode", choices=["free", "score"])
    ap.add_argument("--dist", type=float, default=2.2)
    ap.add_argument("--campus-lat", type=float, default=None)
    ap.add_argument("--campus-lon", type=float, default=None)
    ap.add_argument("--pace", default="5:40")
    ap.add_argument("--force-points", action="store_true")
    a = ap.parse_args()

    cli = swcli.Client()
    unid = int(cli.session.get("unid", 0) or 0)
    import campus
    if a.campus_lat is not None and a.campus_lon is not None:
        lat, lon = float(a.campus_lat), float(a.campus_lon)
    else:
        camp = campus.pick_campus(cli, unid)
        if camp.get("lat") is None or camp.get("lon") is None:
            print("[ERR] 校区坐标未收录（%s）：先在软件里点「地图选点」保存一次，"
                  "或传 --campus-lat --campus-lon" % camp.get("name", "?"))
            sys.exit(1)
        lat, lon = camp["lat"], camp["lon"]
        unid = int(camp.get("unid") or unid or 0)
    print("模式=%s 距离=%.2fkm 校区=(%.6f, %.6f) unid=%s"
          % (a.mode, a.dist, lat, lon, unid))
    out = prepare(cli, a.mode, a.dist, campus_lat=lat, campus_lon=lon,
                  unid=unid, pace=a.pace, force_points=a.force_points)
    print("-" * 60)
    print("轨迹文件 : %s" % out["track"])
    if out["warn"]:
        print("警告     : %s" % out["warn"])
