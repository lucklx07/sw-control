import base64
import hashlib
import json
import os
import random
import struct
import time
import uuid

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad


try:
    import android_screens
except Exception:                       
    android_screens = None


HOST = "https://run.gxapp.iydsj.com"
DISCOVERY = "https://discovery.gxapp.iydsj.com"

KEYDATA_ONE = "nhang.school"
KEYDATA_TWO = "5K0E8400-E29"
KEYDATA_THREE = "597DEA1AFB49"

SALT = "2slhe02lsfiwowlcixisla_sls-_slaor"
SALT_ALPHABET = "+kot8A*B45jF6CD@a!UVWubcdKLZ{efgMpNOxyz01PQ}Rn)Tvw23XYh(iG7rsEqJHI9+Slm/"

RSA_PUB_PEM = """-----BEGIN PUBLIC KEY-----
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQC5pqlTzsGNZk1RxhH4O4x3JNTD
V7FbVH66mPfW5v1tnIy4ty7xv8DGMG4Zn/TvstwlJWeYOADHdi8uF21lJaBvzvPt
VEhifHXZq825fI9hGYtDoaVQmCN/Nfs2dKmt89XDrhtl3SZxO6TumOCTQt+5oqjF
2Jo3o1YtkAyGzjaJnwIDAQAB
-----END PUBLIC KEY-----"""






















_APP_VERSION = "7.3.92"


def app_version_for(platform: str = "android") -> str:
    raw = (os.environ.get("SW_APP_VERSION") or "").strip()
    parts = raw.split(".")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return raw
    return _APP_VERSION




ANDROID_APP_VERSION = _APP_VERSION
IOS_APP_VERSION = _APP_VERSION




UA_ANDROID = "okhttp/4.12.0"
UA_IOS = "SWCampus/%s (iPhone; iOS 18.1; Scale/3.00)" % _APP_VERSION

























_IOS_SCREEN = {

    "Apple iPhone 15": ("393x852", "1179x2556"),
    "Apple iPhone 15 Plus": ("430x932", "1290x2796"),
    "Apple iPhone 15 Pro": ("393x852", "1179x2556"),
    "Apple iPhone 15 Pro Max": ("430x932", "1290x2796"),
    "Apple iPhone 16": ("393x852", "1179x2556"),
    "Apple iPhone 16 Plus": ("430x932", "1290x2796"),
    "Apple iPhone 16 Pro": ("402x874", "1206x2622"),
    "Apple iPhone 16 Pro Max": ("440x956", "1320x2868"),
}



_IOS_SCREEN_MODEL = {
    "iPhone 13": ("390x844", "1170x2532"),
    "iPhone 13 mini": ("375x812", "1080x2340"),
    "iPhone 14": ("390x844", "1170x2532"),
    "iPhone 14 Plus": ("428x926", "1284x2778"),
    "iPhone 14 Pro": ("393x852", "1179x2556"),
    "iPhone 14 Pro Max": ("430x932", "1290x2796"),
    "iPhone 15": ("393x852", "1179x2556"),
    "iPhone 15 Plus": ("430x932", "1290x2796"),
    "iPhone 15 Pro": ("393x852", "1179x2556"),
    "iPhone 15 Pro Max": ("430x932", "1290x2796"),
    "iPhone 16": ("393x852", "1179x2556"),
    "iPhone 16 Plus": ("430x932", "1290x2796"),
    "iPhone 16 Pro": ("402x874", "1206x2622"),
    "iPhone 16 Pro Max": ("440x956", "1320x2868"),
    "iPhone 17": ("402x874", "1206x2622"),
    "iPhone 17 Pro": ("402x874", "1206x2622"),
    "iPhone 17 Pro Max": ("440x956", "1320x2868"),
    "iPhone 18": ("402x874", "1206x2622"),
    "iPhone 18 Pro": ("402x874", "1206x2622"),
    "iPhone 18 Pro Max": ("440x956", "1320x2868"),
    "iPhone SE (3rd generation)": ("375x667", "750x1334"),
}

_IOS_SCREEN_DEFAULT = ("393x852", "1179x2556")
_ANDROID_SCREEN_DEFAULT = ("360x800", "1080x2400")


def screen_for(device_name: str, platform: str = "android"):
    if (platform or "").lower() == "ios":
        name = device_name or ""
        if name in _IOS_SCREEN:
            return _IOS_SCREEN[name]
        bare = name[6:].strip() if name.lower().startswith("apple ") else name
        if bare in _IOS_SCREEN_MODEL:
            return _IOS_SCREEN_MODEL[bare]



        low = bare.lower()
        if "pro max" in low:
            return ("440x956", "1320x2868")      
        if "plus" in low or low.endswith(" max"):
            return ("430x932", "1290x2796")
        if "pro" in low:
            return ("402x874", "1206x2622")
        return _IOS_SCREEN_DEFAULT


    if android_screens is not None:
        try:
            return android_screens.screen_for_model(device_name)
        except Exception:
            pass
    return _ANDROID_SCREEN_DEFAULT


def cpu_model_for(platform: str = "android") -> str:
    return "arm64" if (platform or "").lower() == "ios" else "arm64-v8a"


def android_id_for(device_id: str) -> str:
    raw = (device_id or "").strip().lower()
    if not raw:
        return ""
    return hashlib.md5(("androidId:" + raw).encode("utf-8")).hexdigest()[:16]


def build_ua(platform: str, device_name: str, os_version: str,
             app_version: str = None) -> str:
    plat = (platform or "android").lower()
    if plat == "ios":
        return "SWCampus/%s (iPhone; iOS %s; Scale/3.00)" % (
            app_version or app_version_for(plat), os_version or "18.0")
    return "okhttp/4.12.0"


def device_profile(identity, platform: str = None) -> dict:
    plat = (platform or getattr(identity, "platform", None) or "android").lower()
    if plat not in ("android", "ios"):
        plat = "android"
    name = getattr(identity, "device_name", "") or ""
    forced = platform is not None and plat != (getattr(identity, "platform", "") or "").lower()
    osv = getattr(identity, "os_version", "") or ""
    if not osv:
        osv = "18.0" if plat == "ios" else "14"

    cpu = None if forced else getattr(identity, "cpu_model", None)
    lp = None if forced else getattr(identity, "logic_pixel", None)
    pp = None if forced else getattr(identity, "physic_pixel", None)
    ua = None if forced else getattr(identity, "ua", None)








    if plat in ("android", "ios"):
        ua = None

    if not (cpu and lp and pp):
        d_lp, d_pp = screen_for(name, plat)
        cpu = cpu or cpu_model_for(plat)
        lp = lp or d_lp
        pp = pp or d_pp
    if not ua:
        ua = build_ua(plat, name, osv, app_version_for(plat))
    return {"cpu_model": cpu, "logic_pixel": lp, "physic_pixel": pp, "ua": ua}

_RSA_KEY = RSA.import_key(RSA_PUB_PEM)





def fold32(value: str) -> int:
    h = 0
    for c in value.encode("utf-8"):
        h = ((((h & 0x00FFFFFF) << 8) | c) ^ (h >> 24)) & 0xFFFFFFFF
    return h


def _ror32(v: int, n: int) -> int:
    return ((v >> n) | (v << (32 - n))) & 0xFFFFFFFF


def derive_paes_key(one: str, two: str, three: str, four: str) -> bytes:
    a, b, c, d = fold32(one), fold32(two), fold32(three), fold32(four)
    w9 = c ^ a
    w10 = w9 ^ _ror32(w9, 24)
    w9 = w10 ^ _ror32(w9, 8)
    w10 = w9 ^ b
    w9 ^= d
    w8 = d ^ b
    w11 = w8 ^ _ror32(w8, 24)
    w8 = w11 ^ _ror32(w8, 8)
    w11 = w8 ^ a
    w8 ^= c
    w12 = w8 & w10
    w11 ^= w12
    w12 = w8 | w9
    w8 ^= w9
    w10 ^= w12
    w8 = w10 ^ ((~w8) & 0xFFFFFFFF)
    w12 = w8 ^ w11
    w8 |= w11
    w8 ^= w10
    w10 = w12 & ((~w10) & 0xFFFFFFFF)
    w9 ^= w10
    return struct.pack("<IIII", w9, w8, w12, w11)





def aes_encrypt(key: bytes, plaintext: bytes) -> bytes:
    return AES.new(key, AES.MODE_CBC, b"\x00" * 16).encrypt(pad(plaintext, 16))


def aes_decrypt(key: bytes, ciphertext: bytes) -> bytes:
    return unpad(AES.new(key, AES.MODE_CBC, b"\x00" * 16).decrypt(ciphertext), 16)





def md5_hex(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.md5(data).hexdigest()


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode()


def b64d(s: str) -> bytes:
    return base64.b64decode(s)


def now_ms() -> int:
    return int(time.time() * 1000)


def normalize_key_data(value: str) -> str:
    b = value.encode("utf-8")
    if len(b) <= 7:
        missing = 12 - len(b)
        return value + "".join(random.choices(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz9876543210",
            k=missing))
    if len(b) >= 13:
        return b[-12:].decode("utf-8", "replace")
    return value


def random_req_key() -> str:
    return "".join(random.choice(SALT_ALPHABET) for _ in range(16))


def native_token_sign(uid: int, token: str, ts: int) -> str:
    q = "timeStamp={}&token={}&uid={}".format(ts, token, uid)
    return md5_hex(q + SALT)





class EnvelopeSession:
    def __init__(self, first_ms: int | None = None):
        if first_ms is None:
            first_ms = now_ms()
        self.first_ms = first_ms

        self.key_data_four = normalize_key_data("{:.6f}".format(float(first_ms)))
        self.key_data = [KEYDATA_ONE, KEYDATA_TWO, KEYDATA_THREE, self.key_data_four]
        self.paes_key = derive_paes_key(*self.key_data)

    def build_envelope(self, plaintext: str, order: str = "insert", ts_ms: int | None = None):
        ts = ts_ms if ts_ms is not None else now_ms()
        container_data = b64e(plaintext.encode("utf-8"))
        container = json.dumps({
            "data": container_data,
            "timeStamp": ts,
            "platform": 1,
            "keyDataOne": self.key_data[0],
            "keyDataTwo": self.key_data[1],
            "keyDataThree": self.key_data[2],
            "keyDataFour": self.key_data[3],
        }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

        req_key = random_req_key()
        d = b64e(aes_encrypt(req_key.encode("utf-8"), container))
        h = md5_hex(container)                                  
        k = b64e(PKCS1_v1_5.new(_RSA_KEY).encrypt(req_key.encode("utf-8")))

        if order == "observed":
            js = '{"k":"%s","p":101,"d":"%s","h":"%s","t":0}' % (k, d, h)
        else:
            js = '{"d":"%s","h":"%s","k":"%s","p":101,"t":0}' % (d, h, k)
        meta = {"container": container, "req_key": req_key, "ts": ts,
                "key_data": list(self.key_data)}
        return js, meta





class Identity:

    def __init__(self, device_id="", app_install_time=0, os_version="14",
                 device_name="22081212C", city="", platform="android",
                 cpu_model=None, logic_pixel=None, physic_pixel=None, ua=None):





        self.device_id = device_id or uuid.uuid4().hex

        self.app_install_time = app_install_time or (now_ms() - (
            90 if platform == "android" else 3) * 86_400_000)
        self.app_update_time = self.app_install_time
        self.os_version = os_version
        self.device_name = device_name
        self.city = city
        self.platform = platform if platform in ("android", "ios") else "android"


        self.cpu_model = cpu_model
        self.logic_pixel = logic_pixel
        self.physic_pixel = physic_pixel
        self.ua = ua

    def to_dict(self):
        d = {"device_id": self.device_id, "app_install_time": self.app_install_time,
             "os_version": self.os_version, "device_name": self.device_name,
             "city": self.city, "platform": self.platform}
        for k in ("cpu_model", "logic_pixel", "physic_pixel", "ua"):
            v = getattr(self, k, None)
            if v:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, d):
        return cls(device_id=d.get("device_id", ""),
                   app_install_time=d.get("app_install_time", 0),
                   os_version=d.get("os_version", "14"),
                   device_name=d.get("device_name", "22081212C"),
                   city=d.get("city", ""),
                   platform=d.get("platform", "android"),
                   cpu_model=d.get("cpu_model"),
                   logic_pixel=d.get("logic_pixel"),
                   physic_pixel=d.get("physic_pixel"),
                   ua=d.get("ua"))


def build_android_header(identity: Identity, uid: int, token: str, ts_ms: int | None = None):
    ts = ts_ms if ts_ms is not None else now_ms()
    nonce = str(uuid.uuid4()).upper()
    install = identity.app_install_time
    _pf = device_profile(identity, platform="android")
    m = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "appVersion": app_version_for("android"),
        "osType": "0",
        "DeviceId": identity.device_id,
        "osVersion": identity.os_version,
        "deviceName": identity.device_name,
        "IMEI": "",
        "logicPixel": _pf["logic_pixel"],
        "physicPixel": _pf["physic_pixel"],
        "androidId": android_id_for(identity.device_id),
        "blMac": "",
        "wifiMac": "",
        "cpuModel": _pf["cpu_model"],

        "isRoot": "0",
        "appUpdateTime": install,
        "appInstallTime": install,
        "nonce": nonce,
        "timeStamp": ts,
        "CustomDeviceId": "{}_android_sportsWorld_campus".format(identity.device_id),
        "studentId": uid if uid >= 1 else 0,
    }



    if uid >= 1 and token:
        m["uid"] = uid
        m["token"] = token
        m["tokenSign"] = native_token_sign(uid, token, ts)
    header_plain = json.dumps(m, separators=(",", ":"), ensure_ascii=False)
    extra = {"nonce": nonce, "timeStamp": str(ts),
             "tokenSign": (native_token_sign(uid, token, ts)
                           if uid >= 1 and token else ""),
             "User-Agent": _pf["ua"], "appVersion": app_version_for("android")}
    return header_plain, extra


def build_ios_header(identity: Identity, uid: int, token: str, ts_ms: int | None = None):
    ts = ts_ms if ts_ms is not None else now_ms()
    nonce = str(uuid.uuid4()).upper()
    install = identity.app_install_time
    _pf = device_profile(identity, platform="ios")
    m = {
        "osType": "1",
        "DeviceId": identity.device_id,
        "deviceName": identity.device_name,
        "CustomDeviceId": "{}_iOS_sportsWorld_campus".format(identity.device_id),
        "osVersion": identity.os_version,
        "logicPixel": _pf["logic_pixel"],
        "physicPixel": _pf["physic_pixel"],
        "cpuModel": _pf["cpu_model"],
        "appVersion": app_version_for("ios"),

        "isRoot": "0",
        "appInstallTime": install,
        "nonce": nonce,
        "timeStamp": ts,
        "studentId": uid if uid >= 1 else 0,
    }
    if uid >= 1 and token:
        m["uid"] = uid
        m["token"] = token
        m["tokenSign"] = native_token_sign(uid, token, ts)
    header_plain = json.dumps(m, separators=(",", ":"), ensure_ascii=False)
    extra = {"nonce": nonce, "timeStamp": str(ts),
             "tokenSign": native_token_sign(uid, token, ts),
             "User-Agent": _pf["ua"], "appVersion": app_version_for("ios")}
    return header_plain, extra





















SUBMIT_PLATFORMS = ("android",)


IOS_DISABLED_MSG = (
    "iOS 设备已停用：模拟苹果设备的记录被服务端识别的比例很高"
    "（iOS 侧没有真机抓包，UA / 机型 / 安装时间都是推断值）。"
    "请改用 Android 机型 —— 设备池 385 台都是安卓直板机，覆盖 2023 年至今主流型号。"
)

PLATFORM_BLOCK_MSG = (
    "该设备是 iOS 指纹（osType=1），已停用提交。\n"
    "  实测：模拟 Apple 设备被服务端识别的比例远高于安卓 —— iOS 侧没有任何真机\n"
    "  抓包背书，UA / deviceName / 安装时间都是推断值，属于“一条规则捞全表”的硬\n"
    "  特征；安卓侧 header 是 7.3.92 抓包逐字段还原的，所以几乎不出事。\n"
    "  处理：换一台安卓机型再提交（设备池 385 台全是安卓直板机）。\n"
    "        命令行：python swcli.py devices rebind <账号> <安卓设备别名>；\n"
    "        图形界面：设置 → 设备 → 换设备（会先登出旧设备再改绑）。"
)


def submit_platform(identity) -> str:
    return (getattr(identity, "platform", "") or "android").strip().lower()


def submit_block_reason(identity) -> str:
    if submit_platform(identity) in SUBMIT_PLATFORMS:
        return ""
    return PLATFORM_BLOCK_MSG


def build_header_for(identity: Identity, uid: int, token: str,
                     ts_ms: int | None = None):
    if identity.platform == "ios":
        return build_ios_header(identity, uid, token, ts_ms)
    return build_android_header(identity, uid, token, ts_ms)


def flatten_headers(header_plain: str, ua: str = None) -> dict:
    try:
        m = json.loads(header_plain)
    except Exception:
        return {}
    out = {}
    for k, v in m.items():
        if isinstance(v, bool):
            v = "1" if v else "0"
        elif v is None:
            v = ""
        s = str(v)



        try:
            s.encode("latin-1")
        except UnicodeEncodeError:
            continue
        out[str(k)] = s
    if ua:
        out["User-Agent"] = ua
    return out





def rsa_recovered_digest(response_s: str) -> str:
    sig = b64d(response_s)
    size = (_RSA_KEY.n.bit_length() + 7) // 8
    if len(sig) != size:
        raise ValueError("s 长度 %d != %d" % (len(sig), size))
    em = pow(int.from_bytes(sig, "big"), _RSA_KEY.e, _RSA_KEY.n).to_bytes(size, "big")
    if em[0] != 0x00 or em[1] != 0x01:
        raise ValueError("s 不是 PKCS#1 type-1 块: %s" % em[:4].hex())
    i = 2
    while i < len(em) and em[i] == 0xFF:
        i += 1
    if i >= len(em) or em[i] != 0x00:
        raise ValueError("s 缺少 PKCS#1 分隔符")
    tail = em[i + 1:]
    if len(tail) != 32:
        raise ValueError("摘要长度 %d != 32" % len(tail))
    return tail.decode("ascii")


def decrypt_response(raw_text: str, paes_key: bytes):
    try:
        obj = json.loads(raw_text)
    except Exception as e:
        return None, "响应不是合法 JSON: %s" % e

    if isinstance(obj, dict) and "resp" in obj:
        r0 = obj["resp"]
        obj = json.loads(r0) if isinstance(r0, str) else (r0 if r0 is not None else obj)

    if not (isinstance(obj, dict) and all(k in obj for k in ("r", "s", "v"))):
        return obj, "明文响应（非加密）"

    v = obj["v"]
    v = int(v) if not isinstance(v, int) else v
    if v != 101:
        return None, "响应版本错误: %s != 101" % v

    expected = rsa_recovered_digest(obj["s"])
    layer1 = aes_decrypt(paes_key, b64d(obj["r"]))
    actual = md5_hex(layer1)
    if actual != expected:
        return None, "响应验签失败: 实际 %s 期望 %s" % (actual, expected)

    plaintext = layer1.decode("utf-8", "replace")
    env = json.loads(plaintext)
    if isinstance(env, dict) and isinstance(env.get("d"), str):
        outer = json.loads(aes_decrypt(paes_key, b64d(env["d"])))
    else:
        outer = env
    if isinstance(outer, dict) and isinstance(outer.get("data"), str):
        business = json.loads(b64d(outer["data"]))
    else:
        business = outer
    return business, None





def selftest():
    ok = True
    print("=" * 72)
    print("自检 1 · fold32")
    for s, exp in [("nhang.school", 0x61297d61), ("5K0E8400-E29", 0x203a324c),
                   ("597DEA1AFB49", 0x363a323c), ("86123.456789", 0x3d2f3d3e)]:
        got = fold32(s)
        flag = got == exp
        ok &= flag
        print("  %s fold32(%-16r) = %#010x" % ("OK " if flag else "!! ", s, got))

    print("自检 2 · derive_paes_key")
    k = derive_paes_key("nhang.school", "5K0E8400-E29", "597DEA1AFB49", "86123.456789")
    flag = k.hex() == "faaed5a4d99af386a7d3f5d109071f13"
    ok &= flag
    print("  %s pAesKey = %s" % ("OK " if flag else "!! ", k.hex()))

    print("自检 3 · AES-128-CBC/IV=0 测试向量")
    ct = aes_encrypt(b"9876543210abcdef", b"hello world, this is a test!!")
    flag = ct.hex() == "c4cf3b785dd429f0d80254ad853d92e1295bc6969a5f029dd83b939da9566c78"
    ok &= flag
    print("  %s AES 向量" % ("OK " if flag else "!! "))

    print("自检 4 · keyDataFour 格式")
    four = normalize_key_data("{:.6f}".format(1788958186123.4568))
    flag = four == "86123.456787"
    ok &= flag
    print("  %s keyDataFour = %r" % ("OK " if flag else "!! ", four))

    print("自检 5 · tokenSign（公开版测试向量）")
    cases = [
        (13056447, "TOKENABC", 1788958186123, "4a8d163186d91ac7b539a7bb07d457ba"),
    ]
    for uid, tok, ts, exp in cases:
        got = native_token_sign(uid, tok, ts)
        flag = got == exp
        ok &= flag
        print("  %s tokenSign(uid=%d, ts=%d)" % ("OK " if flag else "!! ", uid, ts))

    print("自检 6 · 信封构造 + 本地回解闭环")
    sess = EnvelopeSession(first_ms=1788958186123)
    env_js, meta = sess.build_envelope('{"a":1}', "insert")
    env = json.loads(env_js)
    back = aes_decrypt(meta["req_key"].encode(), b64d(env["d"]))
    flag = (back == meta["container"] and md5_hex(back) == env["h"]
            and len(b64d(env["k"])) == 128)
    ok &= flag
    print("  %s d 回解 == container, h == MD5(container), k == 128B" % ("OK " if flag else "!! "))

    print("自检 7 · 响应解密链（自造响应）")
    inner = json.dumps({"error": 10000, "data": {"uid": 12345}},
                       separators=(",", ":"))
    layer2 = json.dumps({"data": b64e(inner.encode()), "timeStamp": 1},
                        separators=(",", ":"))
    inner_env = '{"k":"x","p":101,"d":"%s","h":"y","t":0}' % b64e(
        aes_encrypt(sess.paes_key, layer2.encode()))
    r_b64 = b64e(aes_encrypt(sess.paes_key, inner_env.encode()))

    from Crypto.PublicKey import RSA as _R
    from Crypto.Cipher import PKCS1_v1_5 as _P
    tmp = _R.generate(1024)
    em = bytes([0, 1]) + b"\xff" * (128 - 3 - 32) + b"\x00" + md5_hex(inner_env).encode()
    s_sig = _P.new(tmp).encrypt  
    d_key = tmp.d
    sig = pow(int.from_bytes(em, "big"), d_key, tmp.n).to_bytes(128, "big")
    raw = json.dumps({"r": r_b64, "s": b64e(sig), "v": 101}, separators=(",", ":"))

    import swclient  
    old = globals()["_RSA_KEY"]
    globals()["_RSA_KEY"] = tmp.publickey()
    biz, err = decrypt_response(raw, sess.paes_key)
    globals()["_RSA_KEY"] = old
    flag = (err is None and biz and biz.get("data", {}).get("uid") == 12345)
    ok &= bool(flag)
    print("  %s 响应解密链闭环 (uid=12345)" % ("OK " if flag else "!! "))

    print("=" * 72)
    print("汇总: %s" % ("全部通过" if ok else "存在失败项"))
    print("=" * 72)
    return ok


if __name__ == "__main__":
    selftest()
