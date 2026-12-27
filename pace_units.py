from __future__ import annotations


MIN_KM_GUESS_MAX = 30.0

IMPLAUSIBLE_FAST = 180.0     


def _pos(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def as_min_per_km(v):
    f = _pos(v)
    return None if f is None else f * 60.0


def as_speed_ms(v):
    f = _pos(v)
    return None if f is None else 1000.0 / f


def bounds(lo, hi, unit="min_km"):
    a, b = _pos(lo), _pos(hi)
    if a is None or b is None:
        return (None, None)
    if unit == "m_s":
        return (1000.0 / max(a, b), 1000.0 / min(a, b))
    if a > MIN_KM_GUESS_MAX and b > MIN_KM_GUESS_MAX:
        return (min(a, b), max(a, b))          
    return (min(a, b) * 60.0, max(a, b) * 60.0)


def resolve(lo, hi):
    f, s = bounds(lo, hi, "min_km")
    if f is None:
        return (None, None, "unknown", "")
    if f < IMPLAUSIBLE_FAST:
        f2, s2 = bounds(lo, hi, "m_s")
        if f2 is not None:
            return (f2, s2, "m_s",
                    "配速区间按 m/s 解读：%s/%s 若当分/公里是 %s，比世界纪录还快，"
                    "不可能；按 m/s 读 = %s~%s。"
                    % (lo, hi, fmt_pace(f), fmt_pace(f2), fmt_pace(s2)))
    return (f, s, "min_km", "")


def fmt_pace(sec, dash="-"):
    try:
        s = float(sec)
    except (TypeError, ValueError):
        return dash
    if s <= 0:
        return dash
    m, r = divmod(int(round(s)), 60)
    return "%d'%02d\"" % (m, r)


def _selftest():
    ok = True

    def chk(name, cond):
        nonlocal ok
        ok = ok and bool(cond)
        print("  %s %s" % ("OK " if cond else "FAIL", name))


    f, s, unit, note = resolve(4.0, 10.0)
    chk("示例 4/10 → 240~600 分/公里", (round(f), round(s)) == (240, 600)
        and unit == "min_km" and note == "")


    f2, s2, unit2, note2 = resolve(2.17, 10.0)
    chk("2.17 → 按 m/s 读 100~461", (round(f2), round(s2)) == (100, 461)
        and unit2 == "m_s" and note2 != "")
    chk("7'46\" 落在 m/s 之外", s2 < 466 < 600)


    f3, s3, unit3, _ = resolve(240, 600)
    chk("240/600 已是秒 → 原样", (round(f3), round(s3)) == (240, 600))


    f4, s4, u4, n4 = resolve(2.0, 100.0)
    chk("2.0/100.0 → 10~500 s，按 m/s", (round(f4), round(s4)) == (10, 500)
        and u4 == "m_s" and n4)
    chk("该校区 9'00\" 必超出", s4 < 540)

    f5, s5 = bounds(4.0, 100.0)
    chk("4.0/100 → 240~6000（分/公里）", (round(f5), round(s5)) == (240, 6000))
    chk("4.0/100 不误判成 m/s", resolve(4.0, 100.0)[2] == "min_km")

    chk("fmt 四舍五入", fmt_pace(339.5) == "5'40\"" and fmt_pace(0) == "-")
    chk("坏值不炸", bounds(None, "x") == (None, None) and resolve("", 0)[2] == "unknown")
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())
