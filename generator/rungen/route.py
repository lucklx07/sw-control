from __future__ import annotations

import itertools
import math
import os
import random
from typing import List, Tuple, Optional, Sequence

from .core import haversine, bearing, dest_point, add_gps_noise, R_EARTH





class RouteMode:
    LOOP = "loop"                 
    POINT2POINT = "p2p"           
    OUT_AND_BACK = "outback"      









LAP_LATERAL_M = 1.2








POINT_JITTER_M = float(os.environ.get("RGEN_POINT_JITTER_M", "3.5"))











SHAPE_ELLIPSE = "ellipse"
SHAPE_TRACK = "track"
SHAPES = (SHAPE_ELLIPSE, SHAPE_TRACK)





TRACK_STRAIGHT_M = float(os.environ.get("RGEN_TRACK_STRAIGHT_M", "0"))








TRACK_START_AT_CORNER = os.environ.get("RGEN_TRACK_START_CORNER", "1") != "0"








TRACK_START_CLEAR_M = float(os.environ.get("RGEN_TRACK_START_CLEAR_M", "25"))























TRACK_START_TAIL_M = float(os.environ.get("RGEN_TRACK_START_TAIL_M", "40"))






TRACK_TAIL_ALONG_LANE = os.environ.get("RGEN_TRACK_TAIL_ALONG_LANE", "0") != "0"













TRACK_START_AT_BOTTOM = os.environ.get("RGEN_TRACK_START_AT", "bottom").lower() \
    in ("bottom", "1", "true", "yes")
TRACK_START_BOTTOM_DEG = float(os.environ.get("RGEN_TRACK_BOTTOM_DEG", "0"))























TRACK_START_MODE = os.environ.get("RGEN_TRACK_START_MODE", "tail").strip().lower()
TRACK_START_ARC_DEG = float(os.environ.get("RGEN_TRACK_ARC_DEG", "45"))
TRACK_START_ARC_TOL_DEG = float(os.environ.get("RGEN_TRACK_ARC_TOL", "15"))











TRACK_SHAPE_JITTER_M = float(os.environ.get("RGEN_TRACK_SHAPE_JITTER", "1.5"))
TRACK_START_JITTER_M = float(os.environ.get("RGEN_TRACK_START_JITTER", "6"))
TRACK_TAIL_JITTER = float(os.environ.get("RGEN_TRACK_TAIL_JITTER", "0.2"))
TRACK_LAP_PHASE_JITTER = os.environ.get("RGEN_TRACK_LAP_JITTER", "1") != "0"






TRACK_CP_GUARD_M = float(os.environ.get("RGEN_TRACK_CP_GUARD", "13.0"))















TRACK_LEN_FIT = os.environ.get("RGEN_TRACK_LEN_FIT", "1") != "0"





LAST_STRAIGHT_M = 0.0

















TRACK_SNAP_LAPS = os.environ.get("RGEN_TRACK_SNAP_LAPS", "1") != "0"










TRACK_SNAP_GAP_M = float(os.environ.get("RGEN_TRACK_SNAP_GAP", "110"))








TRACK_GAP_FLOOR_M = float(os.environ.get("RGEN_TRACK_GAP_FLOOR", "50"))


def track_gap_floor(start_mode: str = None) -> float:
    mode = (start_mode or TRACK_START_MODE or "tail").strip().lower()
    tail = 0.0 if mode == "arc" else max(0.0, TRACK_START_TAIL_M)
    return min(TRACK_SNAP_GAP_M, TRACK_GAP_FLOOR_M + tail)







TRACK_MIN_DELIVER_M = float(os.environ.get("RGEN_TRACK_MIN_DELIVER", "2000"))







TRACK_EXACT_DELIVER = os.environ.get("RGEN_TRACK_EXACT_DELIVER", "0") != "0"



TRACK_STEP_M = 2.0





def _to_xy(lat0: float, lon0: float,
           pts: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    k = math.cos(math.radians(lat0))
    return [((lo - lon0) * k * math.radians(1) * R_EARTH,
             (la - lat0) * math.radians(1) * R_EARTH) for la, lo in pts]


def _to_ll(lat0: float, lon0: float,
           xy: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    k = math.cos(math.radians(lat0))
    return [(lat0 + math.degrees(y / R_EARTH),
             lon0 + math.degrees(x / (R_EARTH * k))) for x, y in xy]


def polyline_length(pts: Sequence[Tuple[float, float]]) -> float:
    return sum(haversine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
               for i in range(len(pts) - 1))





def catmull_rom(points: Sequence[Tuple[float, float]],
                samples_per_seg: int = 12,
                closed: bool = False,
                alpha: float = 0.5) -> List[Tuple[float, float]]:
    pts = list(points)
    if len(pts) < 2:
        return pts
    if closed:
        pts = [pts[-1]] + pts + [pts[0], pts[1]]
    else:
        pts = [pts[0]] + pts + [pts[-1]]

    def _tj(ti, pi, pj):
        d = math.hypot(pj[0] - pi[0], pj[1] - pi[1])
        return ti + (d ** alpha if d > 1e-9 else 1e-9)

    out: List[Tuple[float, float]] = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        t0 = 0.0
        t1 = _tj(t0, p0, p1)
        t2 = _tj(t1, p1, p2)
        t3 = _tj(t2, p2, p3)
        if t2 - t1 < 1e-12:
            continue

        def lerp(pa, pb, ta, tb, t):
            if tb - ta < 1e-12:
                return pb
            w = (t - ta) / (tb - ta)
            return (pa[0] + (pb[0] - pa[0]) * w,
                    pa[1] + (pb[1] - pa[1]) * w)

        for s in range(samples_per_seg):
            t = t1 + (t2 - t1) * (s / samples_per_seg)
            a1 = lerp(p0, p1, t0, t1, t)
            a2 = lerp(p1, p2, t1, t2, t)
            a3 = lerp(p2, p3, t2, t3, t)
            b1 = lerp(a1, a2, t0, t2, t)
            b2 = lerp(a2, a3, t1, t3, t)
            out.append(lerp(b1, b2, t1, t2, t))
    out.append(pts[-2])
    return out






def scale_xy(path_xy: Sequence[Tuple[float, float]],
             target_len: float) -> List[Tuple[float, float]]:
    if len(path_xy) < 2:
        return list(path_xy)
    import math as _m
    cur = sum(_m.hypot(path_xy[i][0] - path_xy[i - 1][0],
                       path_xy[i][1] - path_xy[i - 1][1])
              for i in range(1, len(path_xy)))
    if cur <= 1e-9:
        return list(path_xy)
    k = target_len / cur
    x0, y0 = path_xy[0]
    return [(x0 + (x - x0) * k, y0 + (y - y0) * k) for x, y in path_xy]


def scale_to_length(path: Sequence[Tuple[float, float]],
                    target_len: float) -> List[Tuple[float, float]]:
    if len(path) < 2:
        return list(path)
    la0, lo0 = path[0]
    xy = _to_xy(la0, lo0, path)
    xy = scale_xy(xy, target_len)
    return _to_ll(la0, lo0, xy)


def _jitter_points(ring: Sequence[Tuple[float, float]],
                   rng: random.Random,
                   jitter_m: float = None,
                   ) -> List[Tuple[float, float]]:
    ring = list(ring)
    if jitter_m is None:                      
        jitter_m = POINT_JITTER_M
    if jitter_m <= 0 or len(ring) < 2:
        return ring
    out = [ring[0]]
    for la, lo in ring[1:]:
        brg = rng.uniform(0.0, 360.0)
        r = jitter_m * math.sqrt(rng.random())
        out.append(dest_point(la, lo, brg, r))
    return out





def _convex_hull(pts: Sequence[Tuple[float, float]]
                 ) -> List[Tuple[float, float]]:
    ps = sorted(set((float(x), float(y)) for x, y in pts))
    if len(ps) <= 2:
        return ps

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[Tuple[float, float]] = []
    for p in ps:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: List[Tuple[float, float]] = []
    for p in reversed(ps):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _min_area_obb(pts: Sequence[Tuple[float, float]]):
    hull = _convex_hull(pts)
    if len(hull) < 3:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0,
                (1.0, 0.0), max(xs) - min(xs), max(ys) - min(ys))

    best = None
    n = len(hull)
    for i in range(n):
        ax, ay = hull[i]
        bx, by = hull[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        if seg < 1e-9:
            continue
        ux, uy = dx / seg, dy / seg
        vx, vy = -uy, ux
        us = [p[0] * ux + p[1] * uy for p in hull]
        vs = [p[0] * vx + p[1] * vy for p in hull]
        w = max(us) - min(us)
        h = max(vs) - min(vs)
        area = w * h
        if best is None or area < best[0] - 1e-9:
            cu = (max(us) + min(us)) / 2.0
            cv = (max(vs) + min(vs)) / 2.0
            best = (area, cu * ux + cv * vx, cu * uy + cv * vy, (ux, uy), w, h)
    _area, cx, cy, u, w, h = best
    if w < h:                       
        u = (-u[1], u[0])
        w, h = h, w
    return cx, cy, u, w, h


def _stadium_ring(start: Tuple[float, float],
                  waypoints: Sequence[Tuple[float, float]],
                  straight_m: float = None,
                  step: float = TRACK_STEP_M,
                  max_len: float = None
                  ) -> List[Tuple[float, float]]:
    la0, lo0 = start
    wxy = _to_xy(la0, lo0, list(waypoints))
    cx, cy, u, w, h = _min_area_obb(wxy)

    R = max(h / 2.0, 5.0)
    S = max(w - h, 0.0)
    if straight_m is not None and straight_m > 0:
        S = float(straight_m)

    if max_len and max_len > 0:

        S = min(S, float(max_len))
        R = min(R, max(float(max_len) / (2.0 * math.pi), 5.0))

    vx, vy = -u[1], u[0]

    def P(a: float, b: float) -> Tuple[float, float]:
        return (cx + a * u[0] + b * vx, cy + a * u[1] + b * vy)

    half = S / 2.0
    n_str = max(2, int(round(S / step))) if S > 1e-6 else 0
    n_arc = max(6, int(round(math.pi * R / step)))

    if n_str + 2 * n_arc > 4000:
        _k = 4000.0 / float(n_str + 2 * n_arc)
        n_str = max(2, int(n_str * _k))
        n_arc = max(6, int(n_arc * _k))

    pts: List[Tuple[float, float]] = []

    for i in range(n_str + 1):
        pts.append(P(-half + S * i / max(1, n_str), -R))

    for i in range(1, n_arc + 1):
        ang = -math.pi / 2.0 + math.pi * i / n_arc
        pts.append(P(half + R * math.cos(ang), R * math.sin(ang)))

    for i in range(1, n_str + 1):
        pts.append(P(half - S * i / max(1, n_str), R))

    for i in range(1, n_arc + 1):
        ang = math.pi / 2.0 + math.pi * i / n_arc
        pts.append(P(-half + R * math.cos(ang), R * math.sin(ang)))

    ll = _to_ll(la0, lo0, pts)
    ll = rotate_ring(ll, start)
    return ll + [ll[0]]


def _nudge_off_points(corner: Tuple[float, float],
                      start: Tuple[float, float],
                      waypoints: Sequence[Tuple[float, float]],
                      straight_m: float = None,
                      clear_m: float = None) -> Tuple[float, float]:
    clear_m = TRACK_START_CLEAR_M if clear_m is None else clear_m
    cps = [(float(p[0]), float(p[1])) for p in waypoints]
    if not cps or clear_m <= 0:
        return corner

    def clr(p):
        return min(haversine(p[0], p[1], q[0], q[1]) for q in cps)

    if clr(corner) >= clear_m:
        return corner

    ring = _stadium_ring(start, waypoints, straight_m=straight_m)
    if len(ring) < 3:
        return corner
    n = len(ring)
    ci = min(range(n), key=lambda i: haversine(corner[0], corner[1],
                                               ring[i][0], ring[i][1]))

    def arc_to(k, d):
        tot = 0.0
        for j in range(k):
            a = ring[(ci + d * j) % n]
            b = ring[(ci + d * (j + 1)) % n]
            tot += haversine(a[0], a[1], b[0], b[1])
        return tot

    best = None
    for d in (+1, -1):
        for k in range(1, n):
            i = (ci + d * k) % n
            if clr(ring[i]) >= clear_m:
                arc = arc_to(k, d)
                if best is None or arc < best[0]:
                    best = (arc, ring[i])
                break
    return best[1] if best else corner


def _south_arc_point(start: Tuple[float, float],
                     waypoints: Sequence[Tuple[float, float]],
                     straight_m: float = None,
                     deg: float = None) -> Tuple[float, float]:
    deg = TRACK_START_ARC_DEG if deg is None else deg
    la0, lo0 = start
    wxy = _to_xy(la0, lo0, list(waypoints))
    cx, cy, u, w, h = _min_area_obb(wxy)
    R = max(h / 2.0, 5.0)
    S = max(w - h, 0.0)
    if straight_m is not None and straight_m > 0:
        S = float(straight_m)
    vx, vy = -u[1], u[0]
    half = S / 2.0

    ends = []
    for sgn in (+1.0, -1.0):
        qy = cy + sgn * (half + R) * u[1]
        ends.append((qy, sgn))
    ends.sort()
    esgn = ends[0][1]                       

    cps = [(float(p[0]), float(p[1])) for p in waypoints]

    def at(th_deg: float):
        th = math.radians(th_deg)
        ca = esgn * (half + R * math.cos(th))
        cb = R * math.sin(th)
        qx = cx + ca * u[0] + cb * vx
        qy = cy + ca * u[1] + cb * vy
        ll = _to_ll(la0, lo0, [(qx, qy)])[0]
        d = min((haversine(ll[0], ll[1], q[0], q[1]) for q in cps), default=1e9)
        return ll, d

    def west_x(ll):
        return _to_xy(la0, lo0, [ll])[0][0]

    vert_ll, _ = at(0.0)
    vert_x = west_x(vert_ll)


    sgn_th = -1.0 if west_x(at(-abs(deg))[0]) <= west_x(at(+abs(deg))[0]) else +1.0
    nom = sgn_th * abs(deg)
    nom_ll, nom_d = at(nom)

    if not cps or nom_d >= TRACK_START_CLEAR_M:
        return nom_ll

    tol = max(0.0, TRACK_START_ARC_TOL_DEG)
    step = 0.5
    best = (nom_d, abs(abs(nom) - abs(deg)), nom_ll)
    k = 1
    while k * step <= tol + 1e-9:
        for s in (+1.0, -1.0):
            th = nom + s * k * step
            if abs(th) > 89.5:              
                continue
            ll, d = at(th)
            if west_x(ll) > vert_x + 1e-6:  
                continue
            key = (d, abs(abs(th) - abs(deg)))
            if key > (best[0], best[1]):
                best = (d, key[1], ll)
        k += 1
    return best[2]


def _stadium_nearest(start: Tuple[float, float],
                     waypoints: Sequence[Tuple[float, float]],
                     straight_m: float = None,
                     start_mode: str = None) -> Tuple[float, float]:
    mode = (start_mode or TRACK_START_MODE or "tail").strip().lower()
    if mode == "arc":


        return _south_arc_point(start, waypoints, straight_m=straight_m)

    la0, lo0 = start
    wxy = _to_xy(la0, lo0, list(waypoints))
    cx, cy, u, w, h = _min_area_obb(wxy)
    R = max(h / 2.0, 5.0)
    S = max(w - h, 0.0)
    if straight_m is not None and straight_m > 0:
        S = float(straight_m)

    vx, vy = -u[1], u[0]
    half = S / 2.0

    if TRACK_START_AT_BOTTOM:



        ends = []
        for sgn in (+1.0, -1.0):
            qx, qy = cx + sgn * (half + R) * u[0], cy + sgn * (half + R) * u[1]
            ends.append((qy, sgn))
        ends.sort()
        esgn = ends[0][1]
        th = math.radians(TRACK_START_BOTTOM_DEG)






        ca = esgn * (half + R * math.cos(th))
        cb = R * math.sin(th)
        qx = cx + ca * u[0] + cb * vx
        qy = cy + ca * u[1] + cb * vy

        return _to_ll(la0, lo0, [(qx, qy)])[0]

    if TRACK_START_AT_CORNER:



        best = None
        for ca, cb in ((half, -R), (half, R), (-half, -R), (-half, R)):
            qx = cx + ca * u[0] + cb * vx
            qy = cy + ca * u[1] + cb * vy
            key = qx + qy
            if best is None or key < best[0]:
                best = (key, qx, qy)
        corner = _to_ll(la0, lo0, [(best[1], best[2])])[0]






        if TRACK_START_TAIL_M > 0:
            return corner

        return _nudge_off_points(corner, start, waypoints, straight_m)

    px, py = 0.0, 0.0                      
    a = (px - cx) * u[0] + (py - cy) * u[1]
    b = (px - cx) * vx + (py - cy) * vy
    if abs(a) <= half:                     
        qa, qb = a, (R if b >= 0 else -R)
    else:                                  
        ca = half if a > 0 else -half
        da, db = a - ca, b
        L = math.hypot(da, db)
        if L < 1e-9:
            qa, qb = ca, R
        else:
            qa, qb = ca + R * da / L, R * db / L
    qx = cx + qa * u[0] + qb * vx
    qy = cy + qa * u[1] + qb * vy
    return _to_ll(la0, lo0, [(qx, qy)])[0]


def _tail_dir_xy(entry: Tuple[float, float],
                 waypoints: Sequence[Tuple[float, float]],
                 straight_m: float = None) -> Tuple[float, float]:
    if not TRACK_TAIL_ALONG_LANE:
        return (-1.0, 0.0)                     
    la0, lo0 = entry
    wxy = _to_xy(la0, lo0, list(waypoints))
    cx, cy, u, _w, _h = _min_area_obb(wxy)
    ex, ey = _to_xy(la0, lo0, [entry])[0]
    a = (ex - cx) * u[0] + (ey - cy) * u[1]
    sgn = 1.0 if a >= 0 else -1.0
    return (sgn * u[0], sgn * u[1])


def _attach_start_tail(closed_ll: Sequence[Tuple[float, float]],
                       entry: Tuple[float, float],
                       tail_m: float,
                       waypoints: Sequence[Tuple[float, float]],
                       straight_m: float = None
                       ) -> List[Tuple[float, float]]:
    ring = _open_ring(closed_ll)
    if tail_m <= 0 or len(ring) < 3:
        return list(closed_ll)
    dx, dy = _tail_dir_xy(entry, waypoints, straight_m)
    la0, lo0 = entry
    ex, ey = _to_xy(la0, lo0, [entry])[0]
    S = _to_ll(la0, lo0, [(ex + dx * tail_m, ey + dy * tail_m)])[0]
    return [S] + ring + [S]





def _build_base_loop(start: Tuple[float, float],
                     waypoints: Sequence[Tuple[float, float]],
                     rng: random.Random,
                     bulge: float = 1.35,
                     shape: str = SHAPE_TRACK,
                     straight_m: float = None,
                     keep_order: bool = False) -> List[Tuple[float, float]]:
    if not waypoints:

        n_ctrl = rng.randint(6, 9)
        r = 150.0
        ctrl = []
        for i in range(n_ctrl):
            ang = 360.0 * i / n_ctrl
            rr = r * (1.0 + 0.18 * math.sin(3 * math.radians(ang) + rng.uniform(0, 3))
                      + 0.09 * math.sin(5 * math.radians(ang) + rng.uniform(0, 3)))
            ctrl.append(dest_point(start[0], start[1], ang, rr))
        return ctrl + [ctrl[0]]





    if shape == SHAPE_TRACK:
        return _stadium_ring(start, waypoints,
                             straight_m=(straight_m if straight_m is not None
                                         else TRACK_STRAIGHT_M))












    if keep_order:






        ring = [start]
        for w in waypoints:
            if haversine(start[0], start[1], w[0], w[1]) > 1.0:   
                ring.append(w)
        if len(ring) < 3:
            ring = [start] + list(waypoints)
    else:
        _tour_len, seq = _tsp_min_legs(start, list(waypoints), start)
        ring = list(seq)

        if len(ring) >= 2 and haversine(ring[0][0], ring[0][1],
                                        ring[-1][0], ring[-1][1]) < 1e-6:
            ring.pop()
    if len(ring) < 3:
        return [start] + list(waypoints) + [start]



    ring = _jitter_points(ring, rng)


    dense = catmull_rom(ring, samples_per_seg=16, closed=True)
    rp = _open_ring(dense)
    if len(rp) < 3:
        return [start] + list(waypoints) + [start]


    rp = rotate_ring(rp, start)
    return rp + [rp[0]]


def _open_ring(pts: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    pts = list(pts)
    if len(pts) >= 2:
        d = haversine(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1])
        if d < 1e-6:
            pts.pop()
    return pts


def rotate_ring(ring: Sequence[Tuple[float, float]],
                to_point: Tuple[float, float]) -> List[Tuple[float, float]]:
    ring = list(ring)
    if len(ring) < 2:
        return ring
    k = nearest_index(ring, to_point)
    return ring[k:] + ring[:k]


def translate_xy(xy: Sequence[Tuple[float, float]],
                 dx: float, dy: float) -> List[Tuple[float, float]]:
    return [(x + dx, y + dy) for x, y in xy]





def _shift_along_ring(entry: Tuple[float, float],
                      ring: Sequence[Tuple[float, float]],
                      dist_m: float) -> Tuple[float, float]:
    r = _open_ring(ring)
    n = len(r)
    if n < 3 or abs(dist_m) < 1e-9:
        return entry
    i = nearest_index(r, entry)
    step = 1 if dist_m > 0 else -1
    remain = abs(dist_m)
    for _ in range(4 * n):                  
        j = (i + step) % n
        d = haversine(r[i][0], r[i][1], r[j][0], r[j][1])
        if d < 1e-9:
            i = j
            continue
        if remain <= d:
            t = remain / d
            return (r[i][0] + (r[j][0] - r[i][0]) * t,
                    r[i][1] + (r[j][1] - r[i][1]) * t)
        remain -= d
        i = j
    return entry


def _wobble_ring(ring_ll: Sequence[Tuple[float, float]],
                 rng: random.Random,
                 amp_m: float,
                 waypoints: Sequence[Tuple[float, float]] = ()) -> List[Tuple[float, float]]:
    pts = list(ring_ll)
    n = len(pts)
    if amp_m <= 0.0 or n < 8:
        return pts
    clat = sum(p[0] for p in pts) / n
    clon = sum(p[1] for p in pts) / n
    kx = math.cos(math.radians(clat))
    xy = [((p[1] - clon) * kx * 111320.0, (p[0] - clat) * 110540.0)
          for p in pts]
    seg = [math.hypot(xy[i + 1][0] - xy[i][0], xy[i + 1][1] - xy[i][1])
           for i in range(n - 1)]
    tot = sum(seg) or 1.0
    s = [0.0]
    for d in seg:
        s.append(s[-1] + d)
    s = [v / tot for v in s]
    ks = (1.0, 2.0, 3.0)
    ws = (0.5, 0.3, 0.2)
    ph = [rng.uniform(0.0, 2.0 * math.pi) for _ in ks]
    cps = [(float(p[0]), float(p[1])) for p in waypoints]
    out = []
    for i, (x, y) in enumerate(xy):
        rr = math.hypot(x, y)
        if rr < 1e-9:
            out.append((x, y))
            continue
        taper = 1.0
        if cps:
            d_cp = min(haversine(pts[i][0], pts[i][1], q[0], q[1]) for q in cps)
            if d_cp < 12.0:
                taper = 0.0
            elif d_cp < 25.0:
                taper = (d_cp - 12.0) / 13.0
        if taper <= 1e-9:
            out.append((x, y))
            continue
        ux, uy = x / rr, y / rr
        dr = taper * sum(amp_m * w * math.sin(2.0 * math.pi * kk * s[i] + p)
                         for w, kk, p in zip(ws, ks, ph))
        out.append((x + ux * dr, y + uy * dr))
    return [(clat + yy / 110540.0, clon + xx / (kx * 111320.0))
            for xx, yy in out]


def anchor_ring(path_ll: Sequence[Tuple[float, float]],
                anchor: Tuple[float, float]) -> List[Tuple[float, float]]:
    ring = _open_ring(path_ll)
    if len(ring) < 3:
        return list(path_ll)
    ring = rotate_ring(ring, anchor)
    la0, lo0 = ring[0]
    xy = _to_xy(la0, lo0, ring)
    ax, ay = _to_xy(anchor[0], anchor[1], [anchor])[0]

    xy = translate_xy(xy, ax, ay)
    out = _to_ll(anchor[0], anchor[1], xy)
    out.append(out[0])
    return out


def _snap_to_targets(path_xy: Sequence[Tuple[float, float]],
                     targets_xy: Sequence[Tuple[float, float]],
                     closed: bool = True,
                     max_iter: int = 8,
                     tol: float = 2.5) -> List[Tuple[float, float]]:
    path = [tuple(p) for p in path_xy]
    n = len(path)
    if n < 5 or not targets_xy:
        return path

    for _ in range(max_iter):
        worst = 0.0
        for t in targets_xy:
            bi, bd = 0, float("inf")
            for i, (x, y) in enumerate(path):
                d = math.hypot(x - t[0], y - t[1])
                if d < bd:
                    bd, bi = d, i
            worst = max(worst, bd)
            if bd <= tol or bd < 1e-9:
                continue
            need = bd - tol
            ux = (t[0] - path[bi][0]) / bd
            uy = (t[1] - path[bi][1]) / bd
            sig = max(2.0, (n - 1) / 12.0)
            m = n - 1 if closed else n
            newp = []
            for i, (x, y) in enumerate(path):
                if closed:
                    dd = min(abs(i - bi), m - abs(i - bi))
                else:
                    dd = abs(i - bi)
                w = math.exp(-(dd * dd) / (2.0 * sig * sig))
                newp.append((x + ux * need * w, y + uy * need * w))
            path = newp
        if worst <= tol:
            break

    return path



def _scale_about_anchors(path_xy: Sequence[Tuple[float, float]],
                         anchors_xy: Sequence[Tuple[float, float]],
                         target_len: float,
                         max_iter: int = 8,
                         tol: float = 1.5,
                         pin_first: bool = False,
                         ) -> List[Tuple[float, float]]:
    path = [tuple(p) for p in path_xy]
    if len(path) < 3:
        return path
    if not anchors_xy:
        return scale_xy(path, target_len)



    all_anchors = list(anchors_xy)
    if pin_first:
        all_anchors = all_anchors + [path[0]]

    ax = sum(a[0] for a in all_anchors) / len(all_anchors)
    ay = sum(a[1] for a in all_anchors) / len(all_anchors)

    def zoom(p, k_):
        return [(ax + (x - ax) * k_, ay + (y - ay) * k_) for x, y in p]


    cur = _xy_len(path)
    if cur <= 1e-9:
        return path
    path = zoom(path, target_len / cur)

    best = path
    best_score = (float("inf"), 0.0)
    for _ in range(max_iter):

        path = _snap_to_targets(path, all_anchors, closed=True,
                                max_iter=4, tol=tol)

        cur = _xy_len(path)
        if cur > 1e-9:
            path = zoom(path, target_len / cur)


        worst_a = max(min(math.hypot(x - t[0], y - t[1]) for x, y in path)
                      for t in all_anchors)
        len_err = abs(_xy_len(path) - target_len)
        score = (worst_a, len_err)
        if score < best_score:
            best_score = score
            best = path
        if worst_a <= tol and len_err / target_len < 0.005:
            break

    return best


def _scale_about_anchors_open(path_xy: Sequence[Tuple[float, float]],
                              anchors_xy: Sequence[Tuple[float, float]],
                              target_len: float,
                              max_iter: int = 10,
                              tol: float = 1.5,
                              pin_start: bool = False,
                              pin_end: Optional[Tuple[float, float]] = None,
                              ) -> List[Tuple[float, float]]:
    path = [tuple(p) for p in path_xy]
    if len(path) < 3:
        return path
    if not anchors_xy:
        return _scale_xy_keep_ends(path, target_len, pin_end)


    hard = list(anchors_xy)
    if pin_start:
        hard = hard + [path[0]]
    if pin_end is not None:
        hard = hard + [tuple(pin_end)]

    ax = sum(a[0] for a in hard) / len(hard)
    ay = sum(a[1] for a in hard) / len(hard)

    p0 = path[0]
    pN = tuple(pin_end) if pin_end is not None else None

    def zoom(p, k_):
        return [(ax + (x - ax) * k_, ay + (y - ay) * k_) for x, y in p]

    def reanchor(p):
        if p0 is not None:
            d0x = p0[0] - p[0][0]
            d0y = p0[1] - p[0][1]
            p = [(x + d0x, y + d0y) for x, y in p]
        if pN is not None:
            rx, ry = pN[0] - p[-1][0], pN[1] - p[-1][1]
            if abs(rx) > 1e-12 or abs(ry) > 1e-12:
                k = len(p)
                pw = 2.2
                p = [(x + rx * (i / (k - 1)) ** pw,
                      y + ry * (i / (k - 1)) ** pw)
                     for i, (x, y) in enumerate(p)]
        return p

    cur = _xy_len(path)
    if cur <= 1e-9:
        return path
    path = reanchor(zoom(path, target_len / cur))

    best, best_score = path, (float("inf"), 0.0)
    for _ in range(max_iter):
        path = _snap_to_targets(path, hard, closed=False, max_iter=4, tol=tol)
        cur = _xy_len(path)
        if cur > 1e-9:
            path = reanchor(zoom(path, target_len / cur))
        else:
            path = reanchor(path)

        worst_a = max(min(math.hypot(x - t[0], y - t[1]) for x, y in path)
                      for t in hard)
        len_err = abs(_xy_len(path) - target_len)
        score = (worst_a, len_err)
        if score < best_score:
            best_score, best = score, path
        if worst_a <= tol and len_err / target_len < 0.005:
            break
    return best




def _repeat_to_length(base: Sequence[Tuple[float, float]],
                      target_len: float,
                      rng: random.Random,
                      lateral_m: float = LAP_LATERAL_M,
                      waypoints: Sequence[Tuple[float, float]] = (),
                      anchor: Optional[Tuple[float, float]] = None,
                      rescale: bool = True,
                      phase: float = 0.0,
                      laps_hint: Optional[int] = None,
                      ) -> Tuple[List[Tuple[float, float]], int]:
    base = _open_ring(base)
    if len(base) < 3:
        return list(base) + [base[0]], 1

    one_len = polyline_length(list(base) + [base[0]])
    if one_len <= 1e-9:
        return list(base) + [base[0]], 1




    def _pick_laps():
        cands = []
        for L in range(1, 101):
            per = target_len / L
            r = per / one_len
            if 0.75 <= r <= 1.35:                
                cands.append((abs(math.log(r)), -L, L))
        if cands:
            cands.sort()
            return cands[0][2]

        best, best_cost = 1, float("inf")
        for L in range(1, 101):
            r = (target_len / L) / one_len
            if r < 0.55 or r > 3.0:
                continue
            cost = abs(math.log(r))
            if cost < best_cost:
                best_cost, best = cost, L
        return best

    laps = int(laps_hint) if laps_hint and int(laps_hint) >= 1 else _pick_laps()
    ideal_one = target_len / laps
    ratio = ideal_one / one_len

    if rescale and 0.55 <= ratio <= 3.0:



        if waypoints:
            gx = sum(w[0] for w in waypoints) / len(waypoints)
            gy = sum(w[1] for w in waypoints) / len(waypoints)
        else:
            gx = sum(p[0] for p in base) / len(base)
            gy = sum(p[1] for p in base) / len(base)
        if anchor is not None:

            k = 1.0 / (len(waypoints) + 1.0) if waypoints else 0.0
            zcx = gx + (anchor[0] - gx) * k
            zcy = gy + (anchor[1] - gy) * k
        else:
            zcx, zcy = gx, gy
        base = [(zcx + (la - zcx) * ratio, zcy + (lo - zcy) * ratio)
                for la, lo in base]

        if anchor is not None:
            d_la = anchor[0] - base[0][0]
            d_lo = anchor[1] - base[0][1]
            base = [(la + d_la, lo + d_lo) for la, lo in base]
    elif rescale and anchor is not None:
        base = scale_to_length(base, ideal_one)




    c_lat = sum(p[0] for p in base) / len(base)
    c_lon = sum(p[1] for p in base) / len(base)

    ctrl: List[Tuple[float, float]] = []













    amp = min(max(lateral_m, 0.0), LAP_LATERAL_M)
    for lap in range(laps):
        if lap == 0 or amp <= 1e-9:
            off = 0.0
        else:
            off = amp * math.sin(phase + lap * 2.399963229728653)   
        for i, (la, lo) in enumerate(base):
            if lap > 0 and i == 0:
                continue                    
            if off <= 1e-9:
                ctrl.append((la, lo))
            else:



                if waypoints:
                    d_cp = min(haversine(la, lo, w[0], w[1])
                               for w in waypoints)
                else:
                    d_cp = float("inf")
                if d_cp < 12.0:
                    off_i = 0.0
                elif d_cp < 25.0:
                    off_i = off * (d_cp - 12.0) / 13.0
                else:
                    off_i = off
                if off_i <= 1e-9:
                    ctrl.append((la, lo))
                else:
                    brg = bearing(c_lat, c_lon, la, lo)
                    ctrl.append(dest_point(la, lo, brg, off_i))

    ctrl.append(ctrl[0])                    
    return ctrl, laps





def _track_zoom(path_xy: Sequence[Tuple[float, float]],
                targets_xy: Sequence[Tuple[float, float]],
                target_len: float) -> List[Tuple[float, float]]:
    if not path_xy or len(path_xy) < 3:
        return list(path_xy)
    cur = _xy_len(path_xy)
    if cur <= 1e-9:
        return list(path_xy)
    k = target_len / cur
    if targets_xy:
        gx = sum(t[0] for t in targets_xy) / len(targets_xy)
        gy = sum(t[1] for t in targets_xy) / len(targets_xy)

        kk = 1.0 / (len(targets_xy) + 1.0)
        zx = gx + (path_xy[0][0] - gx) * kk
        zy = gy + (path_xy[0][1] - gy) * kk
    else:
        zx, zy = path_xy[0]
    out = [(zx + (x - zx) * k, zy + (y - zy) * k) for x, y in path_xy]

    dx = path_xy[0][0] - out[0][0]
    dy = path_xy[0][1] - out[0][1]
    return [(x + dx, y + dy) for x, y in out]







def track_natural_lap(waypoints: Sequence[Tuple[float, float]],
                      straight_m: float = None) -> float:
    if not waypoints:
        return 0.0
    la0, lo0 = waypoints[0]
    _cx, _cy, _u, w, h = _min_area_obb(_to_xy(la0, lo0, list(waypoints)))
    R = max(h / 2.0, 5.0)
    S = float(straight_m) if (straight_m and straight_m > 0) else max(w - h, 0.0)
    return 2.0 * S + 2.0 * math.pi * R


def resolve_deliver(dist_m: float,
                    waypoints: Sequence[Tuple[float, float]],
                    start_mode: str = None,
                    gap_m: float = None,
                    quantize: bool = True,
                    min_deliver_m: float = None,
                    ) -> Tuple[float, float, float]:
    one = track_natural_lap(waypoints)
    if one <= 1e-6:
        return float(dist_m), 0, float(dist_m)
    mode = (start_mode or TRACK_START_MODE or "tail").strip().lower()
    tail = 0.0 if mode == "arc" else max(0.0, TRACK_START_TAIL_M)





    gap = TRACK_SNAP_GAP_M if gap_m is None else float(gap_m)

    floor = (TRACK_MIN_DELIVER_M if min_deliver_m is None
             else max(0.0, float(min_deliver_m)))

    deliver = max(float(dist_m), floor)






    if one > max(4.0 * deliver, 4000.0):
        return deliver, 1, deliver + gap

    laps = max(1, int(round(deliver / one)))
    if not quantize:



        return deliver, laps, deliver + gap
    nat = laps * one + 2.0 * tail

    gen_need = floor + gap
    ring = nat if nat >= gen_need else gen_need

    return ring - gap, laps, ring


def snap_track_target(target_len: float,
                      waypoints: Sequence[Tuple[float, float]],
                      start_mode: str = None,
                      exact: bool = None,
                      ) -> Tuple[float, int]:
    if exact is None:
        exact = TRACK_EXACT_DELIVER
    if exact:
        one = track_natural_lap(waypoints)
        laps = max(1, int(round(float(target_len) / one))) if one > 1e-6 else 0



        return float(target_len) + track_gap_floor(start_mode), laps
    req = float(target_len) - TRACK_SNAP_GAP_M
    _deliver, laps, ring = resolve_deliver(req, waypoints, start_mode)
    return float(ring), int(laps)


def _plan_track_loop(start: Tuple[float, float],
                     waypoints: Sequence[Tuple[float, float]],
                     target_len: float,
                     rng: random.Random,
                     straight_m: float = None,
                     noise_sigma_m: float = 0.0,
                     lateral_m: float = LAP_LATERAL_M,
                     start_mode: str = None,
                     ) -> Tuple[List[Tuple[float, float]], int]:
    sm = straight_m if straight_m is not None else TRACK_STRAIGHT_M







    start_mode = (start_mode or TRACK_START_MODE or "tail").strip().lower()
    if start_mode == "arc":
        tail_m = 0.0
    else:







        tail_m = max(0.0, TRACK_START_TAIL_M)
        if tail_m > 0.0 and TRACK_TAIL_JITTER > 0.0:
            tail_m *= rng.uniform(1.0 - TRACK_TAIL_JITTER, 1.0 + TRACK_TAIL_JITTER)
    ring_target = max(50.0, target_len - 2.0 * tail_m)














    _fit_r = max(800.0, min(ring_target, 8000.0))
    _fit_wps = [p for p in waypoints
                if haversine(start[0], start[1], p[0], p[1]) <= _fit_r]
    if len(_fit_wps) < 3:
        _fit_wps = list(waypoints)
    st = _stadium_nearest(start, _fit_wps, straight_m=sm, start_mode=start_mode)
    ring = _stadium_ring(st, _fit_wps, straight_m=sm, max_len=ring_target)
    global LAST_STRAIGHT_M
    LAST_STRAIGHT_M = float(sm or 0.0)




    if TRACK_LEN_FIT and _fit_wps:
        _wxy = _to_xy(start[0], start[1], list(_fit_wps))
        if len(_wxy) >= 3:
            _cx, _cy, _u, _w, _h = _min_area_obb(_wxy)
            _R = max(_h / 2.0, 5.0)
            _S_auto = float(sm) if sm else max(_w - _h, 0.0)
            _r0_auto = _open_ring(ring)
            _one_auto = polyline_length(_r0_auto + [_r0_auto[0]])
            if _S_auto > 1e-6 and _one_auto > 1e-6:


                _laps_auto = _repeat_to_length(ring, ring_target, rng,
                                               lateral_m=lateral_m,
                                               waypoints=_fit_wps, anchor=st,
                                               rescale=False)[1]
                _S_sol = (ring_target / max(1, _laps_auto)
                          - 2.0 * math.pi * _R) / 2.0

                if 5.0 <= _S_sol <= 3.0 * _S_auto:
                    st = _stadium_nearest(start, _fit_wps, straight_m=_S_sol,
                                          start_mode=start_mode)
                    ring = _stadium_ring(st, _fit_wps, straight_m=_S_sol,
                                         max_len=ring_target)
                    LAST_STRAIGHT_M = float(_S_sol)










    if TRACK_SHAPE_JITTER_M > 0.0:
        _r0 = _open_ring(ring)
        _w = _wobble_ring(_r0, rng, TRACK_SHAPE_JITTER_M, waypoints=waypoints)
        if len(_w) >= 3:






            _l0 = polyline_length(_r0 + [_r0[0]])
            _l1 = polyline_length(_w + [_w[0]])
            if _l0 > 1e-9 and _l1 > 1e-9 and abs(_l1 - _l0) > 1e-6:
                _k = _l0 / _l1
                _c = (sum(p[0] for p in _w) / len(_w),
                      sum(p[1] for p in _w) / len(_w))
                _w = [(_c[0] + (p[0] - _c[0]) * _k,
                       _c[1] + (p[1] - _c[1]) * _k) for p in _w]
            ring = _w + [_w[0]]
    if TRACK_START_JITTER_M > 0.0 and len(waypoints) > 0:
        _j = rng.uniform(-TRACK_START_JITTER_M, TRACK_START_JITTER_M)



        for _sc in (1.0, 0.66, 0.33):
            _cand = _shift_along_ring(st, ring, _j * _sc)
            if min(haversine(_cand[0], _cand[1], w[0], w[1])
                   for w in waypoints) >= 15.0:
                st = _cand
                break

    _phase = rng.uniform(0.0, 2.0 * math.pi) if TRACK_LAP_PHASE_JITTER else 0.0

    def _build(_lt):
        _c, _n = _repeat_to_length(ring, ring_target, rng, lateral_m=lateral_m,
                                   waypoints=waypoints, anchor=st, rescale=False,
                                   phase=_phase, laps_hint=_lt)
        _a, _o = _c[0]
        _l = _to_ll(_a, _o, _track_zoom(_to_xy(_a, _o, _c),
                                        _to_xy(_a, _o, list(waypoints)),
                                        ring_target))
        return _n, _l

    def _worst_cp(_ll):
        _w = 0.0
        for _p in waypoints:
            _d = min(haversine(_p[0], _p[1], _q[0], _q[1]) for _q in _ll)
            if _d > _w:
                _w = _d
        return _w










    _laps0 = _repeat_to_length(ring, ring_target, rng, lateral_m=lateral_m,
                               waypoints=waypoints, anchor=st, rescale=False,
                               phase=_phase)[1]
    laps, ll = _build(_laps0)
    if waypoints and TRACK_CP_GUARD_M > 0.0:
        _w0 = _worst_cp(ll)
        if _w0 > TRACK_CP_GUARD_M:
            _bw = _w0
            for _lt in (_laps0 - 1, _laps0 + 1):
                if _lt < 1:
                    continue
                _n, _l = _build(_lt)
                _w = _worst_cp(_l)
                if _w < _bw:
                    _bw, laps, ll = _w, _n, _l

    if noise_sigma_m > 0:

        step = ring_target / max(1, len(ll))
        sig = min(float(noise_sigma_m), 0.3 * step)
        ll = _add_tangential_noise(ll, sig, rng, closed=True)
        la1, lo1 = ll[0]
        ll = _to_ll(la1, lo1, _track_zoom(_to_xy(la1, lo1, ll),
                                          _to_xy(la1, lo1, list(waypoints)),
                                          ring_target))


    ll = anchor_ring(ll, st)


    ll = _attach_start_tail(ll, st, tail_m, waypoints, straight_m=sm)
    return ll, laps





def plan_route(start: Tuple[float, float],
               waypoints: Sequence[Tuple[float, float]],
               target_len: float,
               mode: str = RouteMode.LOOP,
               end: Optional[Tuple[float, float]] = None,
               rng: Optional[random.Random] = None,
               noise_sigma_m: float = 1.6,
               bulge: float = 1.35,
               shape: str = SHAPE_TRACK,
               straight_m: float = None,
               start_mode: str = None,
               keep_order: bool = False,
               ) -> Tuple[List[Tuple[float, float]], int]:
    rng = rng or random.Random()
    start = (float(start[0]), float(start[1]))
    waypoints = [(float(a), float(b)) for a, b in waypoints]
    closed = (mode == RouteMode.LOOP)
    start_mode = (start_mode or TRACK_START_MODE or "tail").strip().lower()



    if closed and waypoints and shape == SHAPE_TRACK:
        start = _stadium_nearest(
            start, waypoints,
            straight_m=(straight_m if straight_m is not None else TRACK_STRAIGHT_M),
            start_mode=start_mode)


    pin_end: Optional[Tuple[float, float]] = None
    if mode == RouteMode.POINT2POINT:
        end_pt = (float(end[0]), float(end[1])) if end else (
            waypoints[-1] if waypoints else start)


        degenerate = (haversine(start[0], start[1], end_pt[0], end_pt[1]) < 50.0
                      and not waypoints)
        if degenerate:
            base = _build_base_loop(start, waypoints, rng, bulge=bulge,
                                    shape=shape, straight_m=straight_m,
                                    keep_order=keep_order)
            ctrl, laps = _repeat_to_length(base, target_len, rng, lateral_m=0.0,
                                           anchor=start)
            mode = RouteMode.LOOP
            closed = True
        else:




            tsp_len, ordered = _tsp_min_legs(start, waypoints, end_pt)
            mid = ordered[1:-1] if len(ordered) > 2 else []
            ctrl = [start] + mid + [end_pt]
            laps = 1
            pin_end = end_pt
            ctrl, laps, pin_end = _repeat_open_to_length(
                ctrl, target_len, pin_end)

    elif mode == RouteMode.OUT_AND_BACK:



        _one_len, ordered = _tsp_min_legs(start, waypoints, None)
        oneway = list(ordered)
        if len(oneway) < 2:

            ang = rng.uniform(0, 360)
            half = max(60.0, target_len / 4.0)
            turn = dest_point(start[0], start[1], ang, half)
            oneway = [start, turn]

        one_len = polyline_length(oneway) * 2.0        




        laps = (max(1, int(math.floor(target_len / one_len)))
                if one_len > 1e-9 else 1)
        laps = max(1, laps)

        ctrl_list: List[Tuple[float, float]] = []
        for L in range(laps):
            off = 0.0 if L == 0 else min(5.0, 18.0 / max(1.0, laps))
            going = [start] + oneway[1:]
            back = list(reversed(oneway))              
            if L % 2 == 1:

                going, back = back, list(reversed(back))
            part = going + back[1:]
            if ctrl_list:
                part = part[1:]                        
            if off > 1e-9 and waypoints:

                adj = []
                for (la, lo) in part:
                    d_cp = min(haversine(la, lo, w[0], w[1]) for w in waypoints)
                    if d_cp < 12.0:
                        adj.append((la, lo))
                    else:
                        brg = bearing(start[0], start[1], la, lo)
                        adj.append(dest_point(la, lo, (brg + 90) % 360, off))
                part = adj
            ctrl_list.extend(part)

        ctrl = ctrl_list
        closed = False
        pin_end = None                                  
        if ctrl:
            ctrl.append(start)





        cur_len = polyline_length(ctrl)
        delta = target_len - cur_len
        if delta > 1.0 and len(oneway) >= 2 and waypoints:
            far = None
            far_d = -1.0
            for p in oneway:
                d = haversine(start[0], start[1], p[0], p[1])
                if d > far_d:
                    far_d, far = d, p
            if far is not None and far_d > 1.0:

                brg_out = bearing(start[0], start[1], far[0], far[1])
                h_out = delta / 2.0
                tip = dest_point(far[0], far[1], brg_out, h_out)

                bi, bd = 0, float("inf")
                for n, p in enumerate(ctrl):
                    dd = haversine(p[0], p[1], far[0], far[1])
                    if dd < bd:
                        bd, bi = dd, n
                if bd < 25.0:

                    ctrl = (ctrl[:bi + 1] + [tip, ctrl[bi]]
                            + ctrl[bi + 1:])

    else:




        if shape == SHAPE_TRACK and waypoints:
            return _plan_track_loop(start, waypoints, target_len, rng,
                                    straight_m=straight_m,
                                    start_mode=start_mode)
        base = _build_base_loop(start, waypoints, rng, bulge=bulge,
                                shape=shape, straight_m=straight_m,
                                keep_order=keep_order)
        ctrl, laps = _repeat_to_length(
            base, target_len, rng,
            lateral_m=(0.0 if len(waypoints) == 0 else LAP_LATERAL_M),
            waypoints=waypoints, anchor=start)


    la0, lo0 = ctrl[0]
    targets_xy = _to_xy(la0, lo0, list(waypoints))
    cxy = _to_xy(la0, lo0, ctrl)
    if pin_end is not None:
        exy = _to_xy(la0, lo0, [pin_end])[0]


    if len(cxy) >= 2:
        if waypoints and closed:
            cxy = _scale_about_anchors(cxy, targets_xy, target_len,
                                       max_iter=3, tol=2.0, pin_first=True)
        elif waypoints:




            cxy = _scale_about_anchors_open(cxy, targets_xy, target_len,
                                            max_iter=4, tol=2.0,
                                            pin_start=True)
        else:
            cxy = _scale_xy_keep_ends(cxy, target_len,
                                      exy if pin_end is not None else None)


    dense = catmull_rom(cxy, samples_per_seg=12, closed=closed)


    if (not closed) and pin_end is not None:
        rem_x = exy[0] - dense[-1][0]
        rem_y = exy[1] - dense[-1][1]
        k = len(dense)
        if abs(rem_x) > 1e-9 or abs(rem_y) > 1e-9:



            dense = [(x + rem_x * (i / (k - 1)) ** 2.2,
                      y + rem_y * (i / (k - 1)) ** 2.2)
                     for i, (x, y) in enumerate(dense)]


    if waypoints and closed:

        dense = _scale_about_anchors(dense, targets_xy, target_len,
                                     max_iter=6, tol=1.5, pin_first=True)
    else:

        if waypoints:
            dense = _scale_about_anchors_open(dense, targets_xy, target_len,
                                              max_iter=10, tol=1.5,
                                              pin_start=True,
                                              pin_end=exy if pin_end is not None else None)
        else:


            dense = _scale_open_keep_ends(dense, target_len)


    ll = _to_ll(la0, lo0, dense)


    if closed:


        off = haversine(ll[0][0], ll[0][1], start[0], start[1])
        if ll[0] != start or off > 0.5:
            ll = anchor_ring(ll, start)
    else:

        d_la = start[0] - ll[0][0]
        d_lo = start[1] - ll[0][1]
        ll = [(a + d_la, b + d_lo) for a, b in ll]







    noisy = _add_tangential_noise(ll, noise_sigma_m, rng, closed=closed)


    if len(noisy) > 3:
        la0b, lo0b = noisy[0]
        xy = _to_xy(la0b, lo0b, noisy)
        if closed:
            xy = _scale_about_anchors(xy, targets_xy, target_len,
                                      max_iter=3, tol=2.5, pin_first=True)
        else:
            xy = _scale_xy_keep_ends(xy, target_len,
                                     exy if pin_end is not None else None)
        noisy = _to_ll(la0b, lo0b, xy)

        if not closed:
            d_la = start[0] - noisy[0][0]
            d_lo = start[1] - noisy[0][1]
            noisy = [(a + d_la, b + d_lo) for a, b in noisy]

    return noisy, laps


def _add_tangential_noise(path: Sequence[Tuple[float, float]],
                          sigma_m: float,
                          rng: random.Random,
                          closed: bool = False,
                          ) -> List[Tuple[float, float]]:
    pts = [tuple(p) for p in path]
    n = len(pts)
    if n < 3 or sigma_m <= 0:
        return pts

    out: List[Tuple[float, float]] = []
    for i, (la, lo) in enumerate(pts):
        if i == 0 or (not closed and i == n - 1):
            out.append((la, lo))
            continue

        j = (i + 1) % n
        k = (i - 1) % n
        if closed and i == n - 1:
            j = 0
        d = haversine(pts[k][0], pts[k][1], pts[j][0], pts[j][1])
        if d < 1e-6:
            out.append((la, lo))
            continue
        brg = bearing(pts[k][0], pts[k][1], pts[j][0], pts[j][1])
        tang = rng.gauss(0.0, sigma_m)
        lat = rng.gauss(0.0, sigma_m * 0.25)
        p = dest_point(la, lo, brg, tang)
        p = dest_point(p[0], p[1], (brg + 90.0) % 360.0, lat)
        out.append(p)


    if closed and out:
        out.append(out[0])
    return out










NOISE_TANGENTIAL_K = float(os.environ.get("RGEN_NOISE_TAN_K", "0.22"))
NOISE_NORMAL_K = float(os.environ.get("RGEN_NOISE_NRM_K", "1.0"))


def add_sample_noise(path: Sequence[Tuple[float, float]],
                     sigma_m: float,
                     rng: random.Random,
                     ) -> List[Tuple[float, float]]:
    pts = [tuple(p) for p in path]
    n = len(pts)
    if n < 4 or sigma_m <= 0:
        return pts

    closed = haversine(pts[0][0], pts[0][1],
                       pts[-1][0], pts[-1][1]) < 1e-6
    out = list(pts)
    for i in range(1, n - 1):
        la, lo = out[i]
        a, b = out[i - 1], out[i + 1]
        d = haversine(a[0], a[1], b[0], b[1])
        if d < 1e-9:
            continue








        _min_seg = min(haversine(a[0], a[1], la, lo),
                       haversine(la, lo, b[0], b[1]))
        sigma_i = min(sigma_m, max(0.05, _min_seg * 0.28))
        brg = bearing(a[0], a[1], b[0], b[1])

















        p = dest_point(la, lo, brg, rng.gauss(0.0, sigma_i * NOISE_TANGENTIAL_K))
        out[i] = dest_point(p[0], p[1], (brg + 90.0) % 360.0,
                            rng.gauss(0.0, sigma_i * NOISE_NORMAL_K))
    if closed:
        out[-1] = out[0]
    return out


def _xy_len(path_xy: Sequence[Tuple[float, float]]) -> float:
    return sum(math.hypot(path_xy[i][0] - path_xy[i - 1][0],
                          path_xy[i][1] - path_xy[i - 1][1])
               for i in range(1, len(path_xy)))




def _scale_open_keep_ends(path_xy: Sequence[Tuple[float, float]],
                          target_len: float,
                          max_iter: int = 12,
                          tol: float = 1.0) -> List[Tuple[float, float]]:
    return _scale_xy_keep_ends(path_xy, target_len, pin_end=None, max_iter=max_iter)


def _scale_xy_keep_ends(path_xy: Sequence[Tuple[float, float]],
                        target_len: float,
                        pin_end: Optional[Tuple[float, float]] = None,
                        max_iter: int = 12) -> List[Tuple[float, float]]:
    path = [tuple(p) for p in path_xy]
    if len(path) < 3:
        return path

    p0 = path[0]
    pN = tuple(pin_end) if pin_end is not None else path[-1]
    cx = (p0[0] + pN[0]) * 0.5
    cy = (p0[1] + pN[1]) * 0.5

    def zoom(p, k_):
        return [(cx + (x - cx) * k_, cy + (y - cy) * k_) for x, y in p]

    for _ in range(max_iter):
        cur = _xy_len(path)
        if cur <= 1e-9:
            break
        need = target_len / cur
        if abs(need - 1.0) < 1e-5:
            break
        path = zoom(path, need)

        d0x = p0[0] - path[0][0]
        d0y = p0[1] - path[0][1]
        path = [(x + d0x, y + d0y) for x, y in path]

        rx = pN[0] - path[-1][0]
        ry = pN[1] - path[-1][1]
        if abs(rx) > 1e-12 or abs(ry) > 1e-12:
            k = len(path)
            path = [(x + rx * (i / (k - 1)) ** 2.2, y + ry * (i / (k - 1)) ** 2.2)
                    for i, (x, y) in enumerate(path)]

    return path


def _repeat_open_to_length(path: Sequence[Tuple[float, float]],
                           target_len: float,
                           pin_end: Optional[Tuple[float, float]],
                           ) -> Tuple[List[Tuple[float, float]], int, Optional[Tuple[float, float]]]:
    path = [tuple(p) for p in path]
    if len(path) < 2:
        return path, 1, pin_end
    ideal_len = polyline_length(path)
    if ideal_len <= 1e-6:
        return path, 1, pin_end





    ratio = target_len / ideal_len
    if ratio <= 1.15:
        return path, 1, pin_end



    laps = max(1, int(math.floor(ratio)))

    def build(n_laps):
        seq: List[Tuple[float, float]] = []
        for L in range(n_laps):
            part = list(path) if L % 2 == 0 else list(reversed(path))
            if seq:
                part = part[1:]             
            seq.extend(part)
        return seq

    seq = build(laps)





    if laps % 2 == 0 and pin_end is not None and len(path) >= 2:
        tail = [tuple(p) for p in path]          
        tail = tail[1:]                          
        if tail:
            avail = target_len - polyline_length(seq)

            seg_sum = 0.0
            cur = seq[-1]
            cut = []
            for p in tail:
                sl = haversine(cur[0], cur[1], p[0], p[1])
                if seg_sum + sl > avail and cut:

                    rem = avail - seg_sum
                    if sl > 1e-9:
                        f = max(0.0, min(1.0, rem / sl))
                        cut.append((cur[0] + (p[0] - cur[0]) * f,
                                    cur[1] + (p[1] - cur[1]) * f))
                    break
                cut.append(p)
                seg_sum += sl
                cur = p
                if seg_sum >= avail:
                    break
            if cut:
                seq = seq + cut

                last = seq[-1]
                reached = (haversine(last[0], last[1],
                                     pin_end[0], pin_end[1]) < 2.0)
                if not reached:
                    pin_end = tuple(pin_end)
                else:
                    pin_end = None







    delta = target_len - polyline_length(seq)
    if delta > 0.5 and len(seq) >= 2:




        k = len(seq) - 1
        while k > 0 and haversine(seq[k - 1][0], seq[k - 1][1],
                                  seq[k][0], seq[k][1]) < 5.0:
            k -= 1
        if k <= 0:
            k = len(seq) - 1
        u, v = seq[k - 1], seq[k]
        seg = haversine(u[0], u[1], v[0], v[1])
        brg = bearing(u[0], u[1], v[0], v[1])
        if seg > 1e-9:


            h = math.sqrt(max(0.0, delta) * seg / 2.0)

            h_cap = max(0.0, delta) + math.sqrt(2.0 * max(0.0, delta) * seg) + 1.0
            h = min(h, h_cap)
            for _ in range(6):
                w = dest_point(u[0], u[1], (brg + 90.0) % 360, h)
                extra = (haversine(u[0], u[1], w[0], w[1])
                         + haversine(w[0], w[1], v[0], v[1]) - seg)
                err = extra - delta
                if abs(err) < 0.5:
                    break
                deriv = 2.0 * h / max(1e-6, seg) + 1e-6
                h = max(0.0, min(h_cap, h - err / deriv))
            if h > 0.5:

                seq = seq[:k] + [w] + seq[k:]


    new_pin = None
    return seq, laps, new_pin


def _order_waypoints_greedy(nodes: Sequence[Tuple[float, float]],
                            ) -> List[Tuple[float, float]]:
    nodes = list(nodes)
    if len(nodes) <= 3:
        return nodes
    start, end = nodes[0], nodes[-1]
    pool = nodes[1:-1]
    route = [start]
    cur = start
    while pool:
        j = min(range(len(pool)),
                key=lambda k: haversine(cur[0], cur[1], pool[k][0], pool[k][1]))
        cur = pool.pop(j)
        route.append(cur)
    route.append(end)
    return route


def nearest_index(path: Sequence[Tuple[float, float]],
                  target: Tuple[float, float]) -> int:
    best_i, best_d = 0, float("inf")
    for i, (la, lo) in enumerate(path):
        d = haversine(la, lo, target[0], target[1])
        if d < best_d:
            best_d, best_i = d, i
    return best_i





def _tsp_min_legs(start: Tuple[float, float],
                  waypoints: Sequence[Tuple[float, float]],
                  end: Optional[Tuple[float, float]] = None,
                  ) -> Tuple[float, List[Tuple[float, float]]]:
    wps = [(float(a), float(b)) for a, b in waypoints]
    s = (float(start[0]), float(start[1]))

    if not wps:
        if end is None:
            return 0.0, [s]
        e = (float(end[0]), float(end[1]))
        return haversine(s[0], s[1], e[0], e[1]), [s, e]

    if len(wps) <= 8:
        best_len, best_seq = float("inf"), None


        for perm in itertools.permutations(wps):
            seq = [s] + list(perm)
            if end is not None:
                seq = seq + [(float(end[0]), float(end[1]))]
            tot = sum(haversine(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1])
                      for i in range(len(seq) - 1))
            if tot < best_len:
                best_len, best_seq = tot, seq
        return best_len, best_seq


    if end is None:
        pool, tail = list(wps), None
    else:
        tail = (float(end[0]), float(end[1]))
        pool = list(wps)

    seq = [s]
    cur = s
    remaining = list(pool)
    while remaining:
        j = min(range(len(remaining)),
                key=lambda k: haversine(cur[0], cur[1],
                                        remaining[k][0], remaining[k][1]))
        cur = remaining.pop(j)
        seq.append(cur)
    if tail is not None:
        seq.append(tail)

    def total(q):
        return sum(haversine(q[i][0], q[i][1], q[i + 1][0], q[i + 1][1])
                   for i in range(len(q) - 1))

    improved = True
    guard = 0

    n_free = len(seq) - (1 if tail is not None else 0)
    while improved and guard < 200:
        improved = False
        guard += 1
        for i in range(1, n_free - 1):
            for j in range(i + 1, n_free):
                if j - i == 1:
                    continue
                cand = seq[:i] + seq[i:j + 1][::-1] + seq[j + 1:]
                if total(cand) < total(seq) - 1e-9:
                    seq, improved = cand, True
    return total(seq), seq


def min_tour_length(start: Tuple[float, float],
                    waypoints: Sequence[Tuple[float, float]],
                    mode: str = RouteMode.LOOP,
                    end: Optional[Tuple[float, float]] = None,
                    ) -> float:
    if mode == RouteMode.OUT_AND_BACK:
        one, _ = _tsp_min_legs(start, waypoints, None)
        return one * 2.0
    if mode == RouteMode.POINT2POINT:
        if end is None:

            one, _ = _tsp_min_legs(start, waypoints, None)
            return one
        tot, _ = _tsp_min_legs(start, waypoints, end)
        return tot

    tot, seq = _tsp_min_legs(start, waypoints, None)
    if len(seq) > 1:
        tot += haversine(seq[-1][0], seq[-1][1], start[0], start[1])
    return tot


















DRAWN_MIN_GAP_M = 0.5       
DRAWN_HIT_M = 8.0           
DRAWN_MAX_DETOUR_M = 60.0   
DRAWN_SMOOTH_SPAN = 4       
DRAWN_CLOSED_GAP_M = 30.0   


def _path_len_xy(xy: Sequence[Tuple[float, float]]) -> float:
    return sum(math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1])
               for i in range(1, len(xy)))


def _dedupe_xy(xy: Sequence[Tuple[float, float]],
               min_gap: float = DRAWN_MIN_GAP_M) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    for p in xy:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_gap:
            out.append((float(p[0]), float(p[1])))
    return out


def _drop_spikes_xy(xy: Sequence[Tuple[float, float]],
                    angle_deg: float = 12.0,
                    max_leg_m: float = 12.0) -> List[Tuple[float, float]]:
    pts = list(xy)
    if len(pts) < 3:
        return pts
    cos_lim = -math.cos(math.radians(angle_deg))
    out: List[Tuple[float, float]] = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = out[-1], pts[i], pts[i + 1]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        n1 = math.hypot(v1[0], v1[1])
        n2 = math.hypot(v2[0], v2[1])
        if n1 > 1e-9 and n2 > 1e-9:
            cosv = (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)
            if cosv < cos_lim and min(n1, n2) <= max_leg_m:
                continue                     
        out.append(b)
    out.append(pts[-1])
    return out


def _resample_xy(xy: Sequence[Tuple[float, float]],
                 step_m: float) -> List[Tuple[float, float]]:
    pts = list(xy)
    if len(pts) < 2 or step_m <= 0:
        return pts
    seg = [math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
           for i in range(1, len(pts))]
    total = sum(seg)
    if total <= 1e-9:
        return pts
    n = max(2, int(round(total / step_m)) + 1)
    out: List[Tuple[float, float]] = []
    j = 0
    acc = 0.0
    for k in range(n):
        t = total * k / (n - 1)
        while j < len(seg) - 1 and acc + seg[j] < t:
            acc += seg[j]
            j += 1
        r = 0.0 if seg[j] <= 1e-12 else min(1.0, max(0.0, (t - acc) / seg[j]))
        p, q = pts[j], pts[j + 1]
        out.append((p[0] + (q[0] - p[0]) * r, p[1] + (q[1] - p[1]) * r))
    out[0] = pts[0]
    out[-1] = pts[-1]
    return out


def _nearest_vertex_xy(xy: Sequence[Tuple[float, float]],
                       p: Tuple[float, float]) -> Tuple[int, float]:
    best_i, best_d2 = 0, float("inf")
    for i, (x, y) in enumerate(xy):
        d2 = (x - p[0]) ** 2 + (y - p[1]) ** 2
        if d2 < best_d2:
            best_i, best_d2 = i, d2
    return best_i, math.sqrt(best_d2)


def _pull_elastic(xy: Sequence[Tuple[float, float]], idx: int,
                  target: Tuple[float, float],
                  span: int = DRAWN_SMOOTH_SPAN) -> List[Tuple[float, float]]:
    out = list(xy)
    n = len(out)
    if n == 0:
        return out
    idx = max(0, min(n - 1, idx))
    out[idx] = (float(target[0]), float(target[1]))
    for k in range(1, span + 1):
        w = math.cos(math.pi / 2.0 * k / (span + 1.0))
        if w <= 1e-6:
            break
        for j in (idx - k, idx + k):
            if 0 <= j < n and j != idx:
                x, y = xy[j]
                out[j] = (x + (target[0] - x) * w, y + (target[1] - y) * w)
    return out


def snap_xy_to_points(xy: Sequence[Tuple[float, float]],
                      wps_xy: Sequence[Tuple[float, float]],
                      names: Sequence[str],
                      hit_m: float = DRAWN_HIT_M,
                      max_detour_m: float = DRAWN_MAX_DETOUR_M,
                      span: int = DRAWN_SMOOTH_SPAN) -> Tuple[List[Tuple[float, float]], dict]:
    out = list(xy)
    info = {"snapped": 0, "missing": [], "dev_m": {}, "before_m": {}}
    for name, p in zip(names, wps_xy):
        i, d = _nearest_vertex_xy(out, p)
        info["before_m"][name] = round(d, 2)
        if d <= hit_m:
            info["dev_m"][name] = round(d, 2)
            continue
        if d > max_detour_m:
            info["missing"].append({"name": name, "dev_m": round(d, 1)})
            info["dev_m"][name] = round(d, 1)
            continue
        out = _pull_elastic(out, i, p, span=span)
        _, d2 = _nearest_vertex_xy(out, p)
        info["snapped"] += 1
        info["dev_m"][name] = round(d2, 2)
    return out, info


def snap_to_points(coords: Sequence[Tuple[float, float]],
                   waypoints: Sequence,
                   hit_m: float = DRAWN_HIT_M,
                   max_detour_m: float = DRAWN_MAX_DETOUR_M
                   ) -> Tuple[List[Tuple[float, float]], dict]:
    if not coords or not waypoints:
        return list(coords), {"snapped": 0, "missing": [], "dev_m": {}, "before_m": {}}
    la0, lo0 = float(coords[0][0]), float(coords[0][1])
    names, wps = [], []
    for w in waypoints:
        if isinstance(w, dict):
            names.append(str(w.get("name") or w.get("pointName") or "打卡点"))
            wps.append((float(w["lat"]), float(w["lon"])))
        else:
            names.append(str(w[0]))
            wps.append((float(w[1]), float(w[2])))
    xy, info = snap_xy_to_points(_to_xy(la0, lo0, coords),
                                 _to_xy(la0, lo0, wps),
                                 names, hit_m=hit_m, max_detour_m=max_detour_m)
    return _to_ll(la0, lo0, xy), info


def _dist_xy(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _project_on_path_xy(xy: Sequence[Tuple[float, float]], p: Tuple[float, float],
                        around: int = 3) -> Tuple[int, Tuple[float, float], float]:
    n = len(xy)
    if n == 0:
        return -1, p, 0.0


    idx, _ = _nearest_vertex_xy(xy, p)
    best = (idx, xy[idx], _dist_xy(xy[idx], p))


    for k in range(max(0, idx - around), min(n - 2, idx + around) + 1):
        a, b = xy[k], xy[k + 1]
        vx, vy = b[0] - a[0], b[1] - a[1]
        L2 = vx * vx + vy * vy
        if L2 <= 1e-12:
            continue
        t = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        q = (a[0] + t * vx, a[1] + t * vy)
        d = _dist_xy(q, p)
        if d < best[2]:


            best = (idx if t < 0.5 else min(k + 1, n - 1), q, d)
    return best


def snap_samples_to_points(coords: Sequence[Tuple[float, float]],
                           waypoints: Sequence,
                           max_shift_m: float = 20.0
                           ) -> Tuple[List[Tuple[float, float]], dict]:
    if not coords or not waypoints:
        return list(coords), {"moved": 0, "dev_m": {}}
    la0, lo0 = float(coords[0][0]), float(coords[0][1])
    xy = _to_xy(la0, lo0, coords)
    out = list(xy)
    dev = {}
    moved = 0
    for w in waypoints:
        if isinstance(w, dict):
            name = str(w.get("name") or w.get("pointName") or "打卡点")
            p = (float(w["lat"]), float(w["lon"]))
        else:
            name = str(w[0])
            p = (float(w[1]), float(w[2]))
        q = _to_xy(la0, lo0, [p])[0]
        idx, proj, d = _project_on_path_xy(out, q)
        if idx < 0:
            continue
        shift = _dist_xy(out[idx], proj)
        if d >= DRAWN_HIT_M or shift > max_shift_m:

            dev[name] = round(d, 2)
            continue
        out[idx] = proj
        dev[name] = round(d, 2)
        moved += 1
    return _to_ll(la0, lo0, out), {"moved": moved, "dev_m": dev}


def prepare_drawn(pts: Sequence[Tuple[float, float]],
                  target_len: Optional[float] = None,
                  closed: Optional[bool] = True,
                  start: Optional[Tuple[float, float]] = None,
                  step_m: float = TRACK_STEP_M,
                  smooth_samples: int = 8,
                  snap_points: Optional[Sequence] = None,
                  hit_m: float = DRAWN_HIT_M,
                  max_detour_m: float = DRAWN_MAX_DETOUR_M
                  ) -> Tuple[List[Tuple[float, float]], dict]:
    raw: List[Tuple[float, float]] = []
    for p in (pts or []):
        if p is None:
            continue
        try:
            la, lo = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not (-90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0):
            continue
        raw.append((la, lo))

    if len(raw) > 3 and haversine(raw[0][0], raw[0][1],
                                  raw[-1][0], raw[-1][1]) < 1.0:
        raw = raw[:-1]
    if len(raw) < 3:
        raise ValueError("手画路线至少需要 3 个有效点（收到 %d 个）" % len(raw))

    gap0 = haversine(raw[0][0], raw[0][1], raw[-1][0], raw[-1][1])
    if closed is None:
        closed = gap0 <= DRAWN_CLOSED_GAP_M
    closed = bool(closed)

    la0, lo0 = (float(start[0]), float(start[1])) if start else raw[0]
    xy = _to_xy(la0, lo0, raw)
    xy = _drop_spikes_xy(_dedupe_xy(xy))
    if len(xy) < 3:
        raise ValueError("手画路线清洗后只剩 %d 个点（原 %d 个），"
                         "请画大一点或减少原地抖动" % (len(xy), len(raw)))

    info = {"closed": closed, "scale": 1.0, "snapped": 0, "missing": [],
            "dev_m": {}, "before_m": {}, "input_pts": len(raw),
            "warnings": []}
    if closed and gap0 > DRAWN_CLOSED_GAP_M:


        info["warnings"].append(
            "路线按闭环处理，但首末点相距 %.0fm，已用一条直线补齐（这 %.0fm 也算里程）"
            % (gap0, gap0))


    if closed and start is not None:
        sx, sy = _to_xy(la0, lo0, [start])[0]
        i0, d0 = _nearest_vertex_xy(xy, (sx, sy))
        if i0 and d0 <= 80.0:
            xy = xy[i0:] + xy[:i0]


    sm = catmull_rom(xy, samples_per_seg=max(2, int(smooth_samples)),
                     closed=closed)
    sm = _dedupe_xy(sm) if len(sm) > 2 else sm


    cur = _path_len_xy(sm)
    if target_len and target_len > 0 and cur > 1e-6:
        k = float(target_len) / cur
        info["scale"] = round(k, 4)
        if abs(k - 1.0) > 1e-3:
            x0, y0 = sm[0]
            sm = [(x0 + (x - x0) * k, y0 + (y - y0) * k) for x, y in sm]
            if k > 2.0 or k < 0.5:
                info["warnings"].append(
                    "手画形状被缩放 %.2f× 才够目标里程, 形状会明显变形" % k)


    if snap_points:
        names, wps = [], []
        for w in snap_points:
            if isinstance(w, dict):
                names.append(str(w.get("name") or w.get("pointName") or "打卡点"))
                wps.append((float(w["lat"]), float(w["lon"])))
            else:
                names.append(str(w[0]))
                wps.append((float(w[1]), float(w[2])))
        if wps:
            sm, si = snap_xy_to_points(sm, _to_xy(la0, lo0, wps), names,
                                       hit_m=hit_m, max_detour_m=max_detour_m)
            info["snapped"] = si["snapped"]
            info["missing"] = si["missing"]
            info["dev_m"] = si["dev_m"]
            info["before_m"] = si["before_m"]


    out_xy = _resample_xy(sm, step_m)
    coords = _to_ll(la0, lo0, out_xy)

    info["len_m"] = round(polyline_length(coords), 2)
    info["points"] = len(coords)
    return coords, info
