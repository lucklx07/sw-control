import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POOL = os.path.join(ROOT, "devices_pool.json")


@pytest.fixture(scope="module")
def pool():
    with open(POOL, encoding="utf-8") as f:
        return json.load(f)


def test_pool_size(pool):
    assert len(pool) == 513


def test_all_android(pool):
    bad = [(k, v.get("platform")) for k, v in pool.items()
           if (v.get("platform") or "") != "android"]
    assert not bad, "设备池只允许安卓：%s" % bad[:5]


def test_no_foldables(pool):
    pytest.importorskip("Crypto", reason="swcli 依赖 pycryptodome")
    import swcli
    bad = [k for k, v in pool.items()
           if swcli.is_foldable(k) or swcli.is_foldable(v.get("device_name"))]
    assert not bad, "设备池里还有折叠屏：%s" % bad


def test_screen_pairs_are_valid(pool):
    def dims(s):
        m = re.match(r"^(\d{3,4})x(\d{3,4})$", str(s or ""))
        return (int(m.group(1)), int(m.group(2))) if m else None

    bad = []
    for k, v in pool.items():
        lp, pp = dims(v.get("logic_pixel")), dims(v.get("physic_pixel"))
        if not lp or not pp:
            bad.append((k, "格式", v.get("logic_pixel"), v.get("physic_pixel")))
        elif lp == pp:
            bad.append((k, "dp==px", lp, pp))
        elif not (pp[0] >= lp[0] and pp[1] >= lp[1]):
            bad.append((k, "物理<逻辑", lp, pp))
    assert not bad, bad[:5]


def test_device_name_is_clean(pool):
    cjk = re.compile(r"[\u3400-\u9fff]")
    bad = []
    for k, v in pool.items():
        name = str(v.get("device_name") or "")
        if not name or cjk.search(name):
            bad.append((k, name))
        elif name.lower().startswith(
                ("xiaomi ", "redmi ", "honor ", "oppo ", "vivo ", "oneplus ", "realme ")):
            bad.append((k, "带品牌前缀: " + name))
    assert not bad, bad[:5]


def test_os_version_range(pool):
    bad = [(k, v.get("os_version")) for k, v in pool.items()
           if not str(v.get("os_version") or "").isdigit()
           or not (12 <= int(v["os_version"]) <= 17)]
    assert not bad, bad[:5]



def test_is_foldable_positive():
    pytest.importorskip("Crypto", reason="swcli 依赖 pycryptodome")
    import swcli
    for n in ("Xiaomi MIX Fold 4", "Xiaomi 18 Fold", "荣耀 Magic V2",
              "荣耀 Magic Vs3", "荣耀 V Purse", "OPPO Find N3",
              "OPPO Find N3 Flip", "vivo X Fold5", "一加 Open",
              "OnePlus Open", "moto razr 40"):
        assert swcli.is_foldable(n), n

    for c in ("CPH2551", "PKH110", "V2303A", "VER-AN10"):
        assert swcli.is_foldable(c), c


def test_is_foldable_negative():
    pytest.importorskip("Crypto", reason="swcli 依赖 pycryptodome")
    import swcli
    for n in ("Xiaomi 14", "Xiaomi 17 Pro Max", "REDMI K100 Pro Max",
              "荣耀 Magic5 Pro", "荣耀 Magic7", "OPPO Find X8 Ultra",
              "OPPO Find X9s Pro", "vivo X200 Pro", "一加 13", "realme GT8 Pro"):
        assert not swcli.is_foldable(n), n
    for c in ("23127PN0CC", "RMX3820", "V2309A", "PHB110"):
        assert not swcli.is_foldable(c), c


def test_custom_device_rejects_foldable():
    pytest.importorskip("Crypto", reason="swcli 依赖 pycryptodome")
    import swcli
    err = swcli.validate_custom_device("Xiaomi", "MIX Fold 4", "Android", "15")
    assert "折叠屏" in err
