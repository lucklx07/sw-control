from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

EARTH_R = 6371000.0





def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(math.sqrt(min(1.0, max(0.0, h))))


def norm_points(points: Sequence[Any]) -> List[Dict[str, float]]:
    out: List[Dict[str, float]] = []
    for p in points:
        if isinstance(p, dict):
            out.append({
                "lat": float(p["lat"]),
                "lon": float(p["lon"]),
                "ts": int(p["ts"]),
                "speed": float(p.get("speed") or 0.0),
                "cadence": float(p.get("cadence") or 0.0),
                "stride_cm": float(p.get("stride_cm") or 0.0),
                "seg_m": float(p.get("seg_m") or 0.0),
                "dist": float(p.get("dist") or 0.0),
            })
        else:
            out.append({
                "lat": float(p.lat),
                "lon": float(p.lon),
                "ts": int(p.ts_ms),
                "speed": float(p.speed),
                "cadence": float(p.cadence),
                "stride_cm": float(p.stride_cm),
                "seg_m": float(p.seg_m),
                "dist": float(p.dist_from_start),
            })
    return out





def check_time_axis(pts: Sequence[Dict[str, float]], start_ms: int,
                    duration_ms: int, min_gap_ms: int = 1000,
                    max_gap_ms: int = 30_000) -> List[str]:
    if not pts:
        return ["轨迹为空"]
    errs: List[str] = []
    if pts[0]["ts"] != start_ms:
        errs.append("首点 ts=%d ≠ startTime=%d" % (pts[0]["ts"], start_ms))
    span = pts[-1]["ts"] - start_ms
    if span != duration_ms:
        errs.append("时间跨度 %dms ≠ 总时长 %dms" % (span, duration_ms))
    for i in range(1, len(pts)):
        dt = pts[i]["ts"] - pts[i - 1]["ts"]
        if dt <= 0:
            errs.append("[%d] 时间戳未递增（dt=%dms）" % (i, dt))
        elif dt < min_gap_ms:
            errs.append("[%d] 间隔 %dms < %dms" % (i, dt, min_gap_ms))
        elif dt > max_gap_ms:
            errs.append("[%d] 间隔 %dms > %dms（疑似断档）" % (i, dt, max_gap_ms))
    return errs


def check_distance(pts: Sequence[Dict[str, float]], declared_m: float,
                   tol_m: float = 0.05) -> List[str]:
    if len(pts) < 2:
        return ["点数不足，无法算里程"]
    errs: List[str] = []
    total = sum(haversine(pts[i - 1]["lat"], pts[i - 1]["lon"],
                          pts[i]["lat"], pts[i]["lon"])
                for i in range(1, len(pts)))
    if abs(total - declared_m) > max(tol_m, declared_m * 1e-5):
        errs.append("折线实测 %.2fm ≠ 声明 %.2fm（差 %.2fm）"
                    % (total, declared_m, total - declared_m))
    seg_sum = sum(p["seg_m"] for p in pts[1:])
    if abs(seg_sum - total) > max(tol_m, total * 1e-5):
        errs.append("seg_m 合计 %.2fm ≠ 折线 %.2fm" % (seg_sum, total))
    prev = -1.0
    for i, p in enumerate(pts):
        if p["dist"] + 1e-6 < prev:
            errs.append("[%d] 累计里程回退（%.2f < %.2f）" % (i, p["dist"], prev))
            break
        prev = p["dist"]
    if abs(pts[-1]["dist"] - declared_m) > max(tol_m, declared_m * 1e-4):
        errs.append("末点累计里程 %.2fm ≠ 声明 %.2fm"
                    % (pts[-1]["dist"], declared_m))
    return errs


def check_closure(pts: Sequence[Dict[str, float]], tol_m: float = 1.0) -> List[str]:
    if len(pts) < 2:
        return ["点数不足，无法判闭合"]
    gap = haversine(pts[0]["lat"], pts[0]["lon"], pts[-1]["lat"], pts[-1]["lon"])
    return [] if gap <= tol_m else ["闭环首末相距 %.2fm > %.1fm" % (gap, tol_m)]


def check_checkpoints(cps: Iterable[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    for c in cps:
        name = c.get("name") or "?"
        if not c.get("hit"):
            errs.append("打卡点 %s 未命中（最近 %.1fm）"
                        % (name, c.get("hit_dist_m") or -1))
            continue
        d = c.get("hit_dist_m")
        r = float(c.get("radius_m") or 0)
        if d is None:
            errs.append("打卡点 %s 命中但缺 hit_dist_m" % name)
        elif r and d > r:
            errs.append("打卡点 %s 距离 %.2fm > 半径 %.1fm" % (name, d, r))
    return errs


def check_stride_identity(pts: Sequence[Dict[str, float]],
                          tol_mps: float = 0.02) -> List[str]:
    errs: List[str] = []
    for i, p in enumerate(pts):
        if p["cadence"] <= 0 or p["stride_cm"] <= 0:
            errs.append("[%d] 步频/步幅缺失（cad=%.1f stride=%.1f）"
                        % (i, p["cadence"], p["stride_cm"]))
            continue
        v = p["cadence"] / 60.0 * p["stride_cm"] / 100.0
        if abs(v - p["speed"]) > tol_mps:
            errs.append("[%d] 步态不自洽：cad×stride=%.3f m/s，speed=%.3f m/s"
                        % (i, v, p["speed"]))
    return errs


def check_cadence(pts: Sequence[Dict[str, float]], lo: float, hi: float) -> List[str]:
    errs: List[str] = []
    for i, p in enumerate(pts):
        if not (lo <= p["cadence"] <= hi):
            errs.append("[%d] 步频 %.1f 超出 [%.0f, %.0f]" % (i, p["cadence"], lo, hi))
            if len(errs) >= 5:
                break
    return errs


def check_pace(distance_m: float, duration_s: float,
               fast_s_per_km: float, slow_s_per_km: float) -> List[str]:
    if distance_m <= 0 or duration_s <= 0:
        return ["里程/时长非正，无法算配速"]
    pace = duration_s / (distance_m / 1000.0)
    if not (fast_s_per_km <= pace <= slow_s_per_km):
        return ["平均配速 %.0fs/km 超出 [%.0f, %.0f]"
                % (pace, fast_s_per_km, slow_s_per_km)]
    return []


def check_steps_integral(pts: Sequence[Dict[str, float]], total_steps: int,
                         tol_rel: float = 0.015) -> List[str]:
    if len(pts) < 2 or total_steps <= 0:
        return ["点数/步数不足，无法核对"]
    integ = 0.0
    for i in range(1, len(pts)):
        dt = (pts[i]["ts"] - pts[i - 1]["ts"]) / 1000.0
        integ += (pts[i]["cadence"] + pts[i - 1]["cadence"]) / 2.0 / 60.0 * dt
    err = abs(integ - total_steps) / total_steps
    return [] if err <= tol_rel else [
        "步数积分 %.1f 与 totalSteps %d 相差 %.2f%%（上限 %.1f%%）"
        % (integ, total_steps, err * 100, tol_rel * 100)]





def check_bucket_count(speed_buckets, step_buckets, total_time_s: int) -> List[str]:
    expect = max(1, total_time_s // 10)
    errs = []
    if len(speed_buckets) != expect:
        errs.append("速度桶 %d 个 ≠ 期望 %d" % (len(speed_buckets), expect))
    if len(step_buckets) != expect:
        errs.append("步频桶 %d 个 ≠ 期望 %d" % (len(step_buckets), expect))
    return errs


def check_bucket_steps(step_buckets, total_steps: int) -> List[str]:
    s = sum(int(b["stepsNum"]) for b in step_buckets)
    if s != total_steps:
        return ["分桶步数和 %d ≠ totalSteps %d（差 %d）" % (s, total_steps, s - total_steps)]
    if any(int(b["stepsNum"]) <= 0 for b in step_buckets):
        return ["存在 0/负步数的桶 —— 服务端一眼可见"]
    return []


def check_bucket_distance(speed_buckets, total_dis_m: float,
                          tol_rel: float = 0.015) -> List[str]:
    s = sum(float(b["distance"]) for b in speed_buckets)
    err = abs(s - total_dis_m) / max(total_dis_m, 1e-9)
    if err > tol_rel:
        return ["桶位移合计 %.2fm 与 totalDis %.2fm 相差 %.2f%%（上限 %.1f%%）"
                % (s, total_dis_m, err * 100, tol_rel * 100)]
    return []


def check_bucket_ids(buckets, start_ms: int) -> List[str]:
    errs = []
    for i, b in enumerate(buckets):
        if int(b["id"]) != i + 1:
            errs.append("第 %d 个桶 id=%s，应为 %d" % (i, b["id"], i + 1))
            break
    for i, b in enumerate(buckets):
        if int(b["queueNum"]) != i // 3:
            errs.append("第 %d 个桶 queueNum=%s，应为 %d" % (i, b["queueNum"], i // 3))
            break
    for i, b in enumerate(buckets):
        if int(b["flag"]) != start_ms:
            errs.append("第 %d 个桶 flag=%s ≠ startTime %d" % (i, b["flag"], start_ms))
            break
    return errs
