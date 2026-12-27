import argparse
import json
import os
import random
import re
import sys
import tempfile
import time
import uuid

import paths
import swarea
import swclient as sw


HERE = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = paths.data_dir()
IDENTITY_FILE = os.path.join(_DATA_DIR, "identity.json")
DEVICES_FILE = os.path.join(_DATA_DIR, "devices.json")


DEVICES_POOL_FILE = os.path.join(paths.res_dir(), "devices_pool.json")
SESSION_FILE = os.path.join(_DATA_DIR, "session.json")
ACTIVE_FILE = os.path.join(_DATA_DIR, "active_device.txt")
BIND_FILE = os.path.join(_DATA_DIR, "device_bind.json")




















POLICY_OPERATE_TYPE = 1




def load_binds() -> dict:
    if os.path.exists(BIND_FILE):
        try:
            d = json.load(open(BIND_FILE, encoding="utf-8"))
            if isinstance(d, dict):      
                return d
        except Exception:
            pass
    return {}


def save_binds(b: dict):
    json.dump(b, open(BIND_FILE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def get_bind_alias(username: str) -> str:
    if not username:
        return ""
    return str(load_binds().get(str(username), {}).get("alias", "") or "")






POOL_SKIP_KEYS = {"默认"}


def load_devices() -> dict:
    d = {}
    if os.path.exists(DEVICES_FILE):
        try:
            d = json.load(open(DEVICES_FILE, encoding="utf-8"))
            if not isinstance(d, dict):  
                d = {}
        except Exception:
            d = {}
    if os.path.exists(DEVICES_POOL_FILE):
        try:
            pool = json.load(open(DEVICES_POOL_FILE, encoding="utf-8"))
            if not isinstance(pool, dict):
                pool = {}
        except Exception:
            pool = {}
        added = 0
        dropped = 0
        if pool:








            try:
                bound = {v.get("alias") for v in load_binds().values()
                         if isinstance(v, dict)}
            except Exception:
                bound = set()
            for k in list(d.keys()):
                if (isinstance(d.get(k), dict) and d[k].get("_pool")
                        and k not in pool and k not in bound):
                    del d[k]
                    dropped += 1
        for k, v in pool.items():




            if k in POOL_SKIP_KEYS:
                continue
            if k not in d:
                d[k] = v
                added += 1






        synced = 0
        for k, v in pool.items():
            cur = d.get(k)
            if not isinstance(cur, dict) or not cur.get("_pool"):
                continue
            nb = v.get("brand")
            if nb and cur.get("brand") != nb:
                cur["brand"] = nb
                synced += 1
        if added or dropped or synced:  
            try:
                save_devices(d)
            except Exception:
                pass






    fixed = _lock_device_ids(d)
    fixed += _lock_install_times(d)
    fixed += _lock_device_profiles(d)
    if fixed:
        try:
            save_devices(d)
        except Exception:
            pass
    return d


def _lock_device_profiles(d: dict) -> int:
    fixed = 0
    for v in d.values():
        if not isinstance(v, dict):
            continue
        if all(v.get(k) for k in ("cpu_model", "logic_pixel",
                                  "physic_pixel", "ua")):
            continue
        try:
            ident = sw.Identity.from_dict(v)
            pf = sw.device_profile(ident)
        except Exception:
            continue
        for k in ("cpu_model", "logic_pixel", "physic_pixel", "ua"):
            if not v.get(k):
                v[k] = pf[k]
        fixed += 1
    return fixed


def _lock_device_ids(d: dict) -> int:
    fixed = 0
    for v in d.values():
        if not isinstance(v, dict):
            continue
        if str(v.get("device_id") or "").strip():
            continue
        try:
            plat = str(v.get("platform") or "android").lower()
            v["device_id"] = (str(uuid.uuid4()).upper() if plat == "ios"
                              else uuid.uuid4().hex)
        except Exception:
            continue
        fixed += 1
    return fixed


def _lock_install_times(d: dict) -> int:
    fixed = 0
    for v in d.values():
        if not isinstance(v, dict):
            continue
        try:
            iv = int(v.get("app_install_time") or 0)
        except Exception:
            iv = 0
        if iv > 0:
            continue
        try:
            plat = str(v.get("platform") or "android").lower()
            days = random.randint(120, 420) if plat != "ios" else random.randint(30, 180)
            v["app_install_time"] = (sw.now_ms() - days * 86_400_000
                                     - random.randint(0, 86_400_000))
        except Exception:
            continue
        fixed += 1
    return fixed


def save_devices(d: dict):
    json.dump(d, open(DEVICES_FILE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def get_active_name() -> str:
    if os.path.exists(ACTIVE_FILE):
        return open(ACTIVE_FILE, encoding="utf-8").read().strip()
    return ""


def set_active_name(name: str):
    open(ACTIVE_FILE, "w", encoding="utf-8").write(name)


def seed_devices_from_identity():
    devs = load_devices()
    if "默认" in devs:
        try:
            bound = {v.get("alias") for v in load_binds().values()
                     if isinstance(v, dict)}
        except Exception:
            bound = set()
        if "默认" not in bound:
            devs.pop("默认", None)
            save_devices(devs)
            if get_active_name() == "默认":


                set_active_name("")
    return devs










_DEV_KEY_ALIASES = {
    "device_id": ["device_id", "deviceid", "device_id_str", "id", "uuid",
                  "device_id_encoded", "rawDeviceId"],
    "device_name": ["device_name", "devicename", "deviceModel", "devicemodel",
                    "model", "phone_model", "phonemodel", "device"],
    "os_version": ["os_version", "osversion", "osVersion", "os", "android",
                   "android_version", "os_ver"],
    "app_install_time": ["app_install_time", "appinstalltime", "installTime",
                         "installtime", "install_time", "appInstallTime",
                         "first_install_time"],
    "city": ["city", "location", "area", "region", "address"],
    "platform": ["platform", "os_type", "ostype", "system"],
}


def _pick_dev(v: dict, field: str, default=None):
    if not isinstance(v, dict):
        return default
    for k in _DEV_KEY_ALIASES.get(field, [field]):
        for kk in list(v.keys()):
            if kk.lower() == k.lower():
                val = v[kk]

                while isinstance(val, dict) and val:
                    first = next(iter(val.values()))
                    if isinstance(first, (dict, list)):
                        val = first
                    else:
                        break
                if val not in (None, "", {}):
                    return val
    return default


def _import_devices_json(args, devs: dict) -> int:
    path = getattr(args, "json_file", None) or (args.name if args.name else "")
    if not path or not os.path.exists(path):
        print("[ERR] 找不到 JSON 文件: %s" % path)
        print("      用法: python swcli.py devices import-json <file.json> [--prefix 张三-] [--force]")
        return 2
    try:
        obj = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print("[ERR] JSON 解析失败: %s" % e)
        return 2


    entries = []  
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                nm = _pick_dev(v, "device_name") or k
                entries.append((k, v))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if not isinstance(v, dict):
                continue
            nm = (v.get("name") or v.get("alias") or v.get("deviceName")
                  or v.get("device_name") or "档案%d" % (i + 1))
            entries.append((str(nm), v))
    else:
        print("[ERR] 不支持的 JSON 结构（应为 dict 或 list）")
        return 2

    if not entries:
        print("[!] 没有可导入的设备档案")
        return 1

    base = getattr(args, "prefix", "") or ""
    cur = load_identity()
    imported = skipped = 0
    for raw_name, v in entries:
        name = base + str(raw_name)
        if name in devs and not args.force:
            print("  [skip] %s（已存在，--force 覆盖）" % name)
            skipped += 1
            continue

        device_id = _pick_dev(v, "device_id")
        if not device_id:

            print("  [skip] %s（缺 device_id，无法导入）" % name)
            skipped += 1
            continue
        platform = str(_pick_dev(v, "platform") or cur.platform).strip().lower()

        if is_foldable(str(_pick_dev(v, "device_name") or name)):
            print("  [skip] %s（折叠屏已剔除：展开内屏指纹不合理）" % name)
            skipped += 1
            continue



        if platform in ("ios", "apple", "iphone", "ipad"):
            print("  [skip] %s（iOS 指纹已停用：无真机抓包背书）" % name)
            skipped += 1
            continue
        platform = "android"
        nd = {
            "device_id": str(device_id),
            "device_name": str(_pick_dev(v, "device_name") or cur.device_name),
            "os_version": str(_pick_dev(v, "os_version") or cur.os_version),
            "app_install_time": _pick_dev(v, "app_install_time")
                                or cur.app_install_time,
            "city": str(_pick_dev(v, "city") or cur.city),
            "platform": platform,
        }
        if isinstance(nd["app_install_time"], str):
            try:
                nd["app_install_time"] = int(nd["app_install_time"])
            except ValueError:
                nd["app_install_time"] = cur.app_install_time
        nd["_note"] = "disguise/guise 导入"
        devs[name] = nd
        imported += 1
        print("  [OK] %s  device_id=%s %s platform=%s"
              % (name, nd["device_id"][:24],
                 nd["device_name"], nd["platform"]))
    save_devices(devs)
    print("-" * 56)
    print("导入完成：新增 %d，跳过 %d，档案总数 %d"
          % (imported, skipped, len(devs)))
    print("切换: python swcli.py devices use <别名>")
    return 0 if imported or not skipped else 1





def _guise_brand_os(brand: str, name: str) -> str:
    b = (brand or "").lower()
    if b == "apple":
        return "18.0"
    if any(k in (name or "").lower() for k in ("iphone", "ipad")):
        return "18.0"

    return "14"


def _import_guise(args, devs: dict) -> int:
    path = getattr(args, "json_file", None) or (args.name if args.name else "")
    if not path or not os.path.exists(path):
        print("[ERR] 找不到文件: %s" % path)
        print("      用法: python swcli.py devices import-guise <Guise-Template.json.txt> [--force]")
        return 2
    try:
        arr = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print("[ERR] 解析失败: %s" % e)
        return 2
    if isinstance(arr, dict):
        arr = arr.get("data") or arr.get("list") or []
    if not isinstance(arr, list):
        print("[ERR] Guise 模板应为数组")
        return 2

    imported = skipped = 0
    for it in arr:
        if not isinstance(it, dict):
            continue
        gid = str(it.get("id") or "").strip()
        name = str(it.get("name") or "").strip()
        if not gid:
            skipped += 1
            continue

        cfg = {}
        c = it.get("configuration")
        if isinstance(c, dict):
            cfg = c
        elif isinstance(c, str) and c:
            try:
                cfg = json.loads(c)
            except Exception:
                cfg = {}
        brand = str(cfg.get("brand") or "unknown")
        model = str(cfg.get("model") or name)


        dev_name = model

        if is_foldable(dev_name, name, model):
            print("  [skip] %-14s 折叠屏不导入（展开内屏指纹不合理）" % name)
            skipped += 1
            continue
        platform = "ios" if brand.lower() == "apple" else "android"
        if platform == "ios":





            print("  [skip] %-14s Apple 模板不导入（iOS 指纹已停用，"
                  "无真机抓包背书）" % name)
            skipped += 1
            continue
        osv = _guise_brand_os(brand, name)

        alias = "guise-" + name
        if alias in devs and not args.force:
            print("  [skip] %s（已存在，--force 覆盖）" % alias)
            skipped += 1
            continue

        devs[alias] = {
            "device_id": "",          
            "device_name": dev_name,
            "os_version": osv,
            "app_install_time": 0,
            "city": "",
            "platform": platform,
            "brand": brand,
            "model": model,
            "system": "Android",
            "version": osv,
            "_note": "guise 模板导入（ID 本机生成）",
            "_pool": True,
        }
        imported += 1
        print("  [OK] %-14s %-22s %s  os=%s"
              % (alias, dev_name, platform, osv))

    save_devices(devs)
    print("-" * 56)
    print("Guise 模板导入完成：新增 %d，跳过 %d，设备池 %d 台"
          % (imported, skipped, len(devs)))
    print("绑定: 图形界面首次登录会让你选设备；命令行用 "
          "devices bind <账号> / devices rebind <账号> <别名>")
    return 0 if imported or not skipped else 1





def ensure_account_device(username: str):
    username = str(username or "").strip()
    if not username:
        return load_identity()
    devs = load_devices()
    binds = load_binds()


    if username in binds:
        alias = binds[username].get("alias")
        if alias in devs:
            if get_active_name() != alias:
                set_active_name(alias)
                save_identity(sw.Identity.from_dict(devs[alias]))
            return sw.Identity.from_dict(devs[alias])


    used = {b.get("alias") for b in binds.values() if b.get("alias")}
    alias = ""
    pref = get_preferred_device()
    if pref and pref in devs and pref not in used:
        alias = pref
        set_preferred_device("")        
        print("  [绑定] 使用指定的首选设备 %s" % alias)
    elif pref and pref not in devs:
        set_preferred_device("")        
    if not alias:

        pool = [k for k, d in devs.items()
                if d.get("_pool") and k not in used]
        if not pool:
            pool = [k for k, d in devs.items()
                    if k not in used and not d.get("_pool")]
        if not pool:
            pool = [k for k in devs if k not in used]
        if not pool:
            print("[warn] 设备库为空，无法为账号绑定；请先 devices import-guise")
            return load_identity()
        alias = random.choice(pool)
    nd = dict(devs[alias])


    if not nd.get("app_install_time"):
        nd["app_install_time"] = int(time.time() * 1000)
        devs[alias] = nd
        save_devices(devs)

    binds[username] = {"alias": alias, "bind_time": int(time.time() * 1000),
                       "uid": 0}
    save_binds(binds)
    set_active_name(alias)
    save_identity(sw.Identity.from_dict(nd))

    print("  [绑定] 账号 %s → 设备 %s（%s，platform=%s）"
          % (username, alias, nd.get("device_name"), nd.get("platform")))
    return sw.Identity.from_dict(nd)






















DEVICE_PREF_FILE = os.path.join(_DATA_DIR, "device_prefer.json")


def device_platform_of(system: str) -> str:
    s = str(system or "").strip().lower()
    if "ios" in s or "iphone" in s or "ipad" in s:
        return "ios"
    return "android"


def requested_platform(brand, model, system="") -> str:
    if device_platform_of(system) == "ios":
        return "ios"
    blob = ("%s %s" % (brand or "", model or "")).strip().lower()
    if str(brand or "").strip().lower() == "apple" \
            or "iphone" in blob or "ipad" in blob:
        return "ios"
    return "android"


def compose_device_name(brand: str, model: str) -> str:
    b = str(brand or "").strip()
    m = str(model or "").strip()
    if not m:
        return b
    if b and m.lower().startswith(b.lower()):
        rest = m[len(b):].lstrip()
        if rest:
            return rest
    return m








_VER_RE = re.compile(r"^(\d{1,2})(?:\.(\d{1,2})){0,2}$")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")

_IPHONE_MIN_IOS = {18: 26, 17: 26, 16: 18, 15: 17, 14: 16, 13: 15, 12: 14, 11: 13}









FOLDABLE_RE = re.compile(
    r"fold|flip|magic\s*vs?\d|find\s*n\d|v\s*purse|razr"
    r"|(?:一加|oneplus)\s*open", re.I)




FOLDABLE_CODES = frozenset(c.lower() for c in (
    "2608BPX34C", "2308CPXD0C", "24072PX77C",           
    "2405CPX3DC", "2505APX7BC",                          
    "VER-AN10", "VER-AN00", "FCP-AN10", "FLC-AN00",      
    "MBH-AN10", "PNM-AN10", "VCA-AN00",                  
    "LRA-AN00", "CLE-AN00",                              
    "PGU110", "PHN110", "PKH110", "PLP110",              
    "PGT110", "PHT110",                                  
    "V2303A", "V2337A", "V2436A", "V2545A",              
    "CPH2551",                                           
))


def is_foldable(*names) -> bool:
    for n in names:
        s = str(n or "").strip().lower()
        if s and (s in FOLDABLE_CODES or FOLDABLE_RE.search(s)):
            return True
    return False

_MODEL_INDEX = {"stamp": None, "by_code": {}, "by_name": {}}


def _device_catalog() -> dict:
    try:
        stamp = os.path.getmtime(DEVICES_POOL_FILE)
    except OSError:
        return _MODEL_INDEX
    if _MODEL_INDEX.get("stamp") == stamp:
        return _MODEL_INDEX
    by_code, by_name = {}, {}
    try:
        with open(DEVICES_POOL_FILE, encoding="utf-8") as f:
            pool = json.load(f)
    except Exception:
        pool = {}
    for alias, v in (pool or {}).items():
        if not isinstance(v, dict):
            continue
        code = str(v.get("device_name") or v.get("model") or "").strip()
        if not code:
            continue
        marketing = str(alias if not str(alias).startswith("guise-") else code).strip()
        rec = {"code": code,
               "alias": alias,
               "marketing": marketing,
               "brand": str(v.get("brand") or "").strip(),
               "version": str(v.get("version") or v.get("os_version") or "").strip(),
               "platform": str(v.get("platform") or "android")}
        by_code.setdefault(code.upper(), rec)
        by_name.setdefault(marketing.lower(), rec)
        by_name.setdefault(code.lower(), rec)
    _MODEL_INDEX.update({"stamp": stamp, "by_code": by_code, "by_name": by_name})
    return _MODEL_INDEX


def lookup_device_catalog(text: str):
    t = str(text or "").strip()
    if not t:
        return None
    cat = _device_catalog()
    return cat["by_code"].get(t.upper()) or cat["by_name"].get(t.lower())


def _iphone_generation(model: str) -> int:
    m = re.search(r"iphone\s*(\d{1,2})", str(model or ""), re.I)
    return int(m.group(1)) if m else 0


def validate_custom_device(brand, model, system="", version="") -> str:
    brand = str(brand or "").strip()
    model = str(model or "").strip()
    plat = requested_platform(brand, model, system)





    if plat == "ios":
        return sw.IOS_DISABLED_MSG
    if not brand:
        return "品牌要填（只用于归类和匹配，不会进 deviceName）"
    if not model:
        return "型号代码要填"
    if len(model) > 40:
        return "型号太长 —— 这里要填真机 Build.MODEL，一般不超过 20 个字符"
    if _CJK_RE.search(model):
        return ("型号代码里不能有中文。这里填真机 Build.MODEL（如 23127PN0CC）；"
                "「Xiaomi 14」这类营销名请填在营销名一栏")
    if is_foldable(model, brand):
        return ("折叠屏已从设备池剔除，不能再建：各代内屏尺寸并不相同（池里 25 台"
                "共用一组 2496x2224），而且真机跑步时手机是折叠状态，报“展开内屏”"
                "的分辨率本身就不合理。请选直板机。")
    ver = str(version or "").strip()
    if ver:
        m = _VER_RE.match(ver)
        if not m:
            return "系统版本格式不对，填数字（如 14 / 15 / 26.6.1）"
        major = int(m.group(1))
        if plat == "ios":
            if major < 12:
                return "iOS 版本太低（保留在 iOS %s 的机器已不在支持范围）" % ver
            gen = _iphone_generation(model)
            floor = _IPHONE_MIN_IOS.get(gen)
            if floor and major < floor:
                return ("iPhone %d 出厂就是 iOS %d，报 %s 是不可能组合"
                        % (gen, floor, ver))
        else:
            if not re.match(r"^\d{1,2}(\.\d{1,2})?$", ver):
                return "安卓版本只填主版本号（如 14 / 15），不要带三段式小版本"
            if not (8 <= major <= 20):
                return "安卓版本超出合理范围（8 ~ 20）"
    if plat == "ios":
        low = model.lower()
        if low.startswith("apple "):
            low = low[6:].strip()

        if not low.startswith("iphone"):
            return "iOS 设备只支持 iPhone 型号（iPad 没有参数表，不支持）"
    return ""


def screen_preview(text: str):
    try:
        import android_screens as _as
        return _as.screen_for_model_ex(text)
    except Exception:
        return sw._ANDROID_SCREEN_DEFAULT[0], sw._ANDROID_SCREEN_DEFAULT[1], False


def build_custom_device(brand, model, system="", version="", marketing="") -> dict:
    plat = requested_platform(brand, model, system)
    if plat == "ios":                       
        raise ValueError(sw.IOS_DISABLED_MSG)
    brand = str(brand or "").strip()
    raw = str(model or "").strip()
    marketing = str(marketing or "").strip()
    version = str(version or "").strip()

    hit = lookup_device_catalog(raw)
    via_brand = False
    if not hit and brand and raw:

        hit = lookup_device_catalog("%s %s" % (brand, raw))
        via_brand = bool(hit)
    if hit and hit.get("platform") == plat:
        if not via_brand and raw.upper() == str(hit.get("code")).upper():
            marketing = marketing or hit.get("marketing") or ""
        else:                                  
            marketing = marketing or (("%s %s" % (brand, raw)).strip()
                                      if via_brand else raw)
            raw = hit.get("code") or raw

        brand = hit.get("brand") or brand
        version = version or hit.get("version") or ""

    name = compose_device_name(brand, raw)
    osv = version or ("26.6.1" if plat == "ios" else "14")
    ident = sw.Identity(device_name=name, os_version=osv, platform=plat)
    if plat == "ios":
        ident.device_id = str(uuid.uuid4()).upper()



    if plat == "android":
        src = marketing or name
        cands = []
        for c in (marketing, name, ("%s %s" % (brand, marketing or name)).strip()):
            c = str(c or "").strip()
            if c and c not in cands:
                cands.append(c)
        lp = pp = ""
        matched = False
        for c in cands:
            _lp, _pp, ok = screen_preview(c)
            if ok:
                src, lp, pp, matched = c, _lp, _pp, True
                break
        if not matched:
            lp, pp, _ = screen_preview(src)
    else:
        src = name
        matched = True
        lp, pp = sw.screen_for(name, "ios")

    ident.logic_pixel, ident.physic_pixel = lp, pp
    ident.cpu_model = sw.cpu_model_for(plat)
    prof = sw.device_profile(ident)
    d = ident.to_dict()
    d.update({"device_name": name, "os_version": osv, "platform": plat,
              "brand": brand, "model": name,
              "system": "iOS" if plat == "ios" else "Android", "version": osv,
              "city": "", "_note": "自定义（手填机型）", "_custom": True,
              "_screen_from": src, "_screen_matched": bool(matched)})
    if marketing:
        d["marketing"] = marketing
    for k in ("cpu_model", "logic_pixel", "physic_pixel"):
        if prof.get(k):
            d[k] = prof[k]
    return d


def add_custom_device(brand, model, system="", version="", marketing=""):
    brand = str(brand or "").strip()
    model = str(model or "").strip()
    marketing = str(marketing or "").strip()
    hit = lookup_device_catalog(model)
    if not brand and hit:
        brand = str(hit.get("brand") or "")
    err = validate_custom_device(brand, model, system, version)
    if err:
        return None, err
    devs = load_devices()
    entry = build_custom_device(brand, model, system, version, marketing)
    name = entry["device_name"]
    osv = str(entry["os_version"])
    plat = entry["platform"]



    variants = {name}
    if entry.get("brand"):
        variants.add(("%s %s" % (entry["brand"], name)).strip())
    if entry.get("marketing"):
        variants.add(entry["marketing"])






    def _managed(v):
        return isinstance(v, dict) and (v.get("_pool") or v.get("_custom"))

    for k, v in devs.items():
        if (_managed(v) and v.get("device_name") in variants
                and (v.get("platform") or "") == plat
                and str(v.get("os_version") or "") == osv):
            return k, ""

    same = any(_managed(v) and v.get("device_name") in variants
               and (v.get("platform") or "") == plat for v in devs.values())

    label = entry.get("marketing") or name
    alias = ("自定义-%s %s%s" % (label, "iOS" if plat == "ios" else "Android", osv)
             if same else "自定义-%s" % label)
    base, i = alias, 2
    while alias in devs:
        alias = "%s %d" % (base, i)
        i += 1
    devs[alias] = entry
    save_devices(devs)
    return alias, ""


def remove_custom_device(alias: str):
    devs = load_devices()
    d = devs.get(alias)
    if not isinstance(d, dict):
        return False, "没有这台设备"
    if not d.get("_custom"):
        return False, "只有“自定义”设备能删，池子里的模板请保留"
    if get_active_name() == alias:
        return False, "这台正在使用中，先切到别的设备"
    for u, b in load_binds().items():
        if (b or {}).get("alias") == alias:
            return False, "已分配给账号 %s，不能删" % u
    devs.pop(alias, None)
    save_devices(devs)
    return True, ""


def set_preferred_device(alias: str):
    alias = str(alias or "").strip()
    if not alias:
        try:
            if os.path.exists(DEVICE_PREF_FILE):
                os.remove(DEVICE_PREF_FILE)
        except Exception:
            pass
        return
    try:
        json.dump({"alias": alias, "at": int(time.time() * 1000)},
                  open(DEVICE_PREF_FILE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    except Exception:
        pass


def get_preferred_device() -> str:
    try:
        d = json.load(open(DEVICE_PREF_FILE, encoding="utf-8"))
        return str((d or {}).get("alias") or "")
    except Exception:
        return ""


def device_usage() -> dict:
    out = {}
    for u, b in load_binds().items():
        a = (b or {}).get("alias")
        if a:
            out[a] = str(u)
    return out


def _clear_account_token(username: str, device_alias: str = ""):
    p = os.path.join(_DATA_DIR, "qt_accts.json")
    try:
        lst = json.load(open(p, encoding="utf-8"))
    except Exception:
        return
    if not isinstance(lst, list):
        return
    hit = False
    for it in lst:
        if isinstance(it, dict) and str(it.get("u")) == str(username):
            if it.get("token"):
                it["token"] = ""
                hit = True
            if device_alias:
                it["device"] = device_alias
                hit = True
    if hit:
        try:
            json.dump(lst, open(p, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
        except Exception:
            pass


def rebind_account_device(username: str, alias: str) -> dict:
    username = str(username or "").strip()
    alias = str(alias or "").strip()
    if not username or not alias:
        return {"ok": False, "msg": "账号和设备都要选"}
    devs = load_devices()
    if alias not in devs:
        return {"ok": False, "msg": "设备不存在：%s" % alias}
    binds = load_binds()
    for u, b in binds.items():
        if str(u) != username and (b or {}).get("alias") == alias:
            return {"ok": False, "msg": "这台设备已经分配给账号 %s 了" % u}
    cur = (binds.get(username) or {}).get("alias")
    if cur == alias:
        return {"ok": True, "msg": "本来就是这台，没有改动", "same": True,
                "alias": alias}

    logged_out = False
    logout_msg = ""
    try:
        sess = load_session() or {}
        if sess.get("token") and str(sess.get("username") or "") == username:





            res = server_logout(verbose=False) or {}
            logout_msg = str(res.get("msg") or "")
            logged_out = bool(res.get("server"))
            if not logged_out:


                return {"ok": False, "alias": cur or "", "logged_out": False,
                        "msg": "旧设备未在服务端登出，已中止换绑（请重新登录后再换设备）"
                               + ("：" + logout_msg if logout_msg else "")}
    except Exception as e:
        return {"ok": False, "alias": cur or "", "logged_out": False,
                "msg": "登出旧设备时异常，已中止换绑：%s" % str(e)[:120]}

    _clear_account_token(username, alias)
    old = dict(binds.get(username) or {})
    binds[username] = {"alias": alias,
                       "bind_time": int(time.time() * 1000),
                       "uid": int(old.get("uid") or 0)}
    save_binds(binds)


    try:
        cur_user = str((load_session() or {}).get("username") or "")
    except Exception:
        cur_user = ""
    if not cur_user or cur_user == username:
        set_active_name(alias)
        save_identity(sw.Identity.from_dict(devs[alias]))

    d = devs[alias]
    return {"ok": True, "alias": alias, "device_name": d.get("device_name"),
            "platform": d.get("platform"), "os_version": d.get("os_version"),
            "logged_out": logged_out, "prev": cur or "",
            "msg": "已换到 %s（%s）%s"
                   % (alias, d.get("device_name") or "",
                      "，旧设备已登出" if logged_out else "")}


def cmd_devices(args):
    devs = seed_devices_from_identity()
    act = get_active_name()

    if args.devices_cmd == "list" or args.devices_cmd is None:
        print("=" * 68)
        print("设备档案库（%d 个）  当前使用: %s" % (len(devs), act or "—"))
        print("=" * 68)
        if not devs:
            print("  （空）")
            return 0
        print("  %-4s %-14s %-34s %-18s %s"
              % ("标记", "别名", "device_id", "机型", "城市"))
        print("  " + "-" * 66)
        for name, d in devs.items():
            mark = "★" if name == act else " "
            print("  %-4s %-16s %-34s %-18s %s"
                  % (mark, name, d.get("device_id", "")[:34],
                     d.get("device_name", "")[:18], d.get("city", "")))
        print("  " + "-" * 66)
        print("  切换: python swcli.py devices use <别名>")
        return 0

    if args.devices_cmd == "use":
        name = args.name
        if name not in devs:
            print("[ERR] 无此设备: %s" % name)
            print("      现有: %s" % ", ".join(devs.keys()))
            return 2
        set_active_name(name)

        ident = sw.Identity.from_dict(devs[name])
        save_identity(ident)
        print("[OK] 已切换到设备 '%s'" % name)
        print("     device_id = %s" % ident.device_id)
        print("     机型      = %s  城市 = %s" % (ident.device_name, ident.city))
        print("[!] device_id 变更后，旧 session 可能失效；如遇 10121 请重新登录")
        return 0

    if args.devices_cmd == "import":

        name = args.name
        if name in devs and not args.force:
            print("[ERR] 别名已存在: %s（加 --force 覆盖）" % name)
            return 2
        ident = load_identity()
        nd = ident.to_dict()
        if args.note:
            nd["_note"] = args.note
        devs[name] = nd
        save_devices(devs)
        print("[OK] 已导入为 '%s': device_id=%s" % (name, ident.device_id))
        return 0

    if args.devices_cmd == "import-json":


        return _import_devices_json(args, devs)

    if args.devices_cmd == "import-guise":


        return _import_guise(args, devs)

    if args.devices_cmd == "bind":


        if args.name == "list" or not args.name:
            binds = load_binds()
            print("=" * 60)
            print("账号 → 设备 绑定（%d 个）" % len(binds))
            print("=" * 60)
            if not binds:
                print("  （空）登录后自动绑定")
            for u, b in binds.items():
                alias = b.get("alias", "")
                d = devs.get(alias, {})
                print("  %-13s -> %-12s %s  (%s)"
                      % (str(u)[:11] + "*" if len(str(u)) > 11 else str(u),
                         alias, d.get("device_name", ""),
                         b.get("bind_time", "")))
            print("  " + "-" * 56)
            print("  手动分配: python swcli.py devices bind <账号>")
            return 0

        if args.force:
            binds = load_binds()
            binds.pop(args.name, None)
            save_binds(binds)
        ident = ensure_account_device(args.name)
        print("[OK] 账号 %s → device_id=%s %s"
              % (args.name, ident.device_id[:24], ident.device_name))
        return 0

    if args.devices_cmd == "unbind":

        if not args.name:
            print("用法: python swcli.py devices unbind <账号>")
            return 2
        binds = load_binds()
        if args.name not in binds:
            print("[!] 该账号未绑定")
            return 0
        binds.pop(args.name)
        save_binds(binds)
        print("[OK] 已解绑 %s（下次登录会重新分配）" % args.name)
        return 0

    if args.devices_cmd == "add-custom":



        alias, err = add_custom_device(getattr(args, "brand", "") or "",
                                       getattr(args, "model", "") or "",
                                       getattr(args, "system", "") or "",
                                       getattr(args, "version", "") or "",
                                       getattr(args, "marketing", "") or "")
        if err:
            print("[ERR] " + err)
            return 2
        d = load_devices().get(alias, {})
        print("[OK] %s '%s'" % ("沿用已有设备" if d.get("_pool") else "自定义设备", alias))
        print("     机型 = %s | 平台 = %s | 系统 = %s"
              % (d.get("device_name"), d.get("platform"), d.get("os_version")))
        print("     分辨率 = %s / %s%s"
              % (d.get("logic_pixel"), d.get("physic_pixel"),
                 "" if (not d.get("_custom") or d.get("_screen_matched"))
                 else "（未命中机型规则，走默认档）"))
        print("     绑定给账号: devices bind <账号>  或  devices rebind <账号> %s" % alias)
        return 0

    if args.devices_cmd == "prefer":
        name = args.name or ""
        if name and name not in devs:
            print("[ERR] 无此设备: %s" % name)
            return 2
        set_preferred_device(name)
        print("[OK] 已设置下一次新账号的首选设备：%s" % (name or "（已取消）"))
        return 0

    if args.devices_cmd == "rebind":

        acc = args.name or ""
        target = getattr(args, "target", "") or ""
        if not target:
            print("用法: devices rebind <账号> <设备别名>")
            return 2
        res = rebind_account_device(acc, target)
        print(("[OK] " if res.get("ok") else "[ERR] ") + str(res.get("msg")))
        return 0 if res.get("ok") else 2

    if args.devices_cmd == "del":
        name = args.name
        if name not in devs:
            print("[ERR] 无此设备: %s" % name)
            return 2
        if name == act:
            print("[ERR] '%s' 正在使用中，先切到别的再删" % name)
            return 2
        devs.pop(name)
        save_devices(devs)
        print("[OK] 已删除 '%s'" % name)
        return 0

    print("用法: devices [list|use <别名>|import <别名>|del <别名>]")
    return 1





def load_identity() -> sw.Identity:

    try:
        sess = load_session()
        uname = sess.get("username", "")
        if uname:
            b_alias = get_bind_alias(uname)
            if b_alias:
                devs = load_devices()
                if b_alias in devs:
                    return sw.Identity.from_dict(devs[b_alias])
    except Exception:
        pass

    act = get_active_name()
    if act:
        devs = load_devices()
        if act in devs:
            try:
                return sw.Identity.from_dict(devs[act])
            except Exception:
                pass
    if os.path.exists(IDENTITY_FILE):
        try:
            d = json.load(open(IDENTITY_FILE, encoding="utf-8"))
            return sw.Identity.from_dict(d)
        except Exception:
            pass
    ident = sw.Identity()
    save_identity(ident)
    print("[identity] 首次生成设备身份并落盘: device_id=%s" % ident.device_id)
    return ident


def save_identity(ident: sw.Identity):
    json.dump(ident.to_dict(), open(IDENTITY_FILE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def load_session() -> dict:
    if os.path.exists(SESSION_FILE):
        try:
            d = json.load(open(SESSION_FILE, encoding="utf-8"))
            if isinstance(d, dict):      
                return d
        except Exception:
            pass
    return {}


def save_session(s: dict):
    d = os.path.dirname(SESSION_FILE) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".session-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(s, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp, SESSION_FILE)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise





class Client:
    def __init__(self):
        self.identity = load_identity()
        self.session = load_session()
        self.env = None  

    @property
    def uid(self) -> int:
        return int(self.session.get("uid", 0) or 0)

    @property
    def token(self) -> str:
        return self.session.get("token", "") or ""

    def _ensure_env(self):
        if self.env is None:
            self.env = sw.EnvelopeSession()
            print("[envelope] keyDataFour=%s pAesKey=%s"
                  % (self.env.key_data_four, self.env.paes_key.hex()))

    def call(self, method: str, path: str, body: str = "{}",
             host: str = sw.HOST, raw_body: bool = False, verbose: bool = True,
             extra_headers: dict = None, timeout: float = 25):
        import urllib.request
        import urllib.error

        self._ensure_env()




        if "/save/record" in path:
            _reason = sw.submit_block_reason(self.identity)
            if _reason:
                return 0, None, _reason, ""
        header_plain, extra = sw.build_header_for(
            self.identity, self.uid, self.token)
        h_env, h_meta = self.env.build_envelope(header_plain, "observed")
        b_env, b_meta = self.env.build_envelope(
            body, "insert", ts_ms=h_meta["ts"] + 1)



        _pf = sw.device_profile(self.identity)
        headers = sw.flatten_headers(header_plain, _pf.get("ua"))






        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "application/json")
        headers["headerSign"] = h_env
        for k, v in (extra or {}).items():          
            headers.setdefault(k, v)
        if extra_headers:
            headers.update(extra_headers)

        url = host + path
        data = b_env.encode("utf-8") if method.upper() != "GET" else None
        req = urllib.request.Request(url, data=data, method=method.upper(),
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, raw = r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read().decode("utf-8", "replace")
        except Exception as e:
            return 0, None, "网络错误: %s" % e, ""

        if verbose:
            print("[http] %s %s -> %d (%d 字节)" % (method.upper(), path, status, len(raw)))

        paes = sw.derive_paes_key(*b_meta["key_data"])
        biz, err = sw.decrypt_response(raw, paes)
        if raw_body and biz is None:
            pass
        return status, biz, err, raw





def cmd_whoami(args):
    c = Client()
    print("device_id        = %s" % c.identity.device_id)
    print("app_install_time = %d" % c.identity.app_install_time)
    print("device_name      = %s" % c.identity.device_name)
    print("os_version       = %s" % c.identity.os_version)
    print("city             = %s" % c.identity.city)
    print("档案别名         = %s" % (get_active_name() or "（未使用档案库）"))

    uname = c.session.get("username", "")
    if uname:
        b_alias = get_bind_alias(uname)
        print("账号绑定         = %s -> %s" % (uname, b_alias or "（未绑定）"))
    print("-" * 50)
    if c.uid and c.token:
        print("uid   = %d" % c.uid)
        print("token = %s" % c.token)
        print("name  = %s" % c.session.get("name", ""))
        print("unid  = %s" % c.session.get("unid", ""))
        print("状态  : 已登录")
    else:
        print("状态  : 未登录（请先执行 login，或手动写入 session.json）")
    return 0


def server_logout(verbose: bool = True) -> dict:
    c = Client()
    sess = c.session
    logged = bool(c.uid and c.token)
    server_ok = None
    msgs = []

    if logged:
        for path, tag in (("/api/v61300/user/userLogout", "新版"),
                          ("/api/v6/user/logout", "旧版")):
            try:
                status, biz, err, raw = c.call("POST", path, "{}", verbose=False)
                if status == 401:
                    server_ok = True
                    msgs.append("%s %s: HTTP 401（token 已失效）" % (tag, path))
                    break
                if biz is not None:
                    err_code = biz.get("error")
                    ok = (status == 200 and err_code in (10000, None))
                    server_ok = ok if server_ok is None else (server_ok or ok)
                    msgs.append("%s %s: HTTP %d error=%s" % (tag, path, status, err_code))
                    if ok:
                        break
                else:
                    msgs.append("%s %s: %s" % (tag, path, str(err)[:100]))
            except Exception as e:
                msgs.append("%s %s: 异常 %s" % (tag, path, str(e)[:100]))
    else:
        msgs.append("未登录，跳过服务端注销")


    save_session({})
    msgs.append("本地会话已清空 (session.json={})")
    if verbose:
        print("[logout] " + " | ".join(msgs))
    ok = server_ok is not False  
    return {"ok": ok, "server": server_ok, "msg": " | ".join(msgs)}


def cmd_logout(args):
    res = server_logout(verbose=True)
    print("退出完成：" + res["msg"])
    return 0 if res["ok"] else 1


def cmd_campus(args):
    import campus
    act = str(getattr(args, "action", None) or "list")
    target = str(getattr(args, "target", None) or "").strip()

    if act == "list":
        lib = campus.library_list()
        cur = None
        try:
            c = Client()
            if c.uid and c.token:
                cur = campus.pick_campus(c, int(c.session.get("unid") or 0),
                                         verbose=False)
        except Exception:
            pass
        if cur:
            print("当前账号校区：%s (%.6f, %.6f)  来源=%s"
                  % (cur.get("name") or "-", cur.get("lat") or 0,
                     cur.get("lon") or 0, cur.get("source") or "-"))
        if not lib:
            print("共享校区库为空。在 GUI 地图页选点保存，或：\n"
                  "  python swcli.py campus add \"学校名\" <lat> <lon> --city 城市")
            return 0
        print("共享校区库（%d 条）：" % len(lib))
        for i, it in enumerate(lib, 1):
            print("  [%d] %-24s %-7s %.6f, %.6f   unid=%-8s  id=%s"
                  % (i, it["name"] or "(未命名)", it["city"] or "-",
                     it["lat"], it["lon"],
                     ",".join(str(u) for u in it["unids"]) or "-", it["id"]))
        print("\n选用：python swcli.py campus use <序号|id|名称>")
        return 0

    c = Client()
    if not (c.uid and c.token):
        print("[ERR] 需要先登录（要写当前账号的 unid 映射）")
        return 2
    unid = int(c.session.get("unid") or 0)

    if act == "add":
        name = target
        try:
            lat, lon = float(args.lat), float(args.lon)
        except (TypeError, ValueError):
            print("用法: python swcli.py campus add \"学校名\" <lat> <lon> [--city 城市]")
            return 1
        if not name:
            print("[ERR] 缺少校区名")
            return 1
        res = campus.save_campus_entry(unid, campus.account_of(c), name,
                                       str(getattr(args, "city", "") or ""),
                                       lat, lon)
        print("[OK] 已保存并应用到当前账号：unid=%s %s (%.6f, %.6f)"
              % (unid, name, lat, lon))
        print("     共享库条目 id=%s（其它账号可用 campus use %s 复用）"
              % ((res.get("lib") or {}).get("id", "?"),
                 (res.get("lib") or {}).get("id", "?")))
        return 0


    lib = campus.library_list()
    hit = None
    if target.isdigit() and 1 <= int(target) <= len(lib):
        hit = lib[int(target) - 1]
    else:
        for it in lib:
            if target and (target == it["id"] or target == it["name"]
                           or (it["name"] and target in it["name"])):
                hit = it
                break
    if not hit:
        print("[ERR] 校区库里找不到「%s」；先跑 `python swcli.py campus list`"
              % (target or "<空>"))
        return 1
    campus.save_campus_entry(unid, campus.account_of(c), hit["name"],
                             hit["city"], hit["lat"], hit["lon"])
    print("[OK] 已应用到当前账号：unid=%s %s (%.6f, %.6f) 城市=%s"
          % (unid, hit["name"], hit["lat"], hit["lon"], hit["city"] or "-"))
    return 0


def cmd_call(args):
    c = Client()
    body = args.body
    if os.path.exists(body):
        body = open(body, encoding="utf-8").read()
    status, biz, err, raw = c.call(args.method, args.path, body,
                                   host=(args.host or sw.HOST))
    if biz is None:
        print("[ERR] %s" % err)
        print("[RAW] %s" % raw[:600])
        return 2
    print(json.dumps(biz, ensure_ascii=False, indent=2))
    return 0





HOST_RUN = "https://run.gxapp.iydsj.com"
HOST_DISCOVERY = "https://discovery.gxapp.iydsj.com"
HOST_CONTROL = "https://control.gxapp.iydsj.com"
HOST_PARTNER = "https://partner.iydsj.com"


PROBE_TARGETS = [

    ("GET",  HOST_RUN, "/api/v3/getserver/gmttime", ""),
    ("GET",  HOST_RUN, "/api/v70100/run/getHistoryConfig", ""),
    ("GET",  HOST_RUN, "/api/v70100/run/data/index?type=1", ""),
    ("GET",  HOST_RUN, "/api/v70300/user/info", ""),
    ("POST", HOST_RUN, "/api/v1/getGeoFenceForRun", "{}"),
    ("POST", HOST_RUN, "/api/v41/running/getPersonalSemesterInfo", "{}"),
    ("GET",  HOST_RUN, "/api/v592/home/remind", ""),
    ("GET",  HOST_RUN, "/api/v592/sport/ai/aiTask", ""),
    ("GET",  HOST_RUN, "/api/v70101/physicaltest/physicalResultInform", ""),
    ("GET",  HOST_RUN, "/api/alipay/v70260/getIdentityInfo", ""),

    ("POST", HOST_DISCOVERY, "/api/v70100/run/calendar/list", "{}"),
    ("GET",  HOST_DISCOVERY, "/api/v70250/home/config", ""),
]


def cmd_probe(args):
    c = Client()
    targets = PROBE_TARGETS
    results = []
    for m, host, p, b in targets:
        print("=" * 66)
        status, biz, err, raw = c.call(m, p, b, host=host)
        if biz is None:
            print("[ERR] %s" % err)
            print("[RAW] %s" % raw[:300])
            results.append((p, False))
        else:
            s = json.dumps(biz, ensure_ascii=False)
            print(s[:600])
            errc = biz.get("error") if isinstance(biz, dict) else None
            results.append((p, errc == 10000))
        time.sleep(1.0)
    print("=" * 66)
    print("汇总:")
    for p, ok in results:
        print("  %s %s" % ("OK " if ok else "-- ", p))
    return 0


def cmd_login(args):
    if not args.username or not args.password:
        print("用法: python swcli.py login <手机号> <密码>")
        return 1


    src = open(os.path.join(paths.res_dir(), "auto_login.py"), encoding="utf-8").read()
    head = src.split("# ============================================================\n# MAIN")[0]
    ns = {"__name__": "autologin"}
    exec(compile(head, "auto_login", "exec"), ns)

    print("开始登录: %s" % args.username)
    ident = ensure_account_device(args.username)  
    result = ns["login"](args.username, args.password, identity=ident)
    if not result:
        print("[FAIL] 登录失败")
        return 2

    sess = load_session()
    sess.update({"uid": result["uid"], "token": result["token"],
                 "unid": result.get("unid", ""), "name": result.get("name", ""),
                 "username": args.username})
    save_session(sess)

    try:
        binds = load_binds()
        uname = str(args.username or "")
        if uname in binds:
            binds[uname]["uid"] = int(result.get("uid", 0) or 0)
            save_binds(binds)
    except Exception:
        pass
    print("[OK] 登录成功，会话已写入 session.json")
    print("     uid=%s token=%s" % (result["uid"], result["token"]))
    return 0


def cmd_runwatch(args):
    c = Client()
    print("--- 用户信息 ---")
    _, biz, err, _ = c.call("POST", "/api/v70300/user/info", "{}", verbose=False)
    if biz and isinstance(biz, dict):
        d = biz.get("data") or {}
        print("  uid=%s name=%s unid=%s campus=%s"
              % (d.get("uid"), d.get("name"), d.get("unid"), d.get("campusName")))
    else:
        print("  ERR %s" % err)

    print("--- 跑步统计 ---")
    _, biz, err, _ = c.call("GET", "/api/v70100/run/data/index?type=1", "", verbose=False)
    if biz and isinstance(biz, dict):
        d = biz.get("data") or {}
        print("  已跑里程=%s m  周里程=%s m  最长=%s m  最长时长=%ss  最佳配速=%s"
              % (d.get("runCountLength"), d.get("weekRunLength"),
                 d.get("longestDistance"), d.get("longestTime"), d.get("bestSpeed")))
    else:
        print("  ERR %s" % err)

    print("--- 校园跑规则 ---")
    _, biz, err, _ = c.call("GET", "/api/v70100/run/getHistoryConfig", "", verbose=False)
    if biz and isinstance(biz, dict):
        for item in (biz.get("data") or []):
            cfg = item.get("campusConfigModel") or {}
            print("  unid=%s mode=%s 单次下限=%sm 每日上限=%sm 时段=%s"
                  % (cfg.get("unid"), cfg.get("mode"), cfg.get("maleMinSingleDis"),
                     cfg.get("maleDayUpper"),
                     [("%s~%s" % (t.get("startTime"), t.get("endTime")))
                      for t in (cfg.get("randomValidTimes") or [])]))
    else:
        print("  ERR %s" % err)
    return 0


def cmd_semester(args):
    c = Client()
    if not (c.uid and c.token):
        print("[ERR] 未登录，先执行: python swcli.py login <手机号> <密码>")
        return 1
    targets = [
        ("首页聚合（学期目标真源）", "POST", "/api/v77/home/page", "{}",
         "https://discovery.gxapp.iydsj.com"),
        ("学期个人进度", "POST", "/api/v41/running/getPersonalSemesterInfo",
         '{"runMode":1}', HOST_RUN),
        ("学期结算汇总", "POST", "/api/v55/runnings/recordssummary/semester",
         '{"sid":0}', HOST_RUN),
        ("学期考核目标", "POST", "/api/run/goals/v70260/query", "{}", HOST_RUN),
        ("首页数据看板", "GET", "/api/v70100/run/data/index?type=1", "", HOST_RUN),
    ]
    for title, m, p, b, host in targets:
        print("=" * 68)
        print("--- %s  %s %s" % (title, m, p))
        status, biz, err, raw = c.call(m, p, b, verbose=False, host=host)
        if biz is None:
            print("  [ERR] %s" % err)
            print("  [RAW] %s" % str(raw or "")[:300])
            continue
        code = biz.get("error") if isinstance(biz, dict) else None
        print("  error=%s  msg=%s" % (code, biz.get("errorMsg") or biz.get("message") or ""))
        d = biz.get("data") if isinstance(biz, dict) else None
        print("  data=%s" % json.dumps(d, ensure_ascii=False)[:2000])
        time.sleep(0.3)
    return 0


def cmd_audit(args):
    import audit
    c = Client()
    if not (c.uid and c.token):
        print("[ERR] 未登录。先执行：python swcli.py login 手机号 密码")
        return 2

    if args.rrid:
        rec, err = audit.fetch_one(c, args.rrid)
        if err:
            print("[ERR] 查 rrid=%s 失败：%s" % (args.rrid, err))
            return 2
        pair = [(rec, audit.judge(rec))]
        print("=" * 96)
        print("单条记录  rrid=%s" % args.rrid)
        print("=" * 96)
        print(audit.render(pair, full=args.full))
        print()
        print(audit.summary_hint(pair))
        return 0

    n = max(1, int(args.last or 10))
    items, err = audit.fetch_recent(c, n, args.type)
    if err:
        print("[ERR] 拉取记录列表失败：%s" % err)
        return 2
    if not items:
        print("[空] 没取到记录（该类型下可能还没有记录）")
        return 0


    pairs = []
    total = len(items)
    _tty = sys.stdout.isatty()          
    for i, it in enumerate(items, 1):
        rrid = it.get("rrid")
        if _tty:
            sys.stdout.write("\r  读取详情 %d/%d ..." % (i, total))
            sys.stdout.flush()
        if not rrid:
            continue
        rec, e = audit.fetch_one(c, rrid)
        if e:
            sys.stdout.write("\r[warn] rrid=%s 取详情失败：%s\n" % (rrid, e))
            continue
        pairs.append((rec, audit.judge(rec)))
    if _tty:
        sys.stdout.write("\r" + " " * 40 + "\r")

    print("=" * 96)
    print("最近 %d 条（type=%d）" % (n, args.type))
    print("=" * 96)
    print(audit.render(pairs, full=args.full))
    print()
    print(audit.summary_hint(pairs))
    return 0


def cmd_ledger(args):
    import swledger
    rrid = int(getattr(args, "rrid", 0) or 0)
    if rrid:
        e = swledger.find(rrid)
        if not e:
            print("[空] 台账里没有 rrid=%s" % rrid)
            return 1
        print(json.dumps(e, ensure_ascii=False, indent=2))
        return 0

    rows = swledger.read_all(limit=max(1, int(getattr(args, "last", 20) or 20)))
    if not rows:
        print("[空] 台账还没有记录（提交成功一条后才会写入）")
        print("     文件：%s" % swledger.ledger_path())
        return 0

    print("提交台账（最近 %d 条）  %s" % (len(rows), swledger.ledger_path()))
    print("-" * 96)
    print("%-13s %-11s %9s %7s  %-12s %-5s %s"
          % ("起跑时间", "rrid", "距离", "时长", "判定", "OBS", "uuid"))
    n_ok = n_unknown = 0
    for e in rows:
        try:
            ts = int(e.get("start_ms") or e.get("submitted_at") or 0) / 1000.0
            when = time.strftime("%m-%d %H:%M", time.localtime(ts))
        except Exception:
            when = "-"
        secs = int(e.get("total_time") or 0)
        obs_ok = e.get("obs_ok")
        keys = e.get("obs_keys") or []
        obs = "-" if obs_ok is None else "%s/%d" % (obs_ok, max(1, len(keys)))
        verdict = e.get("verdict") or "未判定"


        if verdict == "不达标" and e.get("mode") == "free" and not e.get("is_cheat"):
            verdict = "不计成绩"
        if verdict == "达标":
            n_ok += 1
        if not e.get("verdict"):
            n_unknown += 1
        print("%-13s %-11s %7.2fkm %6s  %-12s %-5s %s"
              % (when, e.get("rrid"), float(e.get("total_dis") or 0) / 1000.0,
                 "%d:%02d" % (secs // 60, secs % 60), verdict, obs,
                 str(e.get("uuid") or "")[:8]))
    print("-" * 96)
    extra = "，未判定 %d 条" % n_unknown if n_unknown else ""
    print("共 %d 条：达标 %d 条%s" % (len(rows), n_ok, extra))
    return 0


def _print_ledger_hint(swledger):
    rows = swledger.read_all(limit=10)
    if not rows:
        print("     台账为空：%s" % swledger.ledger_path())
        return
    print("     台账最近 %d 条（直接抄 rrid）：" % len(rows))
    for e in rows:
        try:
            when = time.strftime("%m-%d %H:%M",
                                 time.localtime(int(e.get("start_ms") or 0) / 1000.0))
        except Exception:
            when = "-"
        print("       %-11s %s  %6.2fkm  %s"
              % (e.get("rrid"), when,
                 float(e.get("total_dis") or 0) / 1000.0,
                 str(e.get("uuid") or "")[:8]))


def cmd_obs_real(args):
    import swledger
    import swobs

    rrid = int(getattr(args, "rrid", 0) or 0)
    uuid = str(getattr(args, "uuid", "") or "").strip()
    start_ms = int(getattr(args, "start", 0) or 0)
    want_key = str(getattr(args, "key", "") or "").strip()

    entry = {}
    if rrid:
        entry = swledger.find(rrid) or {}
        if not entry:
            print("[warn] 台账里没有 rrid=%s，按命令行给的参数继续" % rrid)

    if not (rrid or uuid):
        print("[ERR] 需要 --rrid <id> 或 --uuid <uuid>（可加 --start <毫秒>）")
        _print_ledger_hint(swledger)
        return 2

    uuid = uuid or str(entry.get("uuid") or "")
    start_ms = start_ms or int(entry.get("start_ms") or 0)
    rrid = rrid or int(entry.get("rrid") or 0)
    if not uuid:
        print("[ERR] 缺 uuid（台账条目没存到，也没用 --uuid 指定）")
        _print_ledger_hint(swledger)
        return 2
    if not start_ms and not want_key:
        print("[ERR] 缺起跑时间 → 无法拼日期式 key，请用 --start <毫秒时间戳> 指定")
        return 2

    keys = [want_key] if want_key else swobs.obs_keys(start_ms, rrid, uuid)
    print("--- obs-real（只读回拉）---")
    print("  rrid=%s  uuid=%s" % (rrid or "-", uuid))
    if start_ms:
        print("  起跑 %s" % time.strftime("%Y-%m-%d %H:%M:%S",
                                         time.localtime(start_ms / 1000.0)))
    for k in keys:
        print("  key  %s" % k)

    c = Client()

    _ua = sw.device_profile(c.identity).get("ua") or sw.UA_ANDROID
    got, used, last_err = None, "", ""
    for k in keys:
        try:
            got = swobs.read_back(c.call, k, ua=_ua)
        except Exception as e:
            got, last_err = None, str(e)
            continue
        if got:
            used = k
            break
    if not got:
        print("[ERR] 回读失败：%s" % (last_err or "对象不存在或为空"))
        print("     可能原因：这条记录的 OBS 从未上传成功 / key 的小时数对不上（跨零点）")
        return 4

    try:
        obj = json.loads(got.decode("utf-8"))
    except Exception as e:
        print("[ERR] 回读内容不是 JSON（%s），前 120 字节：%r"
              % (e, got[:120]))
        return 4

    print("  [OK] 回读 %d 字节 / %d 键" % (len(got), len(obj)))
    for label, val in swobs.summarize_object(obj):
        print("  %-12s %s" % (label, val))

    out = str(getattr(args, "out", "") or "").strip()
    if out:
        dec = swobs.decode_object(obj, parse=True)
        rd = dec.get("run_data")
        if isinstance(rd, dict) and isinstance(rd.get("allLocJson"), str):
            try:                                  
                rd["allLocJson"] = json.loads(rd["allLocJson"])
            except Exception:
                pass
        dec["_key"] = used
        dec["_bytes"] = len(got)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(dec, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("  [OK] 已解码落盘：%s" % out)
    return 0


def cmd_obs_repair(args):
    import swobs
    import swclient as sw

    if getattr(args, "list", False):
        rows = swobs.spool_list(limit=int(getattr(args, "limit", 30) or 30))
        if not rows:
            print("没有落盘产物（%s 为空）" % swobs.spool_root())
            return 0
        print("落盘产物 %d 条（%s）：" % (len(rows), swobs.spool_root()))
        print("  %-12s %-9s %-8s %s" % ("rrid", "上传", "大小", "创建时间"))
        for e in rows:
            up = "%s/%s" % (e.get("uploaded", "?"), e.get("total", len(e.get("keys") or [])))
            mark = "✓" if str(e.get("uploaded")) == str(len(e.get("keys") or [])) else "✗"
            try:
                when = time.strftime("%m-%d %H:%M:%S",
                                     time.localtime(float(e.get("created") or 0)))
            except Exception:
                when = "?"
            print("  %-12s %-8s %-7s %s  %s"
                  % (e.get("rrid"), up, "%dKB" % (int(e.get("bytes") or 0) // 1024),
                     when, mark))
        print("\n补传：python swcli.py obs-repair --rrid <rrid>")
        return 0

    rrid = int(getattr(args, "rrid", 0) or 0)
    if rrid <= 0:
        print("用法: python swcli.py obs-repair --rrid <rrid>   （或 --list 查看可补项）")
        return 1

    payload, keys, meta = swobs.spool_load(rrid)
    if payload is None:
        print("[ERR] 没有 rrid=%d 的落盘产物：%s"
              % (rrid, os.path.join(swobs.spool_root(), str(rrid))))
        print("      只有落盘过（upload_track 成功写入）的记录才能补传。")
        return 1

    print("--- obs-repair（用落盘字节重传）---")
    print("  rrid   = %d" % rrid)
    print("  uuid   = %s" % meta.get("uuid"))
    print("  字节   = %d" % len(payload))
    print("  key    = %s" % ", ".join(keys))
    try:
        print("  创建于 = %s" % time.strftime(
            "%Y-%m-%d %H:%M:%S", time.localtime(float(meta.get("created") or 0))))
    except Exception:
        pass
    if getattr(args, "dry_run", False):
        print("  [dry-run] 不发送。")
        return 0

    c = Client()
    try:
        ua = sw.device_profile(c.identity).get("ua")
    except Exception:
        ua = None
    ok, keys, err = swobs.spool_repair(c.call, rrid, ua=ua)
    if ok == len(keys) and keys:
        print("[OK] 补传成功（%d/%d）" % (ok, len(keys)))
        for k in keys:
            print("     · %s" % k)
        try:
            import swledger
            swledger.patch(rrid, obs_ok=int(ok))
        except Exception:
            pass
        return 0
    print("[warn] 补传 %d/%d%s" % (ok, len(keys), ("：" + err) if err else ""))
    return 4


def cmd_policy(args):
    import swsubmit
    c = Client()
    unid = args.unid or int(c.session.get("unid", 0) or 0)
    body = json.dumps({"runMode": 1, "ruleUpdateTime": 0,
                       "geoFenceUpdateTime": 0, "selectUnid": unid,
                       "operateType": POLICY_OPERATE_TYPE}, separators=(",", ":"))
    _, biz, err, _ = c.call("POST", "/api/v70103/runModePolicy", body)
    if biz is None:
        print("[ERR] %s" % err)
        return 2
    d = biz.get("data") or {}
    rule = d.get("runRuleModel") or {}
    print(json.dumps(biz, ensure_ascii=False, indent=2))
    print("-" * 50)
    print("policy      = %s" % d.get("policy"))
    print("timestamp   = %s   (policy 时间戳，进 signature 实体)" % d.get("timestamp"))
    print("minDistance = %s   (selDistance 用)" % rule.get("minDistance"))
    print("faceVerify  = %s" % rule.get("faceVerify"))




    print("配速区间    = %s ~ %s 分/公里" % (rule.get("speedTop"),
                                          rule.get("speedBottom")
                                          if "speedBottom" in rule
                                          else rule.get("speedTop")))
    print("时长下限    = %s s" % rule.get("minRunTime"))


    print("步频区间    = %s ~ %s 步/分%s"
          % (rule.get("stepBottom", "-"), rule.get("stepTop", "-"),
             "" if (rule.get("stepBottom") or rule.get("stepTop"))
             else "（未下发，生成器用 100~206）"))
    if rule.get("minSteps") is not None:
        print("步数下限    = %s 步" % rule.get("minSteps"))
    if rule.get("maxRunTime") is not None:
        print("时长上限    = %s s" % rule.get("maxRunTime"))
    print("顺序跑      = sequenceRule %s / strength %s（都为 0 = 不校验顺序）"
          % (rule.get("sequenceRule"), rule.get("sequenceStrength")))

    _areas = swarea.parse_run_areas(d)
    if _areas:
        print("跑步区域    = %d 个：%s" % (len(_areas), swarea.candidates_text(_areas)))
        _sel = swarea.resolve_run_area(_areas,
                                       swsubmit.geo_fences_from_policy(d))
        print("              → 本次会选：%s" % swarea.describe(_sel))
        if _sel.get("ambiguous"):
            print("              ⚠ 需显式指定：submit --area <id>")
    else:
        print("跑步区域    = 未分跑区（runAreaModels 为空，runAreaId 用 -1）")

    _fz = max(0, _as_int(d.get("freezeRunTime")
                         if d.get("freezeRunTime") is not None
                         else rule.get("freezeRunTime")))
    print("冻结期      = %s" % ("未冻结" if _fz <= 0
                              else "冻结中，剩余 %s（freezeRunTime=%d 秒）"
                                   % (fmt_freeze(_fz), _fz)))
    print("runRuleModel keys  = %s" % ", ".join(sorted(str(k) for k in rule)))
    _face = d.get("runFaceCheckConfigDTO") or rule.get("runFaceCheckConfigDTO") or {}
    print("人脸配置位置       = %s" % ("data.runFaceCheckConfigDTO"
                                     if d.get("runFaceCheckConfigDTO")
                                     else ("runRuleModel.runFaceCheckConfigDTO"
                                           if rule.get("runFaceCheckConfigDTO")
                                           else "（两处都没有）")))
    if isinstance(_face, dict) and _face:
        print("人脸配置原文       = %s"
              % json.dumps(_face, ensure_ascii=False)[:400])


    _pol = parse_run_policy(d)
    print("解析结果           = 有效时段 %s | 人脸 %s"
          % (fmt_valid_times(_pol["valid_times"]),
             "开启" if _pol["face"]["enable"] else "未开启"))




    print("-" * 50)
    print("data 顶层 keys     = %s" % ", ".join(sorted(str(k) for k in d)))
    for _k, _v in d.items():
        if isinstance(_v, (list, dict)) and len(_v) > 3:
            print("  [%s] <%s len=%d> %s"
                  % (_k, type(_v).__name__, len(_v),
                     json.dumps(_v, ensure_ascii=False)[:220]))
        else:
            print("  [%s] %s"
                  % (_k, _v if isinstance(_v, str)
                     else json.dumps(_v, ensure_ascii=False)[:260]))


    try:
        _p = os.path.join(paths.data_dir(), "policy_dump.json")
        with open(_p, "w", encoding="utf-8") as _f:
            json.dump(biz, _f, ensure_ascii=False, indent=2)
        print("-" * 50)
        print("完整返回已保存 → %s" % _p)
    except Exception as _e:
        print("[warn] 保存 policy_dump.json 失败：%s" % _e)
    return 0

























def _norm_hhmm(s) -> str:
    s = str(s or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{1,2})\s*[:：]\s*(\d{1,2})", s)
    if not m:
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h < 24 and 0 <= mi < 60):
        return ""
    return "%02d:%02d" % (h, mi)


def _as_int(v, default: int = 0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _as_bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v)


def _iter_time_slots(raw):
    if isinstance(raw, str):
        raw = [raw]
    elif isinstance(raw, dict):
        raw = [raw]                      
    for it in (raw or []):
        if isinstance(it, dict):
            yield (it.get("start") or it.get("startTime") or it.get("begin")
                   or it.get("beginTime") or "",
                   it.get("end") or it.get("endTime") or it.get("stop")
                   or it.get("stopTime") or "")
        elif isinstance(it, (list, tuple)) and len(it) >= 2:
            yield (it[0], it[1])
        elif isinstance(it, str):
            for sep in ("~", "～", "-", "—", "至"):
                if sep in it:
                    a, b = it.split(sep, 1)
                    yield (a, b)
                    break


def parse_run_policy(pd: dict) -> dict:
    pd = pd or {}
    rule = pd.get("runRuleModel") or {}


    face = (pd.get("runFaceCheckConfigDTO")
            or rule.get("runFaceCheckConfigDTO")
            or rule.get("runFaceCheckConfig")
            or rule.get("faceCheckConfig")
            or {})
    if not isinstance(face, dict):
        face = {}




    _vt_key, raw_vt = "", None
    for _k in ("validTime", "validTimes", "validTimeList", "validTimeRange",
               "runTime", "runTimeList", "timeRange"):
        if _k in rule:
            _vt_key = _k
            raw_vt = rule.get(_k) or None      
            break

    slots = []
    for a, b in _iter_time_slots(raw_vt):
        st, en = _norm_hhmm(a), _norm_hhmm(b)





        if st and en:
            if st == en:
                slots.append({"start": "00:00", "end": "23:59", "all_day": True})
            else:
                slots.append({"start": st, "end": en})






    _dg_raw = _as_int(rule.get("dayGoal"))
    _dg_cnt = _dg_raw if 0 < _dg_raw < 500 else 0      
    _dg_km = (_dg_raw / 1000.0) if _dg_raw >= 500 else 0.0   

    return {
        "face": {


            "enable": (_as_bool(face.get("enable"))
                       or _as_bool(face.get("isRunFaceCheck"))
                       or _as_bool(face.get("isFaceCheck"))
                       or _as_bool(face.get("open"))
                       or _as_bool(rule.get("faceVerify"))
                       or _as_bool(rule.get("isRunFaceCheck"))),
            "min": _as_int(face.get("checkPointMin") or face.get("pointMin")),
            "max": _as_int(face.get("checkPointMax") or face.get("pointMax")),
            "valid_time": _as_int(face.get("checkRunValidTime")
                                  or face.get("validTime")),
            "type": rule.get("faceVerifyType"),
        },
        "valid_times": slots,
        "speed_top": rule.get("speedTop"),
        "speed_bottom": rule.get("speedBottom"),
        "step_top": rule.get("stepTop"),
        "step_bottom": rule.get("stepBottom"),



        "sequence_rule": _as_int(rule.get("sequenceRule")),
        "sequence_strength": _as_int(rule.get("sequenceStrength")),
        "min_distance": _as_int(rule.get("minDistance")),
        "day_goal": _dg_cnt,

        "day_goal_km": _dg_km,
        "min_run_time": _as_int(rule.get("minRunTime")),






        "min_steps": _as_int(rule.get("minSteps")),
        "max_run_time": _as_int(rule.get("maxRunTime")),





        "freeze_run_time": max(0, _as_int(
            pd.get("freezeRunTime")
            if pd.get("freezeRunTime") is not None
            else rule.get("freezeRunTime"))),



        "week_goal": _as_int(rule.get("weekCountGoal") or rule.get("weekGoal")
                             or rule.get("weekCount") or rule.get("weekLimit")
                             or rule.get("maxWeekCount") or rule.get("weekTimes")),
        "pause_time": _as_int(rule.get("runningPauseTime")
                              or rule.get("pauseTime") or rule.get("maxPauseTime")
                              or rule.get("pauseLimit") or rule.get("stopTime")),

        "time_interval": _as_int(rule.get("timeInterval")),

        "unqualified_rate": _as_int(rule.get("unqualifiedRate")),


        "run_areas": swarea.parse_run_areas(pd),

        "raw_keys": sorted(str(k) for k in rule.keys())[:40],
        "raw_face_keys": sorted(str(k) for k in face.keys())[:20],
        "raw_valid_time": raw_vt,
        "raw_valid_time_key": _vt_key,          
        "raw_face_present": bool(face),         
    }


def fmt_valid_times(slots: list) -> str:
    if not slots:
        return "不限"
    parts = []
    for s in slots:
        st, en = s.get("start", ""), s.get("end", "")

        if s.get("all_day") or (st and st == en):
            parts.append("全天")
        else:
            parts.append("%s~%s" % (st, en))
    return "、".join(parts)


def fmt_pace(v) -> str:
    if v in (None, "", 0, "0", "-"):
        return ""
    s = str(v).strip()
    if not s or s == "-":
        return ""
    if any(ch in s for ch in ("'", "’", "′")):
        return s.replace("’", "'").replace("′", "'")
    try:
        f = float(s)
    except (TypeError, ValueError):
        return s
    if f <= 0:
        return ""
    if f > 30:                       
        m, sec = divmod(int(round(f)), 60)
        return "%d'%02d\"" % (m, sec)
    if f >= 1:                       
        m = int(f)
        sec = int(round((f - m) * 60))
        if sec >= 60:
            m, sec = m + 1, 0
        return "%d'%02d\"" % (m, sec)
    return s














SERVER_TIME_PATH = "/api/v3/getserver/gmttime"
CLOCK_SANE_MS = 24 * 3600 * 1000      


def _parse_server_ms(v):
    if isinstance(v, dict):
        for k in ("timestamp", "time", "gmtTime", "serverTime", "data", "now"):
            if v.get(k) is not None:
                return _parse_server_ms(v.get(k))
        return None
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    if f <= 0:
        return None

    return int(f * 1000) if f < 1e11 else int(f)


def fetch_server_skew(c, verbose: bool = True,
                      timeout: float = 8.0) -> tuple:
    t0 = sw.now_ms()
    try:
        _st, biz, err, _raw = c.call("GET", SERVER_TIME_PATH, "",
                                     host=HOST_RUN, verbose=False,
                                     timeout=timeout)
    except Exception as exc:                       
        return 0, False, "请求异常: %s" % str(exc)[:120]
    t1 = sw.now_ms()

    if not isinstance(biz, dict):
        return 0, False, "无业务体: %s" % str(err or "")[:120]
    server_ms = _parse_server_ms(biz.get("data"))
    if server_ms is None:

        return 0, False, "响应无时间戳: %s" % json.dumps(
            biz, ensure_ascii=False)[:120]

    skew = int(server_ms - (t0 + t1) // 2)
    if abs(skew) > CLOCK_SANE_MS:
        return 0, False, "偏差离谱（%.1f 小时），判为异常不采用" % (skew / 3600000.0)
    if verbose:
        print("  [时钟] 本机偏差 %+.2fs（服务端 %.0f ms / 往返 %.0f ms）"
              % (skew / 1000.0, server_ms, (t1 - t0)))
        if abs(skew) >= 60000:
            print("  [时钟] ⚠ 本机时钟偏差超过 1 分钟，已按服务端时间生成轨迹；"
                  "建议顺手校一下系统时间（否则日志/截图时间会对不上）")
    return skew, True, ""


def check_start_in_valid_times(first_ms: int, slots: list):
    if not slots or not first_ms:
        return True, ""
    try:
        t = time.localtime(int(first_ms) / 1000.0)
    except (TypeError, ValueError, OSError):
        return True, ""
    hhmm = "%02d:%02d" % (t.tm_hour, t.tm_min)
    for s in slots:
        st, en = s.get("start", ""), s.get("end", "")
        if s.get("all_day") or (st and st == en):
            return True, ""                     
        if st <= en:
            hit = st <= hhmm <= en
        else:                                   
            hit = hhmm >= st or hhmm <= en
        if hit:
            return True, ""
    return False, ("起跑时间 %s 不在学校有效时段内（%s）"
                   % (hhmm, fmt_valid_times(slots)))









def prefs_path() -> str:
    return os.path.join(paths.data_dir(), "qt_prefs.json")


def prefs_allow_frozen() -> bool:
    try:
        with open(prefs_path(), encoding="utf-8") as fp:
            d = json.load(fp)
        return bool((d or {}).get("allow_frozen_submit", False))
    except Exception:
        return False


def prefs_audit() -> bool:
    try:
        with open(prefs_path(), encoding="utf-8") as fp:
            d = json.load(fp)
        return bool((d or {}).get("audit_before_submit", True))
    except Exception:
        return True


def fmt_freeze(secs: int) -> str:
    secs = max(0, int(secs or 0))
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if d:
        parts.append("%d 天" % d)
    if h:
        parts.append("%d 小时" % h)
    if m:
        parts.append("%d 分" % m)
    if s or not parts:
        parts.append("%d 秒" % s)
    return " ".join(parts)


def check_freeze(pol: dict):
    secs = int((pol or {}).get("freeze_run_time") or 0)
    if secs <= 0:
        return True, ""
    return False, ("账号处于跑步冻结期，剩余 %s（freezeRunTime=%d 秒）。"
                   "真实 App 此时「开始跑步」按钮是禁用的，"
                   "冻结期内提交属于明确的违规信号" % (fmt_freeze(secs), secs))


def fmt_face_duration(vt) -> str:
    try:
        vt = int(vt or 0)
    except (TypeError, ValueError):
        return ""
    if vt <= 0:
        return ""
    if vt < 60:
        return "%d 秒" % vt
    mins = vt / 60.0
    if abs(mins - round(mins)) < 0.05:
        return "%d 分钟" % int(round(mins))
    return "%.1f 分钟" % mins


def face_check_warning(face: dict) -> str:
    if not face or not face.get("enable"):
        return ""
    bits = []
    lo, hi = face.get("min") or 0, face.get("max") or 0
    if lo and hi and lo != hi:
        bits.append("每 %d~%d 个打卡点抽检一次" % (lo, hi))
    elif lo or hi:
        bits.append("每 %d 个打卡点抽检一次" % (lo or hi))
    _dur = fmt_face_duration(face.get("valid_time"))
    if _dur:
        bits.append("跑后 %s内完成验证" % _dur)
    tail = "；".join(bits)
    return ("本校已开启“人脸抽查”" + ("：" + tail if tail else "")
            + " —— 提交后需在 App 内做人脸验证，本工具无法代过")


def check_record_verdict(c, rrid, sleep_s: float = 2.0):
    import audit
    if sleep_s and sleep_s > 0:
        time.sleep(float(sleep_s))
    rec, err = audit.fetch_one(c, rrid)
    if rec is None:
        print("  [warn] 详情拉取失败（提交已成功 rrid=%s）：%s" % (rrid, err))
        return None
    j = audit.judge(rec)
    print("  [判定] %s   距离 %.2f km / 时长 %d 秒 / 配速 %s"
          % (j["verdict"], j["km"], j["seconds"], j["pace"]))
    if j.get("status_info"):
        print("     服务端文案：%s" % j["status_info"])
    for f in (j.get("fails") or []):
        print("     ✗ %s：%s" % (f.get("label") or f.get("type"),
                                 f.get("reason") or ""))
    if j["ok"] and not j["cheat"]:
        print("  [OK] 达标且无异常")
    elif j["ok"] and j["cheat"]:
        print("  [warn] 数据达标，但服务端标记「锻炼过程存在异常」")
    else:
        print("  [warn] 未达标 —— 这条不计入成绩，按上面的原因调整")
    return j


def _report_verdict(c, rrid, ledger_mod, sleep_s: float = 2.0, mode: str = ""):
    print("--- 记录判定 ---")
    try:
        j = check_record_verdict(c, rrid, sleep_s=sleep_s)
        if j:
            ledger_mod.patch(int(rrid), verdict=j["verdict"],
                             complete=bool(j["ok"]),
                             is_cheat=bool(j["cheat"]),
                             fails=j.get("fails") or [])





            if mode == "free" and not j["ok"] and not j["cheat"]:
                print("  [提示] 自由跑不计入学期成绩，这里的『不达标』只是没到"
                      "最低里程，记录已正常入库。想计入成绩请用 --mode score（≥2 km）。")
        return j
    except Exception as e:
        print("  [warn] 判定异常: %s" % e)
        return None


def cmd_submit(args):
    import swsubmit

    mode = (getattr(args, "mode", None) or "").lower()
    track_path = args.track
    route_path = getattr(args, "route", None)
    if route_path and not mode:

        mode = "free"
    prep = {}   


    clat = clon = None





    _resume = {}
    _rp = getattr(args, "resume", None)
    if _rp:
        try:
            with open(_rp, "r", encoding="utf-8") as _f:
                _resume = json.load(_f) or {}
        except Exception as _e:
            print("[ERR] 预演文件读取失败: %s" % _e)
            return 2
        if _resume.get("track") and not track_path:
            track_path = _resume["track"]
            print("  [预演] 复用轨迹：%s" % track_path)




        if _resume.get("points"):
            prep["points"] = _resume["points"]
            print("  [预演] 复用打卡点：%d 个" % len(prep["points"]))

    c = Client()
    if not (c.uid and c.token):
        print("[ERR] 未登录：session.json 缺 uid/token")
        return 2



    _blocked = sw.submit_block_reason(c.identity)
    if _blocked:
        print("[ERR] %s" % _blocked)
        print("  当前设备：%s（platform=%s）"
              % (getattr(c.identity, "device_name", "?"),
                 sw.submit_platform(c.identity)))
        return 3
    unid = args.unid or int(c.session.get("unid", 0) or 0)












    record_address = str(getattr(args, "address", None)
                         or getattr(c.identity, "city", "") or "")




    _gen_wanted = bool(mode in ("free", "score") and not track_path)
    if _gen_wanted:
        import swmode
        import campus
        idn = c.identity.to_dict() if hasattr(c.identity, "to_dict") else {}

        if args.campus_lat is not None and args.campus_lon is not None:
            clat, clon = float(args.campus_lat), float(args.campus_lon)










            _city, _city_src = campus.city_for(unid, clat, clon, "", c=c)
            camp = {"name": "命令行指定", "lat": clat, "lon": clon,
                    "unid": unid, "city": _city, "city_src": _city_src}
        else:
            camp = campus.pick_campus(c, unid)
            if camp.get("lat") is None or camp.get("lon") is None:
                print("[ERR] 校区坐标未收录（%s）：先在软件里点「地图选点」保存一次，"
                      "或传 --campus-lat --campus-lon"
                      % camp.get("name", "?"))
                return 2
            clat, clon = camp["lat"], camp["lon"]
            unid = int(camp.get("unid") or unid or 0)


        record_address, _addr_src = campus.resolve_address(
            getattr(c.identity, "city", "") or "", unid,
            explicit=getattr(args, "address", None),
            campus_city=camp.get("city"))




        if not record_address:
            _c3, _s3, _ = campus.auto_city(clat, clon)
            if _c3:
                record_address, _addr_src = _c3, "坐标兜底·%s" % _s3
        print("  [地址] address=%s（来源：%s）" % (record_address or "<空>", _addr_src))
        if not record_address:
            print("[warn] 记录地址为空：App 详情页不会显示地点。"
                  "请用 --address 指定城市名，或在「地图选点」里手填城市。")





        _exp_addr = str(getattr(args, "address", None) or "").strip()
        _camp_city = str(camp.get("city") or "").strip()
        if _exp_addr and _camp_city and not _exp_addr.startswith(_camp_city[:2]):
            print("[warn] --address「%s」与校区坐标所在城市「%s」不一致："
                  "记录会显示 %s，但地图轨迹落在 %s"
                  % (_exp_addr, _camp_city, _exp_addr, _camp_city))
    elif not track_path:
        print("用法: python swcli.py submit --mode free|score [--dist 2.2]")
        print("      python swcli.py submit <轨迹JSON> [--dry-run]")
        return 1
    else:






        import campus
        _addr_city, _aclat, _aclon = "", None, None
        if args.campus_lat is not None and args.campus_lon is not None:
            _aclat, _aclon = float(args.campus_lat), float(args.campus_lon)
            try:
                _addr_city, _ = campus.city_for(unid, _aclat, _aclon, "", c=c)
            except Exception:
                _addr_city = ""
        else:
            try:
                _acamp = campus.pick_campus(c, unid)
                _aclat, _aclon = _acamp.get("lat"), _acamp.get("lon")
                _addr_city = _acamp.get("city") or ""
                unid = int(_acamp.get("unid") or unid or 0)
            except Exception:
                pass


        clat, clon = _aclat, _aclon
        record_address, _addr_src = campus.resolve_address(
            getattr(c.identity, "city", "") or "", unid,
            explicit=getattr(args, "address", None),
            campus_city=_addr_city)
        if not record_address and _aclat is not None and _aclon is not None:
            try:
                _c3, _s3, _ = campus.auto_city(_aclat, _aclon)
                if _c3:
                    record_address, _addr_src = _c3, "坐标兜底·%s" % _s3
            except Exception:
                pass

        if _resume.get("address"):
            record_address = str(_resume["address"])
            _addr_src = "预演文件（与确认时一致）"
        print("  [地址] address=%s（来源：%s）" % (record_address or "<空>", _addr_src))
        if not record_address:
            print("[warn] 记录地址为空：App 详情页不会显示地点。"
                  "请用 --address 指定城市名，或在「地图选点」里手填城市。")


    print("--- 拉取跑步策略 runModePolicy ---")

    run_mode = getattr(args, "run_mode", None)
    if run_mode is None:
        run_mode = 1
    pbody = json.dumps({"runMode": run_mode, "ruleUpdateTime": 0,
                        "geoFenceUpdateTime": 0, "selectUnid": unid,
                        "operateType": POLICY_OPERATE_TYPE}, separators=(",", ":"))
    _, pbiz, perr, _ = c.call("POST", "/api/v70103/runModePolicy", pbody,
                              verbose=False)
    if pbiz is None:
        print("[ERR] 策略获取失败: %s" % perr)
        return 2
    pd = pbiz.get("data") or {}
    rule = pd.get("runRuleModel") or {}
    policy = int(pd.get("policy") or 0)
















    if mode == "score" and getattr(args, "policy", None) is None:
        policy = 1

    if getattr(args, "policy", None) is not None:
        policy = int(args.policy)
    policy_ts = int(pd.get("timestamp") or 0)


    pol = parse_run_policy(pd)








    if mode == "score" and (pol.get("sequence_rule") or 0) > 0:
        if getattr(args, "route", None):
            print("  [顺序] 策略要求按点位顺序经过（sequenceRule=%s）；"
                  "自定义路线按画的线走，--keep-order 对它无效 —— "
                  "请照地图上 1~N 的次序画" % pol["sequence_rule"])
        elif not getattr(args, "keep_order", False):
            print("  [顺序] 策略要求按点位顺序经过（sequenceRule=%s），本次按最短路径串点；"
                  "需要严格顺序请重跑并加 --keep-order" % pol["sequence_rule"])




    if args.min_distance:
        min_distance, _md_src = int(args.min_distance), "--min-distance"
    elif pol["min_distance"]:
        min_distance, _md_src = int(pol["min_distance"]), "本校策略"
    else:
        min_distance, _md_src = 2000, "兜底（接口未下发）"
    face_check = 1 if pol["face"]["enable"] else 0
    print("  runMode=%s policy=%d policy_ts=%d minDistance=%d（%s）faceCheck=%d"
          % (run_mode, policy, policy_ts, min_distance, _md_src, face_check))
    print("  [时段] %s" % ("有效时段 " + fmt_valid_times(pol["valid_times"])
                          if pol["valid_times"]
                          else "学校未配置有效时段（不限制）"))
    _fcw = face_check_warning(pol["face"])
    print("  [人脸] %s" % ("⚠ " + _fcw if _fcw else "未开启抽查"))



    _cad_lo = pol.get("step_bottom") or 0
    _cad_hi = pol.get("step_top") or 0
    if _cad_lo or _cad_hi:
        print("  [步频] 本校区间 %s~%s 步/分（生成器已按此收口，自检逐窗校验）"
              % (_cad_lo or "-", _cad_hi or "-"))
    _mr = pol.get("min_run_time") or 0
    _ms = pol.get("min_steps") or 0
    if _mr or _ms:
        print("  [时长/步数] 下限：时长 %s 秒 / 步数 %s 步"
              "（不满足则自动放慢配速）"
              % (_mr or "-", _ms or "-"))









    _policy_fences = []
    run_area = {"id": -1, "name": "", "fence_ids": [], "reason": "",
                "candidates": [], "ambiguous": False, "error": False}
    if mode == "score":
        _policy_fences = swsubmit.geo_fences_from_policy(pd)
        _prefer_area = swarea.env_area_id()
        if getattr(args, "area", None) is not None:
            _prefer_area = int(args.area)
        _anchor = ((clat, clon)
                   if (clat is not None and clon is not None) else None)
        run_area = swarea.resolve_run_area(pol.get("run_areas") or [],
                                           _policy_fences, prefer=_prefer_area,
                                           anchor=_anchor)




        _resume_area = _resume.get("run_area_id")
        if _resume_area is None and _resume.get("five_point_json"):
            _resume_area = swsubmit.run_area_from_five_point_json(
                _resume["five_point_json"])
        if _resume_area is not None:
            run_area = dict(run_area)
            run_area["id"] = int(_resume_area or -1)
            run_area["ambiguous"] = False
            run_area["error"] = False
            print("  [预演] 复用跑区 %s（与预演时一致）" % run_area["id"])
        print("  %s" % swarea.describe(run_area))
        if run_area.get("error"):

            print("[stop] %s" % run_area.get("reason"))
            return 2
        if run_area.get("ambiguous"):
            print("  [跑区] ⚠ %s" % run_area.get("reason"))
            print("  [跑区] 本次按 runAreaId=-1 提交（旧行为）—— 若提交后被判"
                  "「没经过打卡点」，用 --area <id> 指定：%s"
                  % swarea.candidates_text(pol.get("run_areas") or []))
            run_area = dict(run_area)
            run_area["id"] = -1
        elif (pol.get("run_areas") and len(pol["run_areas"]) > 1):
            print("       候选：%s" % swarea.candidates_text(pol["run_areas"]))






    _fz_ok, _fz_why = check_freeze(pol)
    if not _fz_ok:
        _fz_allow = (bool(getattr(args, "allow_frozen", False))
                     or prefs_allow_frozen())
        print("  [冻结] ⚠ %s" % _fz_why)
        if _fz_allow:
            print("       已放行（%s）—— 冻结期内提交有被判违规的风险。"
                  % ("--allow-frozen" if getattr(args, "allow_frozen", False)
                     else "设置里的「冻结期允许提交」"))
        elif getattr(args, "dry_run", False):
            print("  [dry-run] 仅提示不阻止（真实提交会被拦）")
        elif not getattr(args, "force", False):
            print("[stop] 已阻止提交 —— 冻结期内跑步会被判违规。")
            print("       设置 → 通用设置 → 勾选「冻结期允许提交」，"
                  "或加 --allow-frozen 强制提交。")
            return 7
        else:
            print("  [冻结] --force：忽略冻结期，继续提交")
    else:
        print("  [冻结] ✓ 当前不在冻结期")






    _skew_ms = 0
    if _gen_wanted:
        if (not getattr(args, "start", None)
                and not getattr(args, "no_clock_sync", False)):
            _skew_ms, _sk_ok, _sk_note = fetch_server_skew(c, verbose=True)
            if not _sk_ok:
                print("  [时钟] 未校准（%s）→ 按本机时钟生成" % _sk_note)
        elif getattr(args, "start", None):
            print("  [时钟] 起跑时间由 --start 指定，不做校准")


        swmode.set_clock_offset(_skew_ms)









    if _gen_wanted:
        try:



            _pf = _ps = None
            try:
                import pace_units as _pu


                _pf, _ps, _unit, _note = _pu.resolve(pol.get("speed_top"),
                                                    pol.get("speed_bottom"))
            except Exception:
                _pf = _ps = None
            if route_path:
                snap = None
                pj = getattr(args, "points_json", None)
                if pj:
                    with open(pj, "r", encoding="utf-8") as f:
                        snap = json.load(f)
                    if isinstance(snap, dict):
                        snap = snap.get("points") or snap.get("pool") or []
                prep = swmode.prep_drawn(
                    c, mode, route_path,
                    dist_km=getattr(args, "route_dist", None),
                    campus_lat=clat, campus_lon=clon, unid=unid,
                    start=args.start, pace=args.pace,
                    force_points=args.force_points,
                    points_snapshot=snap,
                    ele_base=getattr(args, "ele_base", None),
                    snap=not getattr(args, "no_snap", False),
                    min_deliver_m=min_distance,
                    step_bottom=pol.get("step_bottom"),
                    step_top=pol.get("step_top"),
                    min_run_time=pol.get("min_run_time"),
                    min_steps=pol.get("min_steps"),
                    run_area_id=int(run_area.get("id", -1)),
                    pace_fast=_pf, pace_slow=_ps,
                    closed=(False if getattr(args, "route_open", False) else None))
            else:
                prep = swmode.prepare(c, mode, args.dist, campus_lat=clat,
                                      campus_lon=clon, unid=unid,
                                      start=args.start, pace=args.pace,
                                      shape=args.shape,
                                      straight_m=getattr(args, "track_straight", 0.0),
                                      ele_base=getattr(args, "ele_base", None),
                                      keep_order=bool(getattr(args, "keep_order", False)),
                                      min_deliver_m=min_distance,
                                      step_bottom=pol.get("step_bottom"),
                                      step_top=pol.get("step_top"),
                                      min_run_time=pol.get("min_run_time"),
                                      min_steps=pol.get("min_steps"),
                                      run_area_id=int(run_area.get("id", -1)),
                                      pace_fast=_pf, pace_slow=_ps,
                                      force_points=args.force_points)
        except Exception as e:
            print("[ERR] 轨迹准备失败: %s" % e)
            return 2
        if prep.get("warn"):
            print("[warn] %s" % prep["warn"])
            if not args.force:
                print("[stop] 已阻止提交。确认要跑请加 --force（或改用 --mode free）")
                return 5
        track_path = prep["track"]


    print("--- 组装提交体 ---")
    track = json.load(open(track_path, encoding="utf-8"))



    first_ms = int((track.get("points") or [{}])[0].get("ts") or 0)
    now_ms = sw.now_ms() + int(_skew_ms)
    if first_ms and first_ms > now_ms - 60000:
        shift = first_ms - (now_ms - 60000)
        for p in track.get("points") or []:
            p["ts"] = int(p["ts"]) - shift
        print("  [护栏] 起点时间在未来/过近，整体前移 %.0f 秒" % (shift / 1000.0))







    first_ms = int((track.get("points") or [{}])[0].get("ts") or 0)
    _vt_ok, _vt_why = check_start_in_valid_times(first_ms, pol["valid_times"])
    if not _vt_ok:
        print("  [时段] ✗ %s" % _vt_why)
        if getattr(args, "dry_run", False):
            print("  [dry-run] 仅提示不阻止（真实提交会被拦）")
        elif not getattr(args, "force", False):
            print("[stop] 已阻止提交 —— 该时段提交会被判无效，等于白跑。")
            print("       把 --start 改到 %s 内，或加 --force 强制提交。"
                  % fmt_valid_times(pol["valid_times"]))
            return 6
        else:
            print("  [时段] --force：忽略时段限制，继续提交")
    elif pol["valid_times"]:
        print("  [时段] ✓ 起跑时间在有效时段内")








    is_score = (mode == "score")
    sport_type = 1 if is_score else 4

    if getattr(args, "sport_type", None) is not None:
        sport_type = int(args.sport_type)








    geo_fences = []
    if is_score:


        geo_fences = swarea.filter_fences(_policy_fences, run_area)
        if geo_fences:
            print("  [围栏] runModePolicy 下发 %d 个围栏 / %d 个顶点"
                  " → geoFencesJson 已填充"
                  % (len(geo_fences),
                     sum(len(g.get("points") or []) for g in geo_fences)))
        else:
            print("  [围栏] runModePolicy 未带围栏 → 退回 getGeoFenceForRun")
            geo_fences = swarea.filter_fences(swsubmit.fetch_geo_fences(c.call),
                                              run_area)
    five_point_json = ""


    if is_score and _resume.get("five_point_json"):
        five_point_json = _resume["five_point_json"]
        print("  [预演] 复用打卡点：%s 个" % (_resume.get("points_count") or "?"))
    elif is_score and prep.get("points"):
        try:
            first_ts = int((track.get("points") or [{}])[0].get("ts") or 0)
            five_point_json = swsubmit.five_point_wrapper(
                prep["points"], first_ts, geo_fences,
                run_area_id=int(run_area.get("id", -1)))
            print("  [五点] 计分跑携带 %d 个真实打卡点" % len(prep["points"]))
        except Exception as e:
            print("  [warn] 五点组装失败（不阻塞提交）: %s" % e)








    obs_cps = list(prep.get("points") or []) if is_score else []
    if is_score and not obs_cps and five_point_json:
        obs_cps = swsubmit.points_from_five_point_json(five_point_json)
        if obs_cps:
            prep["points"] = obs_cps
            print("  [五点] 预演文件未带点位，已从 fivePointJson 还原 %d 个"
                  % len(obs_cps))
    try:
        body, meta = swsubmit.build_record_body(
            track, uid=c.uid, unid=unid, policy=policy, policy_ts=policy_ts,
            min_distance=min_distance, weight=args.weight,
            face_check=face_check, address=record_address,
            sport_type=sport_type, five_point_json=five_point_json,
            with_steps=True)
    except Exception as e:
        print("[ERR] 提交体组装失败: %s" % e)
        return 2
    print("  mode=%s sportType=%d uuid=%s 距离=%.0fm 时长=%ds 步数=%d"
          % (mode or "manual", body["sportType"], meta["uuid"],
             meta["total_dis"], meta["total_time"], meta["total_steps"]))
    print("  signature=%s" % body["signature"])





    _audit_on = (not bool(getattr(args, "no_audit", False))) and prefs_audit()
    if _audit_on:
        try:
            import swaudit




            try:
                import swobs as _swobs
                meta["segments"] = _swobs.build_segments(
                    body.get("speedPerTenSec") or [],
                    body.get("stepsPerTenSec") or [],
                    int(meta.get("start_ms") or 0))
            except Exception as _e:
                print("  [warn] 分段预演失败（自检跳过 60 秒段核对）: %s" % _e)
            _rep = swaudit.audit(body, meta, pol)
            print(swaudit.render(_rep))
            if not _rep["ok"]:
                if getattr(args, "dry_run", False):
                    print("  [dry-run] 自检未通过，仅提示（真实提交会被拦）")
                elif not getattr(args, "force", False):
                    print("[stop] 已阻止提交 —— 自检硬指标不通过，"
                          "发出去大概率被判无效或被丢弃。")
                    print("       确认要发就加 --force，"
                          "或在 设置 → 通用设置 里关掉「提交前自检」。")
                    return 8
                else:
                    print("  [自检] --force：忽略失败项，继续提交")
        except Exception as _e:
            print("  [warn] 自检执行失败（不阻塞提交）: %s" % _e)
    else:
        print("  [自检] 已关闭（--no-audit 或设置里的「提交前自检」）")

    if args.dry_run:
        print("[dry-run] 不发送。body %d 字节" % len(json.dumps(body)))
        _po = getattr(args, "preview_out", None)
        if _po:
            try:
                _pdata = {
                    "track": track_path,
                    "five_point_json": five_point_json,

                    "points": prep.get("points") or [],
                    "points_count": len(prep.get("points") or []),
                    "total_dis": meta["total_dis"],
                    "total_time": meta["total_time"],
                    "total_steps": meta["total_steps"],
                    "body_bytes": len(json.dumps(body)),
                    "unid": unid, "policy": policy,

                    "run_area_id": int(run_area.get("id", -1)),
                    "run_area": run_area.get("name") or "",
                    "address": record_address,
                    "start": getattr(args, "start", None) or "",
                    "warn": prep.get("warn") or "",
                }
                with open(_po, "w", encoding="utf-8") as _f:
                    json.dump(_pdata, _f, ensure_ascii=False, indent=1)
                print("[preview] %s" % _po)
            except Exception as _e:
                print("[warn] 预演文件写入失败: %s" % _e)
        return 0





    print("--- 提交 ---")
    status, biz, err, raw = c.call(
        "POST", swsubmit.RECORD_PATH,
        json.dumps(body, separators=(",", ":")))
    if biz is None:
        print("[ERR] %s" % err)
        print("[RAW] %s" % raw[:800])
        return 2
    print(json.dumps(biz, ensure_ascii=False, indent=2))
    rrid = biz.get("data", {}).get("rrid") if isinstance(biz.get("data"), dict) else None
    if not rrid:
        print("[?] 响应无 rrid，请核对 error 字段")
        return 3
    print("[OK] 提交成功 rrid=%s" % rrid)






    import swledger
    try:
        _lp = swledger.append({
            "rrid": int(rrid), "uuid": meta["uuid"],
            "start_ms": meta["start_ms"],
            "total_dis": meta["total_dis"], "total_time": meta["total_time"],
            "total_steps": meta["total_steps"],
            "sport_type": body["sportType"], "mode": mode or "manual",
            "uid": c.uid, "account": c.session.get("username") or "",
            "device": get_active_name() or "",
            "points": len(meta["points"]),



            "address": record_address,
            "obs_ok": None, "obs_keys": [], "verdict": None,
        })
        print("  [台账] %s" % _lp)
    except Exception as _e:
        print("  [warn] 台账写入失败（不影响提交）: %s" % _e)

    if args.no_obs:
        print("[skip] 已指定 --no-obs，不上传轨迹（记录会显示默认位置）")
        if not args.no_verify:
            _report_verdict(c, rrid, swledger, sleep_s=2.0, mode=mode)
        return 0


    import swobs
    print("--- OBS 轨迹上传 ---")

    pts = meta["points"]



    print("  [五点] %s → %d 个打卡点"
          % ("计分跑" if is_score else "自由跑（无点位）", len(obs_cps)))


    _obs_ua = sw.device_profile(c.identity).get("ua") or sw.UA_ANDROID
    obs_ok, keys = 0, []
    try:
        obs_ok, keys = swobs.upload_track(
            c.call, pts, rrid=int(rrid), uuid=meta["uuid"], uid=c.uid,
            start_ms=meta["start_ms"], total_time=meta["total_time"],
            with_steps=True, fixed_points=obs_cps, geo_fences=geo_fences,
            run_area_id=int(run_area.get("id", -1)),
            ua=_obs_ua)
    except Exception as e:
        print("[ERR] OBS 上传异常: %s" % e)
    try:
        swledger.patch(int(rrid), obs_ok=int(obs_ok), obs_keys=list(keys))
    except Exception as _e:
        print("  [warn] 台账补写 OBS 结果失败: %s" % _e)














    _obs_all_ok = bool(keys) and obs_ok == len(keys)
    _obs_struct_ok = True          
    if _obs_all_ok:
        print("[OK] OBS 上传成功（%d 个 key）" % obs_ok)
        for _k in keys:
            print("     · %s" % _k)
    else:
        print("[warn] OBS 上传成功 %d/%d" % (obs_ok, len(keys)))
        print("       记录已提交（rrid=%s），轨迹没上去 —— 详情页会是默认位置。" % rrid)
        print("       补救：`python swcli.py obs-repair --rrid %s`"
              "（用落盘字节重传，不要重新生成）" % rrid)
        print("       复核：`python swcli.py obs-real --rrid %s`" % rrid)


    if not args.no_verify:
        print("--- OBS 回读校验 ---")
        if not keys:
            print("  [skip] 没有可回读的 key（上传阶段未返回 key）")
        else:
            try:
                got = swobs.read_back(c.call, keys[0], ua=_obs_ua)
                if not got:
                    print("  [warn] 回读为空，跳过")
                else:
                    obj = json.loads(got.decode("utf-8"))
                    n = swobs.decode_point_count(obj)
                    print("  [OK] 回读 %d 字节，对象 %d 键，轨迹点 %d 个"
                          % (len(got), len(obj), n))



                    print("      rrid=%s  uuid=%s"
                          % (swobs.decode_value(obj.get("rrid"), parse=False),
                             swobs.decode_value(obj.get("uuid"), parse=False)))



                    _vr = swobs.verify_object(
                        obj,
                        total_dis=int(body.get("totalDis") or 0),
                        total_time=int(body.get("totalTime") or 0),
                        total_steps=int(body.get("totalSteps") or 0),
                        point_count=len(meta.get("points") or []))
                    _st = _vr["stats"]
                    print("      对账：点数=%s  窗距离=%.0fm  步数=%s  圈=%s  段=%s"
                          % (_st.get("points"), _st.get("speed_dist") or 0,
                             _st.get("steps"), _st.get("laps_json_dist", "-"),
                             _st.get("segment_json_dist", "-")))
                    if _vr["ok"]:
                        print("  [OK] 两份载荷一致（距离/步数/点数逐项对上）")
                    else:
                        for _p in _vr["problems"]:
                            print("  [warn] 对账不一致：%s" % _p)
                        _obs_struct_ok = False
            except Exception as e:
                print("  [warn] 回读校验异常: %s" % e)






    if not args.no_verify:
        _report_verdict(c, rrid, swledger, sleep_s=2.0, mode=mode)


    return 0 if (_obs_all_ok and _obs_struct_ok) else 4



def _ele_base_arg(s: str) -> float:
    try:
        v = float(s)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("海拔基线必须是数字（米），收到: %r" % (s,))
    if not (-500.0 <= v <= 9000.0):
        raise argparse.ArgumentTypeError(
            "海拔基线应在 -500~9000 米之间（地球陆地范围），收到: %g" % v)
    return v


def build_parser():
    p = argparse.ArgumentParser(
        prog="swcli", description="运动世界校园 PC 端命令行工具")
    sub = p.add_subparsers(dest="cmd")

    sp = sub.add_parser("whoami", help="显示设备身份与登录态")
    sp.set_defaults(func=cmd_whoami)

    sp = sub.add_parser("devices", help="设备档案：列出/切换/导入/绑定/删除")
    sp.add_argument("devices_cmd", nargs="?", default="list",
                    choices=["list", "use", "import", "import-json",
                             "import-guise", "bind", "unbind", "del",
                             "add-custom", "prefer", "rebind"],
                    help="list(默认) / use <别名> / import <别名> / "
                         "import-json <file.json> / import-guise <模板> / "
                         "bind <账号> / unbind <账号> / del <别名> / "
                         "add-custom --brand.. --model.. [--marketing..] / prefer <别名> / "
                         "rebind <账号> <别名>")
    sp.add_argument("name", nargs="?", default=None, help="设备别名 / 文件路径 / 账号")
    sp.add_argument("target", nargs="?", default=None, help="rebind 时的设备别名")
    sp.add_argument("--note", default=None, help="备注（import 时）")
    sp.add_argument("--brand", default="", help="自定义设备的品牌（如 Xiaomi / Apple）")
    sp.add_argument("--model", default="", help="型号代码（如 23127PN0CC / iPhone 17 Pro Max）")
    sp.add_argument("--system", default="", help="Android / iOS")
    sp.add_argument("--version", default="", help="系统版本（如 15 / 26.6.1），留空按机型目录补")
    sp.add_argument("--marketing", default="",
                    help="营销名（可选，如 Xiaomi 14）：只用于匹配分辨率，不会发给服务器")
    sp.add_argument("--prefix", default=None,
                    help="导入前缀（import-json 时给每套档案加别名前缀）")
    sp.add_argument("--force", action="store_true", help="覆盖同名")
    sp.set_defaults(func=cmd_devices)

    sp = sub.add_parser("use", help="快捷切换设备：python swcli.py use <别名>")
    sp.add_argument("name", help="设备别名")
    sp.set_defaults(func=lambda a: cmd_devices(
        type("X", (), {"devices_cmd": "use", "name": a.name})()))

    sp = sub.add_parser("logout", help="登出：调服务端注销接口 + 清空本地会话")
    sp.set_defaults(func=cmd_logout)

    sp = sub.add_parser("campus",
                        help="校区库：list 查看 / use 选用 / add 新增（保存一次，所有账号可选）")
    sp.add_argument("action", nargs="?", default="list",
                    choices=["list", "use", "add"])
    sp.add_argument("target", nargs="?", default="",
                    help="use 给 序号/id/名称；add 给 校区名")
    sp.add_argument("lat", nargs="?", type=float, help="add：纬度（WGS-84）")
    sp.add_argument("lon", nargs="?", type=float, help="add：经度（WGS-84）")
    sp.add_argument("--city", default="", help="add：城市名（提交体 address 用）")
    sp.set_defaults(func=cmd_campus)

    sp = sub.add_parser("call", help="调用接口")
    sp.add_argument("method", help="GET / POST")
    sp.add_argument("path", help="接口路径，如 /api/v70100/run/getHistoryConfig")
    sp.add_argument("body", nargs="?", default="{}", help="业务 JSON 或文件路径")
    sp.add_argument("--host", default=None, help="覆盖域名")
    sp.set_defaults(func=cmd_call)

    sp = sub.add_parser("probe", help="探测常用跑步接口")
    sp.set_defaults(func=cmd_probe)

    sp = sub.add_parser("login", help="登录（走 GT4 滑块链）")
    sp.add_argument("username", nargs="?", default=None, help="手机号")
    sp.add_argument("password", nargs="?", default=None, help="密码")
    sp.set_defaults(func=cmd_login)

    sp = sub.add_parser("runwatch", help="查看跑步数据概况（只读）")
    sp.set_defaults(func=cmd_runwatch)

    sp = sub.add_parser("semester", help="学期目标与进度（只读）")
    sp.set_defaults(func=cmd_semester)

    sp = sub.add_parser("audit", help="运动记录自检（只读）：摊开达标/异常判定字段")
    sp.add_argument("--last", type=int, default=10, help="看最近 N 条（默认 10）")
    sp.add_argument("--rrid", type=int, default=0, help="只看指定 rrid")
    sp.add_argument("--type", type=int, default=1, choices=[1, 2],
                    help="1=跑步 2=AI运动（室内走另一接口 /api/v74/runnings/indoor，暂不支持）")
    sp.add_argument("--full", action="store_true",
                    help="额外打印完整 JSON（用来找没覆盖到的字段）")
    sp.set_defaults(func=cmd_audit)

    sp = sub.add_parser("ledger", help="提交台账（本地）：最近提交的 rrid/uuid/判定")
    sp.add_argument("-n", "--last", type=int, default=20, help="显示最近 N 条（默认 20）")
    sp.add_argument("--rrid", type=int, default=0, help="只看指定 rrid（打印原始 JSON）")
    sp.set_defaults(func=cmd_ledger)

    sp = sub.add_parser("obs-real",
                        help="回拉历史记录的 OBS 轨迹（只读）：rrid → key → 解码")
    sp.add_argument("--rrid", type=int, default=0, help="台账里的 rrid（自动取 uuid/起跑时间）")
    sp.add_argument("--uuid", default="", help="轨迹 uuid（没有台账时必填）")
    sp.add_argument("--start", type=int, default=0,
                    help="起跑时间（毫秒时间戳；台账缺 start_ms 时必填）")
    sp.add_argument("--key", default="", help="直接指定 objectKey（跳过拼装）")
    sp.add_argument("--out", default="", help="把解码后的对象写成 JSON 文件")
    sp.set_defaults(func=cmd_obs_real)

    sp = sub.add_parser("obs-repair",
                        help="用落盘字节补传 OBS 轨迹（记录在、轨迹丢了时用）")
    sp.add_argument("--rrid", type=int, default=0, help="要补传的 rrid")
    sp.add_argument("--list", action="store_true",
                    help="列出所有落盘产物（哪些能补、上次成功几个）")
    sp.add_argument("--limit", type=int, default=30, help="--list 显示条数")
    sp.add_argument("--dry-run", action="store_true", help="只检查落盘，不发送")
    sp.set_defaults(func=cmd_obs_repair)

    sp = sub.add_parser("policy", help="拉取跑步策略（policy/timestamp/minDistance）")
    sp.add_argument("--unid", type=int, default=0, help="校区 unid，默认取会话")
    sp.set_defaults(func=cmd_policy)

    sp = sub.add_parser("submit", help="提交跑步记录（支持 free/score 双模式）")
    sp.add_argument("track", nargs="?", default=None,
                    help="轨迹 JSON 路径；给了 --mode 时可省略（自动生成）")
    sp.add_argument("--mode", choices=["free", "score"], default=None,
                    help="free=自由跑(校园范围内,无需打卡点) / score=计分跑(必须过打卡点)")
    sp.add_argument("--dist", type=float, default=2.2, help="目标距离 km（--mode 时用）")
    sp.add_argument("--keep-order", action="store_true",
                    help="严格按服务端下发顺序经过打卡点（默认按最短路径重排；"
                         "顺序跑/学校有顺序要求时用它）")

    sp.add_argument("--area", type=int, default=None, metavar="ID",
                    help="跑步区域 id（多操场学校必填；候选会打印在提交日志里。"
                         "也可用环境变量 SW_RUN_AREA_ID）")
    sp.add_argument("--no-clock-sync", action="store_true",
                    help="跳过服务端时钟校准（默认提交前拉一次服务端时间，"
                         "按偏差生成轨迹；--start 显式指定时自动跳过）")
    sp.add_argument("--shape", choices=["ellipse", "track"], default="track",
                    help="轨迹形状：track=标准跑道（默认，两个半圆 + 两条直道）；"
                         "ellipse=椭圆")
    sp.add_argument("--track-straight", type=float, default=0.0,
                    help="跑道形状的直道长度（米）；0=按打卡点自适应")
    sp.add_argument("--campus-lat", type=float, default=None, help="校区中心纬度")
    sp.add_argument("--campus-lon", type=float, default=None, help="校区中心经度")
    sp.add_argument("--address", default=None,
                    help="记录 address（城市名，如 湖州市）；默认取校区城市，"
                         "再退设备档案 city")
    sp.add_argument("--start", default=None, help="开始时间 'YYYY-MM-DD HH:MM:SS'")
    sp.add_argument("--pace", default="5:40", help="目标配速，如 5:40")
    sp.add_argument("--force-points", action="store_true",
                    help="忽略打卡点缓存，强制重新拉取")
    sp.add_argument("--route", default=None, metavar="PATH",
                    help="自定义绘制路线 JSON（[[lat,lon]…] / GeoJSON LineString）；"
                         "给了它就用画的线出轨迹，不再自动生成形状")
    sp.add_argument("--route-dist", type=float, default=None, metavar="KM",
                    help="把手画线等比拉伸到该里程（默认按画线本身的长度）")
    sp.add_argument("--route-open", action="store_true",
                    help="强制把手画线当开放路线（点到点），默认按文件里的 closed")
    sp.add_argument("--points-json", default=None, metavar="PATH",
                    help="打卡点快照（预取结果）；给了就不再拉接口，避免限流与换点")
    sp.add_argument("--no-snap", action="store_true",
                    help="手画路线不做打卡点吸附：完全按画的线跑（打不到点会被拦，"
                         "确认要跑可再加 --force）")
    sp.add_argument("--force", action="store_true",
                    help="忽略阻止项强行提交（打卡点不可达 / 起跑不在有效时段）")
    sp.add_argument("--allow-frozen", action="store_true",
                    help="账号在跑步冻结期时仍然提交（默认拦截；"
                         "等效于设置页的「冻结期允许提交」）")
    sp.add_argument("--no-audit", action="store_true",
                    help="跳过提交前的真实性自检（默认会跑，硬指标不过就拦下；"
                         "等效于设置页关掉「提交前自检」）")
    sp.add_argument("--unid", type=int, default=0, help="校区 unid，默认取会话")
    sp.add_argument("--min-distance", type=int, default=0,
                    help="最低里程覆盖（米）：默认取本校 minDistance，同时影响生成交付与 selDistance")
    sp.add_argument("--weight", type=float, default=62.0, help="体重 kg（默认 62 = 真机反推 61.7）")



    sp.add_argument("--ele-base", type=_ele_base_arg, default=None, metavar="M",
                    help="海拔基线（米）；不给=按真机随机 29~45m（高海拔校区会明显失真）")
    sp.add_argument("--dry-run", action="store_true", help="只组装不发送")



    sp.add_argument("--preview-out", default=None, metavar="PATH",
                    help="配合 --dry-run：把这次的轨迹文件与打卡点写成 JSON，供 --resume 复用")
    sp.add_argument("--resume", default=None, metavar="PATH",
                    help="读 --preview-out 的文件直接提交（复用那次生成的轨迹与打卡点，不再重新生成）")
    sp.add_argument("--no-obs", action="store_true",
                    help="跳过 OBS 轨迹上传（记录会显示默认位置）")
    sp.add_argument("--no-verify", action="store_true",
                    help="跳过提交后的两项校验：OBS 回读 + 记录判定（complete/isCheat）")
    sp.add_argument("--sport-type", type=int, default=None,
                    help="覆盖 sportType（默认 free=1 / score=5）")
    sp.add_argument("--policy", type=int, default=None,
                    help="覆盖提交体 policy（计分跑默认 0=详情页画 ✓ 打卡点；"
                         "1=不画）")
    sp.add_argument("--run-mode", type=int, default=None,
                    help="runModePolicy 的 runMode（1=计分/校园跑；0=自由跑口径）")
    sp.set_defaults(func=cmd_submit)
    return p


def _harden_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def main():
    _harden_stdio()

    try:
        paths.migrate_legacy()
    except Exception:
        pass
    parser = build_parser()
    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
