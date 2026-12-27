import base64, hashlib, json, uuid, time, struct, random, string, sys, os
import urllib.request, urllib.parse, urllib.error
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad
from io import BytesIO
from PIL import Image




os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np



import swclient as _swc




HOST = "https://run.gxapp.iydsj.com"
GEE_HOST = "https://gcaptcha4.geetest.com"
STATIC_HOST = "https://static.geetest.com/"

UA_IOS = _swc.UA_IOS
UA_WEB = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"















LOGIN_HEADER_ENV = "SW_LOGIN_HEADER"


def _read_setting(key, default=None):
    try:
        import paths
        with open(os.path.join(paths.data_dir(), "settings.json"),
                  encoding="utf-8") as f:
            s = json.load(f)
        return s.get(key, default) if isinstance(s, dict) else default
    except Exception:
        return default


def login_header_mode(identity=None) -> str:
    mode = (os.environ.get(LOGIN_HEADER_ENV) or "").strip().lower()
    if not mode:
        mode = str(_read_setting("login_header", "auto") or "auto").strip().lower()
    if mode in ("ios", "android"):




        if mode == "ios" and \
                (getattr(identity, "platform", "") or "android").lower() != "ios":
            return "android"
        return mode
    plat = (getattr(identity, "platform", "") or "android").lower()
    return "ios" if plat == "ios" else "android"

KEYDATA_ONE = "nhang.school"
KEYDATA_TWO = "5K0E8400-E29"
KEYDATA_THREE = "597DEA1AFB49"

CAPTCHA_ID = "8c065103d81f5fd3efec8ad3e3a84c30"

RSA_PUB_PEM = """-----BEGIN PUBLIC KEY-----
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQC5pqlTzsGNZk1RxhH4O4x3JNTD
V7FbVH66mPfW5v1tnIy4ty7xv8DGMG4Zn/TvstwlJWeYOADHdi8uF21lJaBvzvPt
VEhifHXZq825fI9hGYtDoaVQmCN/Nfs2dKmt89XDrhtl3SZxO6TumOCTQt+5oqjF
2Jo3o1YtkAyGzjaJnwIDAQAB
-----END PUBLIC KEY-----"""

SALT_ALPHABET = "+kot8A*B45jF6CD@a!UVWubcdKLZ{efgMpNOxyz01PQ}Rn)Tvw23XYh(iG7rsEqJHI9+Slm/"
TOKEN_SIGN_SUFFIX = "2slhe02lsfiwowlcixisla_sls-_slaor"


GT4_LIMBS = [
    134982529, 254232810, 164556709, 234907349, 134685994, 35463984, 258277946, 12518857,
    44638621, 93783641, 212253739, 62792472, 186688352, 109500232, 182488077, 261196188,
    26354094, 103248217, 106891695, 165771045, 41530993, 263704736, 111785174, 12753611,
    232116673, 155524985, 218291229, 122452343, 248250238, 118739550, 251169095, 129059733,
    149835464, 5498868, 71719731, 154456417, 49635,
]




def c_string_bytes(s):
    b = s.encode('utf-8')
    idx = b.find(b'\x00')
    return b[:idx] if idx >= 0 else b

def fold32(value):
    h = 0
    for c in c_string_bytes(value):
        h = (((h & 0x00FFFFFF) << 8) | c) ^ (h >> 24)
    return h & 0xFFFFFFFF

def ror32(val, bits):
    return ((val >> bits) | (val << (32 - bits))) & 0xFFFFFFFF

def derive_paes_key(one, two, three, four):
    a = fold32(one); b = fold32(two); c = fold32(three); d = fold32(four)
    w9 = c ^ a
    w10 = w9 ^ ror32(w9, 24)
    w9 = w10 ^ ror32(w9, 8)
    w10 = w9 ^ b
    w9 ^= d
    w8 = d ^ b
    w11 = w8 ^ ror32(w8, 24)
    w8 = w11 ^ ror32(w8, 8)
    w11 = w8 ^ a
    w8 ^= c
    w12 = w8 & w10
    w11 ^= w12
    w12 = w8 | w9
    w8 ^= w9
    w10 ^= w12
    w8 = w10 ^ (~w8 & 0xFFFFFFFF)
    w12 = w8 ^ w11
    w8 |= w11
    w8 ^= w10
    w10 = w12 & (~w10 & 0xFFFFFFFF)
    w9 ^= w10
    return struct.pack('<IIII', w9, w8, w12, w11)




def aes_encrypt(key, plaintext, iv=b'\x00'*16):
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return cipher.encrypt(pad(plaintext, AES.block_size))

def aes_decrypt(key, ciphertext, iv=b'\x00'*16):
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return unpad(cipher.decrypt(ciphertext), AES.block_size)

def md5_hex(data):
    return hashlib.md5(data).hexdigest()

def b64e(data):
    return base64.b64encode(data).decode()

def b64d(s):
    return base64.b64decode(s)




def random_req_key():
    return ''.join(random.choice(SALT_ALPHABET) for _ in range(16))

def normalize_key_data(value):
    b = value.encode('utf-8')
    if len(b) <= 7:
        missing = 12 - len(b)
        return value + ''.join(random.choices(string.ascii_letters + string.digits, k=missing))
    elif len(b) >= 13:
        return value[-12:]
    return value

class EnvelopeSession:
    def __init__(self):
        now_ms = int(time.time() * 1000)


        formatted = "{:.6f}".format(float(now_ms))
        self.key_data_four = normalize_key_data(formatted)
        self.paes_key = derive_paes_key(KEYDATA_ONE, KEYDATA_TWO, KEYDATA_THREE, self.key_data_four)
        self.rsa_key = RSA.import_key(RSA_PUB_PEM)
    
    def build_envelope(self, plaintext, order="insert", ts_ms=None):
        now_ms = ts_ms if ts_ms is not None else int(time.time() * 1000)
        container_data = b64e(plaintext.encode())
        container = json.dumps({
            "data": container_data,
            "timeStamp": now_ms,
            "platform": 1,
            "keyDataOne": KEYDATA_ONE,
            "keyDataTwo": KEYDATA_TWO,
            "keyDataThree": KEYDATA_THREE,
            "keyDataFour": self.key_data_four,
        }, separators=(',', ':'))
        
        req_key = random_req_key()
        d = b64e(aes_encrypt(req_key.encode(), container.encode()))
        h = md5_hex(container.encode())
        cipher_rsa = PKCS1_v1_5.new(self.rsa_key)
        k = b64e(cipher_rsa.encrypt(req_key.encode()))
        

        if order == "observed":
            env = json.dumps({"k": k, "p": 101, "d": d, "h": h, "t": 0}, separators=(',', ':'))
        else:
            env = json.dumps({"d": d, "h": h, "k": k, "p": 101, "t": 0}, separators=(',', ':'))
        return env, now_ms




def build_ios_header(uid=-1, token="", identity=None):
    if identity is not None:

        device_id = identity.device_id or uuid.uuid4().hex
        install = identity.app_install_time or (int(time.time() * 1000) - 3 * 86400000)
        dev_name = identity.device_name or "iPhone"
        os_ver = identity.os_version or "18.1"
    else:
        device_id = uuid.uuid4().hex
        install = int(time.time() * 1000) - 3 * 86400000
        dev_name = "iPhone"
        os_ver = "18.1"
    ts = int(time.time() * 1000)
    



    _pf = _swc.device_profile(identity, platform="ios") if identity is not None else {
        "cpu_model": "arm64",
        "logic_pixel": _swc._IOS_SCREEN_DEFAULT[0],
        "physic_pixel": _swc._IOS_SCREEN_DEFAULT[1],
        "ua": _swc.build_ua("ios", "iPhone", "18.0", _swc.app_version_for("ios")),
    }
    m = {}
    m["osType"] = "1"
    m["DeviceId"] = device_id
    m["deviceName"] = dev_name
    m["CustomDeviceId"] = f"{device_id}_iOS_sportsWorld_campus"
    m["osVersion"] = os_ver
    m["logicPixel"] = _pf["logic_pixel"]
    m["physicPixel"] = _pf["physic_pixel"]
    m["cpuModel"] = _pf["cpu_model"]
    m["appVersion"] = _swc.app_version_for("ios")

    m["isRoot"] = "0"
    m["appInstallTime"] = install
    nonce = str(uuid.uuid4()).upper()
    m["nonce"] = nonce
    m["timeStamp"] = ts
    m["studentId"] = uid if uid >= 1 else 0
    if uid >= 1 and token:
        m["uid"] = uid
        m["token"] = token
        query = f"timeStamp={ts}&token={token}&uid={uid}"
        m["tokenSign"] = md5_hex((query + TOKEN_SIGN_SUFFIX).encode())
    
    header_plain = json.dumps(m, separators=(',', ':'))
    extra = {"nonce": nonce, "timeStamp": str(ts)}
    if uid >= 1 and token:
        extra["tokenSign"] = md5_hex(f"timeStamp={ts}&token={token}&uid={uid}{TOKEN_SIGN_SUFFIX}".encode())
    else:
        extra["tokenSign"] = ""
    return header_plain, extra




def decrypt_response(raw_text, session):
    try:
        resp = json.loads(raw_text)
    except:
        return None, raw_text[:200]
    
    if "resp" in resp:
        if isinstance(resp["resp"], str):
            resp = json.loads(resp["resp"])
        elif resp["resp"] is not None:
            resp = resp["resp"]
    
    if not all(k in resp for k in ["r", "s", "v"]):
        return resp, raw_text[:200]
    
    key = session.paes_key
    r_bytes = b64d(resp["r"])
    
    try:
        layer1 = aes_decrypt(key, r_bytes)
    except Exception as e:
        return None, f"第一层AES解密失败: {e}"
    
    layer1_text = layer1.decode('utf-8', errors='replace')
    env = json.loads(layer1_text)
    

    if "d" in env:
        try:
            layer2 = aes_decrypt(key, b64d(env["d"]))
            outer = json.loads(layer2)
        except:
            outer = env
    else:
        outer = env
    

    if "data" in outer and isinstance(outer["data"], str):
        try:
            business = json.loads(b64d(outer["data"]))
        except:
            business = outer
    else:
        business = outer
    
    return business, None




def http_get(url, headers=None):
    req = urllib.request.Request(url, method='GET')
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, resp.read()

def http_post(url, data, headers=None):
    if isinstance(data, str):
        data = data.encode()
    req = urllib.request.Request(url, data=data, method='POST')
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()




def gee_rsa_public_key():
    n = 0
    for limb in reversed(GT4_LIMBS):
        n = n * (1 << 28) + limb
    return (n, 65537)

def gt4_rsa_encrypt(plaintext_str):
    n, e = gee_rsa_public_key()

    key_size = (n.bit_length() + 7) // 8
    msg = plaintext_str.encode()
    pad_len = key_size - len(msg) - 3
    em = b'\x00\x02' + bytes([random.randint(1, 255) for _ in range(pad_len)]) + b'\x00' + msg
    m = int.from_bytes(em, 'big')
    c = pow(m, e, n)
    return c.to_bytes(key_size, 'big').hex()

def get_str_16():
    result = []
    for _ in range(4):
        v = int(65536.0 * (1.0 + random.random()))
        s = format(v, 'x')
        result.append(s[1:5])
    return ''.join(result)

def get_pow_nonce(pow_msg_base):
    attempts = 0
    while True:
        nonce = ''.join(random.choice('9876543210abcdef') for _ in range(16))
        h = hashlib.sha256((pow_msg_base + nonce).encode()).hexdigest()
        attempts += 1
        if h.startswith("00"):
            print(f"  [GT4] PoW 完成 ({attempts} 次尝试)")
            return nonce

def aes_o(plaintext, str16):
    ct = aes_encrypt(str16.encode(), plaintext.encode(), iv=b'0'*16)
    return ct.hex()

def jsonp_parse(text):
    start = text.index('(')
    end = text.rindex(')')
    return json.loads(text[start+1:end])

def _fft_valid_corr(a, b):
    bh, bw = b.shape
    shape = (a.shape[0] + bh - 1, a.shape[1] + bw - 1)
    fa = np.fft.rfft2(a, shape)
    fb = np.fft.rfft2(b[::-1, ::-1], shape)     
    full = np.fft.irfft2(fa * fb, shape)
    return full[bh - 1:a.shape[0], bw - 1:a.shape[1]]


def gt4_slide_distance(bg_png, slice_png, ypos=None):
    from collections import deque

    def load_gray(png):
        arr = np.array(Image.open(BytesIO(png)).convert('RGBA'), dtype=np.float32)
        r, g, b, a = arr[:,:,0], arr[:,:,1], arr[:,:,2], arr[:,:,3]
        r = r * (a / 255.0); g = g * (a / 255.0); b = b * (a / 255.0)
        return (r * 299 + g * 587 + b * 114) / 1000.0

    bg_gray = load_gray(bg_png)
    sl_gray = load_gray(slice_png)


    def gauss_blur(img):
        sigma = 1.1
        k = np.exp(-np.arange(-2, 3)**2 / (2 * sigma * sigma))
        k = k / k.sum()
        tmp = np.apply_along_axis(lambda m: np.convolve(m, k, mode='same'), 1, img)
        return np.apply_along_axis(lambda m: np.convolve(m, k, mode='same'), 0, np.asarray(tmp))

    def canny(img, low=100.0, high=200.0):
        h, w = img.shape
        p = np.pad(img, 1, mode='reflect')

        gy = (-p[0:-2,0:-2] - 2*p[0:-2,1:-1] - p[0:-2,2:]
              + p[2:,0:-2] + 2*p[2:,1:-1] + p[2:,2:])
        gx = (-p[0:-2,0:-2] - 2*p[1:-1,0:-2] - p[2:,0:-2]
              + p[0:-2,2:] + 2*p[1:-1,2:] + p[2:,2:])
        mag = np.hypot(gx, gy)
        ang = (np.degrees(np.arctan2(gy, gx)) % 180) // 45

        nms = np.zeros_like(mag)
        dirs = [(0,-1), (-1,1), (-1,0), (-1,-1)]
        y1, x1 = slice(1, h-1), slice(1, w-1)
        m0 = mag[y1, x1]
        for d, (dy, dx) in enumerate(dirs):
            mask = (ang[y1, x1] == d)
            m1 = np.roll(mag, (-dy, -dx), axis=(0,1))[y1, x1]
            m2 = np.roll(mag, (dy, dx), axis=(0,1))[y1, x1]
            keep = mask & (m0 >= m1) & (m0 >= m2)
            nms[y1, x1][keep] = m0[keep]

        strong = nms >= high
        weak = (nms >= low) & (nms < high)
        out = np.zeros((h, w), dtype=np.uint8)
        out[strong] = 255
        dq = deque(zip(*np.where(strong)))
        while dq:
            y, x = dq.popleft()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and weak[ny, nx] and out[ny, nx] == 0:
                        out[ny, nx] = 255
                        dq.append((ny, nx))
        return out.astype(np.float64) * 255.0

    bg_edge = canny(gauss_blur(bg_gray))
    sl_edge = canny(gauss_blur(sl_gray))
    if (sl_edge > 0).sum() < 10:
        return 0  


    sh, sw = sl_edge.shape
    n = float(sh * sw)
    t_mean = float(sl_edge.mean())
    t_var = float(((sl_edge - t_mean) ** 2).sum())
    if t_var <= 1e-6:
        return 0
    ones = np.ones((sh, sw), dtype=np.float32)
    corr = _fft_valid_corr(bg_edge, sl_edge)
    s1 = _fft_valid_corr(bg_edge, ones)
    s2 = _fft_valid_corr(bg_edge * bg_edge, ones)
    var_i = s2 - s1 * s1 / n
    with np.errstate(divide='ignore', invalid='ignore'):
        score = (corr - t_mean * s1) / np.sqrt(np.maximum(var_i, 1e-6) * t_var)
        score = np.where(np.isfinite(score), score, 0.0)


    try:
        _y = int(ypos) if ypos is not None else -1
    except (TypeError, ValueError):
        _y = -1
    if 0 <= _y < score.shape[0]:
        _band = score[max(0, _y - 2):min(score.shape[0], _y + 3)]
        _row = _band.mean(axis=0)
        if float(_row.max()) > 0.05:
            return int(np.argmax(_row))
    best = np.unravel_index(int(np.argmax(score)), score.shape)
    return int(best[1])

class SlideCancelled(Exception):
    pass


def solve_gt4(distance_picker=None):
    last_err = None
    for attempt in range(1, 4):
        try:
            return _solve_gt4_once(distance_picker=distance_picker)
        except SlideCancelled:
            raise                       
        except Exception as e:
            last_err = e
            print(f"[GT4] 第 {attempt} 次失败: {str(e)[:120]}")
            if attempt < 3:

                time.sleep(random.uniform(1.5, 4.0))
    raise Exception(f"GT4 连续 3 次失败: {last_err}")


def _solve_gt4_once(distance_picker=None):
    challenge = uuid.uuid4().hex
    callback = f"geetest_{int(time.time()*1000)}"
    

    load_url = f"{GEE_HOST}/load?callback={callback}&captcha_id={CAPTCHA_ID}&challenge={challenge}&client_type=web&risk_type=slide&lang=zh"
    print("[GT4] 请求 /load...")
    status, raw = http_get(load_url, {"User-Agent": UA_WEB})
    text = raw.decode()
    data = jsonp_parse(text)["data"]
    
    bg = data["bg"]
    slice_img = data["slice"]
    lot_number = data["lot_number"]
    payload = data["payload"]
    process_token = data["process_token"]
    pow_detail = data["pow_detail"]
    
    print(f"[GT4] lot_number={lot_number}")
    

    print("[GT4] 下载滑块图片...")
    _, bg_png = http_get(f"{STATIC_HOST}{bg}", {"User-Agent": UA_WEB})
    _, sl_png = http_get(f"{STATIC_HOST}{slice_img}", {"User-Agent": UA_WEB})
    


    _ypos = data.get("ypos")
    if distance_picker is not None:


        try:
            _guess = gt4_slide_distance(bg_png, sl_png, ypos=_ypos)
        except Exception:
            _guess = 0
        print(f"[GT4] 手动模式：自动识别参考距离 {_guess}，等待用户调整…")
        dist = int(distance_picker(bg_png, sl_png, _ypos, _guess) or 0)
        if dist <= 0:
            raise SlideCancelled("手动滑块已取消")
        print(f"[GT4] 手动选择距离: {dist}")
    else:
        dist = gt4_slide_distance(bg_png, sl_png, ypos=_ypos)
        print(f"[GT4] 缺口距离: {dist}")
    

    pow_base = f"{pow_detail.get('version','')}|{pow_detail.get('bits','')}|{pow_detail.get('hashfunc','')}|{pow_detail.get('datetime','')}|{CAPTCHA_ID}|{lot_number}||"
    pow_nonce = get_pow_nonce(pow_base)
    pow_msg = pow_base + pow_nonce
    pow_sign = hashlib.sha256(pow_msg.encode()).hexdigest()
    

    str16 = get_str_16()
    userresponse = dist / 1.0059466666666665 + 2.0
    
    lf = lambda a, b: lot_number[a:b]
    plaintext = json.dumps({
        "setLeft": dist,
        "passtime": 1887,
        "userresponse": userresponse,
        "device_id": "",
        "lot_number": lot_number,
        "pow_msg": pow_msg,
        "pow_sign": pow_sign,
        "geetest": "captcha",
        "lang": "zh",
        "ep": "123",
        "biht": "1426265548",
        "gee_guard": {"roe": {"aup": "3", "sep": "3", "egp": "3", "auh": "3", "rew": "3", "snh": "3", "res": "3", "cdc": "3"}},
        "YciC": "P3Vn",
        lf(26, 30) + lf(7, 11): lf(6, 14),
        "em": {"ph": 0, "cp": 0, "ek": "11", "wd": 1, "nt": 0, "si": 0, "sc": 0},
    }, separators=(',', ':'))
    
    r_hex = gt4_rsa_encrypt(str16)
    i_hex = aes_o(plaintext, str16)
    w = i_hex + r_hex
    

    cb = f"geetest_{int(time.time()*1000)}"
    verify_url = f"{GEE_HOST}/verify?callback={cb}&captcha_id={CAPTCHA_ID}&client_type=web&lot_number={urllib.parse.quote(lot_number)}&risk_type=slide&payload={urllib.parse.quote(payload)}&process_token={urllib.parse.quote(process_token)}&payload_protocol=1&pt=1&w={urllib.parse.quote(w)}"
    
    print("[GT4] 请求 /verify...")
    status, raw = http_get(verify_url, {"User-Agent": UA_WEB})
    text = raw.decode()
    root = jsonp_parse(text)
    
    if root.get("status") != "success":
        raise Exception(f"GT4 verify 失败: {text[:200]}")
    
    data_obj = root.get("data", {})
    seccode = data_obj.get("seccode")
    if not seccode:

        raise Exception(f"GT4 verify 无 seccode: {text[:300]}")
    creds = {
        "lotNumber": seccode["lot_number"],
        "captchaOutput": seccode["captcha_output"],
        "passToken": seccode["pass_token"],
        "genTime": seccode["gen_time"],
    }
    print(f"[GT4] 验证成功! lot={creds['lotNumber']}")
    return creds




def send_envelope_request(session, method, url, body_plain, extra_headers=None, identity=None):
    plat = login_header_mode(identity)
    ident = identity if identity is not None else _swc.Identity(platform=plat)
    if plat == "ios":
        header_plain, header_extra = build_ios_header(identity=ident)
    else:


        header_plain, header_extra = _swc.build_android_header(ident, 0, "")

    header_env, header_ts = session.build_envelope(header_plain, "observed")
    

    body_env, _ = session.build_envelope(body_plain, "insert", header_ts + 1)
    


    _pf = _swc.device_profile(ident, platform=plat)
    headers = _swc.flatten_headers(header_plain, _pf.get("ua") or UA_IOS)



    headers.setdefault("Content-Type", "application/json")
    headers.setdefault("Accept", "application/json")
    headers["headerSign"] = header_env
    for _k, _v in (header_extra or {}).items():
        headers.setdefault(_k, _v)
    if extra_headers:
        headers.update(extra_headers)
    
    status, raw = http_post(url, body_env, headers)
    raw_text = raw.decode()
    
    print(f"  HTTP {status} | 响应 {len(raw_text)} 字节")
    
    biz, err = decrypt_response(raw_text, session)
    if err and biz is None:
        print(f"  ❌ 解密失败: {err}")
        return None
    if biz is None:
        print(f"  明文响应: {err}")
        return json.loads(err) if err.startswith('{') else None
    
    print(f"  业务响应: {json.dumps(biz, ensure_ascii=False)[:200]}")
    return biz




def login(username, password, identity=None, auto_slide=True,
          slide_picker=None, info=None):
    session = EnvelopeSession()
    _plat = login_header_mode(identity)      
    print(f"keyDataFour = {session.key_data_four}")
    print(f"pAesKey = {session.paes_key.hex()}")
    print(f"登录头平台 = {_plat}")
    if identity is not None:
        print(f"设备身份: platform={identity.platform} device_id={identity.device_id} "
              f"device_name={identity.device_name} os={identity.os_version}")
    

    print("\n" + "="*60)
    print("Step 1: checkGeeUse (免验证码探测)")
    print("="*60)
    body = json.dumps({
        "username": username,
        "uuid": str(uuid.uuid4()),
        "unid": 0,
        "type": 2,
    }, separators=(',', ':'))
    
    biz = send_envelope_request(session, "POST", f"{HOST}/api/v65/security/checkGeeUse",
                                body, identity=identity)
    if biz is None:
        print("❌ checkGeeUse 失败")
        return None
    
    skip = biz.get("data", False)
    print(f"  checkGeeUse data={skip} ({'免验证码' if skip else '需要滑块验证'})")
    
    uuid_value = str(uuid.uuid4())
    
    if not skip:

        print("\n" + "="*60)
        print("Step 2: GT4 滑块验证")
        print("="*60)
        if not auto_slide:
            if slide_picker is None:

                print("  ⏭ 需要滑块验证，但「登录自动过滑块」已关闭")
                if isinstance(info, dict):
                    info["need_captcha"] = True
                return None
            try:
                creds = solve_gt4(distance_picker=slide_picker)
            except SlideCancelled as e:
                print(f"  ⏹ {e}")
                if isinstance(info, dict):
                    info["cancel_captcha"] = True
                return None
            except Exception:


                if isinstance(info, dict):
                    info["slide_failed"] = True
                raise
        else:
            try:
                creds = solve_gt4()
            except Exception:
                if isinstance(info, dict):
                    info["slide_failed"] = True
                raise
        

        print("\n" + "="*60)
        print("Step 3: geevalidate (提交滑块凭证)")
        print("="*60)
        gv_body = json.dumps({
            "lotNumber": creds["lotNumber"],
            "captchaOutput": creds["captchaOutput"],
            "passToken": creds["passToken"],
            "genTime": creds["genTime"],
            "isOffline": False,







            "osType": 1,
            "businessType": 0,
            "uuid": uuid_value,
            "username": username,
        }, separators=(',', ':'))
        
        biz = send_envelope_request(session, "POST", f"{HOST}/api/v70270/security/geevalidate",
                                    gv_body, identity=identity)
        if biz is None:
            print("❌ geevalidate 失败")
            return None
        
        err = biz.get("error")
        if err == 10000:
            print("  ✅ geevalidate 验证通过")
        elif err == 10003:
            print("  ❌ geevalidate 验证失败(10003)")
            return None
        else:
            print(f"  ⚠️ geevalidate error={err}，继续尝试登录")
        

        time.sleep(random.uniform(1.2, 3.5))
    

    print("\n" + "="*60)
    print("Step 4: login")
    print("="*60)
    _dev_name = identity.device_name if identity is not None else (
        "iPhone" if _plat == "ios" else "Android")
    _os_ver = identity.os_version if identity is not None else (
        "18.1" if _plat == "ios" else "14")
    login_body = json.dumps({
        "device_model": _dev_name,
        "os_version": _os_ver,
        "mac_address": "",
        "imei": "",
        "loginType": 0,
        "username": username,
        "password": password,
        "uuid": uuid_value,



        "osType": "0",
    }, separators=(',', ':'))
    
    credential = b64e(f"{username}:{password}".encode())
    extra = {"Authorization": f"Basic {credential}"}
    
    biz = send_envelope_request(session, "POST", f"{HOST}/api/v70100/login",
                                login_body, extra, identity=identity)
    if biz is None:
        print("❌ login 失败")
        return None
    
    err = biz.get("error")
    if err == 10000:
        data = biz.get("data", {})
        uid = data.get("uid", 0)
        token = data.get("token", "")
        unid = data.get("unid", "0")
        name = data.get("name", "")
        print(f"\n{'='*60}")
        print(f"✅ 登录成功!")
        print(f"  uid   = {uid}")
        print(f"  token = {token}")
        print(f"  unid  = {unid}")
        print(f"  name  = {name}")
        print(f"{'='*60}")
        return {"uid": uid, "token": token, "unid": unid, "name": name}
    else:
        print(f"❌ 登录失败: error={err} message={biz.get('message','')}")
        print(f"  完整响应: {json.dumps(biz, ensure_ascii=False)}")
        return None




if __name__ == '__main__':

    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        print("❌ 需要 Pillow 和 numpy: pip install Pillow numpy")
        sys.exit(1)
    

    if len(sys.argv) >= 3:
        user = sys.argv[1]
        passwd = sys.argv[2]
    else:
        print("\n运动世界校园 - 自动登录工具")
        print("用法: python auto_login.py <手机号> <密码>")
        print("示例: python auto_login.py 13800138000 mypassword123\n")
        user = input("手机号: ").strip()
        passwd = input("密码: ").strip()
    
    print(f"\n开始登录: {user}")
    result = login(user, passwd)
    
    if result:

        import paths
        sess = os.path.join(paths.data_dir(), "session.json")
        with open(sess, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n会话已保存到 {sess}")
