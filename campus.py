from __future__ import annotations

import json
import math
import os
import threading
import time

import paths







KNOWN_CAMPUS = {











}





DEFAULT_UNID = 0
DEFAULT_CAMPUS = {
    "name": "",
    "lat": 0.0,
    "lon": 0.0,
    "city": "",
    "unid": DEFAULT_UNID,
}


HERE = os.path.dirname(os.path.abspath(__file__))
CAMPUS_FILE = os.path.join(paths.data_dir(), "campus.json")


def load_campus_overrides() -> dict:
    if os.path.exists(CAMPUS_FILE):
        try:
            d = json.load(open(CAMPUS_FILE, encoding="utf-8"))
            if isinstance(d, dict):      
                return d
        except Exception:
            pass
    return {}


def save_campus_overrides(d: dict):
    tmp = CAMPUS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    os.replace(tmp, CAMPUS_FILE)




ACCOUNT_KEY = "_by_account"


def account_of(c) -> str:
    try:
        s = getattr(c, "session", None) or {}
        for k in ("username", "phone", "mobile", "account"):
            v = str(s.get(k) or "").strip()
            if v:
                return v
        uid = int(getattr(c, "uid", 0) or 0)
        return str(uid) if uid else ""
    except Exception:
        return ""


def pick_account_campus(c, unid: int | None = None) -> dict | None:
    acc = account_of(c)
    if not acc:
        return None
    try:
        o = (load_campus_overrides().get(ACCOUNT_KEY) or {}).get(acc)
    except Exception:
        o = None
    if not isinstance(o, dict) or o.get("lat") is None or o.get("lon") is None:
        return None
    try:

        _now, _saved = int(unid or 0), int(o.get("unid") or 0)
        if _now and _saved and _now != _saved:
            return None
    except Exception:
        pass
    try:
        return {"name": o.get("name") or ("校区%d" % int(o.get("unid") or unid or 0)),
                "lat": float(o["lat"]), "lon": float(o["lon"]),
                "city": str(o.get("city") or ""),
                "unid": int(o.get("unid") or unid or 0),
                "source": "account-override"}
    except Exception:
        return None








LIB_KEY = "_library"


def _lib_norm(s) -> str:
    return "".join(str(s or "").split()).lower()


def library_list(overrides: dict = None) -> list:
    ov = overrides if isinstance(overrides, dict) else load_campus_overrides()
    raw = ov.get(LIB_KEY)
    if isinstance(raw, dict):
        items = list(raw.values())
    elif isinstance(raw, list):
        items = raw
    else:
        items = []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            lat, lon = float(it["lat"]), float(it["lon"])
        except Exception:
            continue
        out.append({"id": str(it.get("id") or ""),
                    "name": str(it.get("name") or ""),
                    "city": str(it.get("city") or ""),
                    "lat": lat, "lon": lon,
                    "unids": [int(x) for x in (it.get("unids") or [])
                              if str(x).isdigit()],
                    "saved_at": int(it.get("saved_at") or 0),
                    "saved_by": str(it.get("saved_by") or "")})
    out.sort(key=lambda x: -x["saved_at"])
    return out


def library_upsert(overrides: dict, name: str, city: str, lat: float, lon: float,
                   unid: int = 0, saved_by: str = "") -> dict:
    import hashlib
    import math
    import time as _t

    def _dist_m(a_lat, a_lon, b_lat, b_lon):
        dy = (a_lat - b_lat) * 111320.0
        dx = (a_lon - b_lon) * 111320.0 * math.cos(math.radians((a_lat + b_lat) / 2.0))
        return math.hypot(dx, dy)

    items = library_list(overrides)
    nm = _lib_norm(name)
    hit = None
    for it in items:
        d = _dist_m(float(lat), float(lon), it["lat"], it["lon"])
        if d <= 80.0:
            hit = it
            break
        if nm and _lib_norm(it["name"]) == nm and d <= 20000.0:
            hit = it
            break
    if hit is None:
        hit = {"id": "c" + hashlib.md5(
                   ("%.5f,%.5f,%s" % (float(lat), float(lon), nm)).encode("utf-8")
               ).hexdigest()[:8],
               "name": name, "city": city, "lat": float(lat), "lon": float(lon),
               "unids": [], "saved_at": 0, "saved_by": ""}
        items.append(hit)
    hit.update({"name": name or hit.get("name") or "",
                "city": city or hit.get("city") or "",
                "lat": float(lat), "lon": float(lon),
                "saved_at": int(_t.time() * 1000)})
    if saved_by:
        hit["saved_by"] = str(saved_by)
    if unid and int(unid) not in hit["unids"]:
        hit["unids"].append(int(unid))

    overrides[LIB_KEY] = items
    return hit


def save_campus_entry(unid: int, account: str, name: str, city: str,
                      lat: float, lon: float) -> dict:
    overrides = load_campus_overrides()
    entry = {"name": name, "lat": float(lat), "lon": float(lon), "city": city}
    if unid:
        overrides[str(int(unid))] = dict(entry)
    if account:
        by = overrides.get(ACCOUNT_KEY)
        if not isinstance(by, dict):
            by = {}
        by[str(account)] = {"name": name, "lat": float(lat), "lon": float(lon),
                            "city": city, "unid": int(unid or 0)}
        overrides[ACCOUNT_KEY] = by
    lib = library_upsert(overrides, name, city, lat, lon, unid=unid,
                         saved_by=account)
    save_campus_overrides(overrides)
    return {"ok": True, "unid": int(unid or 0), "saved": dict(entry), "lib": lib}


def _pick_campus_raw(c, unid: int | None = None, *, campus_name: str | None = None,
                     verbose: bool = True) -> dict:
    unid = int(unid or 0)


    logged = bool(c is not None and getattr(c, "uid", 0) and getattr(c, "token", ""))
    if not logged:
        return {"name": "未登录", "lat": None, "lon": None, "city": "",
                "unid": 0, "source": "none"}

    overrides = load_campus_overrides()


    acc_camp = pick_account_campus(c, unid)
    if acc_camp:
        return acc_camp


    if unid and str(unid) in overrides:
        o = overrides[str(unid)]
        return {"name": o.get("name") or campus_name or ("校区%d" % unid),
                "lat": float(o["lat"]), "lon": float(o["lon"]),
                "city": str(o.get("city") or ""),
                "unid": unid, "source": "override"}







    _lib = library_list(overrides)
    if unid:
        for it in _lib:
            if int(unid) in it["unids"]:
                return {"name": it["name"] or campus_name or ("校区%d" % unid),
                        "lat": it["lat"], "lon": it["lon"],
                        "city": it["city"], "unid": unid, "source": "library"}








    if _lib:
        _nm = campus_name
        if not _nm and c is not None:
            try:
                _nm = campus_name_of(c, unid)
            except Exception:
                _nm = ""
        _k = _lib_norm(_nm)
        if _k:
            for it in _lib:
                if _lib_norm(it.get("name")) == _k:
                    if verbose:
                        print("[campus] 共享库按校名命中: %s (%.6f, %.6f)"
                              % (it["name"], it["lat"], it["lon"]))
                    return {"name": it["name"], "lat": it["lat"], "lon": it["lon"],
                            "city": it["city"], "unid": unid,
                            "source": "library-name"}


    if unid and unid in KNOWN_CAMPUS:
        k = dict(KNOWN_CAMPUS[unid])
        k["unid"] = unid
        k["source"] = "known"
        k.setdefault("city", "")
        if verbose:
            print("[campus] 内置已知校区: %s (%.6f, %.6f) unid=%s"
                  % (k["name"], k["lat"], k["lon"], unid))
        return k


    try:
        fence = fetch_fence_center(c, verbose=verbose)
        if fence and fence.get("lat") is not None and fence.get("lon") is not None:
            f_unid = int(fence.get("unid") or 0)
            if f_unid == 0 or f_unid == unid:
                fence["source"] = "server-fence"

                if not fence.get("city"):
                    fence["city"] = _known_city(unid, overrides)

                if campus_name and fence.get("name") in ("", "学校", "校区"):
                    fence["name"] = campus_name
                return fence
            if verbose:
                print("[campus] 服务端围栏 unid=%s 与当前学生 unid=%s 不符，忽略"
                      % (f_unid, unid))
    except Exception as e:
        if verbose:
            print("[campus] 服务端围栏拉取失败: %s" % (str(e)[:120]))


    name = campus_name or ("校区%d" % unid if unid else "未知校区")
    return {"name": name, "lat": None, "lon": None, "city": _known_city(unid, overrides),
            "unid": unid, "source": "no-coord"}


def pick_campus(c, unid: int | None = None, *, campus_name: str | None = None,
                verbose: bool = True) -> dict:
    res = _pick_campus_raw(c, unid, campus_name=campus_name, verbose=verbose)
    city = str(res.get("city") or "").strip()
    if city:
        res["city_src"] = "校区配置"
        return res
    if res.get("lat") is None or res.get("lon") is None:
        res["city_src"] = ""
        return res
    _uid = int(res.get("unid") or unid or 0)
    _city, _src = city_for(_uid, res["lat"], res["lon"], campus_name or "", c=c)
    if _city:
        res["city"], res["city_src"] = _city, _src
        if verbose:
            print("[campus] 城市自动判定: %s（%s）" % (_city, _src))
    else:
        res["city_src"] = ""
    return res


def _known_city(unid: int, overrides: dict | None = None) -> str:
    overrides = overrides if overrides is not None else load_campus_overrides()
    if unid and str(unid) in overrides:
        c = overrides[str(unid)].get("city")
        if c:
            return str(c)
    k = KNOWN_CAMPUS.get(int(unid or 0)) or {}
    return str(k.get("city") or "")






















CITY_CACHE_KEY = "_city_cache"




CITY_CACHE_MAX_DRIFT_KM = 20.0


_NAME_MEMO: dict = {}


_NAME_FAIL: dict = {}
_NAME_FAIL_TTL = 60.0


_CITY_LOCK = threading.Lock()


def campus_name_of(c, unid: int = 0) -> str:
    key = "%s:%s" % (getattr(c, "uid", "") or "", int(unid or 0))
    if key in _NAME_MEMO:
        return _NAME_MEMO[key]
    _t = _NAME_FAIL.get(key)
    if _t is not None and (time.time() - _t) < _NAME_FAIL_TTL:
        return ""
    name = ""
    try:


        _, biz, _, _ = c.call("POST", "/api/v70300/user/info", "{}",
                              verbose=False, timeout=8)
        d = (biz or {}).get("data") or {}
        if isinstance(d, dict):
            name = str(d.get("campusName") or d.get("schoolName") or "").strip()
    except Exception:
        name = ""
    if name:                      
        _NAME_MEMO[key] = name
        _NAME_FAIL.pop(key, None)
    else:
        _NAME_FAIL[key] = time.time()
    return name


def _city_cache_get(unid: int, lat=None, lon=None) -> tuple:
    if not unid:
        return "", ""
    try:
        e = (load_campus_overrides().get(CITY_CACHE_KEY) or {}).get(str(int(unid)))
        if not (isinstance(e, dict) and e.get("city")):
            return "", ""
        if lat is not None and lon is not None:
            try:
                if e.get("lat") is not None and e.get("lon") is not None:
                    import cities_cn
                    d = cities_cn.haversine(float(lat), float(lon),
                                            float(e["lat"]), float(e["lon"]))
                    if d > CITY_CACHE_MAX_DRIFT_KM:
                        return "", ""
            except Exception:
                pass
        return str(e["city"]), "缓存·%s" % (e.get("src") or "自动判定")
    except Exception:
        return "", ""


def _city_cache_put(unid: int, city: str, src: str, dist_km=None,
                    lat=None, lon=None):
    if not unid or not city:
        return
    try:
        with _CITY_LOCK:
            d = load_campus_overrides()
            cache = d.get(CITY_CACHE_KEY)
            if not isinstance(cache, dict):
                cache = {}
            k = str(int(unid))
            old = cache.get(k) if isinstance(cache.get(k), dict) else {}
            same_place = True
            try:
                if (lat is not None and lon is not None
                        and old.get("lat") is not None and old.get("lon") is not None):
                    import cities_cn
                    same_place = (cities_cn.haversine(float(lat), float(lon),
                                                      float(old["lat"]),
                                                      float(old["lon"]))
                                  <= CITY_CACHE_MAX_DRIFT_KM)
            except Exception:
                same_place = True
            if old.get("city") == city and same_place:
                return                  
            cache[k] = {"city": city, "src": src,
                        "dist_km": (round(dist_km, 1) if dist_km is not None else None),
                        "lat": (round(float(lat), 6) if lat is not None else None),
                        "lon": (round(float(lon), 6) if lon is not None else None)}
            d[CITY_CACHE_KEY] = cache
            save_campus_overrides(d)
    except Exception:
        pass


def auto_city(lat, lon, campus_name: str = "", unid: int = 0) -> tuple:
    if lat is None or lon is None:
        return "", "", None
    try:
        import cities_cn
    except Exception:
        return "", "", None
    try:
        city, src, dist = cities_cn.guess(float(lat), float(lon), campus_name or "")
    except Exception:
        return "", "", None
    if not city:
        return "", "", None
    src = src or "坐标"




    if src == "坐标" and dist is not None and dist > 40.0:
        src = "坐标·距中心%.0fkm，建议核对" % dist
    _city_cache_put(unid, city, src, dist, lat=lat, lon=lon)
    return city, "自动判定·%s" % src, dist


def city_for(unid: int, lat, lon, campus_name: str = "", c=None) -> tuple:
    city = _known_city(int(unid or 0))
    if city:
        return city, "校区配置"
    city, src = _city_cache_get(int(unid or 0), lat, lon)
    if city:
        return city, src
    name = campus_name
    if not name and c is not None:
        name = campus_name_of(c, int(unid or 0))
    city, src, _d = auto_city(lat, lon, name, int(unid or 0))
    return city, src









def known_city(unid: int, overrides: dict | None = None) -> str:
    return _known_city(unid, overrides)





def resolve_address(identity_city: str, unid: int, *,
                    explicit: str | None = None,
                    campus_city: str | None = None) -> tuple:
    if explicit:
        return str(explicit), "命令行 --address"
    city = str(campus_city or "").strip() or known_city(unid)
    if not city:





        try:
            city, _src = _city_cache_get(int(unid or 0))
            if city:
                return city, (_src if str(_src).startswith("缓存")
                              else "城市缓存·%s" % _src)
        except Exception:
            pass
    if city:
        return city, "校区"
    return str(identity_city or ""), "设备档案（该 unid 未收录城市，建议在 campus.json 补 city）"


def selftest() -> bool:
    ok = True

    def chk(cond, msg):
        nonlocal ok
        print("  %s %s" % ("OK  " if cond else "FAIL", msg))
        ok = ok and bool(cond)





    _T = 999999
    KNOWN_CAMPUS[_T] = {"name": "测试校区", "lat": 30.9825,
                        "lon": 120.3213, "city": "测试市"}
    try:
        chk(known_city(_T) == "测试市", "known_city(临时校区) == 测试市")



        a, s = resolve_address("大连市", _T)
        chk(a == "测试市" and s == "校区",
            "显式坐标路径 → 测试市（不是设备档案的 大连市）  实得 %r/%s" % (a, s))


        a, s = resolve_address("大连市", _T, campus_city="汕头市")
        chk(a == "汕头市", "调用方给的 campus_city 优先于反查  实得 %r" % a)


        a, s = resolve_address("大连市", _T, explicit="北京市", campus_city="汕头市")
        chk(a == "北京市" and "address" in s, "--address 覆盖一切  实得 %r/%s" % (a, s))
    finally:
        KNOWN_CAMPUS.pop(_T, None)


    a, s = resolve_address("大连市", 0)
    chk(a == "大连市" and "设备档案" in s, "未知 unid → 退回设备档案  实得 %r/%s" % (a, s))


    a, s = resolve_address("", 0)
    chk(a == "", "无任何来源 → 空串  实得 %r" % a)




    c1, s1 = city_for(0, 30.9825, 120.3213, "示例大学 湖州校区")
    chk(c1 == "湖州市", "校名优先：示例大学湖州校区 → 湖州市  实得 %r(%s)" % (c1, s1))

    c2, s2 = city_for(0, 23.0970, 113.2980, "示例大学 中山校区")
    chk(c2 == "广州市", "校名误匹配要能纠回：示例大学 中山校区 → 广州市  实得 %r(%s)" % (c2, s2))

    c3, s3 = city_for(0, 34.2170, 117.1440, "示例大学")
    chk(c3 == "徐州市", "无城市名的校名走坐标：矿大 → 徐州市  实得 %r(%s)" % (c3, s3))

    _T2 = 999998
    KNOWN_CAMPUS[_T2] = {"name": "测试校区", "lat": 30.9825,
                         "lon": 120.3213, "city": "测试市"}
    try:
        c4, s4 = city_for(_T2, 30.9825, 120.3213, "测试校区")
        chk(s4 == "校区配置" and c4 == known_city(_T2),
            "手工配置优先  实得 %r(%s)" % (c4, s4))
    finally:
        KNOWN_CAMPUS.pop(_T2, None)



    _u = [(30.9820, 120.3200), (30.9820, 120.3260), (30.9810, 120.3260),
          (30.9810, 120.3210), (30.9800, 120.3210), (30.9800, 120.3260),
          (30.9790, 120.3260), (30.9790, 120.3200)]
    _mean = (sum(p[0] for p in _u) / len(_u), sum(p[1] for p in _u) / len(_u))
    chk(not _point_in_poly(_mean[0], _mean[1], _u),
        "U 形围栏：顶点均值应落在多边形外（确认这不是空测）")
    _c = _polygon_center(_u)
    chk(_point_in_poly(_c[0], _c[1], _u), "U 形围栏中心落在多边形内  实得 %r" % (_c,))


    _g = [(30.9820, 120.3200, "gcj")]
    _w = _points_to_wgs(_g)[0]
    _shift = _span_m([(30.9820, 120.3200), _w])
    chk(400 <= _shift <= 700, "围栏 GCJ→WGS 偏移应在 400~700 m  实得 %.0f m" % _shift)
    import swobs as _sw
    _back = _sw.wgs84_to_gcj02(*_w)
    chk(_span_m([_back, (30.9820, 120.3200)]) < 0.5,
        "围栏坐标往返误差 < 0.5 m  实得 %.2f m"
        % _span_m([_back, (30.9820, 120.3200)]))


    _poly = [{"glat": a, "glng": b} for a, b in _u]
    _r = _extract_fence_center({"data": {"geoFence": {"name": "围栏",
                                                      "points": _poly}}})
    chk(bool(_r) and _r.get("vertices") == len(_u),
        "geoFence.points 能识别出 %d 个顶点  实得 %r"
        % (len(_u), (_r or {}).get("vertices")))
    _r2 = _extract_fence_center({"data": {"campusList": [
        {"lat": 30.98, "lon": 120.32}, {"lat": 23.10, "lon": 113.30},
        {"lat": 34.21, "lon": 117.14}]}})
    chk(_r2 is None, "跨省校区列表不被当成围栏  实得 %r" % (_r2,))

    print("  %s 汇总: %s" % ("OK  " if ok else "FAIL", "全部通过" if ok else "存在失败"))
    return ok



def fetch_fence_center(c, *, verbose: bool = True):
    try:
        status, biz, err, raw = c.call("POST", "/api/v1/getGeoFenceForRun",
                                       "{}", verbose=False)
    except Exception as e:
        if verbose:
            print("[campus] getGeoFenceForRun 异常: %s" % str(e)[:120])
        return None

    if biz is None:
        if verbose:
            print("[campus] getGeoFenceForRun 无业务体: %s" % str(err)[:120])
        return None


    center = _extract_fence_center(biz)
    if center:
        if verbose:
            print("[campus] 服务端围栏中心: (%.6f, %.6f) unid=%s"
                  % (center["lat"], center["lon"], center.get("unid", "?")))
        return center

    if verbose:
        print("[campus] getGeoFenceForRun 返回结构未识别到中心，回退")
    return None


def _extract_fence_center(biz) -> dict | None:
    try:
        data = biz.get("data") if isinstance(biz, dict) else None
    except Exception:
        data = None

    polys = _collect_polygons(data)
    if polys:



        strong = [p for p in polys if p.get("strong")]
        pool = strong or polys
        good = [p for p in pool
                if _poly_area_m2(p["points"]) <= 50_000_000.0
                and _span_m([(x[0], x[1]) for x in p["points"]]) <= 8000.0]
        if good:

            poly = max(good, key=lambda p: _poly_area_m2(p["points"]))
            try:
                pts = _points_to_wgs(poly["points"])
            except Exception as e:
                print("[campus] 围栏坐标转换失败（按无围栏继续）: %s" % str(e)[:100])
                return None
            if len(pts) >= 3:
                lat, lon = _polygon_center(pts)



                return {"name": poly.get("name") or _find_name(biz),
                        "lat": lat, "lon": lon, "unid": 0,
                        "vertices": len(pts), "source_crs": "gcj02"}



    raw = _collect_latlons(data)
    if len(raw) >= 3:
        span = _span_m([(p[0], p[1]) for p in raw])
        if span <= 5000:
            pts = _points_to_wgs(raw)
            lat, lon = _polygon_center(pts) if len(pts) >= 3 else (
                sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            print("[campus] 围栏结构未识别，按坐标集合估算中心（跨度 %.0f m）" % span)
            return {"name": _find_name(biz), "lat": lat, "lon": lon, "unid": 0,
                    "vertices": len(pts), "source_crs": "gcj02"}
        print("[campus] 围栏坐标跨度 %.0f m（> 5 km），判为脏数据，忽略" % span)
    return None




_LAT_KEYS = ("glat", "gLat", "lat", "latitude")
_LON_KEYS = ("glon", "glng", "gLng", "lon", "lng", "longitude")


def _pt_of(d):
    if not isinstance(d, dict):
        return None
    for k in ("glat", "gLat"):
        if d.get(k) not in (None, "", 0, 0.0):
            for k2 in ("glon", "glng", "gLng", "gLon"):
                if d.get(k2) not in (None, ""):
                    try:
                        return (float(d[k]), float(d[k2]), "gcj")
                    except (TypeError, ValueError):
                        return None
    lat = lon = None
    for k in _LAT_KEYS:
        if d.get(k) not in (None, ""):
            lat = d.get(k)
            break
    for k in _LON_KEYS:
        if d.get(k) not in (None, ""):
            lon = d.get(k)
            break
    if lat is None or lon is None:
        return None
    try:
        latf, lonf = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if latf == 0.0 and lonf == 0.0:      
        return None
    return (latf, lonf, "bd09")


def _is_point_list(v) -> bool:
    if not isinstance(v, list) or len(v) < 3:
        return False
    dicts = [x for x in v if isinstance(x, dict)]
    if len(dicts) * 2 < len(v):
        return False
    return sum(1 for x in dicts if _pt_of(x)) * 2 >= len(dicts)


def _collect_polygons(node, depth=0, out=None, key="", parent=None) -> list:
    if out is None:
        out = []
    if depth > 6:
        return out
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, list) and _is_point_list(v):
                pts = [p for p in (_pt_of(x) for x in v) if p]
                if len(pts) >= 3:
                    kl = str(k).lower()
                    strong = any(t in kl for t in (
                        "point", "fence", "polygon", "vertice", "vertex",
                        "coord", "path", "track", "latlng", "latlngs"))
                    if not strong:
                        strong = any(x in node for x in (
                            "fenceName", "geoFenceName", "fenceId", "geoFenceId",
                            "geoFencePoint", "fencePoint"))
                    out.append({
                        "points": pts,
                        "name": str(node.get("name") or node.get("fenceName")
                                    or node.get("geoFenceName") or ""),
                        "id": node.get("id") or node.get("fenceId"),
                        "strong": strong,
                    })
            else:
                _collect_polygons(v, depth + 1, out, k, node)
    elif isinstance(node, list):
        for v in node:
            _collect_polygons(v, depth + 1, out, key, parent)
    return out


def _collect_latlons(node, depth=0):
    out = []
    if depth > 6:
        return out
    if isinstance(node, dict):
        p = _pt_of(node)
        if p:
            out.append(p)
        for v in node.values():
            out.extend(_collect_latlons(v, depth + 1))
    elif isinstance(node, list):
        for v in node:
            out.extend(_collect_latlons(v, depth + 1))
    return out


def _points_to_wgs(points):
    out = []
    gcj = bd = None
    for lat, lon, kind in points:
        if kind == "gcj":
            if gcj is None:
                import swobs as _swobs
                gcj = _swobs
            out.append(gcj.gcj02_to_wgs84(lat, lon))
        elif kind == "bd09":
            if bd is None:
                import swobs as _swobs
                bd = _swobs
            g = bd.bd09_to_gcj02(lat, lon)
            out.append(bd.gcj02_to_wgs84(g[0], g[1]))
        else:
            out.append((lat, lon))
    return out


def _span_m(points) -> float:
    if not points:
        return 0.0
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    lat0 = (min(lats) + max(lats)) / 2.0
    dy = (max(lats) - min(lats)) * 110540.0
    dx = (max(lons) - min(lons)) * 111320.0 * math.cos(math.radians(lat0))
    return math.hypot(dx, dy)


def _poly_area_m2(points) -> float:
    if len(points) < 3:
        return 0.0
    lat0 = sum(p[0] for p in points) / len(points)
    kx = 111320.0 * math.cos(math.radians(lat0))
    ky = 110540.0
    s = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i][1] * kx, points[i][0] * ky
        x2, y2 = points[(i + 1) % n][1] * kx, points[(i + 1) % n][0] * ky
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _point_in_poly(lat, lon, points) -> bool:
    inside = False
    n = len(points)
    for i in range(n):
        y1, x1 = points[i][0], points[i][1]
        y2, x2 = points[(i + 1) % n][0], points[(i + 1) % n][1]
        if (y1 > lat) != (y2 > lat):
            xin = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < xin:
                inside = not inside
    return inside


def _seg_dist_m(lat, lon, a, b, kx, ky) -> float:
    ax, ay = a[1] * kx, a[0] * ky
    bx, by = b[1] * kx, b[0] * ky
    px, py = lon * kx, lat * ky
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _polygon_center(points):
    pts = [(float(p[0]), float(p[1])) for p in points]
    n = len(pts)
    if n == 1:
        return pts[0]
    if n == 2:
        return ((pts[0][0] + pts[1][0]) / 2.0, (pts[0][1] + pts[1][1]) / 2.0)

    lat0 = sum(p[0] for p in pts) / n
    kx = 111320.0 * math.cos(math.radians(lat0))
    ky = 110540.0


    a = cx = cy = 0.0
    for i in range(n):
        x1, y1 = pts[i][1] * kx, pts[i][0] * ky
        x2, y2 = pts[(i + 1) % n][1] * kx, pts[(i + 1) % n][0] * ky
        cross = x1 * y2 - x2 * y1
        a += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    a *= 0.5
    if abs(a) > 1e-6:
        cx /= (6.0 * a)
        cy /= (6.0 * a)
        clat, clon = cy / ky, cx / kx
        if _point_in_poly(clat, clon, pts):
            return (clat, clon)


    lats = [p[0] for p in pts]
    lo, hi = min(lats), max(lats)
    best = None
    steps = 40
    for i in range(steps + 1):
        y = lo + (hi - lo) * i / steps
        xs = []
        for j in range(n):
            y1, x1 = pts[j][0], pts[j][1]
            y2, x2 = pts[(j + 1) % n][0], pts[(j + 1) % n][1]
            if (y1 > y) != (y2 > y):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for j in range(0, len(xs) - 1, 2):
            xm = (xs[j] + xs[j + 1]) / 2.0
            if not _point_in_poly(y, xm, pts):
                continue
            d = min(_seg_dist_m(y, xm, pts[k], pts[(k + 1) % n], kx, ky)
                    for k in range(n))
            if best is None or d > best[0]:
                best = (d, y, xm)
    if best:
        return (best[1], best[2])


    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)


def _find_unid(biz) -> int:
    def walk(n, d=0):
        if d > 6:
            return None
        if isinstance(n, dict):
            for k in ("unid", "selectUnid", "campusId", "schoolId", "id"):
                v = n.get(k)
                if v is not None and str(v).isdigit():
                    return int(v)
            for v in n.values():
                r = walk(v, d + 1)
                if r is not None:
                    return r
        elif isinstance(n, list):
            for v in n:
                r = walk(v, d + 1)
                if r is not None:
                    return r
        return None
    return walk(biz) or 0


def _find_name(biz) -> str:
    def walk(n, d=0):
        if d > 6:
            return ""
        if isinstance(n, dict):
            for k in ("campusName", "schoolName", "name", "fenceName",
                      "geoFenceName"):
                v = n.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
            for v in n.values():
                r = walk(v, d + 1)
                if r:
                    return r
        elif isinstance(n, list):
            for v in n:
                r = walk(v, d + 1)
                if r:
                    return r
        return ""
    return walk(biz) or "校区"


if __name__ == "__main__":
    import sys as _sys
    _sys.exit(0 if selftest() else 1)
