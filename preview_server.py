from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


ROOT = os.path.dirname(os.path.abspath(__file__))
GENERATOR_DIR = os.path.join(ROOT, "generator")
if GENERATOR_DIR not in sys.path:
    sys.path.insert(0, GENERATOR_DIR)

from rungen import (  
    RunningGenerator, RunnerProfile, RouteMode, SHAPE_TRACK,
)


WEB_DIR = os.path.join(ROOT, "web")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def _pick_float(qs, key, default, lo, hi):
    try:
        value = float(qs.get(key, [default])[0])
    except (TypeError, ValueError):
        value = float(default)
    return max(lo, min(hi, value))


def _pick_int(qs, key, default, lo, hi):
    try:
        value = int(qs.get(key, [default])[0])
    except (TypeError, ValueError):
        value = int(default)
    return max(lo, min(hi, value))


def build_preview(qs) -> dict:
    distance_km = _pick_float(qs, "distance", 3.0, 0.5, 10.0)
    pace_s = _pick_float(qs, "pace", 330.0, 240.0, 600.0)
    cadence = _pick_float(qs, "cadence", 172.0, 140.0, 200.0)
    seed = _pick_int(qs, "seed", 20261027, 0, 2**31 - 1)
    ele_profile = qs.get("ele_profile", ["auto"])[0].lower()
    if ele_profile not in ("auto", "flat", "rolling", "hilly"):
        ele_profile = "auto"
    ele_texture = qs.get("ele_texture", ["standard"])[0].lower()
    if ele_texture not in ("smooth", "standard", "rich"):
        ele_texture = "standard"
    relief_raw = qs.get("ele_relief", [""])[0].strip()
    try:
        ele_relief = float(relief_raw) if relief_raw else None
    except ValueError:
        ele_relief = None
    if ele_relief is not None:
        ele_relief = max(0.2, min(20.0, ele_relief))

    gen = RunningGenerator(
        start=(39.9042, 116.4074),
        distance_km=distance_km,
        start_time=datetime.now() - timedelta(hours=2),
        profile=RunnerProfile(
            base_pace_s_per_km=pace_s,
            base_cadence=cadence,
            height_cm=172.0,
            weight_kg=65.0,
            age=22,
            fitness_level=0.5,
        ),
        mode=RouteMode.LOOP,
        seed=seed,
        shape=SHAPE_TRACK,
        ele_profile=ele_profile,
        ele_relief_m=ele_relief,
        ele_texture=ele_texture,
    )
    rec = gen.generate()
    points = rec.points
    grades = list(getattr(gen, "grades", [0.0] * len(points)))
    return {
        "meta": {
            "seed": seed,
            "distance_km": round(rec.distance_m / 1000.0, 3),
            "profile": ele_profile,
            "texture": ele_texture,
            "terrain": gen.terrain.describe(),
        },
        "summary": {
            "distance_m": round(rec.distance_m, 2),
            "duration_s": round(rec.duration_s, 1),
            "avg_pace_s": round(rec.avg_pace_s_per_km, 1),
            "avg_cadence": round(rec.avg_cadence, 1),
            "avg_stride_cm": round(rec.avg_stride_cm, 1),
            "ascent_m": round(rec.total_ascent_m, 2),
            "descent_m": round(rec.total_descent_m, 2),
            "avg_hr": rec.avg_heart_rate,
            "max_hr": rec.max_heart_rate,
            "steps": rec.total_steps,
            "points": len(points),
        },
        "series": {
            "dist_km": [round(p.dist_from_start / 1000.0, 4) for p in points],
            "ele": [round(p.ele, 2) for p in points],
            "pace_s": [round(1000.0 / max(1e-6, p.speed), 1) for p in points],
            "cadence": [round(p.cadence, 1) for p in points],
            "stride_cm": [round(p.stride_cm, 1) for p in points],
            "hr": [int(p.hr) for p in points],
            "grade_pct": [round(float(g) * 100.0, 2) for g in grades],
        },
    }


class PreviewHandler(BaseHTTPRequestHandler):
    server_version = "RunPreview/1.0"

    def _headers(self, content_type: str, cache: str = "no-store"):
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'unsafe-inline'; "
            "script-src 'unsafe-inline'; connect-src 'self'; "
            "img-src 'self' data:; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'",
        )

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip()
        name = (urlparse("//" + host).hostname or "").lower()
        return name in ("127.0.0.1", "localhost", "::1")

    def _json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._headers("application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._host_ok():
            self._json(421, {"error": "invalid host"})
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/preview":
            try:
                self._json(200, build_preview(parse_qs(parsed.query)))
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return
        if parsed.path in ("/", "/run_preview.html"):
            path = os.path.join(WEB_DIR, "run_preview.html")
            try:
                with open(path, "rb") as f:
                    body = f.read()
            except OSError:
                self._json(404, {"error": "preview page not found"})
                return
            self.send_response(200)
            self._headers("text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        self._json(405, {"error": "method not allowed"})

    def log_message(self, fmt, *args):
        print("[preview] " + (fmt % args))


def main():
    ap = argparse.ArgumentParser(description="跑步参数生成预览服务（仅本机）")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), PreviewHandler)
    print("跑步参数预览: http://%s:%d/" % (args.host, args.port))
    print("仅本机服务；不登录、不提交、不上传。Ctrl+C 停止。")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
