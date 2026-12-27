from __future__ import annotations

import bisect
import math
from typing import List, Sequence, Tuple



PROFILE_RELIEF = {


    "auto": (3.0, 4.5),
    "flat": (0.5, 1.2),
    "rolling": (3.0, 6.0),
    "hilly": (6.0, 10.0),
}


TEXTURES = {
    "smooth": {"step_sd": 0.55, "events": (0, 3), "small_amp": (0.10, 0.24)},
    "standard": {"step_sd": 0.85, "events": (0, 3), "small_amp": (0.15, 0.40)},
    "rich": {"step_sd": 1.10, "events": (2, 5), "small_amp": (0.22, 0.52)},
}

_GRID_STEP_M = 2.0
_EPS = 1e-9


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def smoothstep(u: float) -> float:
    u = _clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


class _KnotSeries:

    def __init__(self, span_m: float, rng, gap_lo: float, gap_hi: float,
                 step_sd: float, decay: float = 1.0):
        span_m = max(1.0, float(span_m))
        xs = [0.0]
        ys = [0.0]
        while xs[-1] < span_m - _EPS:
            gap = rng.uniform(gap_lo, gap_hi)
            xs.append(min(span_m, xs[-1] + max(1.0, gap)))
            ys.append(ys[-1] * decay + rng.gauss(0.0, step_sd))
        if len(xs) >= 2:

            ys[-1] = ys[0]
        self.xs = xs
        self.ys = ys

    def sample(self, x: float) -> float:
        if x <= self.xs[0]:
            return self.ys[0]
        if x >= self.xs[-1]:
            return self.ys[-1]
        i = bisect.bisect_right(self.xs, x) - 1
        i = max(0, min(len(self.xs) - 2, i))
        x0, x1 = self.xs[i], self.xs[i + 1]
        y0, y1 = self.ys[i], self.ys[i + 1]
        span = x1 - x0
        if span <= _EPS:
            return y1
        return y0 + (y1 - y0) * ((x - x0) / span)


class _ValueNoise:

    def __init__(self, span_m: float, rng, gap_lo: float = 30.0,
                 gap_hi: float = 100.0):
        span_m = max(1.0, float(span_m))
        xs = [0.0]
        ys = [rng.uniform(-1.0, 1.0)]
        while xs[-1] < span_m - _EPS:
            gap = rng.uniform(gap_lo, gap_hi)
            xs.append(min(span_m, xs[-1] + max(1.0, gap)))
            ys.append(rng.uniform(-1.0, 1.0))
        if len(xs) >= 2:
            ys[-1] = ys[0]
        self.xs = xs
        self.ys = ys

    def sample(self, x: float) -> float:
        if x <= self.xs[0]:
            return self.ys[0]
        if x >= self.xs[-1]:
            return self.ys[-1]
        i = bisect.bisect_right(self.xs, x) - 1
        i = max(0, min(len(self.xs) - 2, i))
        x0, x1 = self.xs[i], self.xs[i + 1]
        y0, y1 = self.ys[i], self.ys[i + 1]
        span = x1 - x0
        if span <= _EPS:
            return y1
        u = smoothstep((x - x0) / span)
        return y0 * (1.0 - u) + y1 * u


def _raised_cosine(x: float, center: float, width: float) -> float:
    if width <= _EPS:
        return 0.0
    u = (x - center) / (width * 0.5)
    if u <= -1.0 or u >= 1.0:
        return 0.0
    return 0.5 * (1.0 + math.cos(math.pi * u))


def _limit_periodic_slope(grid: List[float], relief: float, limit: float) -> List[float]:
    m = len(grid) - 1
    if m < 3 or relief <= 0.0 or limit <= 0.0:
        return grid
    vals = list(grid[:m])
    for _ in range(256):
        max_delta = max(abs(vals[(i + 1) % m] - vals[i]) for i in range(m))
        if max_delta <= limit + 1e-12:
            break
        vals = [(vals[(i - 1) % m] + 2.0 * vals[i] + vals[(i + 1) % m]) / 4.0 for i in range(m)]
        lo, hi = min(vals), max(vals)
        if hi - lo <= _EPS:
            break
        vals = [(v - lo) / (hi - lo) * relief for v in vals]
    max_delta = max(abs(vals[(i + 1) % m] - vals[i]) for i in range(m))
    if max_delta > limit:
        scale = limit / max_delta
        vals = [vals[0] + (v - vals[0]) * scale for v in vals]
    return vals + [vals[0]]

class TerrainProfile:

    def __init__(self, span_m: float, rng, base_m: float,
                 profile: str = "auto", relief_m: float = None,
                 texture: str = "standard", max_grade: float = 0.06):
        self.span = max(1.0, float(span_m))
        self.base = float(base_m)
        profile = (profile or "auto").lower()
        texture = (texture or "standard").lower()
        if profile not in PROFILE_RELIEF:
            profile = "auto"
        if texture not in TEXTURES:
            texture = "standard"
        self.profile = profile
        self.texture = texture

        lo_relief, hi_relief = PROFILE_RELIEF[profile]
        if relief_m is None:
            self.relief = rng.uniform(lo_relief, hi_relief)
        else:
            self.relief = _clamp(float(relief_m), 0.2, 20.0)
        self.max_grade = _clamp(float(max_grade), 0.005, 0.20)

        cfg = TEXTURES[texture]


        base_series = _KnotSeries(self.span, rng, 300.0, 650.0,
                                  cfg["step_sd"], decay=0.94)

        large_series = _KnotSeries(self.span, rng, 1000.0, 3000.0,
                                   0.80, decay=0.88)

        small_noise = _ValueNoise(self.span, rng, 30.0, 100.0)
        small_amp = rng.uniform(*cfg["small_amp"])


        n_events = rng.randint(*cfg["events"])
        events = []
        for _ in range(n_events):
            events.append((
                rng.uniform(0.0, self.span),
                rng.uniform(150.0, 600.0),
                rng.uniform(0.5, 2.0) * (1.0 if rng.random() > 0.42 else -1.0),
            ))

        def raw_shape(x: float) -> float:
            x %= self.span
            value = base_series.sample(x) + large_series.sample(x)
            value += small_amp * small_noise.sample(x)
            for center, width, amp in events:

                value += amp * _raised_cosine(x, center, width)
                value += amp * _raised_cosine(x + self.span, center, width)
                value += amp * _raised_cosine(x - self.span, center, width)
            return value

        n = max(3, int(math.ceil(self.span / _GRID_STEP_M)) + 1)
        self._dx = self.span / (n - 1)
        grid = [raw_shape(i * self._dx) for i in range(n)]
        lo, hi = min(grid), max(grid)
        if hi - lo > _EPS:
            grid = [(v - lo) / (hi - lo) * self.relief for v in grid]
        else:
            grid = [0.0] * n


        grid[-1] = grid[0]
        limit = self.max_grade * self._dx
        grid = _limit_periodic_slope(grid, self.relief, limit)
        self._grid = grid
        self._events = events

    def ele(self, position_m: float) -> float:
        x = float(position_m) % self.span
        i = min(len(self._grid) - 2, max(0, int(x / self._dx)))
        frac = (x - i * self._dx) / self._dx
        return self.base + self._grid[i] * (1.0 - frac) + self._grid[i + 1] * frac

    def describe(self) -> dict:
        return {
            "span_m": round(self.span, 2),
            "relief_m": round(self.relief, 2),
            "profile": self.profile,
            "texture": self.texture,
            "max_grade": self.max_grade,
            "events": len(self._events),
        }


def grades_from_profile(points: Sequence, positions: Sequence[float],
                        field: TerrainProfile, win_m: float = 150.0) -> List[float]:
    n = len(points)
    out = [0.0] * n
    if n < 2:
        return out
    ds = [float(p.dist_from_start) for p in points]
    half = max(1.0, win_m / 2.0)
    lo = 0
    hi = 0
    for i in range(n):
        s = ds[i]
        while lo < i and ds[lo] < s - half:
            lo += 1
        if hi < i:
            hi = i
        while hi + 1 < n and ds[hi + 1] <= s + half:
            hi += 1
        j0, j1 = lo, hi
        if j1 <= j0:
            j0, j1 = max(0, i - 1), min(n - 1, i + 1)
        span = ds[j1] - ds[j0]
        if span < _EPS:
            continue
        e0 = field.ele(positions[j0])
        e1 = field.ele(positions[j1])
        out[i] = _clamp((e1 - e0) / span, -0.12, 0.12)
    sm = []
    for i in range(n):
        a, b = max(0, i - 1), min(n, i + 2)
        sm.append(sum(out[a:b]) / (b - a))
    return sm


def lag_filter(values: Sequence[float], times: Sequence[float],
               tau_s: float) -> List[float]:
    out = []
    prev = None
    prev_t = 0.0
    for v, t in zip(values, times):
        if prev is None:
            prev = float(v)
        else:
            dt = max(1e-3, float(t) - prev_t)
            a = 1.0 - math.exp(-dt / max(1e-3, tau_s))
            prev = prev + a * (float(v) - prev)
        prev_t = float(t)
        out.append(prev)
    return out
