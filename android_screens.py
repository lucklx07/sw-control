BUDGET = ("360x800", "720x1600")
FHD = ("360x800", "1080x2400")
FHD_TALL = ("360x804", "1080x2412")
QHD1200 = ("400x890", "1200x2670")
K1220 = ("407x904", "1220x2712")
K1264 = ("421x933", "1264x2800")
QHD = ("412x914", "1440x3200")
FOLD = ("832x741", "2496x2224")
FLIP = ("360x880", "1080x2640")





_RULES = [

    (r"Xiaomi .*MIX Fold|Xiaomi 18 Fold", FOLD),
    (r"Xiaomi .*MIX Flip", FLIP),
    (r"Xiaomi 13 Pro|Xiaomi 13 Ultra", QHD),
    (r"Xiaomi 13$", FHD),
    (r"Xiaomi 1[45] Pro|Xiaomi 1[45] Ultra|Xiaomi 15S Pro", QHD),
    (r"Xiaomi 1[45]$", QHD1200),
    (r"Xiaomi 17 Pro Max|Xiaomi 17 Ultra|Xiaomi 18 Pro Max", QHD),
    (r"Xiaomi 1[78]", K1220),
    (r"Xiaomi Civi 3", FHD),
    (r"Xiaomi Civi", K1220),
    (r"Redmi K60E|K60 至尊版|K70E|K70 至尊版|K80 至尊版", K1220),
    (r"REDMI K9|Redmi K9|K100", K1220),
    (r"Redmi K6|Redmi K7|REDMI K8", QHD),
    (r"Redmi Turbo|REDMI Turbo", K1220),
    (r"Redmi Note.*Pro|REDMI Note.*Pro", K1220),
    (r"Redmi Note \d+ ?[RRE]|REDMI Note \d+ ?[RRE]", FHD),
    (r"Redmi Note|REDMI Note", FHD),
    (r"Redmi 1[2-7].*(C|R)|REDMI 1[5-7]R", BUDGET),
    (r"REDMI (R70|M100)", BUDGET),

    (r"HUAWEI Mate X|HUAWEI Mate XT|HUAWEI Pura X", FOLD),
    (r"HUAWEI Pocket|HUAWEI nova Flip", FLIP),
    (r"HUAWEI Mate (60|70)$|HUAWEI Mate (60|70) Air", K1220),
    (r"HUAWEI Mate (60|70) (Pro|RS)|HUAWEI Mate (80|90)", K1264),
    (r"HUAWEI P60", K1220),
    (r"HUAWEI Pura (70|80|90)", K1264),
    (r"HUAWEI nova \d+ (Pro|Ultra)", K1220),
    (r"HUAWEI nova", FHD),
    (r"华为畅享", BUDGET),

    (r"荣耀 Magic V Flip", FLIP),
    (r"荣耀 Magic V|荣耀 V Purse", FOLD),
    (r"荣耀 Magic[5-9]", K1264),
    (r"荣耀 (90|100|200|300|400|500|600) (Pro|Ultra)", K1220),
    (r"荣耀 (90|100|200|300|400|500|600)", FHD),
    (r"荣耀 (GT|WIN|Robot)", K1220),
    (r"荣耀 X[5-8]0", FHD),
    (r"荣耀 (Play|畅玩)", BUDGET),
    (r"荣耀 Power", FHD),

    (r"OPPO Find N\d.*Flip", FLIP),
    (r"OPPO Find N", FOLD),
    (r"OPPO Find X\d.*Ultra", QHD),
    (r"OPPO Find X", K1264),
    (r"OPPO Reno", FHD_TALL),
    (r"OPPO K1[1-5].*(Turbo|Pro\+|Pro$)", K1264),
    (r"OPPO K1[1-5]", FHD_TALL),
    (r"OPPO A\d.*Pro", FHD),
    (r"OPPO A\d", BUDGET),

    (r"vivo X Fold", FOLD),
    (r"vivo X\d00 Ultra", QHD),
    (r"vivo X\d00", K1264),
    (r"vivo S\d0 Pro", K1220),
    (r"vivo S\d0", FHD),
    (r"vivo iQOO \d+ (Pro|Ultra)", QHD),
    (r"vivo iQOO 1[1-6]", QHD),
    (r"vivo iQOO 15T", K1264),
    (r"vivo iQOO Neo", K1264),
    (r"vivo iQOO Z\d+ Turbo", K1220),
    (r"vivo iQOO Z\d+", FHD),
    (r"vivo Y\d+.*(GT|Pro)", FHD),
    (r"vivo Y\d+", BUDGET),

    (r"一加 .*Open", FOLD),
    (r"一加 (11|12|13|15)", QHD),
    (r"一加 Ace", K1264),
    (r"一加 Turbo", K1220),
    (r"一加 Nord (CE \d+ Lite|N30 SE|N300)", BUDGET),
    (r"一加 Nord", FHD),

    (r"真我 GT \d+ Pro|真我 GT \d+ 240W|真我 GT Neo\d+ Pro|真我 GT8 Pro", K1264),
    (r"真我 GT Neo.*SE|真我 Neo\d.*SE|真我 Neo7x", K1220),
    (r"真我 GT|真我 Neo\d", K1264),
    (r"真我 \d+ Pro", K1220),
    (r"真我 \d+", FHD),
    (r"真我 V\d0", BUDGET),
]

_DEFAULT = FHD


def screen_for_model_ex(name, brand=""):
    import re
    text = str(name or "")
    for pat, val in _RULES:
        if re.search(pat, text, re.I):
            return val[0], val[1], True
    return _DEFAULT[0], _DEFAULT[1], False


def screen_for_model(name, brand=""):
    lp, pp, _ = screen_for_model_ex(name, brand)
    return lp, pp
