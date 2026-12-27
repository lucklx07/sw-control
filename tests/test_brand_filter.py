import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   

pytest.importorskip("PySide6", reason="设备筛选是 Qt 控件")

from PySide6.QtWidgets import QApplication, QComboBox  

import gui_qt  


def _app():
    return QApplication.instance() or QApplication([])


def _texts(pf):
    return [pf.itemText(i) for i in range(pf.count())]



def test_junk_brand_falls_back():
    cases = [
        {"brand": "0", "device_name": "RMX3820"},
        {"brand": "unknown", "device_name": "RMX3820"},
        {"brand": "other", "device_name": "RMX3820", "model": "RMX3820"},
        {"brand": "", "device_name": "RMX3820"},
        {"brand": None, "device_name": "RMX3820"},
    ]
    for d in cases:

        assert gui_qt._brand_key("设备", d) == ""


def test_junk_brand_still_detects_real_brand_from_model():

    assert gui_qt._brand_key("x", {"brand": "0",
                                   "device_name": "23127PN0CC"}) == ""  
    assert gui_qt._brand_key("Xiaomi 14", {"brand": "0"}) == "xiaomi"



def test_brand_filter_never_shows_zero():
    _app()
    pf = QComboBox()
    devs = {
        "A": {"brand": "Xiaomi", "device_name": "23127PN0CC"},
        "B": {"brand": "0", "device_name": "RMX3820"},
    }
    gui_qt._fill_brand_filter(pf, devs)
    texts = _texts(pf)
    assert texts[0].startswith("全部品牌")
    assert all("（0 台）" not in t for t in texts), texts
    assert "小米 Xiaomi（1 台）" in texts


def test_brand_filter_on_real_pool():
    import swcli
    _app()
    pf = QComboBox()
    gui_qt._fill_brand_filter(pf, swcli.load_devices())
    texts = _texts(pf)
    assert texts[0] == "全部品牌（%d 台）" % len(swcli.load_devices())
    assert all("（0 台）" not in t for t in texts), texts
    assert all("未标注品牌" not in t for t in texts), texts
