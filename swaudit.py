import math




V_PEAK_MAX = 6.30        
GAP_MAX_S = 12.0         
WIN_CONSERVATION = 0.03  
STRIDE_MIN = 0.60        
STRIDE_MAX = 1.60        
V_SCALE_MIN = 0.75       
V_SCALE_MAX = 1.30       
CORR_WARN = 0.25         
CIRC_WARN = 0.97         
ASCENT_MIN_M = 1000.0    
PACE_PASS_RATIO = 0.95   





ELE_BAND_MIN = 1.0        
ELE_BAND_MAX = 120.0      
ELE_UNIQUE_RATIO = 0.30   
STRIDE_STD_MIN = 0.010    
STRIDE_STD_MAX = 0.300    
STRIDE_OOE_MAX = 0.10     
CORR_MIN = 0.10           
CORR_MIN_RANGE = 0.60     
WIN_PEAK_MAX = 6.30       
WIN_PEAK_RATIO = 1.15     
SEG60_RATIO_MAX = 1.80    
SEG_CONSERVATION = 0.02   








DIST_ABS_TOL_M = 2.0      
DIST_REL_TOL = 0.001      
JUMP_MAX_M = 200.0        
JUMP_WARN_M = 80.0        


def _f(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _pearson(a: list, b: list) -> float:
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    ma, mb = sum(a[:n]) / n, sum(b[:n]) / n
    sa = sb = sab = 0.0
    for i in range(n):
        da, db = a[i] - ma, b[i] - mb
        sa += da * da
        sb += db * db
        sab += da * db
    if sa <= 1e-12 or sb <= 1e-12:
        return 0.0
    return sab / math.sqrt(sa * sb)


def _hav(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2)
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(max(0.0, h)))


def _geo_len(latlon: list) -> float:
    return sum(_hav(latlon[i][0], latlon[i][1],
                    latlon[i + 1][0], latlon[i + 1][1])
               for i in range(len(latlon) - 1))


def _circularity(latlon: list):
    if len(latlon) < 12:
        return None
    la0 = sum(p[0] for p in latlon) / len(latlon)
    kx = math.cos(math.radians(la0)) * 111320.0
    ky = 111320.0
    xy = [((lo - latlon[0][1]) * kx, (la - latlon[0][0]) * ky)
          for la, lo in latlon]
    area = 0.0
    per = 0.0
    n = len(xy)
    for i in range(n):
        x1, y1 = xy[i]
        x2, y2 = xy[(i + 1) % n]
        area += x1 * y2 - x2 * y1
        per += math.hypot(x2 - x1, y2 - y1)
    area = abs(area) / 2.0
    if per <= 1e-6 or area <= 0:
        return None
    return 4.0 * math.pi * area / (per * per)


def _ck(name, value, limit, ok, level="fail", note=""):
    return {"name": name, "value": value, "limit": limit, "pass": bool(ok),
            "level": level, "note": note}


def audit(body: dict, meta: dict, pol: dict = None) -> dict:
    body = body or {}
    meta = meta or {}



    pts = list(meta.get("points") or [])
    checks = []

    total_dis = _f(body.get("totalDis"))
    total_time = int(_f(body.get("totalTime")))
    total_steps = int(_f(body.get("totalSteps")))




    latlon_all = [(_f(p.get("lat")), _f(p.get("lon"))) for p in pts]
    latlon = [x for x in latlon_all if x[0] and x[1]]
    speeds = [_f(p.get("speed")) for p in pts]
    times = [_f(p.get("t_rel")) for p in pts]
    cum = [_f(p.get("dist")) for p in pts]


    peak = max(speeds) if speeds else 0.0
    checks.append(_ck("速度峰值", round(peak, 3), "<= %.2f m/s" % V_PEAK_MAX,
                      peak <= V_PEAK_MAX,
                      note="真机不会出现比 %.2f m/s 更快的瞬时速度" % V_PEAK_MAX))


    gaps = [times[i] - times[i - 1] for i in range(1, len(times))]
    gap = max(gaps) if gaps else 0.0
    checks.append(_ck("最大采样间隔", round(gap, 1), "<= %.0f s" % GAP_MAX_S,
                      gap <= GAP_MAX_S,
                      note="真机约 1~5 秒一个点，断档太明显"))




    st_ms = int(_f(body.get("startTime")))
    sp_ms = int(_f(body.get("stopTime")))
    span = sp_ms - st_ms
    span_ok = st_ms > 0 and sp_ms > st_ms and span == total_time * 1000
    checks.append(_ck("报文时间轴", span, "= %d ms" % (total_time * 1000),
                      span_ok,
                      note="stopTime − startTime 与 totalTime 不一致"))




    if times:
        t0, tN = times[0], times[-1]
        edge_ok = abs(t0) <= 1e-6 and int(round(tN)) == total_time
        checks.append(_ck("首末点时间边界", (round(t0, 3), int(round(tN))),
                          "0 / %d" % total_time, edge_ok,
                          note="首末点没落在 startTime / stopTime 上"))
    else:
        checks.append(_ck("首末点时间边界", "-", "0 / %d" % total_time, False,
                          note="轨迹点为空"))



    neg = sum(1 for i in range(1, len(times)) if times[i] <= times[i - 1])
    secs = [int(round(t)) for t in times]
    dup = sum(1 for i in range(1, len(secs)) if secs[i] <= secs[i - 1])
    checks.append(_ck("时间戳递增", "负%d/重%d" % (neg, dup), "0/0",
                      neg == 0 and dup == 0,
                      note="存在负间隔或同秒重复点，10 秒窗会出现 0 时长段"))




    geo = _geo_len(latlon) if len(latlon) > 1 else 0.0
    delta = abs(geo - total_dis)
    tol_m = max(DIST_ABS_TOL_M, total_dis * DIST_REL_TOL)
    checks.append(_ck("路径长度/声明距离", round(delta, 2), "<= %.1f m" % tol_m,
                      total_dis > 0 and delta <= tol_m,
                      note="坐标连起来的长度与 totalDis 偏差过大（geo=%.2f）" % geo))


    bad = [i for i, (la, lo) in enumerate(latlon_all)
           if not (-90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0)
           or (la == 0.0 and lo == 0.0)]
    checks.append(_ck("坐标合法性", len(bad), "0 个坏点", not bad,
                      note=("第 %s 个点越界或为 (0,0)" % bad[:5]) if bad else ""))

    jumps = [_hav(latlon_all[i - 1][0], latlon_all[i - 1][1],
                  latlon_all[i][0], latlon_all[i][1])
             for i in range(1, len(latlon_all))]
    max_jump = max(jumps) if jumps else 0.0
    checks.append(_ck("相邻点最大跳变", round(max_jump, 1), "<= %.0f m" % JUMP_MAX_M,
                      max_jump <= JUMP_MAX_M,
                      note="超过 %.0f m 等于瞬移" % JUMP_MAX_M))
    checks.append(_ck("相邻跳变（软）", round(max_jump, 1), "<= %.0f m" % JUMP_WARN_M,
                      max_jump <= JUMP_WARN_M, level="warn",
                      note="偏大，但采样间隔长（≤12s）时也可能出现"))


    if cum:
        drift = abs(cum[-1] - total_dis)
        mono = all(cum[i] >= cum[i - 1] - 0.05 for i in range(1, len(cum)))
        ok = drift <= max(1.0, total_dis * 0.002) and mono
        checks.append(_ck("逐点累计距离", round(drift, 2),
                          "<= 1 m 且单调", ok,
                          note="totalDis 字段中途回退说明累计断档"))
    else:
        checks.append(_ck("逐点累计距离", 0.0, "-", False,
                          note="OBS 点为空"))








    ratios = []
    for i in range(1, len(latlon)):
        dt = times[i] - times[i - 1]
        if dt <= 0 or speeds[i] <= 0:
            continue
        d = _hav(latlon[i - 1][0], latlon[i - 1][1],
                 latlon[i][0], latlon[i][1])
        ratios.append((d / dt) / speeds[i])
    if ratios:
        ratios.sort()
        med = ratios[len(ratios) // 2]
        checks.append(_ck("速度尺度（位移/瞬时）", round(med, 3),
                          "%.2f ~ %.2f" % (V_SCALE_MIN, V_SCALE_MAX),
                          V_SCALE_MIN <= med <= V_SCALE_MAX,
                          note="速度字段与坐标不同量级时，这一项会立刻露馅"))
    else:
        checks.append(_ck("速度尺度（位移/瞬时）", 0.0, "-", False,
                          note="没有可用的采样点对"))


    sv, dv = [], []
    for i in range(1, len(latlon) - 1):
        dt = times[i + 1] - times[i - 1]
        if dt <= 0:
            continue
        d = _hav(latlon[i - 1][0], latlon[i - 1][1],
                 latlon[i + 1][0], latlon[i + 1][1])
        dv.append(d / dt)
        sv.append((speeds[i - 1] + speeds[i] + speeds[i + 1]) / 3.0)
    corr = _pearson(sv, dv)
    checks.append(_ck("速度/位移走势相关", round(corr, 3), ">= %.2f" % CORR_WARN,
                      corr >= CORR_WARN, level="warn",
                      note="速度曲线与坐标走势对不上（采样稀疏时本就偏低）"))


    stride = (total_dis / total_steps) if total_steps > 0 else 0.0
    checks.append(_ck("平均步幅", round(stride, 3),
                      "%.2f ~ %.2f m" % (STRIDE_MIN, STRIDE_MAX),
                      STRIDE_MIN <= stride <= STRIDE_MAX,
                      note="步数为 0 或步幅离谱，详情页的步频图会一眼假"))







    strides = []
    for p in pts:
        cad = _f(p.get("_cadence") or p.get("cadence"))
        spd = _f(p.get("speed"))
        if cad > 0 and spd > 0:
            strides.append(spd / (cad / 60.0))
    if len(strides) >= 10:
        m_st = sum(strides) / len(strides)
        sd_st = math.sqrt(sum((x - m_st) ** 2 for x in strides) / len(strides))
        checks.append(_ck("步幅离散度", round(sd_st, 3),
                          "%.3f ~ %.3f m" % (STRIDE_STD_MIN, STRIDE_STD_MAX),
                          STRIDE_STD_MIN <= sd_st <= STRIDE_STD_MAX, level="warn",
                          note="标准差过小 = 步幅被写成常数；过大 = 步频与速度不同源"))
        ooe = sum(1 for x in strides
                  if not (STRIDE_MIN <= x <= STRIDE_MAX)) / float(len(strides))
        checks.append(_ck("步幅越界比例", round(ooe, 3),
                          "<= %.2f" % STRIDE_OOE_MAX,
                          ooe <= STRIDE_OOE_MAX, level="warn",
                          note="超过一成的点步幅出包络 ⇒ 速度与步频不是同一套数据"))
    else:
        checks.append(_ck("步幅离散度", 0.0, "-", True, level="warn",
                          note="可用的 速度/步频 点对不足 10 个，跳过"))





    eles = [_f(p.get("ele")) for p in pts]
    if len(eles) >= 10:
        band = max(eles) - min(eles)
        need = total_dis >= ASCENT_MIN_M
        checks.append(_ck("海拔带", round(band, 2),
                          "%.1f ~ %.1f m" % (ELE_BAND_MIN, ELE_BAND_MAX),
                          (ELE_BAND_MIN <= band <= ELE_BAND_MAX) if need
                          else (band <= ELE_BAND_MAX),
                          level="warn",
                          note="整条海拔被压平（或起伏离谱）⇒ 海拔图空/一眼假"))
        uniq = len({round(e, 2) for e in eles}) / float(len(eles))
        checks.append(_ck("海拔取值离散", round(uniq, 3),
                          ">= %.2f" % ELE_UNIQUE_RATIO,
                          uniq >= ELE_UNIQUE_RATIO, level="warn",
                          note="海拔只有少数几个取值 ⇒ 用了固定振幅的模板"))
        is_round = abs(band - round(band)) < 0.005 and band >= ELE_BAND_MIN
        checks.append(_ck("海拔带非整值", round(band, 2), "≠ 整数",
                          not is_round, level="warn",
                          note="整条记录的海拔带恰为整数米，像固定振幅生成"))
    else:
        checks.append(_ck("海拔带", 0.0, "-", True, level="warn",
                          note="点数不足，跳过"))


    circ = _circularity(latlon)
    if circ is None:
        checks.append(_ck("轨迹圆度", 0.0, "-", True, level="warn",
                          note="点数不足，跳过"))
    else:
        checks.append(_ck("轨迹圆度", round(circ, 3), "< %.2f" % CIRC_WARN,
                          circ < CIRC_WARN, level="warn",
                          note="太接近正圆像机器生成（跑道/椭圆约 0.88~0.93）"))


    sp = body.get("speedPerTenSec") or []
    st = body.get("stepsPerTenSec") or []
    win_dis = sum(_f(x.get("distance")) for x in sp)
    win_steps = sum(int(_f(x.get("stepsNum"))) for x in st)
    win_dur = sum(int(_f(x.get("endTime"))) - int(_f(x.get("beginTime")))
                  for x in sp) / 1000.0

    r_dis = (win_dis / total_dis) if total_dis > 0 else 0.0
    checks.append(_ck("10 秒窗里程合计", round(r_dis, 4),
                      "1 ± %.2f" % WIN_CONSERVATION,
                      abs(r_dis - 1.0) <= WIN_CONSERVATION,
                      note="服务端按窗累加，对不上就会被判数据不一致"))
    checks.append(_ck("10 秒窗时长合计", round(win_dur, 1),
                      "<= %d s（最多丢 1 窗）" % total_time,
                      total_time - 10.5 <= win_dur <= total_time + 1.0,
                      note="窗口按整 10 秒切，末窗不足 10 秒的部分不计入"))
    r_steps = (win_steps / total_steps) if total_steps > 0 else 0.0
    checks.append(_ck("10 秒窗步数合计", round(r_steps, 4),
                      "1 ± %.2f" % WIN_CONSERVATION,
                      abs(r_steps - 1.0) <= WIN_CONSERVATION,
                      note="sum(stepsNum) 必须近似 totalSteps"))





    wspeeds = []
    for x in sp:
        sec = (int(_f(x.get("endTime"))) - int(_f(x.get("beginTime")))) / 1000.0
        d = _f(x.get("distance"))
        if sec > 0 and d > 0:
            wspeeds.append(d / sec)
    if wspeeds:
        wp = max(wspeeds)
        checks.append(_ck("10 秒窗峰值速度", round(wp, 2),
                          "<= %.2f m/s" % WIN_PEAK_MAX,
                          wp <= WIN_PEAK_MAX, level="warn",
                          note="单窗位移速度超过人类极限 ⇒ 坐标跳点或窗距算错"))
        ppe = max([s for s in speeds if s > 0] or [0.0])
        if ppe > 0:
            wr = wp / ppe
            checks.append(_ck("窗峰/点峰", round(wr, 2),
                              "<= %.2f" % WIN_PEAK_RATIO,
                              wr <= WIN_PEAK_RATIO, level="warn",
                              note="窗距对应的速度高于所有点的瞬时速度 ⇒ 坐标与速度字段不同源"))
    else:
        checks.append(_ck("10 秒窗峰值速度", 0.0, "-", True, level="warn",
                          note="没有可用的 10 秒窗，跳过"))







    segs = list(meta.get("segments") or [])
    if segs:
        seg_dis = sum(_f(x.get("distance")) for x in segs)
        r_seg = (seg_dis / total_dis) if total_dis > 0 else 0.0
        checks.append(_ck("60 秒段里程合计", round(r_seg, 4),
                          "1 ± %.2f" % SEG_CONSERVATION,
                          abs(r_seg - 1.0) <= SEG_CONSERVATION, level="warn",
                          note="segment_json 与 totalDis 不同源（OBS 与提交体对不上）"))
        seg_dur = sum((int(_f(x.get("endTime"))) - int(_f(x.get("startTime"))))
                      / 1000.0 for x in segs)
        checks.append(_ck("60 秒段时长合计", round(seg_dur, 1),
                          "%d ~ %d s" % (max(0, total_time - 30), total_time + 1),
                          total_time - 30.5 <= seg_dur <= total_time + 1.0,
                          level="warn",
                          note="段首尾相接应覆盖整条记录（末段不足 30 秒的部分不计）"))
    if len(sp) >= 6:
        b60 = []
        for b in range(0, len(sp), 6):
            g = sp[b:b + 6]
            d = sum(_f(x.get("distance")) for x in g)
            sec = (int(_f(g[-1].get("endTime")))
                   - int(_f(g[0].get("beginTime")))) / 1000.0
            if sec > 0 and d > 0:
                b60.append(d / sec)
        if len(b60) >= 2:
            b60.sort()
            med = b60[len(b60) // 2]
            ratio60 = (b60[-1] / med) if med > 0 else 0.0
            checks.append(_ck("60 秒段速度比", round(ratio60, 2),
                              "<= %.2f" % SEG60_RATIO_MAX,
                              ratio60 <= SEG60_RATIO_MAX, level="warn",
                              note="最快 60 秒段远快于中位段 ⇒ 有瞬移/静止片段"))






    if len(sp) >= 6:
        ss = sorted([s for s in speeds if s > 0])
        if ss:
            p10 = ss[int(len(ss) * 0.1)]
            p90 = ss[min(len(ss) - 1, int(len(ss) * 0.9))]
            if (p90 - p10) >= CORR_MIN_RANGE:
                bv, bc = [], []
                for b in range(0, len(sp), 6):
                    g = sp[b:b + 6]
                    d = sum(_f(x.get("distance")) for x in g)
                    sec = (int(_f(g[-1].get("endTime")))
                           - int(_f(g[0].get("beginTime")))) / 1000.0
                    if sec <= 0 or d <= 0:
                        continue
                    lo, hi = int(_f(g[0].get("beginTime"))), int(_f(g[-1].get("endTime")))
                    cads = [_f(p.get("_cadence") or p.get("cadence")) for p in pts
                            if lo <= _f(p.get("ts")) <= hi and _f(p.get("_cadence") or p.get("cadence")) > 0]
                    if not cads:
                        continue
                    bv.append(d / sec)
                    bc.append(sum(cads) / len(cads))
                if len(bv) >= 3:
                    c = _pearson(bv, bc)
                    checks.append(_ck("速度-步频相关", round(c, 2),
                                      ">= %.2f" % CORR_MIN, c >= CORR_MIN,
                                      level="warn",
                                      note="速度变化与步频无关 ⇒ 步频是独立随机生成的"))
                else:
                    checks.append(_ck("速度-步频相关", 0.0, "-", True, level="warn",
                                      note="可用 60 秒段不足 3 个，跳过"))
            else:
                checks.append(_ck("速度-步频相关", round(p90 - p10, 2),
                                  "跨度 < %.1f m/s 不判" % CORR_MIN_RANGE,
                                  True, level="warn",
                                  note="稳态跑速度跨度太小，相关系数由噪声主导（跳过）"))


    ascent = _f(body.get("totalAscent"))
    need = total_dis >= ASCENT_MIN_M
    checks.append(_ck("累计上升", round(ascent, 1),
                      "> 0（里程 ≥ 1 km）",
                      (ascent > 0) if need else True, level="warn",
                      note="海拔曲线被压平成 0 时，详情页的山形图是空的"))


    if pol:
        try:
            a = pol.get("speed_top")
            b = pol.get("speed_bottom")
            lo, hi = float(a), float(b)
            if lo > hi:
                lo, hi = hi, lo
            good = 0
            tot = 0
            for x in sp:
                d = _f(x.get("distance"))
                win_s = (int(_f(x.get("endTime")))
                         - int(_f(x.get("beginTime")))) / 1000.0
                if d <= 0.5 or win_s <= 0:
                    continue
                pace = 1000.0 / ((d / win_s) * 60.0)      
                tot += 1
                if lo <= pace <= hi:
                    good += 1
            if tot:
                r = good / float(tot)
                checks.append(_ck("配速在校园区间内", round(r, 3),
                                  ">= %.2f（%g~%g 分/公里）"
                                  % (PACE_PASS_RATIO, lo, hi),
                                  r >= PACE_PASS_RATIO, level="warn",
                                  note="单窗配速出区间太多，整条可能被判无效"))
        except (TypeError, ValueError):
            pass





    if pol:
        try:
            lo = float(pol.get("step_bottom") or 0)
            hi = float(pol.get("step_top") or 0)
            if lo > 0 and hi > 0:
                if lo > hi:
                    lo, hi = hi, lo
                bad = tot_w = 0
                for w in body.get("stepsPerTenSec") or []:
                    n = int(_f(w.get("stepsNum")))
                    win_s = (int(_f(w.get("endTime")))
                             - int(_f(w.get("beginTime")))) / 1000.0
                    if win_s <= 0:
                        continue
                    spm = n * 60.0 / win_s
                    tot_w += 1
                    if spm < lo - 1e-6 or spm > hi + 1e-6:
                        bad += 1
                if tot_w:
                    checks.append(_ck(
                        "步频在校园区间内", bad, "== 0（%g~%g 步/分）" % (lo, hi),
                        bad == 0, level="warn",
                        note="%d/%d 个窗越界；学校按窗判步频时这些窗算不达标"
                             % (bad, tot_w)))
        except (TypeError, ValueError):
            pass




    if pol:
        try:
            tmin = int(pol.get("min_run_time") or 0)
            smin = int(pol.get("min_steps") or 0)
            t = int(_f(body.get("totalTime")))
            s = int(_f(body.get("totalSteps")))
            if tmin > 0:
                checks.append(_ck("总时长满足下限", t, ">= %d s" % tmin,
                                  t >= tmin, level="fail",
                                  note="不足 minRunTime，服务端会判无效"))
            if smin > 0:
                checks.append(_ck("总步数满足下限", s, ">= %d 步" % smin,
                                  s >= smin, level="fail",
                                  note="不足 minSteps，服务端会判无效"))
        except (TypeError, ValueError):
            pass

    fails = [c for c in checks if not c["pass"] and c["level"] == "fail"]
    warns = [c for c in checks if not c["pass"] and c["level"] == "warn"]
    return {"checks": checks, "fails": fails, "warns": warns,
            "ok": not fails}


def summary(rep: dict) -> str:
    cs = (rep or {}).get("checks") or []
    bad = [c for c in cs if not c["pass"]]
    return "%d/%d 项通过" % (len(cs) - len(bad), len(cs))


def render(rep: dict, verbose: bool = False) -> str:
    lines = ["[自检] %s" % summary(rep)]
    cs = (rep or {}).get("checks") or []
    for c in cs:
        if c["pass"] and not verbose:
            continue
        mark = "✓" if c["pass"] else ("✗" if c["level"] == "fail" else "!")
        lines.append("  %s %-14s %-12s 允许 %s"
                     % (mark, c["name"], c["value"], c["limit"]))
        if not c["pass"] and c.get("note"):
            lines.append("      %s" % c["note"])
    return "\n".join(lines)
