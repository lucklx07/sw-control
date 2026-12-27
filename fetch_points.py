from __future__ import annotations

import json
import os
import sys
import time
import uuid as _uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths          
import swclient as sw

POINTS_PATH = "/api/v560/get/1/distance/1"


def md5_url_sign(url: str) -> str:
    http_url = url.replace("https://", "http://", 1)
    return sw.md5_hex((http_url + sw.SALT).encode("utf-8"))


def fetch_points(c, lat: float, lon: float, unid: int, verbose: bool = True,
                 run_area_id: int = -1):
    c._ensure_env()
    url = sw.HOST + POINTS_PATH
    ts = sw.now_ms()
    runec_input = "%d%.6f%.6f%d" % (c.uid, lon, lat, (ts // 1000) * 1000)
    runec_env, _ = c.env.build_envelope(runec_input, "observed")

    body = json.dumps({
        "sportType": 4,
        "longitude": lon,
        "latitude": lat,
        "sign": md5_url_sign(url),
        "uuid": str(_uuid.uuid4()),
        "selectedUnid": str(unid),
        "runAreaId": int(run_area_id if run_area_id is not None else -1),
        "runec": runec_env,
    }, separators=(",", ":"), ensure_ascii=False)

    _, biz, err, raw = c.call("POST", POINTS_PATH, body, verbose=verbose)
    if biz is None:
        return None, [], err




    d = biz.get("data")
    if isinstance(d, dict):
        pts = (d.get("pointsResModels") or d.get("list") or d.get("points")
               or d.get("pointList") or [])
    elif isinstance(d, list):
        pts = d
    else:
        pts = []
    return biz, pts, None


def main():
    import swcli
    c = swcli.Client()
    lat = float(sys.argv[1]) if len(sys.argv) > 1 else 30.981367
    lon = float(sys.argv[2]) if len(sys.argv) > 2 else 120.332141
    unid = int(c.session.get("unid", 0) or 0)
    print("锚点 (%.6f, %.6f)  unid=%s" % (lat, lon, unid))
    biz, pts, err = fetch_points(c, lat, lon, unid)
    if biz is None:
        print("[ERR] %s" % err)
        return 2
    print(json.dumps(biz, ensure_ascii=False, indent=2)[:3000])
    print("-" * 60)
    print("点位数: %d" % len(pts))



    ids = [p.get("id") for p in pts]
    print("下发顺序 id : %s" % (ids if any(i is not None for i in ids) else "（无 id 字段）"))
    if pts and not any(i is not None for i in ids):
        print("结论: 服务端未下发 id（没有编号可校）→ 只能按数组顺序串点，"
              "swmode.order_by_point_id 不会动作")
    if any(i is not None for i in ids):
        try:
            nums = [int(i) for i in ids]
            print("升序后 id   : %s" % sorted(nums))
            if nums == sorted(nums):
                print("结论: 下发顺序 == id 顺序（无需校序）")
            elif sorted(nums) == list(range(1, len(nums) + 1)):
                print("结论: 下发顺序 ≠ id 顺序，且 id 是 1..N 全排列 → 计分跑会按 id 校序")
            else:
                print("结论: 下发顺序 ≠ id 顺序，但 id 不是 1..N 全排列 → 保持下发顺序")
        except (TypeError, ValueError):
            print("结论: id 非纯数字 → 保持下发顺序")
    for i, p in enumerate(pts):
        print("  [%d] id=%-6s %-12s (%.6f, %.6f) r=%s fixed=%s"
              % (i, p.get("id"), p.get("pointName") or "-",
                 float(p.get("lat") or 0), float(p.get("lon") or 0),
                 p.get("radius"), p.get("isFixed")))
    if pts:



        out = os.path.join(paths.data_dir(), "points_raw.json")
        json.dump(pts, open(out, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print("[已写出] %s（原始字段，供核对；不是打卡点缓存）" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
