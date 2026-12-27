from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional, Tuple

ENV_AREA = "SW_RUN_AREA_ID"


def _haversine_m(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2)
         * math.sin(math.radians(b[1] - a[1]) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(max(0.0, h)))


def _fence_centroid(fence: dict) -> Optional[Tuple[float, float]]:
    pts = (fence or {}).get("points") or []
    lats, lngs = [], []
    for p in pts:
        if not isinstance(p, dict):
            continue
        la = p.get("glat") or p.get("lat") or 0.0
        lo = p.get("glng") or p.get("glon") or p.get("lng") or p.get("lon") or 0.0
        try:
            la, lo = float(la), float(lo)
        except (TypeError, ValueError):
            continue
        if la == 0.0 and lo == 0.0:
            continue
        lats.append(la)
        lngs.append(lo)
    if not lats:
        return None
    return (sum(lats) / len(lats), sum(lngs) / len(lngs))


def _gcj_to_wgs(point: Tuple[float, float]) -> Tuple[float, float]:
    try:
        from swobs import gcj02_to_wgs84
        return gcj02_to_wgs84(point[0], point[1])
    except Exception:
        return point


def _as_int(v, default: int = -1) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def _as_bool(v, default: bool = True) -> bool:
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    s = str(v).strip().lower()
    if s in ("0", "false", "no", "n", "off"):
        return False
    if s in ("1", "true", "yes", "y", "on"):
        return True
    return default


def _fence_ids_of(area: dict) -> List[int]:
    raw = None
    for k in ("fenceIds", "fenceId", "geoFenceIds", "geoFenceId"):
        if k in area and area.get(k) not in (None, "", []):
            raw = area.get(k)
            break
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple, set)):
        raw = [raw]
    out: List[int] = []
    for x in raw:
        i = _as_int(x, -1)
        if i >= 0 and i not in out:
            out.append(i)
    return out


def parse_run_areas(pd: dict) -> List[Dict[str, Any]]:
    pd = pd or {}
    rule = pd.get("runRuleModel") or {}
    raw = None
    for src in (pd, rule):
        if not isinstance(src, dict):
            continue
        for k in ("runAreaModels", "runAreaModel", "runAreas", "areaModels"):
            v = src.get(k)
            if isinstance(v, list) and v:
                raw = v
                break
        if raw:
            break
    if not raw:
        return []

    out: List[Dict[str, Any]] = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        aid = _as_int(item.get("id", item.get("areaId")), -1)
        if aid < 0 or aid in seen:
            continue
        seen.add(aid)
        out.append({
            "id": aid,
            "name": str(item.get("name") or item.get("areaName") or ""),
            "valid": _as_bool(item.get("valid", item.get("isValid", item.get("enable"))), True),
            "select": _as_bool(item.get("select", item.get("isSelect", item.get("selected"))), False),
            "fence_ids": _fence_ids_of(item),
        })
    return out


def env_area_id() -> int:
    return _as_int(os.environ.get(ENV_AREA), -1)


def candidates_text(areas: List[dict]) -> str:
    parts = []
    for a in areas or []:
        flags = []
        if a.get("select"):
            flags.append("服务端已选")
        if not a.get("valid"):
            flags.append("不可用")
        if a.get("fence_ids"):
            flags.append("围栏=%s" % ",".join(str(x) for x in a["fence_ids"]))
        parts.append("id=%s %s%s" % (
            a.get("id"), a.get("name") or "未命名",
            ("（%s）" % "/".join(flags)) if flags else ""))
    return " / ".join(parts)


def _match_area(areas: List[dict], area_id: int) -> Optional[dict]:
    for a in areas:
        if int(a.get("id", -1)) == int(area_id):
            return a
    return None


def resolve_run_area(areas: List[dict], fences: Optional[List[dict]] = None,
                     prefer: int = -1,
                     anchor: Optional[Tuple[float, float]] = None) -> Dict[str, Any]:
    areas = list(areas or [])
    fences = list(fences or [])
    result = {"id": -1, "name": "", "fence_ids": [], "reason": "",
              "candidates": areas, "ambiguous": False, "error": False}

    if not areas:
        result["reason"] = "学校未分跑区"
        return result


    if prefer is not None and int(prefer) >= 0:
        hit = _match_area(areas, int(prefer))
        if hit is None:
            result["reason"] = ("指定的跑区 %s 不存在（可选：%s）"
                                % (prefer, candidates_text(areas)))
            result["ambiguous"] = True
            result["error"] = True
            return result
        result.update({"id": int(hit["id"]), "name": hit["name"],
                       "fence_ids": list(hit["fence_ids"]),
                       "reason": "显式指定"})
        return result

    enabled = [a for a in areas if a.get("valid", True)]
    chosen = [a for a in enabled if a.get("select")]


    if len(chosen) == 1:
        a = chosen[0]
        result.update({"id": int(a["id"]), "name": a["name"],
                       "fence_ids": list(a["fence_ids"]),
                       "reason": "服务端已选区域"})
        return result


    if len(enabled) == 1:
        a = enabled[0]
        result.update({"id": int(a["id"]), "name": a["name"],
                       "fence_ids": list(a["fence_ids"]),
                       "reason": "唯一可用区域"})
        return result


    if len(enabled) > 1 and fences:
        only = [a for a in enabled
                if a["fence_ids"]
                and all(str(f.get("id", "")) in {str(x) for x in a["fence_ids"]}
                        for f in fences)]
        if len(only) == 1:
            a = only[0]
            result.update({"id": int(a["id"]), "name": a["name"],
                           "fence_ids": list(a["fence_ids"]),
                           "reason": "围栏归属唯一"})
            return result


    if len(enabled) > 1 and fences and anchor is not None:
        dists = []
        for a in enabled:
            ids = {str(x) for x in a["fence_ids"]}
            mine = [f for f in fences if str(f.get("id", "")) in ids]
            cents = [c for c in (_fence_centroid(f) for f in mine) if c]
            if not cents:
                continue
            c = (sum(x[0] for x in cents) / len(cents),
                 sum(x[1] for x in cents) / len(cents))
            dists.append((_haversine_m(anchor, _gcj_to_wgs(c)), a))
        if dists:
            dists.sort(key=lambda x: x[0])
            best_d, best = dists[0]

            if len(dists) == 1 or (dists[1][0] - best_d) >= 100.0:
                result.update({"id": int(best["id"]), "name": best["name"],
                               "fence_ids": list(best["fence_ids"]),
                               "reason": "按校区坐标最近（%.0fm；次近 %.0fm）"
                                         % (best_d, dists[1][0] if len(dists) > 1 else -1)})
                return result


    if not enabled:
        result["reason"] = "学校下发的跑区全部不可用（valid=0）"
        result["ambiguous"] = bool(areas)
        return result
    result["reason"] = ("学校有 %d 个可用跑步区域，无法唯一确定（%s）"
                        % (len(enabled), candidates_text(enabled)))
    result["ambiguous"] = True
    return result


def filter_fences(fences: Optional[List[dict]], area: Optional[dict]) -> List[dict]:
    fences = list(fences or [])
    if not area or int(area.get("id", -1)) < 0 or not area.get("fence_ids"):
        return fences
    ids = {str(x) for x in area["fence_ids"]}
    keep = [f for f in fences if str(f.get("id", "")) in ids]
    return keep or fences


def describe(area: Optional[dict]) -> str:
    if not area:
        return "跑区: -"
    if int(area.get("id", -1)) < 0:
        return "跑区: 未指定（%s）" % (area.get("reason") or "-")
    return ("跑区: %s %s（%s）"
            % (area.get("id"), area.get("name") or "未命名",
               area.get("reason") or "-"))
