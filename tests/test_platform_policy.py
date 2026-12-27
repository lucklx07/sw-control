import json
import types

import pytest

pytest.importorskip("Crypto", reason="swclient 依赖 pycryptodome")

import swclient as sw  
import swcli  



def test_android_identity_can_submit():
    ident = sw.Identity(platform="android", device_name="23127PN0CC",
                        os_version="14")
    assert sw.submit_platform(ident) == "android"
    assert sw.submit_block_reason(ident) == ""


def test_ios_identity_is_blocked():
    ident = sw.Identity(platform="ios", device_name="iPhone 15 Pro",
                        os_version="18.1")
    msg = sw.submit_block_reason(ident)
    assert msg
    assert "iOS" in msg and "停用" in msg

    assert "抓包" in msg


def test_unknown_platform_defaults_to_android():
    assert sw.submit_block_reason({}) == ""
    assert sw.submit_block_reason({"platform": ""}) == ""
    assert sw.submit_block_reason({"platform": "ANDROID"}) == ""


def test_client_call_blocks_save_record_for_ios(monkeypatch):
    monkeypatch.setattr(swcli, "load_identity",
                        lambda: sw.Identity(platform="ios",
                                            device_name="iPhone 15 Pro",
                                            os_version="18.1"))
    monkeypatch.setattr(swcli, "load_session",
                        lambda: {"uid": 900002, "token": "x"})
    c = swcli.Client()
    status, biz, err, raw = c.call(
        "POST", "/api/v70260/runnings/save/record", "{}", verbose=False)
    assert status == 0 and biz is None
    assert "停用" in err


def test_login_header_never_ios_for_android(monkeypatch):
    import auto_login as al
    monkeypatch.setenv("SW_LOGIN_HEADER", "ios")
    assert al.login_header_mode(sw.Identity(platform="android")) == "android"



def test_custom_device_rejects_ios():
    err = swcli.validate_custom_device("Apple", "iPhone 15 Pro", "iOS", "18.1")
    assert err == sw.IOS_DISABLED_MSG
    assert "停用" in err


def test_custom_device_rejects_ios_even_without_version():
    assert swcli.validate_custom_device("Apple", "iPhone 17 Pro Max") == \
        sw.IOS_DISABLED_MSG


def test_custom_device_android_still_passes():
    assert swcli.validate_custom_device("Xiaomi", "23127PN0CC", "Android", "14") == ""


def test_build_custom_device_raises_for_ios():
    with pytest.raises(ValueError) as ei:
        swcli.build_custom_device("Apple", "iPhone 15 Pro", "iOS", "18.1")
    assert "停用" in str(ei.value)


def test_build_custom_device_android_unchanged():
    d = swcli.build_custom_device("Xiaomi", "23127PN0CC", "Android", "14")
    assert d["platform"] == "android"
    assert d["device_name"] == "23127PN0CC"      

    assert d["logic_pixel"] != d["physic_pixel"]



def test_import_json_skips_ios(monkeypatch, tmp_path):
    payload = [
        {"name": "我的iPhone", "device_id": "A" * 32,
         "device_name": "iPhone 15 Pro", "platform": "ios", "os_version": "18.1"},
        {"name": "我的小米", "device_id": "B" * 32,
         "device_name": "23127PN0CC", "platform": "android", "os_version": "14"},
    ]
    f = tmp_path / "devices.json"
    f.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    saved = {}
    monkeypatch.setattr(swcli, "save_devices", lambda d: saved.update(d))
    monkeypatch.setattr(swcli, "load_identity",
                        lambda: sw.Identity(platform="android", os_version="14"))

    devs = {}
    args = types.SimpleNamespace(json_file=str(f), prefix="", force=False)
    assert swcli._import_devices_json(args, devs) == 0
    assert set(saved) == {"我的小米"}          
    assert saved["我的小米"]["platform"] == "android"


def test_import_json_numeric_platform_is_android(monkeypatch, tmp_path):
    payload = [{"name": "模板1", "device_id": "C" * 32,
                "device_name": "23127PN0CC", "platform": 1, "os_version": "14"}]
    f = tmp_path / "d.json"
    f.write_text(json.dumps(payload), encoding="utf-8")

    saved = {}
    monkeypatch.setattr(swcli, "save_devices", lambda d: saved.update(d))
    monkeypatch.setattr(swcli, "load_identity",
                        lambda: sw.Identity(platform="android", os_version="14"))
    devs = {}
    swcli._import_devices_json(types.SimpleNamespace(
        json_file=str(f), prefix="", force=False), devs)
    assert saved["模板1"]["platform"] == "android"



def test_android_header_is_still_capture_aligned():
    ident = sw.Identity(platform="android", device_name="23127PN0CC",
                        os_version="14")
    plain, extra = sw.build_android_header(ident, 0, "")
    m = json.loads(plain)
    assert m["osType"] == "0"                    
    assert m["cpuModel"] == "arm64-v8a"
    assert extra["User-Agent"] == "okhttp/4.12.0"  
    assert len(m["androidId"]) == 16             
    assert m["androidId"] == m["androidId"].lower()
