PASS_THRESHOLD = 65


def base_score(w3: int) -> int:
    if w3 < 3:
        return 0
    if w3 < 5:
        return 5
    if w3 < 8:
        return 15
    if w3 < 15:
        return 25
    return 30


def point_type_score(w2: int) -> int:
    if w2 == 1:
        return 30
    if w2 == 2:
        return 20
    return 15


def distance_score(s1: float) -> int:
    if s1 < 10.0:
        return 30
    if s1 < 50.0:
        return 20
    if s1 < 100.0:
        return 10
    return 0


def speed_score(s0: float) -> int:
    return 10 if s0 > 0.0 else 0


def total_score(w2: int, s0: float, s1: float, w3: int) -> int:
    return (base_score(w3) + point_type_score(w2)
            + distance_score(s1) + speed_score(s0))


def isValidPoint(w2: int, s0: float, s1: float, w3: int,
                 w4: int = 1, w5: int = 0) -> bool:
    if (w4 & 0xFF) == 0:
        return False
    if (w5 & 0xFF) != 0:
        return False
    return total_score(w2, s0, s1, w3) > PASS_THRESHOLD


if __name__ == "__main__":

    print("isValidPoint 评分表 (libswsport.so@0x10e84 精确复现)")
    print("=" * 66)
    print(f"{'w3':>4} {'w8':>4} | {'s1区间':>12} {'w10':>4} | {'w2':>3} {'w9':>3}")
    print("-" * 66)
    for w3, w8 in [(0, 0), (3, 5), (5, 15), (8, 25), (15, 30), (30, 30)]:
        for s1r, w10 in [("<10", 30), ("<50", 20), ("<100", 10), (">=100", 0)]:
            for w2, w9 in [(1, 30), (2, 20), (0, 15)]:
                print(f"{w3:>4} {w8:>4} | {s1r:>12} {w10:>4} | {w2:>3} {w9:>3}")
    print()
    print("典型组合验证 (生成器用 w2=1, w3=20, s0>0):")
    for s1 in [0.5, 5, 9.9, 10, 30, 49.9, 50, 99.9, 100, 500, 5000]:
        sc = total_score(1, 3.0, s1, 20)
        print(f"  s1={s1:<7} 总分={sc:<4} -> {'通过' if sc > 65 else '失败'}")
