from __future__ import annotations

import math
import os
import random
import time
from datetime import datetime, timedelta
from typing import List, Tuple, Optional, Sequence

from isvalidpoint import isValidPoint, total_score

from .core import (
    GeoPoint, Split, Checkpoint, TrackRecord, RunnerProfile,
    haversine, bearing, dest_point, add_gps_noise, fmt_pace, fmt_duration,
    DEFAULT_SAMPLE_INTERVAL, IVP_W2, IVP_W3, IVP_W4, IVP_W5,
)
from .route import (RouteMode, plan_route, nearest_index, min_tour_length,
                    add_sample_noise, SHAPE_ELLIPSE, SHAPE_TRACK, SHAPES)


from . import route as _ROUTE
from . import terrain as _TERRAIN










ELE_NOISE_M = 0.15










ASC_SMOOTH_S = 30.0
ASC_CAL_K = 0.40









CAD_DRIFT_SIGMA = float(os.environ.get("RGEN_CAD_DRIFT_SIGMA", "0.004"))
CAD_DRIFT_PULL = float(os.environ.get("RGEN_CAD_DRIFT_PULL", "0.97"))
CAD_DRIFT_CLAMP = float(os.environ.get("RGEN_CAD_DRIFT_CLAMP", "0.05"))
CAD_LOCAL_SIGMA = float(os.environ.get("RGEN_CAD_LOCAL_SIGMA", "0.012"))
CAD_LOCAL_PULL = float(os.environ.get("RGEN_CAD_LOCAL_PULL", "0.82"))
CAD_LOCAL_CLAMP = float(os.environ.get("RGEN_CAD_LOCAL_CLAMP", "0.04"))




ELE_GPS_SIGMA = float(os.environ.get("RGEN_ELE_SIGMA", "0.35"))
ELE_GPS_RHO = float(os.environ.get("RGEN_ELE_RHO", "0.86"))




CAD_GRADE_UP = float(os.environ.get("RGEN_CAD_GRADE_UP", "0.50"))
CAD_GRADE_DOWN = float(os.environ.get("RGEN_CAD_GRADE_DOWN", "0.15"))

HR_GRADE_GAIN = float(os.environ.get("RGEN_HR_GRADE_GAIN", "85.0"))


HR_GRADE_LAG_S = float(os.environ.get("RGEN_HR_GRADE_LAG", "30.0"))



def _ma_by_time(vals: List[float], times: List[float], win_s: float) -> List[float]:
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


def _sum_pos(vals: List[float]) -> float:
    g = 0.0
    prev = None
    for v in vals:
        if prev is not None and v > prev:
            g += v - prev
        prev = v
    return round(g + 0.0, 2)


def _sum_neg(vals: List[float]) -> float:
    g = 0.0
    prev = None
    for v in vals:
        if prev is not None and prev > v:
            g += prev - v
        prev = v
    return round(g + 0.0, 2)


def _sum_pos_range(vals: List[float], i0: int, i1: int) -> float:
    g = 0.0
    lo = max(1, i0 + 1)
    hi = min(len(vals), i1 + 1)
    for i in range(lo, hi):
        d = vals[i] - vals[i - 1]
        if d > 0.0:
            g += d
    return round(g + 0.0, 2)


class RunningGenerator:

    def __init__(self,
                 start: Tuple[float, float],
                 distance_km: float,
                 start_time,
                 checkpoints: Optional[Sequence] = None,
                 profile: Optional[RunnerProfile] = None,
                 mode: str = RouteMode.LOOP,
                 end: Optional[Tuple[float, float]] = None,
                 sample_interval_s: float = DEFAULT_SAMPLE_INTERVAL,
                 seed: Optional[int] = None,
                 target_duration_s: Optional[float] = None,
                 noise_sigma_m: float = 1.0,
                 shape: str = SHAPE_TRACK,
                 route_polyline: Optional[Sequence[Tuple[float, float]]] = None,
                 route_closed: Optional[bool] = None,
                 base_ele_m: Optional[float] = None,
                 snap_checkpoints: bool = True,
                 keep_order: bool = False,
                 ele_profile: str = "auto",
                 ele_relief_m: Optional[float] = None,
                 ele_gps_sigma_m: Optional[float] = None,
                 ele_max_grade: float = 0.06,
                 ele_texture: str = "standard",
                 pace_bounds: Optional[Tuple[float, float]] = None,
                 ):







        self.pace_bounds = None
        if pace_bounds:
            try:
                f, s = float(pace_bounds[0]), float(pace_bounds[1])
            except (TypeError, ValueError, IndexError):
                f = s = 0.0
            if f > 0 and s > f:
                self.pace_bounds = (f, s)

        self.start = (float(start[0]), float(start[1]))





        self._route = None
        if route_polyline:
            pts = []
            for p in route_polyline:
                if p is None:
                    continue
                try:
                    pts.append((float(p[0]), float(p[1])))
                except (TypeError, ValueError, IndexError):
                    continue
            if len(pts) < 3:
                raise ValueError("route_polyline 至少需要 3 个有效点（收到 %d 个）" % len(pts))
            self._route = pts
        self._route_closed = (bool(route_closed) if route_closed is not None
                              else (mode == RouteMode.LOOP))
        self.drawn_info: Optional[dict] = None

        self._auto_distance = (distance_km is None or float(distance_km) <= 0)
        if self._auto_distance:
            if self._route is None:
                raise ValueError("必须给 distance_km；或传 route_polyline 让里程按画线长度自算")
            self.distance_m = 0.0     
        else:
            self.distance_m = float(distance_km) * 1000.0

        self._drawn_coords: Optional[List[Tuple[float, float]]] = None
        self._drawn_warns: List[str] = []



        self.snap_checkpoints = bool(snap_checkpoints)

        self.keep_order = bool(keep_order)

        self.ele_profile = (ele_profile or "auto").lower()
        if self.ele_profile not in _TERRAIN.PROFILE_RELIEF:
            raise ValueError("未知 ele_profile: %r" % ele_profile)
        self.ele_texture = (ele_texture or "standard").lower()
        if self.ele_texture not in _TERRAIN.TEXTURES:
            raise ValueError("未知 ele_texture: %r" % ele_texture)
        self.ele_relief_m = (None if ele_relief_m in (None, "")
                             else float(ele_relief_m))
        if self.ele_relief_m is not None and not (0.2 <= self.ele_relief_m <= 20.0):
            raise ValueError("ele_relief_m 应在 0.2~20m 之间: %r" % ele_relief_m)
        self.ele_gps_sigma_m = (ELE_GPS_SIGMA if ele_gps_sigma_m in (None, "")
                                else float(ele_gps_sigma_m))
        if not (0.0 <= self.ele_gps_sigma_m <= 3.0):
            raise ValueError("ele_gps_sigma_m 应在 0~3m 之间: %r" % ele_gps_sigma_m)
        self.ele_max_grade = float(ele_max_grade)
        if not (0.005 <= self.ele_max_grade <= 0.20):
            raise ValueError("ele_max_grade 应在 0.005~0.20 之间: %r" % ele_max_grade)
        self.mode = mode
        self.end = end
        self.dt = float(sample_interval_s)
        self.noise_sigma_m = noise_sigma_m







        if base_ele_m in (None, ""):
            self.base_ele_m = None
        else:
            self.base_ele_m = float(base_ele_m)
            if not (-500.0 <= self.base_ele_m <= 9000.0):
                raise ValueError("base_ele_m 超出合理范围（-500~9000m）: %r"
                                 % (base_ele_m,))

        self.shape = shape if shape in SHAPES else SHAPE_ELLIPSE


        self.checkpoints: List[Checkpoint] = []
        for cp in (checkpoints or []):
            if isinstance(cp, Checkpoint):
                self.checkpoints.append(cp)
            elif isinstance(cp, dict):
                self.checkpoints.append(Checkpoint(
                    name=cp.get("name", f"打卡点{len(self.checkpoints)+1}"),
                    lat=float(cp["lat"]), lon=float(cp["lon"]),
                    radius_m=float(cp.get("radius_m", 30.0)),
                ))
            else:
                name, la, lo = cp[0], cp[1], cp[2]
                radius = cp[3] if len(cp) > 3 else 30.0
                self.checkpoints.append(Checkpoint(name, float(la), float(lo), float(radius)))








        if self._route is not None:
            self._prepare_drawn_geometry()


        self.start_time = self._parse_time(start_time)

        self.profile = profile or RunnerProfile()
        self.target_duration_s = target_duration_s









        if seed is not None:
            self.rng = random.Random(seed)
        else:
            entropy = (int(self.start_time.timestamp()) * 1000003
                       ^ time.time_ns() ^ (os.getpid() << 17))
            self.rng = random.Random(entropy)


        self.all_points_valid = False
        self.min_point_score = 0
        self.laps = 1

        self.terrain = None
        self.grades: List[float] = []
        self.warnings: List[str] = []

        if self._drawn_warns:
            self.warnings.extend(self._drawn_warns)




    @staticmethod
    def _parse_time(t) -> datetime:
        if isinstance(t, datetime):
            dt = t.replace(microsecond=0)
        elif isinstance(t, (int, float)):
            dt = datetime.fromtimestamp(t).replace(microsecond=0)
        else:
            s = str(t).strip()
            fmts = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S",
                    "%Y/%m/%d %H:%M", "%m-%d %H:%M", "%H:%M:%S", "%H:%M")
            dt = None
            for f in fmts:
                try:
                    dt = datetime.strptime(s, f)
                    if "%Y" not in f:                
                        now = datetime.now()
                        dt = dt.replace(year=now.year, month=now.month,
                                        day=now.day)
                    dt = dt.replace(microsecond=0)
                    break
                except ValueError:
                    continue
            if dt is None:
                raise ValueError(f"无法解析时间: {t!r}")



        now = datetime.now().replace(microsecond=0)
        if dt > now:
            dt = now
        return dt




    def _speed_profile(self, n: int) -> List[float]:
        base = self.profile.base_speed
        fit = self.profile.fitness
        rng = self.rng
        speeds: List[float] = []



        def _noise_curve(cells: int, amp: float) -> List[float]:
            cells = max(2, int(cells))
            lattice = [rng.gauss(0.0, 1.0) for _ in range(cells + 2)]
            vals = []
            for i in range(n):
                x = i / max(1, n - 1) * cells
                i0 = min(cells, int(x))
                u = _TERRAIN.smoothstep(x - i0)
                vals.append(lattice[i0] * (1.0 - u) + lattice[i0 + 1] * u)
            mean = sum(vals) / len(vals)
            sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
            if sd < 1e-9:
                return [0.0] * n
            return [(v - mean) / sd * amp for v in vals]





        block = _noise_curve(rng.randint(2, 4), 0.008)
        slow = _noise_curve(rng.randint(4, 7), 0.012)
        medium = _noise_curve(rng.randint(10, 16), 0.014)
        fast = _noise_curve(rng.randint(26, 44), 0.0120)
        micro_rho = 0.70
        micro = []
        micro_v = 0.0
        for _ in range(n):
            micro_v = (micro_rho * micro_v
                       + rng.gauss(0.0, 0.0060 * math.sqrt(1.0 - micro_rho * micro_rho)))
            micro.append(micro_v)


        events = [0.0] * n
        for _ in range(max(1, n // 85)):
            center = rng.uniform(0.08, 0.92) * n
            half = rng.uniform(2.5, 6.0)
            amp = rng.uniform(0.012, 0.032) * (1.0 if rng.random() < 0.55 else -1.0)
            lo = max(1, int(center - half * 2.0))
            hi = min(n, int(center + half * 2.0) + 1)
            for j in range(lo, hi):
                u = (j - center) / max(1e-9, half * 2.0)
                events[j] += amp * 0.5 * (1.0 + math.cos(math.pi * u))

        fatigue_onset = rng.uniform(0.55, 0.72)
        fade_amp = (0.012 + 0.018 * (1.0 - fit)) * rng.uniform(0.85, 1.15)


        split_amp = rng.uniform(0.018, 0.028) * (1.0 if rng.random() < 0.62 else -1.0)

        for i in range(n):
            t = i / max(1, n - 1)


            warm = 0.92 + 0.08 * (t / 0.03) if t < 0.03 else 1.0


            if t > fatigue_onset:
                fade = 1.0 - fade_amp * ((t - fatigue_onset) /
                                         max(1e-9, 1.0 - fatigue_onset))
            else:
                fade = 1.0


            split = split_amp * (2.0 * t - 1.0)
            wave = (1.0 + block[i] + slow[i] + medium[i] + split
                    + fast[i] + micro[i] + events[i])
            v = base * warm * fade * wave



            speeds.append(max(base * 0.94, min(base * 1.041, v)))


        w = 1 if n >= 48 else 0
        sm = []
        for i in range(n):
            a, b = max(0, i - w), min(n, i + w + 1)
            sm.append(sum(speeds[a:b]) / (b - a))


        m = sum(sm) / len(sm)
        if m > 1e-9:
            sm = [v * base / m for v in sm]







        if self.pace_bounds:
            fast_s, slow_s = self.pace_bounds
            v_lo, v_hi = 1000.0 / slow_s, 1000.0 / fast_s     
            if not (v_lo <= base <= v_hi):
                raise ValueError(
                    "目标配速 %d s/km 不在学校允许区间 %d~%d s/km 内"
                    % (1000.0 / base, fast_s, slow_s))



            v_lo_m = min(max(v_lo * 1.015, v_lo), base)
            v_hi_m = max(min(v_hi * 0.985, v_hi), base)
            k = 1.0
            hi_v, lo_v = max(sm), min(sm)
            if hi_v > v_hi_m and hi_v > base:
                k = min(k, (v_hi_m - base) / (hi_v - base))
            if lo_v < v_lo_m and base > lo_v:
                k = min(k, (base - v_lo_m) / (base - lo_v))
            k = max(0.0, min(1.0, k))
            if k < 1.0:
                sm = [base + (v - base) * k for v in sm]

            sm = [min(v_hi, max(v_lo, v)) for v in sm]
        return sm




    def _terrain_positions(self, points: Sequence) -> Tuple[float, List[float]]:
        total = max(1.0, float(points[-1].dist_from_start))
        laps = max(1, int(getattr(self, "laps", 1) or 1))
        cycle = max(1.0, total / laps)
        ds = [float(p.dist_from_start) for p in points]
        if self.mode == RouteMode.OUT_AND_BACK:
            span = max(1.0, cycle * 0.5)
            positions = []
            for d in ds:
                within = d % cycle
                positions.append(min(within, cycle - within))
            return span, positions
        span = max(1.0, cycle)
        return span, [d % span for d in ds]

    def _make_elevation(self, points: Sequence) -> Tuple[List[float], List[float]]:
        rng = self.rng
        base_cal = rng.uniform(29, 45)   
        base = self.base_ele_m if self.base_ele_m is not None else base_cal
        span, positions = self._terrain_positions(points)
        field = _TERRAIN.TerrainProfile(
            span, random.Random(rng.getrandbits(64)), base,
            profile=self.ele_profile,
            relief_m=self.ele_relief_m,
            texture=self.ele_texture,
            max_grade=self.ele_max_grade,
        )
        eles: List[float] = []



        rho = max(0.0, min(0.98, float(ELE_GPS_RHO)))
        innov_sd = max(0.0, float(self.ele_gps_sigma_m)) * math.sqrt(1.0 - rho * rho)
        ele_noise = 0.0
        for pos in positions:
            ele_noise = rho * ele_noise + rng.gauss(0.0, innov_sd)
            eles.append(field.ele(pos) + ele_noise)
        grades = _TERRAIN.grades_from_profile(points, positions, field,
                                              win_m=150.0)

        self.terrain = field
        self.terrain_positions = positions
        self.grades = grades
        return eles, grades




    def _prepare_drawn_geometry(self) -> None:
        snap = ([(c.name, c.lat, c.lon) for c in self.checkpoints]
                if (self.checkpoints and self.snap_checkpoints) else None)
        coords, info = _ROUTE.prepare_drawn(
            self._route,
            target_len=(None if self._auto_distance else self.distance_m),
            closed=self._route_closed,
            start=self.start,
            step_m=_ROUTE.TRACK_STEP_M,
            snap_points=snap,
            hit_m=_ROUTE.DRAWN_HIT_M,
            max_detour_m=_ROUTE.DRAWN_MAX_DETOUR_M,
        )
        self._drawn_coords = coords
        self.drawn_info = info
        if self._auto_distance:

            self.distance_m = float(info["len_m"])
        if self.distance_m < 200.0:
            raise ValueError("手画路线只有 %.0fm，太短了（至少要 200m）" % self.distance_m)
        for w in (info.get("warnings") or []):
            self._drawn_warns.append(w)
        for m in (info.get("missing") or []):
            self._drawn_warns.append(
                "手画路线无法吸附到打卡点「%s」：最近 %.1fm（超过 %.0fm 上限）"
                % (m["name"], m["dev_m"], _ROUTE.DRAWN_MAX_DETOUR_M))

    def _plan_drawn(self, waypoints) -> Tuple[List[Tuple[float, float]], int]:
        if self._drawn_coords is None:
            self._prepare_drawn_geometry()
        return self._drawn_coords, 1




    def generate(self) -> TrackRecord:
        prof = self.profile
        rng = self.rng






        if self.checkpoints:
            wps = [(c.lat, c.lon) for c in self.checkpoints]





            _far_m = max(3000.0, self.distance_m * 3.0)
            _near = [p for p in wps
                     if haversine(self.start[0], self.start[1], p[0], p[1]) <= _far_m]
            if len(_near) >= 2:
                wps = _near
            need = min_tour_length(self.start, wps, mode=self.mode, end=self.end)

            min_needed = need * 1.12
            if self.distance_m < min_needed:
                if min_needed > max(self.distance_m * 4.0, 20000.0):

                    self.warnings.append(
                        "打卡点跨度过大（最短巡游 %.1fkm，请求 %.2fkm）——"
                        "多半混进了别的校区的点，已按请求里程生成"
                        % (min_needed / 1000, self.distance_m / 1000))
                elif self._route is not None:




                    self.warnings.append(
                        "手画里程 %.2fkm 小于经过全部 %d 个打卡点所需的最短 %.2fkm —— "
                        "本条路线很可能打不全卡（已按画线里程保留，未自动放大）"
                        % (self.distance_m / 1000, len(self.checkpoints),
                           min_needed / 1000))
                else:
                    self.warnings.append(
                        f"目标距离 {self.distance_m/1000:.2f}km 不足以经过全部 "
                        f"{len(self.checkpoints)} 个打卡点 (最短需 "
                        f"{min_needed/1000:.2f}km)。已自动上调到 "
                        f"{min_needed/1000:.2f}km。")
                    self.distance_m = min_needed








        if (self.shape == SHAPE_TRACK and self.checkpoints
                and self._route is None
                and _ROUTE.TRACK_SNAP_LAPS):
            _before = self.distance_m
            self.distance_m, _laps_snap = _ROUTE.snap_track_target(
                self.distance_m,
                [(c.lat, c.lon) for c in self.checkpoints],
                start_mode=getattr(_ROUTE, "TRACK_START_MODE", None),


                exact=getattr(_ROUTE, "TRACK_EXACT_DELIVER", False))
            if _laps_snap and abs(self.distance_m - _before) > 1.0:
                self.warnings.append(
                    "跑道形状：里程已吸附到 %d 圈 × 自然单圈长 ⇒ %.0f m"
                    "（请求 %.0f m）。这样跑道与打卡点 OBB 精确重合，"
                    "打卡点不会被推离。" % (_laps_snap, self.distance_m, _before))


        if self.target_duration_s:
            est_dur = float(self.target_duration_s)
            self.distance_m = prof.base_speed * est_dur
        else:




            est_dur = self.distance_m / prof.base_speed


        n = max(20, int(round(est_dur / self.dt)) + 1)





        if n > 120000:
            raise RuntimeError(
                "轨迹采样点过多（%d 个，约 %.0f km）：打卡点可能跨了多个校区，"
                "请检查校区坐标或改用自由跑" % (n, self.distance_m / 1000.0))


        self._est_dur = est_dur


        speeds = self._speed_profile(n)


        waypoints = [(c.lat, c.lon) for c in self.checkpoints]










        if self._route is not None:

            coords, self.laps = self._plan_drawn(waypoints)
        else:
            coords, self.laps = plan_route(self.start, waypoints, self.distance_m,
                                           mode=self.mode, end=self.end, rng=rng,
                                           noise_sigma_m=0.0, shape=self.shape,
                                           keep_order=self.keep_order)

        coords = self._align_geometry(coords, n, speeds)






        if self._drawn_coords is not None and self.checkpoints:
            coords, s_info = _ROUTE.snap_samples_to_points(
                coords, [(c.name, c.lat, c.lon) for c in self.checkpoints])
            self.drawn_info = dict(self.drawn_info or {})
            self.drawn_info["sample_dev_m"] = s_info.get("dev_m")



        coords = add_sample_noise(coords, self.noise_sigma_m, rng)




        coords = self._correct_length(coords, self.distance_m)












        if self.mode == RouteMode.LOOP and len(coords) >= 6:
            coords = self._flatten_tail_segment(coords)











        points, cum = self._walk(coords, speeds, n)
        if not points:
            raise RuntimeError("未生成任何轨迹点")


        for _ in range(8):
            if cum <= 1e-6:
                break











            dev = cum - self.distance_m
            if -1e-6 <= dev <= 0.5:
                break

            cur_geo = sum(haversine(coords[i - 1][0], coords[i - 1][1],
                                    coords[i][0], coords[i][1])
                          for i in range(1, len(coords)))
            nxt = cur_geo * (self.distance_m / cum)
            coords = self._correct_length(coords, max(1.0, nxt))
            points, cum = self._walk(coords, speeds, n)
            if not points:
                raise RuntimeError("未生成任何轨迹点")


















        self._fit_pace_bounds(points)
        self._sync_reported_distance(points)
        real_dist = points[-1].dist_from_start
        real_dur = (points[-1].ts_ms - points[0].ts_ms) / 1000.0




        eles, grades = self._make_elevation(points)
        for p, e in zip(points, eles):
            p.ele = e


        self._fill_physiology(points, real_dist, real_dur, grades)


        rec = self._build_record(points, real_dist, real_dur)


        rec.checkpoints = self._resolve_checkpoints(points)


        self._validate(points)
        rec.all_points_valid = self.all_points_valid
        rec.min_point_score = self.min_point_score
        rec.warnings = list(self.warnings)

        return rec


    def _correct_length(self, coords: List[Tuple[float, float]],
                        target_m: float) -> List[Tuple[float, float]]:
        if len(coords) < 3 or target_m <= 0:
            return coords
        cur = sum(haversine(coords[i - 1][0], coords[i - 1][1],
                            coords[i][0], coords[i][1])
                  for i in range(1, len(coords)))
        if cur <= 1e-6:
            return coords

        closed = self.mode == RouteMode.LOOP
        if closed:







            n_pts = len(coords) - 1          
            cx = sum(coords[i][0] for i in range(n_pts)) / n_pts
            cy = sum(coords[i][1] for i in range(n_pts)) / n_pts
            k = target_m / cur
            out = [(cx + (a - cx) * k, cy + (b - cy) * k) for a, b in coords]

            la0, lo0 = coords[0]
            d0a, d0b = la0 - out[0][0], lo0 - out[0][1]
            out = [(a + d0a, b + d0b) for a, b in out]





            gap = haversine(out[-1][0], out[-1][1], out[0][0], out[0][1])
            seg_med = cur / max(1, len(out) - 1)
            if gap > seg_med * 0.5:

                brg = bearing(out[-1][0], out[-1][1], out[0][0], out[0][1])
                out[-1] = dest_point(out[-1][0], out[-1][1], brg, gap * 0.5)
            else:
                out[-1] = out[0]
            return out


        p0, pN = coords[0], coords[-1]
        cx = (p0[0] + pN[0]) * 0.5
        cy = (p0[1] + pN[1]) * 0.5
        out = list(coords)
        for _ in range(6):
            cur = sum(haversine(out[i - 1][0], out[i - 1][1],
                                out[i][0], out[i][1])
                      for i in range(1, len(out)))
            if cur <= 1e-6:
                break
            k = target_m / cur
            if abs(k - 1.0) < 1e-5:
                break
            out = [(cx + (a - cx) * k, cy + (b - cy) * k) for a, b in out]

            d0a, d0b = p0[0] - out[0][0], p0[1] - out[0][1]
            out = [(a + d0a, b + d0b) for a, b in out]

            ra, rb = pN[0] - out[-1][0], pN[1] - out[-1][1]
            if abs(ra) > 1e-12 or abs(rb) > 1e-12:
                m = len(out) - 1
                out = [(a + ra * (i / m) ** 2.2, b + rb * (i / m) ** 2.2)
                       for i, (a, b) in enumerate(out)]
        return out


    def _flatten_tail_segment(self, coords: List[Tuple[float, float]],
                              lookback: int = 8,
                              ) -> List[Tuple[float, float]]:
        out = [tuple(p) for p in coords]
        n = len(out)
        if n < lookback + 3:
            return out

        def seg_at(i):       
            return haversine(out[i - 1][0], out[i - 1][1],
                             out[i][0], out[i][1])

        segs = [seg_at(i) for i in range(1, n)]
        if not segs:
            return out
        med = sorted(segs)[len(segs) // 2]
        if med <= 1e-6:
            return out
        last = segs[-1]
        if last <= med * 1.35:
            return out

        excess = last - med





        shift = excess
        idx = n - 2
        depth = 0
        while idx > 0 and shift > 0.05 and depth < lookback:
            curp = out[idx]
            nxt = out[idx + 1]
            sl = haversine(curp[0], curp[1], nxt[0], nxt[1])
            if sl <= 1e-9:
                break

            step = min(shift, sl * 0.6)
            f = step / sl
            out[idx] = (curp[0] + (nxt[0] - curp[0]) * f,
                        curp[1] + (nxt[1] - curp[1]) * f)

            shift = step * 0.55
            idx -= 1
            depth += 1
        return out


    def _smooth_closing_gap(self, coords: List[Tuple[float, float]],
                            speeds: List[float],
                            lookback: int = 6) -> List[Tuple[float, float]]:
        if self.mode != RouteMode.LOOP or len(coords) < lookback + 3:
            return coords

        out = [tuple(p) for p in coords]
        m = len(out) - 1
        segs = [haversine(out[i - 1][0], out[i - 1][1], out[i][0], out[i][1])
                for i in range(1, len(out))]
        if not segs:
            return out

        avg = sum(segs) / len(segs)
        if avg <= 1e-6 or segs[-1] <= avg * 1.35:
            return out

        excess = segs[-1] - avg
        rng_pts = min(lookback, m - 1)
        if rng_pts < 2:
            return out


        w = [i + 1 for i in range(rng_pts)]
        wsum = float(sum(w))

        for j, wi in enumerate(w):
            idx = m - rng_pts + j          
            if idx <= 0:
                continue
            shift = excess * (wi / wsum)
            la_p, lo_p = out[idx - 1]
            la_c, lo_c = out[idx]
            d = haversine(la_p, lo_p, la_c, lo_c)
            if d < 1e-9:
                continue
            brg = bearing(la_p, lo_p, la_c, lo_c)

            new_d = max(0.5, d - shift * 0.5)
            out[idx] = dest_point(la_p, lo_p, brg, new_d)


        out[-1] = out[0]
        return out


    def _align_geometry(self, coords: List[Tuple[float, float]],
                        n: int, speeds: List[float]) -> List[Tuple[float, float]]:
        if len(coords) < 2:
            return [(self.start[0], self.start[1])] * n


        cumlen = [0.0]
        for i in range(1, len(coords)):
            cumlen.append(cumlen[-1] + haversine(coords[i - 1][0], coords[i - 1][1],
                                                 coords[i][0], coords[i][1]))
        total = cumlen[-1] or 1.0







        _st = self._get_steps(n, self._target_dur())
        steps = [v * s for v, s in zip(speeds, _st)]
        run = [0.0]
        for s in steps:
            run.append(run[-1] + s)
        run_total = run[-1] or 1.0
        prog = [r / run_total for r in run]


        prog[0] = 0.0
        prog[-1] = 1.0












        if n > 8:
            step_med = sorted(prog[i] - prog[i - 1]
                              for i in range(1, n))[(n - 1) // 2]
            k = min(8, n - 2)
            last_gap = prog[-1] - prog[-2]
            if step_med > 1e-12 and last_gap > step_med * 1.25:
                i0 = n - 1 - k                       
                span = 1.0 - prog[i0]
                w = [speeds[i] * _st[i] for i in range(i0, n - 1)]
                wsum = sum(w)
                if wsum > 0:
                    acc = prog[i0]
                    for j in range(k):
                        acc += span * w[j] / wsum
                        prog[i0 + j + 1] = acc
                    prog[-1] = 1.0

        out = []
        j = 0
        for i in range(n):
            target = prog[i] * total

            while j < len(cumlen) - 2 and cumlen[j + 1] <= target:
                j += 1
            seg = cumlen[j + 1] - cumlen[j]
            t = 0.0 if seg < 1e-9 else (target - cumlen[j]) / seg
            t = max(0.0, min(1.0, t))
            la = coords[j][0] + (coords[j + 1][0] - coords[j][0]) * t
            lo = coords[j][1] + (coords[j + 1][1] - coords[j][1]) * t
            out.append((la, lo))
        return out


    def _target_dur(self) -> float:
        d = getattr(self, "_est_dur", None)
        if d is not None:
            return float(d)
        if self.target_duration_s:
            return float(self.target_duration_s)
        return self.distance_m / self.profile.base_speed

    def _get_steps(self, n: int, total_s: float) -> List[float]:
        cache = getattr(self, "_steps_cache", None)
        if cache is not None and cache[0] == n and abs(cache[1] - total_s) < 1e-9:
            return cache[2]
        steps = self._sample_steps(n, total_s)
        self._steps_cache = (n, total_s, steps)
        return steps

    def _sample_steps(self, n: int, total_s: float) -> List[float]:
        m = max(0, n - 1)
        if m == 0:
            return []
        rng = self.rng
        dt = self.dt



        if total_s <= m * dt * 0.5:
            return [total_s / m] * m
        steps: List[float] = []
        for _ in range(m):
            if rng.random() < 0.80:
                steps.append(dt)
            else:
                steps.append(float(rng.choice((1.0, 2.0, 3.0, 4.0, 6.0, 7.0, 8.0))))


        loose = [i for i, s in enumerate(steps) if s != dt]
        delta = total_s - sum(steps)
        if loose and abs(delta) > 1e-9:
            per = delta / len(loose)
            for i in loose:
                steps[i] = max(0.5, steps[i] + per)

        resid = total_s - sum(steps)
        if abs(resid) > 1e-6 and sum(steps) > 0:
            k = total_s / sum(steps)
            steps = [s * k for s in steps]
        return steps

    def _walk(self, coords, speeds, n, total_s=None) -> Tuple[List[GeoPoint], float]:
        points: List[GeoPoint] = []
        cum = 0.0
        elapsed = 0.0
        prev_la, prev_lo = coords[0]
        t0 = self.start_time

        if total_s is None:
            total_s = self._target_dur()
        steps = self._get_steps(n, total_s)

        for i in range(n):
            la, lo = coords[i]
            low_gap = False

            if i == 0:
                seg = 0.0
                step = 0.0          
            else:
                step = steps[i - 1]
                seg = haversine(prev_la, prev_lo, la, lo)







                min_gap = max(0.4, speeds[i] * step * 0.55)
                low_gap = seg < min_gap












                anchor = (i == n - 1 and self.mode == RouteMode.LOOP)
                if low_gap and not anchor:
                    brg = (bearing(prev_la, prev_lo, la, lo)
                           if seg > 1e-9 else self.rng.uniform(0, 360))
                    la, lo = dest_point(prev_la, prev_lo, brg, min_gap)
                    seg = haversine(prev_la, prev_lo, la, lo)

            cum += seg
            elapsed += step
            ts = int((t0 + timedelta(seconds=elapsed)).timestamp() * 1000)














            spd = speeds[i] if (i > 0 and step > 0) else speeds[0]
            if spd <= 0:
                spd = 0.6

            points.append(GeoPoint(
                lat=la, lon=lo, ts_ms=ts, ele=0.0,
                speed=spd,
                dist_from_start=cum, seg_m=seg,
            ))
            prev_la, prev_lo = la, lo

        return points, cum


    _PACE_FIT_MARGIN = 0.03      
    _PACE_FIT_MIN_DT = 0.2       

    def _fit_pace_bounds(self, points: List[GeoPoint]) -> int:
        if not self.pace_bounds or len(points) < 3:
            return 0
        try:
            lo, hi = float(self.pace_bounds[0]), float(self.pace_bounds[1])
        except (TypeError, ValueError, IndexError):
            return 0
        if not (0 < lo < hi):
            return 0

        lo *= (1.0 + self._PACE_FIT_MARGIN)
        hi *= (1.0 - self._PACE_FIT_MARGIN)
        if hi <= lo:
            return 0

        n = len(points)
        dt = [(points[i].ts_ms - points[i - 1].ts_ms) / 1000.0
              for i in range(1, n)]
        ch = [haversine(points[i - 1].lat, points[i - 1].lon,
                        points[i].lat, points[i].lon)
              for i in range(1, n)]
        total = sum(dt)
        if total <= 0:
            return 0

        low_b = [max(self._PACE_FIT_MIN_DT, lo * d / 1000.0) for d in ch]
        high_b = [max(a, hi * d / 1000.0) for a, d in zip(low_b, ch)]


        x = [min(max(v, a), b) for v, a, b in zip(dt, low_b, high_b)]
        feasible = (sum(low_b) <= total <= sum(high_b))
        if not feasible:
            self.warnings.append(
                "折返过于密集：配速区间无法在 %d 秒内完全满足（需要 %.0f~%.0f 秒），"
                "已尽量贴近，图上可能仍有少量越界点" % (total, sum(low_b), sum(high_b)))


        for _ in range(6):
            diff = total - sum(x)
            if abs(diff) < 1e-6:
                break
            if diff > 0:
                slack = [b - v for v, b in zip(x, high_b)]
            else:
                slack = [v - a for v, a in zip(x, low_b)]
            room = sum(slack)
            if room <= 1e-9:

                break
            k = min(1.0, abs(diff) / room)
            if diff > 0:
                x = [v + k * s for v, s in zip(x, slack)]
            else:
                x = [v - k * s for v, s in zip(x, slack)]


        t0 = points[0].ts_ms
        acc = 0.0
        moved = 0
        for i in range(1, n):
            old = dt[i - 1]
            acc += x[i - 1]
            points[i].ts_ms = t0 + int(round(acc * 1000.0))
            if abs(x[i - 1] - old) > 1e-3:
                moved += 1
        if points[-1].ts_ms != t0 + int(round(total * 1000.0)):
            points[-1].ts_ms = t0 + int(round(total * 1000.0))
        return moved

    def _sync_reported_distance(self, points: List[GeoPoint]) -> None:
        if len(points) < 2:
            return
        target = float(points[-1].dist_from_start)
        if target <= 1e-9:
            return
        travel: List[float] = []
        total = 0.0
        for a, b in zip(points, points[1:]):
            dt = (b.ts_ms - a.ts_ms) / 1000.0
            inc = max(0.0, (a.speed + b.speed) * 0.5 * max(0.0, dt))
            travel.append(inc)
            total += inc
        if total <= 1e-9:
            return
        scale = target / total
        cum = 0.0
        points[0].dist_from_start = 0.0
        points[0].seg_m = 0.0
        for p, inc in zip(points[1:], travel):
            inc *= scale
            cum += inc
            p.dist_from_start = cum
            p.seg_m = inc

        delta = target - points[-1].dist_from_start
        if abs(delta) > 1e-9:
            points[-1].dist_from_start = target
            points[-1].seg_m = max(0.0, points[-1].seg_m + delta)


    def _fill_physiology(self, points: List[GeoPoint],
                         dist_m: float, dur_s: float,
                         grades: Optional[Sequence[float]] = None) -> None:
        prof = self.profile
        rng = self.rng
        avg_v = dist_m / dur_s if dur_s else prof.base_speed
        n = len(points)
        if grades is None or len(grades) != n:
            grades = [0.0] * n






        cad_min, cad_max = prof.cad_floor, prof.cad_ceil
        drift = 0.0
        local = 0.0
        micro = 0.0
        raw = []
        for p, g in zip(points, grades):
            v = max(0.35, p.speed)                  
            ratio = v / prof.base_speed


            drift = CAD_DRIFT_PULL * drift + rng.gauss(0, CAD_DRIFT_SIGMA)
            drift = max(-CAD_DRIFT_CLAMP, min(CAD_DRIFT_CLAMP, drift))
            local = CAD_LOCAL_PULL * local + rng.gauss(0, CAD_LOCAL_SIGMA)
            local = max(-CAD_LOCAL_CLAMP, min(CAD_LOCAL_CLAMP, local))
            micro = 0.50 * micro + rng.gauss(0, 0.0012)
            up = max(0.0, g)
            dn = max(0.0, -g)
            c = (prof.base_cadence * (ratio ** 0.16)
                 * (1.0 + CAD_GRADE_UP * up - CAD_GRADE_DOWN * dn)
                 * (1.0 + drift + local + micro))
            raw.append(max(cad_min, min(cad_max, c)))



        w = 1
        cad = []
        for i in range(len(raw)):
            a, b = max(0, i - w), min(len(raw), i + w + 1)
            cad.append(sum(raw[a:b]) / (b - a))



        cad_mean = sum(cad) / max(1, len(cad))
        if cad_mean > 1e-9:
            k = max(0.96, min(1.04, prof.base_cadence / cad_mean))


            cad = [max(cad_min, min(cad_max, c * k)) for c in cad]







        stride_floor = prof.height_cm * 0.34
        stride_ceil = prof.height_cm * 1.15
        for p, c in zip(points, cad):
            v = max(0.35, p.speed)
            st = prof.stride_cm(v, c)

            if st < stride_floor:
                st = stride_floor
                c = v * 6000.0 / st
            elif st > stride_ceil:
                st = stride_ceil
                c = v * 6000.0 / st




            c2 = max(cad_min, min(cad_max, c))
            if abs(c2 - c) > 1e-9:
                c = c2
                st = prof.stride_cm(v, c)
            p.cadence = c
            p.stride_cm = st




        max_hr = prof.max_hr()
        hr_base = 0.62 * max_hr + (avg_v - 2.6) * 11
        drift_total = 0.09 * max_hr
        times = [p.ts_ms / 1000.0 for p in points]

        climb = [min(0.6, max(0.0, g) * max(0.35, p.speed))
                 for p, g in zip(points, grades)]
        climb_lag = _TERRAIN.lag_filter(climb, times, HR_GRADE_LAG_S)
        for i, p in enumerate(points):
            t = i / max(1, n - 1)
            h = (hr_base
                 + drift_total * t                    
                 + (p.speed - avg_v) * 8.5            
                 + HR_GRADE_GAIN * climb_lag[i]       
                 - 120.0 * max(0.0, -grades[i])       
                 + rng.gauss(0, 2.2))
            p.hr = int(max(95, min(max_hr, h)))



    def _build_record(self, points: List[GeoPoint],
                      dist_m: float, dur_s: float) -> TrackRecord:
        prof = self.profile
        avg_v = dist_m / dur_s if dur_s else 0.0

        cad = [p.cadence for p in points]
        avg_cad = sum(cad) / len(cad)
        avg_stride = sum(p.stride_cm for p in points) / len(points)
        total_steps = int(sum(p.cadence / 60.0 * self.dt for p in points))














        _eles = [round(p.ele, 2) for p in points]
        _times = [p.ts_ms / 1000.0 for p in points]
        _sm = _ma_by_time(_eles, _times, ASC_SMOOTH_S)
        asc = ASC_CAL_K * _sum_pos(_sm)
        desc = ASC_CAL_K * _sum_neg(_sm)

        hrs = [p.hr for p in points]
        avg_hr = int(sum(hrs) / len(hrs))
        max_hr_v = max(hrs)


        kcal = prof.weight_kg * (dist_m / 1000.0) * 1.036

        splits = self._build_splits(points, _sm)

        avg_pace = dur_s / (dist_m / 1000.0) if dist_m else 0.0




        valid_paces = [1000.0 / p.speed
                       for p in points if p.speed > 0]
        best_pace = min(valid_paces) if valid_paces else avg_pace

        return TrackRecord(
            start_time=datetime.fromtimestamp(points[0].ts_ms / 1000),
            end_time=datetime.fromtimestamp(points[-1].ts_ms / 1000),
            distance_m=dist_m,
            duration_s=dur_s,
            points=points,
            splits=splits,
            avg_pace_s_per_km=avg_pace,
            best_pace_s_per_km=best_pace,
            avg_speed_mps=avg_v,
            max_speed_mps=max(p.speed for p in points),
            avg_cadence=avg_cad,
            avg_stride_cm=avg_stride,
            total_steps=total_steps,
            total_ascent_m=asc,
            total_descent_m=desc,
            avg_heart_rate=avg_hr,
            max_heart_rate=max_hr_v,
            calories=kcal,
        )


    def _build_splits(self, points: List[GeoPoint],
                      sm: Optional[List[float]] = None) -> List[Split]:
        splits: List[Split] = []
        if len(points) < 2:
            return splits



        prev_i = 0

        total_d = points[-1].dist_from_start
        if total_d <= 0:
            return splits


        target_m = self.distance_m if self.distance_m > 0 else total_d

        n_full = int(round(min(target_m, total_d) / 1000.0))
        if n_full < 1:
            n_full = int(total_d // 1000.0)

        n_full = max(0, min(n_full, int(total_d // 1000.0) + 1))

        tail_d = total_d - n_full * 1000.0


        merge_tail = (n_full >= 1 and 0.0 <= tail_d < 30.0)

        for km in range(1, n_full + 1):
            d_a = (km - 1) * 1000.0
            d_b = km * 1000.0
            if merge_tail and km == n_full:
                d_b = total_d                       
            if d_b > total_d:
                d_b = total_d
            if d_b - d_a < 1e-6:
                continue
            s = self._make_split_span(km, points, d_a, d_b, sm, prev_i)
            if s is not None:
                splits.append(s)
                prev_i = self._index_at_distance(points, d_b)


        if not merge_tail and tail_d >= 30.0:
            if len(points) - 1 > self._index_at_distance(points, n_full * 1000.0):
                s = self._make_split_span(n_full + 1, points,
                                          n_full * 1000.0, total_d, sm, prev_i)
                if s is not None:
                    s.partial = True
                    splits.append(s)

        return splits

    def _make_split_span(self, km: int, points: List[GeoPoint],
                         d_a: float, d_b: float,
                         sm: Optional[List[float]] = None,
                         i_prev: int = 0) -> Optional[Split]:
        if d_b - d_a < 1e-6:
            return None
        t_a, _ = self._interp_at(points, d_a)
        t_b, _ = self._interp_at(points, d_b)
        d = d_b - d_a
        t = max(0.0, t_b - t_a)
        pace = t / (d / 1000.0) if d > 0 else 0.0

        i_a = self._index_at_distance(points, d_a)
        i_b = self._index_at_distance(points, d_b)
        seg = points[max(0, i_a - 1):i_b + 1] or points[i_a:i_a + 1]









        if sm is not None and len(sm) == len(points):
            asc = ASC_CAL_K * _sum_pos_range(sm, i_prev, i_b)
        else:                                     
            _sele = [round(p.ele, 2) for p in seg]   
            _tsec = [p.ts_ms / 1000.0 for p in seg]
            asc = ASC_CAL_K * _sum_pos(_ma_by_time(_sele, _tsec, ASC_SMOOTH_S))
        return Split(
            km=km,
            distance_m=d,
            time_s=t,
            pace_s_per_km=pace,
            avg_cadence=sum(p.cadence for p in seg) / len(seg),
            avg_stride_cm=sum(p.stride_cm for p in seg) / len(seg),
            elev_gain_m=asc,
            avg_hr=int(sum(p.hr for p in seg) / len(seg)),
        )

    @staticmethod
    def _index_at_distance(points: List[GeoPoint], d: float) -> int:
        for i, p in enumerate(points):
            if p.dist_from_start >= d:
                return i
        return len(points) - 1

    @staticmethod
    def _interp_at(points: List[GeoPoint], d: float) -> Tuple[float, float]:
        if not points:
            return 0.0, 0.0
        t0 = points[0].ts_ms / 1000.0
        if d <= points[0].dist_from_start:
            return 0.0, points[0].ele
        if d >= points[-1].dist_from_start:
            return points[-1].ts_ms / 1000.0 - t0, points[-1].ele
        lo, hi = 0, len(points) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if points[mid].dist_from_start <= d:
                lo = mid
            else:
                hi = mid
        span = points[hi].dist_from_start - points[lo].dist_from_start
        f = 0.0 if span <= 1e-9 else (d - points[lo].dist_from_start) / span
        ta = points[lo].ts_ms / 1000.0 - t0
        tb = points[hi].ts_ms / 1000.0 - t0
        return ta + (tb - ta) * f, points[lo].ele + (points[hi].ele - points[lo].ele) * f


    def _resolve_checkpoints(self, points: List[GeoPoint]) -> List[dict]:
        out = []
        for cp in self.checkpoints:
            best_i, best_d = -1, float("inf")
            for i, p in enumerate(points):
                d = haversine(p.lat, p.lon, cp.lat, cp.lon)
                if d < best_d:
                    best_d, best_i = d, i
            cp.hit_index = best_i if best_d <= cp.radius_m else -1
            cp.hit_dist_m = best_d
            if cp.hit_index >= 0:
                cp.hit_time = datetime.fromtimestamp(
                    points[cp.hit_index].ts_ms / 1000).strftime("%H:%M:%S")
            out.append(cp.to_dict())
        return out


    def _validate(self, points: List[GeoPoint]) -> None:
        ok_all = True
        min_score = 10 ** 9
        for i, p in enumerate(points):
            s0 = p.speed
            s1 = p.seg_m if i > 0 else max(1.0, p.speed * self.dt)
            if not isValidPoint(IVP_W2, s0, s1, IVP_W3, IVP_W4, IVP_W5):
                ok_all = False
            sc = total_score(IVP_W2, s0, s1, IVP_W3)
            min_score = min(min_score, sc)
        self.all_points_valid = ok_all
        self.min_point_score = min_score if min_score < 10 ** 9 else 0




    def export_json(self, rec: TrackRecord, path: str) -> None:





        import json as _json
        from . import route as _route
        d = _json.loads(rec.to_json())
        d["last_straight_m"] = float(getattr(_route, "LAST_STRAIGHT_M", 0.0) or 0.0)
        with open(path, "w", encoding="utf-8") as f:
            f.write(_json.dumps(d, ensure_ascii=False, indent=2))

    def export_gpx(self, rec: TrackRecord, path: str) -> None:
        lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<gpx version="1.1" creator="RunningGenerator"',
                 '     xmlns="http://www.topografix.com/GPX/1/1">',
                 '  <trk><name>Running</name><trkseg>']
        for p in rec.points:
            t = datetime.fromtimestamp(p.ts_ms / 1000).strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(f'    <trkpt lat="{p.lat:.7f}" lon="{p.lon:.7f}">'
                         f'<ele>{p.ele:.1f}</ele><time>{t}</time></trkpt>')
        lines += ['  </trkseg></trk>', '</gpx>']
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def export_csv(self, rec: TrackRecord, path: str) -> None:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("idx,timestamp,time,lat,lon,ele,speed_mps,cadence,stride_cm,hr,dist_m,seg_m\n")
            for i, p in enumerate(rec.points):
                f.write(f"{i},{p.ts_ms},"
                        f"{datetime.fromtimestamp(p.ts_ms/1000).strftime('%H:%M:%S')},"
                        f"{p.lat:.7f},{p.lon:.7f},{p.ele:.2f},{p.speed:.4f},"
                        f"{p.cadence:.1f},{p.stride_cm:.1f},{p.hr},"
                        f"{p.dist_from_start:.2f},{p.seg_m:.3f}\n")

    def export_all(self, rec: TrackRecord, outdir: str, prefix: str = "run") -> dict:
        import os
        os.makedirs(outdir, exist_ok=True)
        paths = {
            "json": os.path.join(outdir, f"{prefix}.json"),
            "gpx": os.path.join(outdir, f"{prefix}.gpx"),
            "csv": os.path.join(outdir, f"{prefix}.csv"),
        }
        self.export_json(rec, paths["json"])
        self.export_gpx(rec, paths["gpx"])
        self.export_csv(rec, paths["csv"])
        return paths





def generate_record(start_lat: float, start_lon: float, distance_km: float,
                    start_time=None, checkpoints=None,
                    pace_s_per_km: float = 330.0, mode: str = RouteMode.LOOP,
                    end=None, seed: Optional[int] = None, cadence: float = 172.0,
                    height_cm: float = 172.0, weight_kg: float = 65.0,
                    age: int = 22, fitness: float = 0.5,
                    sample_interval_s: float = DEFAULT_SAMPLE_INTERVAL,
                    shape: str = SHAPE_TRACK,
                    ) -> TrackRecord:
    if start_time is None:
        start_time = datetime.now().replace(microsecond=0)
    prof = RunnerProfile(base_pace_s_per_km=pace_s_per_km,
                         base_cadence=cadence,
                         height_cm=height_cm,
                         weight_kg=weight_kg,
                         age=age,
                         fitness_level=fitness)
    gen = RunningGenerator(
        start=(start_lat, start_lon),
        distance_km=distance_km,
        start_time=start_time,
        checkpoints=checkpoints,
        profile=prof,
        mode=mode,
        end=end,
        seed=seed,
        sample_interval_s=sample_interval_s,
        shape=shape,
    )
    return gen.generate()
