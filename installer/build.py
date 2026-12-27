from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NSI = os.path.join(HERE, "sw-control.nsi")
DIST = os.path.join(ROOT, "dist", "sw-control")
OUT = os.path.join(HERE, "out")
DEFAULT_NSIS = [
    r"C:\Program Files (x86)\NSIS\makensis.exe",
    r"C:\Program Files\NSIS\makensis.exe",
    shutil.which("makensis") or "",
]


def version() -> str:
    import re
    src = open(os.path.join(ROOT, "gui_qt.py"), encoding="utf-8").read()
    m = re.search(r'^APP_VERSION\s*=\s*"v?([\d.]+)"', src, re.M)
    if not m:
        sys.exit("读不到 gui_qt.py 的 APP_VERSION")
    return m.group(1)


def check_dist() -> int:
    exe = os.path.join(DIST, "sw-control.exe")
    if not os.path.exists(exe):
        sys.exit("dist/sw-control/sw-control.exe 不存在，先跑 PyInstaller")
    if os.path.isdir(os.path.join(DIST, "data")):
        sys.exit("dist/sw-control/data 还在：运行时数据不能进安装包，先删掉再编译")
    n = 0
    for _, _, files in os.walk(DIST):
        n += len(files)
    return n


def find_nsis(hint: str | None) -> str:
    for p in ([hint] if hint else []) + DEFAULT_NSIS:
        if p and os.path.exists(p):
            return p
    sys.exit("找不到 makensis.exe，用 --nsis 指定路径")


def ensure_license_utf16() -> None:
    src = os.path.join(HERE, "LICENSE.txt")
    dst = os.path.join(HERE, "LICENSE_utf16.txt")
    text = open(src, encoding="utf-8").read().replace("\n", "\r\n")
    open(dst, "wb").write(b"\xff\xfe" + text.encode("utf-16-le"))


def ensure_bom() -> None:
    data = open(NSI, "rb").read()
    if not data.startswith(b"\xef\xbb\xbf"):
        open(NSI, "wb").write(b"\xef\xbb\xbf" + data)


def ensure_welcome(ver: str) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as e:
        print("  [warn] 没装 Pillow，跳过欢迎图版本更新（沿用现有 welcome.bmp）：%s" % e)
        return
    W, H = 164, 314
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / float(H - 1)
        r = round(10 + (4 - 10) * t)      
        g = round(26 + (90 - 26) * t)
        b = round(64 + (160 - 64) * t)
        for x in range(W):

            px[x, y] = (30, 80, 150) if ((x - (y - 5)) % 26) < 7 else (r, g, b)
    d = ImageDraw.Draw(im)
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

    def _font(names, size):
        for nm in names:
            p = os.path.join(fonts_dir, nm)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
        return ImageFont.load_default()

    fb = _font(("segoeuib.ttf", "arialbd.ttf"), 21)
    fr = _font(("segoeui.ttf", "arial.ttf"), 14)
    fs = _font(("segoeui.ttf", "arial.ttf"), 12)
    d.text((16, 204), "sw-control", font=fb, fill=(255, 255, 255))
    d.text((17, 232), "v%s" % ver, font=fr, fill=(190, 215, 255))
    d.text((17, 282), "running tool", font=fs, fill=(150, 185, 235))
    out = os.path.join(HERE, "welcome.bmp")
    im.save(out, "BMP")
    print("欢迎图: %s（v%s）" % (out, ver))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nsis", help="makensis.exe 路径")
    ap.add_argument("--version", help="覆盖版本号（默认读 gui_qt.py）")
    args = ap.parse_args()

    ver = args.version or version()
    n = check_dist()
    os.makedirs(OUT, exist_ok=True)
    ensure_license_utf16()
    ensure_bom()
    ensure_welcome(ver)
    makensis = find_nsis(args.nsis)
    print("NSIS : %s" % makensis)
    print("源目录: %s（%d 个文件）" % (DIST, n))
    print("版本  : %s" % ver)

    cmd = [makensis, "/V2", "/DAPP_VERSION=%s" % ver, NSI]
    rc = subprocess.call(cmd, cwd=HERE)
    if rc != 0:
        sys.exit("makensis 失败，退出码 %d" % rc)

    out = os.path.join(OUT, "sw-control-setup-v%s.exe" % ver)
    if not os.path.exists(out):
        sys.exit("没找到产物：%s" % out)
    size = os.path.getsize(out) / 1048576
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()
    print("\n产物: %s" % out)
    print("大小: %.1f MB" % size)
    print("SHA256: %s" % sha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
