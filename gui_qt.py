import os
import re
import sys
import time
import json
import random
import socket
import subprocess
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import paths  
import gui  
import pace_units  
import swcli  
import swmode  

from PySide6.QtCore import (Qt, QTimer, QDateTime, QDate, QUrl, QObject, Slot,
                            QTime, Signal, QSize, QPointF, QRectF,
                            QFile, QIODevice, QEvent)
from PySide6.QtGui import (QFont, QColor, QPalette, QIcon, QPixmap, QPainter,
                           QPen, QBrush, QPainterPath, QLinearGradient,
                           QTextCharFormat, QTextCursor, QDesktopServices, QValidator)
from PySide6.QtWidgets import (  
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QCheckBox, QComboBox, QDoubleSpinBox,
    QTextEdit, QFrame, QDialog, QDateTimeEdit, QSizePolicy, QMessageBox,
    QListWidget, QListWidgetItem, QAbstractItemView, QFormLayout, QLayout,
    QCalendarWidget, QTimeEdit, QButtonGroup,
    QProgressBar, QDateEdit, QMenu, QSystemTrayIcon, QStyle,
    QStackedWidget, QStackedLayout, QScrollArea, QSpinBox, QFileDialog,
    QToolButton,
)

def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _elide_mid(s, n=52):
    s = str(s or "")
    if len(s) <= n:
        return s
    head = max(10, n // 2 - 2)
    tail = n - head - 1
    return s[:head] + "…" + s[-tail:]







_NAME_CASE = {
    "REDMI": "Redmi", "XIAOMI": "Xiaomi", "ONEPLUS": "OnePlus",
    "IQOO": "iQOO", "VIVO": "vivo", "REALME": "realme",
    "HONOR": "HONOR", "OPPO": "OPPO", "HUAWEI": "HUAWEI",
    "MOTO": "moto", "SONY": "Sony", "NOTHING": "Nothing",
}


def _norm_name(alias: str) -> str:
    s = str(alias or "").strip()
    if not s:
        return s
    head, sep, rest = s.partition(" ")
    fixed = _NAME_CASE.get(head.upper())
    if fixed and head != fixed:
        return fixed + sep + rest
    return s


def _dev_title(alias: str, d: dict, with_model: bool = True) -> str:
    alias = _norm_name(str(alias or "").strip())
    d = d or {}
    model = str(d.get("device_name") or "").strip()
    brand = str(d.get("brand") or "").strip()
    if not alias:
        if not model:
            return "未命名设备"
        return ("%s %s" % (brand, model)).strip() if brand else model
    if not with_model or not model or model == alias or model in alias:
        return alias
    return "%s（%s）" % (alias, model)




_DEV_DOT = " · "


def _dev_src(d: dict) -> str:
    d = d or {}
    if d.get("_pool"):
        return "池模板"
    if d.get("_custom"):
        return "自定义"
    return "本机"


def _dev_state(who: str, mask_fn) -> str:
    return ("已分配 " + mask_fn(who)) if who else "未分配"





_BRAND_LABEL = {
    "huawei": "华为 HUAWEI", "honor": "荣耀 HONOR",
    "xiaomi": "小米 Xiaomi", "redmi": "红米 Redmi",
    "oppo": "OPPO", "vivo": "vivo", "iqoo": "iQOO",
    "oneplus": "一加 OnePlus", "realme": "realme",
    "apple": "苹果 iPhone", "samsung": "三星 Samsung",
    "meizu": "魅族 Meizu", "motorola": "moto", "nokia": "诺基亚",
    "zte": "中兴 ZTE", "lenovo": "联想 Lenovo", "asus": "华硕 ASUS",
    "blackshark": "黑鲨 BLACKSHARK", "nubia": "努比亚 nubia",
    "sony": "索尼 Sony", "google": "谷歌 Pixel", "tecno": "传音 TECNO",
    "infinix": "传音 Infinix", "nothing": "Nothing", "letv": "乐视",
    "smartisan": "锤子 Smartisan", "gionee": "金立 Gionee",
}




_JUNK_BRANDS = {"0", "-", "none", "null", "unknown", "other", "n/a",
                "未知", "其它", "其他", "未标注"}







_SUBBRAND_HINTS = (
    ("redmi", ("redmi", "红米")),
)


def _brand_key(alias: str, d: dict) -> str:
    d = d or {}
    name = str(alias or "").lower()

    for key, hints in _SUBBRAND_HINTS:
        if any(h in name for h in hints):
            return key
    b = str(d.get("brand") or "").strip().lower()
    if b and b not in _JUNK_BRANDS:
        return b
    blob = ("%s %s %s" % (alias or "", d.get("device_name") or "",
                          d.get("model") or "")).lower()
    for k in _BRAND_LABEL:
        if k in blob:
            return k
    return ""


def _brand_label(key: str) -> str:
    if not key or key == "__none__":
        return "未标注品牌"
    if key in _BRAND_LABEL:
        return _BRAND_LABEL[key]
    return key[:1].upper() + key[1:]


def _fill_brand_filter(pf, devs: dict, all_label: str = "全部品牌") -> None:
    cur = pf.currentData() if pf.count() else ""
    counts = {}
    for alias, d in (devs or {}).items():
        if not isinstance(d, dict):
            continue
        k = _brand_key(alias, d) or "__none__"
        counts[k] = counts.get(k, 0) + 1
    order = {k: i for i, k in enumerate(_BRAND_LABEL)}
    keys = sorted(counts, key=lambda k: (-counts[k], order.get(k, 900), k))
    pf.blockSignals(True)                 
    try:
        pf.clear()
        pf.addItem("%s（%d 台）" % (all_label, sum(counts.values())), "")
        for k in keys:



            if counts.get(k, 0) <= 0:
                continue
            pf.addItem("%s（%d 台）" % (_brand_label(k), counts[k]), k)
        idx = pf.findData(cur) if cur else 0
        pf.setCurrentIndex(idx if idx >= 0 else 0)
    finally:
        pf.blockSignals(False)




CREDIT_BASE_SCORE = 280







































































































APP_VERSION = "v3.0.5"


def _version_tag():
    try:
        name = os.path.basename(sys.executable or "")
    except Exception:
        name = ""
    m = re.search(r"v\d+\.\d+(?:\.\d+)?", name)
    if m:
        return m.group(0)
    return APP_VERSION


VERSION_TAG = _version_tag()
WINDOW_TITLE = "sw-control " + VERSION_TAG


def _icon_path():
    cands = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        cands += [os.path.join(base, "icon.png"), os.path.join(base, "icon.ico")]
    cands += [os.path.join(_app_dir(), "icon.png"),
              os.path.join(_app_dir(), "icon.ico")]
    for p in cands:
        if os.path.exists(p):
            return p
    return ""
LOGO_COLOR = "#0EA5E9"
_ICON_COLOR = "#94A3B8"
_ARROW_CACHE = {}


MAX_ACCTS = 20


def _acct_last_ts(x):
    try:
        return float((x or {}).get("last") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0







_NOTICE_L1A = "本项目完全"
_NOTICE_L1B = "免费；若您付费购买，请立即申请退款并举报商家。"
_NOTICE_L2 = "保守使用，请勿用于违反学校规定的场景。"
SIDE_NOTICE_HTML = _NOTICE_L1A + _NOTICE_L1B + "<br>" + _NOTICE_L2
SIDE_NOTICE_SHA256 = "07bf066f29cd775ae96724d60bde4b560a8fc14acba5719d901a8ee5cf2ba91e"


DEFAULT_WEIGHT_KG = 56.0



NAV_ITEMS = (("dash", "概览", "账号 / 用户 / 统计"),
             ("run", "跑步", "参数配置与提交"),
             ("route", "路线", "画自定义路线（手绘 / 操场混合）"),
             ("indoor", "室内", "室内锻炼 / 步数提交"),
             ("ai", "AI运动", "AI 打卡任务 / 一键完成"),
             ("records", "记录", "按日对账与明细"),
             ("logs", "日志", "实时运行日志"),
             ("settings", "设置", "托盘 / 开机自启 / 日志 / 登录状态"))

PACE_LBL = {"4:00": "4:00（快）", "5:40": "5:40（常用）", "10:00": "10:00（慢）"}




THEMES = {
    "light": dict(
        bg="#F3F6FA", side="#FFFFFF", card="#FFFFFF", border="#E6EBF2",
        text="#0F172A", text2="#475569", text3="#94A3B8",
        primary="#0EA5E9", primaryHi="#0284C7", primaryLo="#0369A1",
        gradA="#2CB5F2", gradB="#0B93DA", gradAH="#1FA9E8", gradBH="#0A86C8",
        onPrimary="#FFFFFF", field="#FFFFFF", fieldBorder="#D8E0EA",
        fieldRO="#F5F7FA", hover="#F0F6FC", sel="#E0F2FE", selText="#0C4A6E",
        chip="#F1F5F9", chipText="#475569", chipBorder="#E6EBF2",
        ok="#10B981", warn="#F59E0B", err="#EF4444",
        logBg="#FBFCFE", logFg="#1F2937", bar="#C9D6E4",
        logTs="#64748B", logInfo="#475569", logOk="#047857",
        logWarn="#B45309", logErr="#DC2626",
        scrim="rgba(15, 23, 42, 150)", heroA="#EAF6FE", heroB="#F7FBFF",
    ),
    "dark": dict(
        bg="#0A111E", side="#0F172A", card="#131C2E", border="#22304A",
        text="#E6EDF7", text2="#93A3B8", text3="#64748B",
        primary="#38BDF8", primaryHi="#0EA5E9", primaryLo="#0284C7",
        gradA="#3FC4F8", gradB="#0E9BDD", gradAH="#57CDFA", gradBH="#18A5E6",
        onPrimary="#04141F", field="#0F1B2E", fieldBorder="#2A3A57",
        fieldRO="#16233A", hover="#182437", sel="#16304C", selText="#7DD3FC",
        chip="#16233A", chipText="#93A3B8", chipBorder="#22304A",
        ok="#34D399", warn="#FBBF24", err="#F87171",
        logBg="#0B1220", logFg="#E6EDF7", bar="#2A3A57",
        logTs="#5B6B80", logInfo="#93A3B8", logOk="#34D399",
        logWarn="#FBBF24", logErr="#F87171",
        scrim="rgba(2, 6, 14, 175)", heroA="#122036", heroB="#16233A",
    ),
}

_QSS_TMPL = """
QMainWindow, QWidget#central, QWidget#contentPane { background: %(bg)s; }
/* ★ QStackedWidget 是 QFrame 子类，不显式给背景时它会按调色板自己画一块底
   （深色主题下就是黑的）。各个页面 widget 是透明的，两栏之间的 spacing、
   卡片外的缝隙全都会透到这一层 —— 用户截图里那条夹在左右栏之间的黑带
   就是这么来的。给它和页面容器都铺上页面底色。 */
QStackedWidget { background: %(bg)s; }
QStackedWidget > QWidget { background: transparent; }
QWidget { color: %(text)s; }
QToolTip { background: %(card)s; color: %(text)s; border: 1px solid %(border)s; padding: 5px 8px; }

/* 侧栏 */
QFrame#side { background: %(side)s; border-right: 1px solid %(border)s; }
QLabel#logo { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
  stop:0 %(gradA)s, stop:1 %(gradB)s); border-radius: 11px; }
QLabel#brandName { font-size: 15px; font-weight: 800; color: %(text)s; }
QLabel#brandSub { font-size: 10px; font-weight: 700; color: %(text3)s; letter-spacing: 1px; }
QLabel#sideSec { font-size: 11px; font-weight: 700; color: %(text3)s; }
QPushButton[kind="nav"] { background: transparent; border: none; border-radius: 9px;
  padding: 9px 12px; text-align: left; font-size: 13px; font-weight: 700; color: %(text2)s; }
QPushButton[kind="nav"]:hover { background: %(hover)s; color: %(text)s; }
QPushButton[kind="nav"]:checked { background: %(sel)s; color: %(selText)s; }
QFrame#acctMini { background: %(chip)s; border: 1px solid %(chipBorder)s; border-radius: 10px; }
QLabel#miniName { font-size: 12px; font-weight: 800; color: %(text)s; }
QLabel#miniSub { font-size: 10px; color: %(text3)s; }
QLabel#sideFoot { font-size: 10px; color: %(text3)s; }
/* 侧栏免费声明（2026-11-15）：浅底 + 左侧主题蓝竖条（用户指定蓝线、不加粗） */
QLabel#sideNotice { background: %(chip)s; border: 1px solid %(chipBorder)s;
  border-left: 3px solid %(primary)s; border-radius: 8px; color: %(text2)s;
  font-size: 11px; padding: 8px 9px; }

/* 右栏地图卡里的「生成中」页（2026-11-15）：不铺地图，只留一个提示窗口 */
QWidget#mapLoadingPane { background: %(bg)s; }
QFrame#mapLoadingBox { background: %(card)s; border: 1px solid %(border)s;
  border-radius: 12px; }
QLabel#mapLoadingTitle { font-size: 14px; font-weight: 700; color: %(text)s; }
QLabel#mapLoadingSub { font-size: 12px; color: %(text3)s; }

/* 顶栏 */
QLabel#pageTitle { font-size: 17px; font-weight: 800; color: %(text)s; }
QLabel#chip { background: %(chip)s; color: %(chipText)s; border: 1px solid %(chipBorder)s;
  border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; }
QLabel#chipOk { background: %(chip)s; color: %(ok)s; border: 1px solid %(ok)s;
  border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; }
QLabel#chipWarn { background: %(chip)s; color: %(warn)s; border: 1px solid %(warn)s;
  border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; }
/* 顶栏信用分徽章（2026-10-30）：金色调，放“就绪”右边
   ★ 2026-11-01：信用分的初始分是 280（满分基准），所以 >=280 = 没被扣过分，
     走下面的 creditChipOk（绿色）；低于 280 = 有过扣分，才用金色提示。 */
QLabel#creditChipOk { background: %(chip)s; color: %(ok)s; border: 1px solid %(ok)s;
  border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; }
QLabel#creditChip { background: %(chip)s; color: %(warn)s; border: 1px solid %(warn)s;
  border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; }
/* 顶栏“当前账号”：整块可点，点了就是切换账号 */
QFrame#acctChip { background: %(chip)s; border: 1px solid %(chipBorder)s; border-radius: 14px; }
QFrame#acctChip:hover { border: 1px solid %(primary)s; background: %(hover)s; }
QLabel#topAv { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
  stop:0 %(gradA)s, stop:1 %(gradB)s); color: %(onPrimary)s;
  border-radius: 12px; font-size: 11px; font-weight: 800; }
QLabel#topAv[on="0"] { background: %(fieldRO)s; color: %(text3)s; }
QLabel#topAcct { color: %(text)s; font-size: 12px; font-weight: 700; }
QLabel#topAcct[on="0"] { color: %(text3)s; font-weight: 600; }

/* 卡片 */
QFrame#card, QFrame#cardTop { background: %(card)s; border: 1px solid %(border)s; border-radius: 14px; }
QLabel#cardTitle { color: %(text)s; font-size: 13px; font-weight: 800; }
QLabel#cardTitle2 { color: %(text)s; font-size: 12px; font-weight: 700; }
QLabel#fld { color: %(text2)s; font-size: 11px; }
QLabel#big { color: %(text)s; font-size: 22px; font-weight: 800; }
QLabel#bigSub { color: %(text3)s; font-size: 10px; }
/* 用户信息卡的值（2026-10-30）：学籍文字长，不能再沿用 22px 的 big，
   否则“2025级国际经济与贸易1班”这种会把整行撑爆。13px/700 一行放得下。 */
QLabel#infoVal { color: %(text)s; font-size: 13px; font-weight: 700; }
QLabel#infoKey { color: %(text3)s; font-size: 11px; }
QLabel#hint { color: %(text3)s; font-size: 11px; }
/* 室内页“当前不可开”警示条（2026-10-30）：黄底黄字，一眼能看到 */
QLabel#indoorWarn { background: %(chip)s; color: %(warn)s; border: 1px solid %(warn)s;
  border-radius: 10px; padding: 9px 12px; font-size: 12px; }
QLabel#ok { color: %(ok)s; font-weight: 700; }
QLabel#no { color: %(err)s; font-weight: 700; }
/* 记录自检徽章：达标 / 存在异常 / 不达标。
   ★ 2026-10-29 补：此前详情弹窗就用了 badgeOk/badgeNo 两个 objectName，
     但 QSS 里从没定义过，等于一直悬空显示默认外观。 */
QLabel#badgeOk { background: %(ok)s; color: #FFFFFF; border-radius: 10px;
  padding: 3px 10px; font-size: 11px; font-weight: 800; }
QLabel#badgeWarn { background: %(warn)s; color: #FFFFFF; border-radius: 10px;
  padding: 3px 10px; font-size: 11px; font-weight: 800; }
QLabel#badgeNo { background: %(err)s; color: #FFFFFF; border-radius: 10px;
  padding: 3px 10px; font-size: 11px; font-weight: 800; }
QLabel#pill { background: %(chip)s; color: %(chipText)s; border: 1px solid %(chipBorder)s;
  border-radius: 10px; padding: 3px 10px; font-size: 11px; font-weight: 700; }
/* 记录行：左侧信息 + 右侧状态胶囊（描边式，浅底彩字，随主题走） */
QLabel#recText { color: %(text)s; font-size: 12px; }
QLabel#tagOk { color: %(ok)s; border: 1px solid %(ok)s; border-radius: 9px;
  padding: 2px 10px; font-size: 11px; font-weight: 700; }
QLabel#tagWarn { color: %(warn)s; border: 1px solid %(warn)s; border-radius: 9px;
  padding: 2px 10px; font-size: 11px; font-weight: 700; }
QLabel#tagNo { color: %(err)s; border: 1px solid %(err)s; border-radius: 9px;
  padding: 2px 10px; font-size: 11px; font-weight: 700; }
/* 未自检：还没拿到服务端裁决，用灰标签，避免把“列表的 complete”当成最终结论 */
QLabel#tagDim { color: %(text3)s; border: 1px solid %(border)s; border-radius: 9px;
  padding: 2px 10px; font-size: 11px; font-weight: 700; }
QFrame#hr { background: %(border)s; max-height: 1px; min-height: 1px; border: none; }

/* 概览头图 */
QFrame#hero { border: 1px solid %(border)s; border-radius: 14px;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 %(heroA)s, stop:1 %(heroB)s); }
QLabel#avatar, QLabel#heroAv { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
  stop:0 %(gradA)s, stop:1 %(gradB)s); color: %(onPrimary)s;
  border-radius: 27px; font-size: 21px; font-weight: 800; }
QLabel#heroName { font-size: 19px; font-weight: 800; color: %(text)s; }
QLabel#heroSub { font-size: 12px; color: %(text2)s; }
QLabel#heroMeta { font-size: 11px; color: %(text3)s; }

/* 账号切换浮层 */
QFrame#overlay { background: %(scrim)s; }
QFrame#acctPanel { background: %(card)s; border: 1px solid %(border)s; border-radius: 16px; }
QFrame#acctRow { background: %(card)s; border: 1px solid %(border)s; border-radius: 11px; }
QFrame#acctRow:hover { background: %(hover)s; border: 1px solid %(primary)s; }
QFrame#acctRow[cur="1"] { background: %(sel)s; border: 1px solid %(primary)s; }
QLabel#acctAv { border-radius: 18px; font-size: 14px; font-weight: 800;
  color: %(onPrimary)s; background: %(primary)s; }
QLabel#acctName { font-size: 13px; font-weight: 800; color: %(text)s; }
QLabel#acctSub { font-size: 11px; color: %(text3)s; }
QLabel#acctTag { font-size: 10px; font-weight: 800; color: %(ok)s;
  border: 1px solid %(ok)s; border-radius: 8px; padding: 1px 6px; }
QLabel#acctTagWarn { font-size: 10px; font-weight: 800; color: %(warn)s;
  border: 1px solid %(warn)s; border-radius: 8px; padding: 1px 6px; }
QLabel#panelTitle { font-size: 15px; font-weight: 800; color: %(text)s; }
QPushButton#rowDel { background: transparent; border: none; padding: 4px; }
QPushButton#rowDel:hover { background: %(chip)s; border-radius: 7px; }

/* 输入 */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QDateEdit, QTimeEdit {
  background: %(field)s; border: 1px solid %(fieldBorder)s; border-radius: 8px;
  padding: 7px 11px; color: %(text)s; min-height: 20px; font-size: 13px;
  selection-background-color: %(sel)s; selection-color: %(selText)s;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover,
QDateTimeEdit:hover, QDateEdit:hover, QTimeEdit:hover {
  border: 1px solid %(primary)s;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateTimeEdit:focus, QDateEdit:focus, QTimeEdit:focus {
  border: 2px solid %(primary)s;
}
QLineEdit[readOnly="true"] { background: %(fieldRO)s; color: %(text3)s; }
/* 禁用态（如“室内榜”不分日期时那个下拉）——没这条时和可用的长得一样，很误导 */
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled,
QDoubleSpinBox:disabled, QDateTimeEdit:disabled, QDateEdit:disabled,
QTimeEdit:disabled {
  background: %(fieldRO)s; color: %(text3)s; border: 1px solid %(border)s;
}
QComboBox QAbstractItemView {
  background: %(card)s; border: 1px solid %(border)s; border-radius: 8px;
  selection-background-color: %(sel)s; selection-color: %(selText)s;
  outline: none; padding: 4px;
}
QComboBox::drop-down {
  subcontrol-origin: padding; subcontrol-position: center right;
  border: none; width: 24px; background: transparent;
}
QComboBox::down-arrow { image: url("%(arrowDn)s"); width: 14px; height: 14px; }
/* 禁用态也要显式给图：Qt 会把没写 :disabled 的 sub-control 按去掉色处理，
   在浅色输入框上几乎看不见 —— 看着就像“这个下拉没有箭头”。 */
QComboBox::down-arrow:disabled { image: url("%(arrowDn)s"); width: 14px; height: 14px; }
/* 日历下拉（QDateEdit / QDateTimeEdit 带 calendarPopup 时）。
   ★ 不写这几条会露出系统原生黑三角；QDateTimeEdit 若又套了 SpinBox 的
     上下微调按钮样式，右边会叠出两个小按钮（2026-11-03 修的就是这个）。 */
QDateEdit::drop-down, QDateTimeEdit::drop-down, QTimeEdit::drop-down {
  subcontrol-origin: padding; subcontrol-position: center right;
  border: none; width: 24px; background: transparent;
}
QDateEdit::down-arrow, QDateTimeEdit::down-arrow, QTimeEdit::down-arrow {
  image: url("%(arrowDn)s"); width: 14px; height: 14px;
}
QDateEdit::down-arrow:disabled, QDateTimeEdit::down-arrow:disabled,
QTimeEdit::down-arrow:disabled {
  image: url("%(arrowDn)s"); width: 14px; height: 14px;
}
/* 日期/时间框不需要上下微调，交给日历弹窗 */
QDateEdit::up-button, QDateEdit::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button,
QTimeEdit::up-button, QTimeEdit::down-button {
  width: 0px; height: 0px; border: none;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
  subcontrol-origin: border; subcontrol-position: top right;
  width: 20px; border: none; border-left: 1px solid %(border)s;
  border-top-right-radius: 7px; background: %(fieldRO)s;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
  subcontrol-origin: border; subcontrol-position: bottom right;
  width: 20px; border: none; border-left: 1px solid %(border)s;
  border-bottom-right-radius: 7px; background: %(fieldRO)s;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
  image: url("%(arrowUp)s"); width: 11px; height: 11px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
  image: url("%(arrowDn)s"); width: 11px; height: 11px;
}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
  background: %(hover)s;
}

/* 按钮 */
QPushButton {
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(gradA)s, stop:1 %(gradB)s);
  color: %(onPrimary)s; border: none; border-radius: 9px;
  padding: 9px 20px; font-size: 13px; font-weight: 700;
}
QPushButton:hover {
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(gradAH)s, stop:1 %(gradBH)s);
}
QPushButton:pressed { background: %(primaryLo)s; }
QPushButton:disabled { background: %(fieldBorder)s; color: %(text3)s; }
QPushButton[kind="gray"] { background: %(card)s; color: %(text2)s; border: 1px solid %(fieldBorder)s; }
QPushButton[kind="gray"]:hover { background: %(hover)s; border: 1px solid %(primary)s; }
QPushButton[kind="gray"]:pressed { background: %(sel)s; }
QPushButton[kind="gray"]:disabled { background: %(fieldRO)s; color: %(text3)s; }
QPushButton[kind="danger"] { background: transparent; color: %(err)s; border: 1px solid %(err)s; }
QPushButton[kind="danger"]:hover { background: %(err)s; color: %(card)s; }
QPushButton[kind="icon"] { background: %(card)s; color: %(text2)s; border: 1px solid %(fieldBorder)s;
  padding: 6px 10px; font-size: 14px; }
QPushButton[kind="icon"]:hover { background: %(hover)s; border: 1px solid %(primary)s; }
/* ★ 注意：这条规则实际不生效 —— size 是 QWidget 自带的 QSize 属性，
   setProperty("size", "small") 会返回 False，全应用的“小按钮”都按上面的
   QPushButton 基础样式渲染。要启用需把属性名换成 sz 之类的自定义名，
   但那会一次性改变 35 个按钮的外观，改之前先确认。 */
QPushButton[size="small"] { padding: 5px 12px; font-size: 12px; border-radius: 7px; }
QPushButton#runBtn {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 %(gradA)s, stop:1 %(gradB)s);
  color: %(onPrimary)s; border-radius: 11px;
  padding: 15px 24px; font-size: 15px; font-weight: 800;
}
QPushButton#runBtn:hover {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 %(gradAH)s, stop:1 %(gradBH)s);
}
QPushButton#runBtn:pressed { background: %(primaryLo)s; }
QPushButton#big { font-size: 22px; font-weight: 800; color: %(text)s;
  background: transparent; border: none; padding: 0; text-align: left; }
QPushButton#big:hover { color: %(primary)s; }

/* 学期目标：次数 + 进度条 */
QLabel#semNum { font-size: 30px; font-weight: 800; color: %(text)s;
  background: transparent; }
QLabel#semUnit { font-size: 13px; color: %(text2)s; background: transparent; }
QProgressBar#semBar { background: %(chip)s; border: 1px solid %(chipBorder)s;
  border-radius: 6px; }
QProgressBar#semBar::chunk { background: %(primary)s; border-radius: 5px; }

/* 复选框 */
QCheckBox { color: %(text2)s; font-size: 12px; spacing: 7px; background: transparent; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 6px;
  border: 2px solid %(fieldBorder)s; background: %(field)s; }
QCheckBox::indicator:hover { border: 2px solid %(primary)s;
  background: %(hover)s; }
QCheckBox::indicator:checked { border: 2px solid %(primary)s;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
    stop:0 %(gradA)s, stop:1 %(gradB)s);
  image: url("%(checkOk)s"); }
QCheckBox::indicator:checked:hover { border: 2px solid %(primaryHi)s;
  image: url("%(checkOk)s"); }
QCheckBox::indicator:disabled { border: 2px solid %(fieldBorder)s;
  background: %(fieldRO)s; }
QCheckBox:disabled { color: %(text3)s; }

/* 滚动条 */
/* ★ QScrollArea 自己透明 ≠ viewport 透明：viewport 是它的子 QWidget，
   默认按调色板 Base 画一块浅底 —— 深色模式下就是参数卡下面那块白。
   这条把 viewport 和它的内容容器一起压成透明。 */
QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget,
#paramHolder { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: %(bar)s; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: %(text3)s; }
QScrollBar:horizontal { background: transparent; height: 9px; margin: 0; }
QScrollBar::handle:horizontal { background: %(bar)s; border-radius: 4px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: %(text3)s; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* 列表与日志 */
QListWidget#list, QTextEdit#list { border: 1px solid %(border)s; border-radius: 9px;
  background: %(card)s; color: %(text2)s; font-size: 12px; }
QListWidget#list::item { padding: 8px 10px; border-bottom: 1px solid %(border)s; }
QListWidget#list::item:hover { background: %(hover)s; }
QListWidget#list::item:selected { background: %(sel)s; color: %(selText)s; }
/* 记录详情「规则核对」：固定几条规则，整块铺开，不要内嵌滚动条 */
QFrame#ruleBox { border: 1px solid %(border)s; border-radius: 9px;
  background: %(card)s; }
QLabel#ruleRow { padding: 9px 11px; font-size: 12px; color: #EF4444;
  border-bottom: 1px solid %(border)s; }
QLabel#ruleRow[ok="true"] { color: #10B981; }
QLabel#ruleRow[last="true"] { border-bottom: 0px; }
QTextEdit#log { background: %(logBg)s; color: %(logFg)s; border: 1px solid %(border)s;
  border-radius: 9px; font-family: Consolas, "Cascadia Mono", monospace; font-size: 12px;
  padding: 8px; }
QTextEdit#doc { border: 1px solid %(border)s; border-radius: 9px; background: %(card)s;
  color: %(text2)s; font-size: 12px; padding: 10px; }
/* 自定义弹窗也统一用 card：浅色 = 纯白，深色 = 卡片色。
   以前这里写的是 bg（浅色 #F3F6FA / 深色 #0A111E），
   于是浅色下弹窗发灰、深色下比卡片还黑，和其它弹窗对不上。 */
QDialog#helpDlg, QDialog#mapDlg, QDialog#pickDlg, QDialog#confirmDlg { background: %(card)s; }

/* 弹窗 / 菜单：QMessageBox、没有 objectName 的 QDialog、输入框、右键菜单、文件选择框
   —— 以前这些一个选择器都没写，全靠系统调色板：深色模式白底浅字、浅色模式偏灰。
   底色统一用 card（浅色 = 纯白 #FFFFFF，深色 = 卡片色），和 App 里的弹窗一致。 */
QDialog, QMessageBox, QInputDialog, QMenu, QFileDialog { background: %(card)s; color: %(text)s; }
QDialog QLabel, QMessageBox QLabel, QInputDialog QLabel,
QFileDialog QLabel, QMenu QLabel { color: %(text)s; background: transparent; }
QDialog QCheckBox, QMessageBox QCheckBox, QInputDialog QCheckBox { color: %(text)s; }
QDialog QScrollArea, QMessageBox QScrollArea { background: transparent; border: none; }
/* 弹窗里的常见容器：不补这些，深色下会露出系统浅色块、或表头浅底浅字 */
QDialog QGroupBox {
  /* 只留标题空间，不要给 QGroupBox 设大 padding：
     它会把内部 layout 的可用高度压掉，QComboBox 之类的文字会叠在一起。 */
  margin-top: 12px; padding: 2px 0 0;
  border: 1px solid %(border)s; border-radius: 10px;
  background: transparent; color: %(text2)s; font-size: 12px; font-weight: 700;
}
QDialog QGroupBox::title {
  subcontrol-origin: margin; left: 12px; padding: 0 5px; color: %(text2)s;
}
QDialog QListWidget, QDialog QTreeWidget, QDialog QTableWidget,
QDialog QTextBrowser, QDialog QPlainTextEdit, QDialog QTextEdit {
  background: %(field)s; color: %(text)s;
  border: 1px solid %(border)s; border-radius: 9px;
  alternate-background-color: %(fieldRO)s;
  selection-background-color: %(sel)s; selection-color: %(selText)s;
}
QDialog QHeaderView::section {
  background: %(chip)s; color: %(text2)s; border: none;
  border-right: 1px solid %(border)s; border-bottom: 1px solid %(border)s;
  padding: 7px 9px; font-size: 12px; font-weight: 700;
}
QDialog QTableCornerButton::section { background: %(chip)s; border: none; }
QDialog QTabWidget::pane {
  background: %(card)s; border: 1px solid %(border)s; border-radius: 9px;
}
QDialog QTabBar::tab {
  background: transparent; color: %(text2)s; padding: 7px 14px;
  border: none; border-bottom: 2px solid transparent;
}
QDialog QTabBar::tab:hover { color: %(text)s; }
QDialog QTabBar::tab:selected { color: %(primary)s; border-bottom: 2px solid %(primary)s; }
QDialog QRadioButton { color: %(text)s; spacing: 7px; }

/* 弹窗按钮：默认那颗用主色，其余走灰底，和 App 自己的确认框保持一致 */
QMessageBox QPushButton, QInputDialog QPushButton {
  min-width: 78px; background: %(chip)s; color: %(text2)s;
  border: 1px solid %(chipBorder)s; padding: 8px 16px; }
QMessageBox QPushButton:hover, QInputDialog QPushButton:hover {
  background: %(hover)s; border: 1px solid %(primary)s; }
QMessageBox QPushButton:default {
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(gradA)s, stop:1 %(gradB)s);
  color: %(onPrimary)s; border: none; }
QMessageBox QPushButton:default:hover {
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(gradAH)s, stop:1 %(gradBH)s); }
QMenu { border: 1px solid %(border)s; padding: 6px 0; }
QMenu::item { padding: 7px 26px 7px 18px; color: %(text)s; font-size: 12px; }
QMenu::item:selected { background: %(sel)s; color: %(selText)s; }
QMenu::item:disabled { color: %(text3)s; }
QMenu::separator { height: 1px; background: %(border)s; margin: 5px 10px; }
/* 子菜单箭头：不写这条，深色下是系统黑三角，几乎看不见 */
QMenu::right-arrow { image: url("%(arrowRight)s"); width: 12px; height: 12px; }
QFileDialog QListView, QFileDialog QTreeView, QFileDialog QAbstractItemView {
  background: %(field)s; color: %(text)s; border: 1px solid %(border)s; border-radius: 8px; }
/* 提交确认框：左列参数名、右列参数值 */
QLabel#kvTitle { color: %(text)s; font-size: 15px; font-weight: 800; }
QLabel#kvSub { color: %(text3)s; font-size: 12px; }
QLabel#kvKey { color: %(text3)s; font-size: 12px; font-weight: 700; }
QLabel#kvVal { color: %(text)s; font-size: 13px; font-weight: 700; }
QLabel#kvValWarn { color: %(err)s; font-size: 13px; font-weight: 700; }
QLabel#kvNote { color: %(warn)s; font-size: 12px; font-weight: 700;
  background: %(chip)s; border: 1px solid %(chipBorder)s; border-radius: 8px;
  padding: 9px 11px; }
QPushButton#okBtn { background: %(primary)s; color: %(onPrimary)s; border: none;
  border-radius: 9px; padding: 10px 20px; font-size: 13px; font-weight: 800; }
QPushButton#okBtn:hover { background: %(primaryLo)s; }
QPushButton#noBtn { background: %(chip)s; color: %(text2)s; border: 1px solid %(chipBorder)s;
  border-radius: 9px; padding: 10px 20px; font-size: 13px; font-weight: 700; }
QPushButton#noBtn:hover { background: %(hover)s; }
QFrame#kvSep { background: %(border)s; max-height: 1px; border: none; }
QLabel#clockLbl { color: %(text3)s; font-size: 12px; padding: 0 2px; }
QLabel#infoChip {
  background: %(chip)s; color: %(chipText)s; border: 1px solid %(chipBorder)s;
  border-radius: 8px; padding: 6px 12px; font-size: 12px; font-weight: 600;
}
QLabel#pickHead { color: %(text)s; font-size: 15px; font-weight: 800; }
QLabel#pickOut { color: %(text3)s; font-size: 13px; font-weight: 700;
  background: %(hover)s; border: 1px solid %(border)s; border-radius: 9px; padding: 7px 0; }

/* 日历（QCalendarWidget 内部件只能用这些选择器，导航条被隐藏、改用自建头部） */
QCalendarWidget { background: transparent; }
QCalendarWidget QWidget#qt_calendar_navigationbar { background: transparent; max-height: 0px; }
QCalendarWidget QAbstractItemView:enabled {
  background: %(card)s; color: %(text)s; font-size: 13px; outline: none;
  border: 1px solid %(border)s; border-radius: 10px;
  selection-background-color: %(primary)s; selection-color: %(onPrimary)s;
}
QCalendarWidget QAbstractItemView:disabled { color: %(text3)s; }
QCalendarWidget QWidget { alternate-background-color: %(card)s; }
QStatusBar { background: %(card)s; color: %(text)s; border-top: 1px solid %(border)s; font-size: 12px; }
QStatusBar::item { border: none; }
"""


def _arrow_png(name, color, rot=0, size=18, weight=1.9):
    key = (name, color, rot, size, weight)
    if key in _ARROW_CACHE:
        return _ARROW_CACHE[key]
    try:
        import tempfile
        from PySide6.QtGui import QPixmap, QPainter, QPen, QColor
        from PySide6.QtCore import QPointF
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(color))
        pen.setWidthF(weight)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.translate(size / 2.0, size / 2.0)
        p.rotate(rot)
        m = size * 0.20
        p.drawPolyline([QPointF(-m, -m / 2.0), QPointF(0, m / 2.0),
                        QPointF(m, -m / 2.0)])
        p.end()
        d = os.path.join(tempfile.gettempdir(), "swcampus_ui")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            d = tempfile.gettempdir()
        path = os.path.join(d, "arrow_%s_%d_%d.png" % (name, rot, int(weight * 10)))
        pm.save(path)
        out = path.replace("\\", "/")
    except Exception:
        out = ""
    _ARROW_CACHE[key] = out
    return out


def _check_png(color="#FFFFFF", size=16, weight=2.6):
    key = ("check", color, size, weight)
    if key in _ARROW_CACHE:
        return _ARROW_CACHE[key]
    try:
        import tempfile
        from PySide6.QtGui import QPixmap, QPainter, QPen, QColor
        from PySide6.QtCore import QPointF
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(color))
        pen.setWidthF(weight)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        s = float(size)
        p.drawPolyline([QPointF(s * 0.24, s * 0.52),
                        QPointF(s * 0.43, s * 0.72),
                        QPointF(s * 0.77, s * 0.30)])
        p.end()
        d = os.path.join(tempfile.gettempdir(), "swcampus_ui")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            d = tempfile.gettempdir()
        path = os.path.join(d, "check_%s_%d.png"
                            % (color.lstrip("#"), size))
        pm.save(path)
        out = path.replace("\\", "/")
    except Exception:
        out = ""
    _ARROW_CACHE[key] = out
    return out


_ICON_CACHE = {}


def _icon(name, color, size=18, weight=1.7):
    key = (name, color, size, weight)
    hit = _ICON_CACHE.get(key)
    if hit is not None:
        return hit
    try:
        px = int(size * 2)                        
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.scale(px / 18.0, px / 18.0)
        c = QColor(color)
        pen = QPen(c)
        pen.setWidthF(weight)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        def line(x1, y1, x2, y2):
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        def poly(*pts):
            p.drawPolyline([QPointF(a, b) for a, b in pts])

        def rrect(x, y, w, h, r=2.0, fill=False):
            p.setBrush(QBrush(c) if fill else Qt.NoBrush)
            p.drawRoundedRect(QRectF(x, y, w, h), r, r)
            p.setBrush(Qt.NoBrush)

        def circle(cx, cy, r, fill=False):
            p.setBrush(QBrush(c) if fill else Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), r, r)
            p.setBrush(Qt.NoBrush)

        if name == "dash":
            for x, y in ((2.6, 2.6), (10.4, 2.6), (2.6, 10.4), (10.4, 10.4)):
                rrect(x, y, 5.0, 5.0, 1.6)
        elif name == "run":                       
            poly((2, 11.6), (5.6, 11.6), (7.6, 5.2), (10.6, 14.4),
                 (12.6, 8.6), (16, 8.6))
        elif name == "route":                     
            poly((3.0, 14.2), (7.4, 8.2), (10.8, 11.4), (15.0, 4.4))
            circle(3.0, 14.2, 1.6, fill=True)
            circle(15.0, 4.4, 1.6, fill=True)
        elif name == "indoor":                    

            poly((2.6, 8.4), (9.0, 2.8), (15.4, 8.4))
            line(4.2, 8.4, 4.2, 15.0)
            line(13.8, 8.4, 13.8, 15.0)
            line(4.2, 15.0, 13.8, 15.0)

            poly((6.0, 12.6), (7.6, 10.4), (9.2, 12.6), (10.6, 10.4),
                 (12.0, 12.6))
        elif name == "ai":                        
            rrect(2.4, 3.2, 13.2, 11.6, 2.4)
            circle(9.0, 6.9, 1.5)
            line(9.0, 8.4, 9.0, 11.0)
            line(6.6, 9.5, 11.4, 9.5)
            line(9.0, 11.0, 7.9, 13.0)
            line(9.0, 11.0, 10.1, 13.0)
        elif name == "records":                   
            rrect(3.6, 3.4, 10.8, 12.2, 2.2)
            rrect(6.8, 1.8, 4.4, 3.2, 1.3)
            line(6.4, 8.6, 11.6, 8.6)
            line(6.4, 12.0, 11.6, 12.0)
        elif name == "logs":                      
            rrect(4.4, 2.4, 9.2, 13.6, 2.2)
            line(7.0, 6.8, 11.0, 6.8)
            line(7.0, 9.8, 11.0, 9.8)
            line(7.0, 12.8, 9.6, 12.8)
        elif name == "help":
            circle(9, 9, 6.6)
            f = QFont()
            f.setPixelSize(9)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(2, 2.6, 14, 13), Qt.AlignCenter, "›")
        elif name == "settings":                  
            circle(9, 9, 3.1)
            for _dx, _dy in ((0, -1), (0.707, -0.707), (1, 0), (0.707, 0.707),
                             (0, 1), (-0.707, 0.707), (-1, 0), (-0.707, -0.707)):
                line(9 + 4.9 * _dx, 9 + 4.9 * _dy,
                     9 + 6.9 * _dx, 9 + 6.9 * _dy)
        elif name == "timer":                     
            circle(9, 9, 6.5)
            line(9, 5.4, 9, 9.4)
            line(9, 9.4, 12.0, 10.8)
        elif name == "swap":
            poly((3.2, 12.0), (14.4, 12.0))
            poly((11.8, 9.6), (14.4, 12.0), (11.8, 14.4))
            poly((14.8, 6.4), (3.6, 6.4))
            poly((6.2, 4.0), (3.6, 6.4), (6.2, 8.8))
        elif name == "plus":
            line(9, 4.2, 9, 13.8)
            line(4.2, 9, 13.8, 9)
        elif name == "trash":
            line(3.2, 5.0, 14.8, 5.0)
            poly((5.0, 5.0), (5.6, 15.0), (12.4, 15.0), (13.0, 5.0))
            line(7.2, 8.0, 7.2, 12.4)
            line(10.8, 8.0, 10.8, 12.4)
            poly((6.8, 3.0), (11.2, 3.0))
        elif name == "refresh":
            p.drawArc(QRectF(3.2, 3.2, 11.6, 11.6), 60 * 16, 260 * 16)
            p.setBrush(QBrush(c))
            poly((11.6, 1.6), (13.9, 4.4), (10.6, 5.4))
            p.setBrush(Qt.NoBrush)
        elif name == "close":
            line(5.0, 5.0, 13.0, 13.0)
            line(13.0, 5.0, 5.0, 13.0)
        elif name in ("moon", "sun"):
            if name == "moon":
                full = QPainterPath()
                full.addEllipse(QRectF(3.4, 2.4, 12.2, 12.2))
                cut = QPainterPath()
                cut.addEllipse(QRectF(7.8, 0.4, 12.2, 12.2))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(c))
                p.drawPath(full.subtracted(cut))
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
            else:
                circle(9, 9, 3.7)
                for x1, y1, x2, y2 in ((9, 1.6, 9, 3.8), (9, 14.2, 9, 16.4),
                                       (1.6, 9, 3.8, 9), (14.2, 9, 16.4, 9),
                                       (3.8, 3.8, 5.4, 5.4), (12.6, 12.6, 14.2, 14.2),
                                       (12.6, 3.8, 14.2, 5.4), (3.8, 12.6, 5.4, 14.2)):
                    line(x1, y1, x2, y2)
        elif name == "check":
            poly((4.0, 9.4), (7.4, 12.8), (14.0, 5.4))
        elif name == "user":
            circle(9, 6.4, 3.1)
            qt = QPainterPath()
            qt.moveTo(3.4, 15.6)
            qt.cubicTo(4.4, 11.4, 6.6, 10.4, 9, 10.4)
            qt.cubicTo(11.4, 10.4, 13.6, 11.4, 14.6, 15.6)
            p.drawPath(qt)
        elif name == "box":                       
            rrect(2.8, 5.4, 12.4, 9.4, 2.2)
            poly((6.6, 5.4), (6.6, 3.4), (11.4, 3.4), (11.4, 5.4))
        elif name == "dot":
            circle(9, 9, 3.4, fill=True)
        p.end()
        ico = QIcon(pm)
    except Exception:
        ico = QIcon()
    _ICON_CACHE[key] = ico
    return ico


def _explain_fail(msg):
    s = str(msg or "").strip()
    if not s:
        return s
    low = s.lower()
    if any(k in low for k in ("geetoken", "gee_token", "deepknow", "receipt")):
        return ("服务端开始校验点位凭证（geeToken），本工具不带这枚凭证，"
                "暂时无法提交 —— 请改用官方 App 完成这次跑步。")
    if "token" in low and any(k in s for k in ("失效", "过期", "无效", "错误")):
        return s + "（登录态已失效：到“概览”重新登录一次）"
    if any(k in s for k in ("设备", "10121")) and any(k in s for k in ("异常", "绑定", "校验")):
        return s + "（这次登录被当成“换机”：该账号上次没正常退出，或别处还登着。" \
                   "先在账号面板退出登录，等 1 小时再试）"
    return s


class Clickable(QFrame):

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(
                e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class Scrim(QFrame):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._close = None
        self.setAttribute(Qt.WA_StyledBackground, True)

    def mouseReleaseEvent(self, e):
        if self._close:
            self._close()
        super().mouseReleaseEvent(e)


_ACTIVE_THEME = {"name": "light"}


def build_qss(theme="light"):
    if theme not in THEMES:
        theme = "light"
    _ACTIVE_THEME["name"] = theme
    tok = dict(THEMES[theme])
    tok["arrowDn"] = _arrow_png("dn", tok["text3"], 0)
    tok["arrowUp"] = _arrow_png("up", tok["text3"], 180)
    tok["arrowRight"] = _arrow_png("right", tok["text3"], -90)
    tok["checkOk"] = _check_png(tok["onPrimary"])
    tok["checkDis"] = _check_png(tok["text3"])
    return _QSS_TMPL % tok


def build_palette(theme="light"):
    if theme not in THEMES:
        theme = "light"
    tok = THEMES[theme]

    def c(key):
        return QColor(tok[key])

    pal = QPalette()

    pal.setColor(QPalette.Window, c("card"))
    pal.setColor(QPalette.WindowText, c("text"))
    pal.setColor(QPalette.Base, c("field"))
    pal.setColor(QPalette.AlternateBase, c("hover"))
    pal.setColor(QPalette.Text, c("text"))
    pal.setColor(QPalette.Button, c("card"))
    pal.setColor(QPalette.ButtonText, c("text"))
    pal.setColor(QPalette.BrightText, c("err"))
    pal.setColor(QPalette.ToolTipBase, c("card"))
    pal.setColor(QPalette.ToolTipText, c("text"))
    pal.setColor(QPalette.PlaceholderText, c("text3"))
    pal.setColor(QPalette.Link, c("primary"))
    pal.setColor(QPalette.Highlight, c("primary"))
    pal.setColor(QPalette.HighlightedText, c("onPrimary"))

    for grp in (QPalette.Active, QPalette.Inactive):
        pal.setColor(grp, QPalette.Window, c("card"))
        pal.setColor(grp, QPalette.WindowText, c("text"))
        pal.setColor(grp, QPalette.Base, c("field"))
        pal.setColor(grp, QPalette.Text, c("text"))
        pal.setColor(grp, QPalette.Button, c("card"))
        pal.setColor(grp, QPalette.ButtonText, c("text"))
        pal.setColor(grp, QPalette.Highlight, c("primary"))
        pal.setColor(grp, QPalette.HighlightedText, c("onPrimary"))
    for grp in (QPalette.Disabled,):
        pal.setColor(grp, QPalette.Window, c("card"))
        pal.setColor(grp, QPalette.WindowText, c("text3"))
        pal.setColor(grp, QPalette.Base, c("fieldRO"))
        pal.setColor(grp, QPalette.Text, c("text3"))
        pal.setColor(grp, QPalette.Button, c("card"))
        pal.setColor(grp, QPalette.ButtonText, c("text3"))
        pal.setColor(grp, QPalette.Highlight, c("fieldBorder"))
        pal.setColor(grp, QPalette.HighlightedText, c("text3"))
    return pal


def _apply_titlebar_theme(widget, dark=True):
    if sys.platform != 'win32' or widget is None:
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        if not hwnd:
            return
        value = ctypes.c_int(1 if dark else 0)

        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


class _TitleBarThemeFilter(QObject):

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Show and isinstance(obj, (QDialog, QMainWindow)):
                if obj.isWindow():
                    _apply_titlebar_theme(obj, _ACTIVE_THEME.get('name') == 'dark')
        except Exception:
            pass
        return False


_TITLEBAR_FILTER = {'obj': None}
_TRANSLATOR = {'obj': None}


def _install_qt_translator(app):
    if _TRANSLATOR['obj'] is not None:
        return
    try:
        from PySide6.QtCore import QTranslator, QLibraryInfo
        tr = QTranslator(app)
        base = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        for name in ('qt_zh_CN', 'qtbase_zh_CN'):
            if tr.load(name, base):
                app.installTranslator(tr)
                _TRANSLATOR['obj'] = tr
                break
    except Exception:
        pass


def _install_titlebar_filter(app):
    if sys.platform != 'win32' or _TITLEBAR_FILTER['obj'] is not None:
        return
    flt = _TitleBarThemeFilter(app)
    app.installEventFilter(flt)
    _TITLEBAR_FILTER['obj'] = flt


def apply_app_theme(app, theme="light"):
    if app is None:
        return
    _install_qt_translator(app)
    app.setStyleSheet(build_qss(theme))
    app.setPalette(build_palette(theme))
    _install_titlebar_filter(app)
    for win in app.topLevelWidgets():
        try:
            if win.isWindow():
                _apply_titlebar_theme(win, theme == 'dark')
        except Exception:
            pass



_WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def _page_url(port, page, query=""):
    try:
        _v = int(os.path.getmtime(os.path.join(_WEB, page)))
    except OSError:
        _v = 0
    q = "v=%d" % _v
    if query:
        q += "&" + query
    return "http://127.0.0.1:%d/%s?%s" % (port, page, q)
MAP_PORT = 8767


MAP_PORTS = tuple(range(MAP_PORT, MAP_PORT + 10))
_map_server_ref = {"srv": None, "port": None}
_qwc_cache = {"js": None}


def _qwebchannel_js():
    if _qwc_cache["js"] is None:
        js = "/* qwebchannel.js 不可用 */"
        try:
            f = QFile(":/qtwebchannel/qwebchannel.js")
            if f.open(QIODevice.OpenModeFlag.ReadOnly):
                js = bytes(f.readAll()).decode("utf-8")
                f.close()
        except Exception:
            pass
        _qwc_cache["js"] = js
    return _qwc_cache["js"]


GEO_HISTORY_FILE = os.path.join(paths.data_dir(), "geocode_history.json")
GEO_HISTORY_MAX = 300


def _http_json(url, timeout=6.0):
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
        "Accept": "application/json,text/plain,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def amap_key():
    try:
        return str((swmode.load_settings() or {}).get("amap_key") or "").strip()
    except Exception:
        return ""


def _geo_history():
    try:
        with open(GEO_HISTORY_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _geo_history_add(items):
    old = _geo_history()
    have = set()
    for it in old:
        try:
            have.add((str(it.get("name")), round(float(it["lat"]), 4), round(float(it["lon"]), 4)))
        except Exception:
            continue
    added = 0
    for it in items:
        try:
            k = (str(it.get("name")), round(float(it["lat"]), 4), round(float(it["lon"]), 4))
        except Exception:
            continue
        if k in have:
            continue
        have.add(k)
        old.insert(0, {"name": it.get("name"), "lat": it["lat"], "lon": it["lon"],
                       "city": it.get("city", ""), "src": "搜索记录"})
        added += 1
    if added:
        try:
            with open(GEO_HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(old[:GEO_HISTORY_MAX], f, ensure_ascii=False, indent=1)
        except Exception:
            pass


def _geocode_amap(kw, key, limit=6):
    import swobs as _swobs
    out, msg = [], ""
    try:
        q = urllib.parse.urlencode({
            "keywords": kw, "key": key, "offset": str(max(1, min(int(limit), 10))),
            "page": "1", "extensions": "base", "citylimit": "false"})
        d = _http_json("https://restapi.amap.com/v3/place/text?" + q)
        if str(d.get("status")) != "1":
            msg = "高德：%s" % (d.get("info") or d.get("infocode") or "请求失败")
        for p in (d.get("pois") or []):
            loc = str(p.get("location") or "")
            if "," not in loc:
                continue
            try:
                lon_g, lat_g = [float(x) for x in loc.split(",", 1)]
            except Exception:
                continue
            lat, lon = _swobs.gcj02_to_wgs84(lat_g, lon_g)
            nm = str(p.get("name") or "").strip()
            addr = str(p.get("address") or "")
            if addr and addr not in ("[]", "无"):
                nm = "%s（%s）" % (nm, addr)
            out.append({"name": nm, "lat": lat, "lon": lon,
                        "city": str(p.get("cityname") or ""), "src": "高德"})
    except Exception as e:
        msg = "高德请求失败：%s" % str(e)[:60]
    if not out:                                   
        try:
            q = urllib.parse.urlencode({"address": kw, "key": key})
            d = _http_json("https://restapi.amap.com/v3/geocode/geo?" + q)
            for g in (d.get("geocodes") or []):
                loc = str(g.get("location") or "")
                if "," not in loc:
                    continue
                lon_g, lat_g = [float(x) for x in loc.split(",", 1)]
                lat, lon = _swobs.gcj02_to_wgs84(lat_g, lon_g)
                out.append({"name": str(g.get("formatted_address") or kw),
                            "lat": lat, "lon": lon,
                            "city": str(g.get("city") or ""), "src": "高德地理编码"})
        except Exception:
            pass
    return out, msg


def _geocode(q, limit=6, with_net=True):
    items, seen, kw = [], set(), (q or "").strip().lower()
    online = False
    key = amap_key()
    info = {"key_set": bool(key), "agent": ("高德" if key else "OSM"), "msg": ""}
    if not kw:
        return items, online, info
    words = [w for w in kw.replace("　", " ").split() if w]

    def _match(hay, name, lat, lon, src, unid=None, city=""):
        if not (kw in hay or (words and all(w in hay for w in words))):
            return
        try:
            lat, lon = float(lat), float(lon)
        except Exception:
            return
        if (round(lat, 5), round(lon, 5)) in seen:
            return
        seen.add((round(lat, 5), round(lon, 5)))
        items.append({"name": str(name), "lat": lat, "lon": lon,
                      "src": src, "unid": unid, "city": str(city or "")})

    try:

        try:
            import campus as _campus
        except Exception:
            _campus = getattr(gui, "campus", None)
        for unid, c in (getattr(_campus, "KNOWN_CAMPUS", {}) or {}).items():
            _match(("%s %s %s" % (c.get("name", ""), c.get("city", ""), unid)).lower(),
                   c.get("name") or unid, c.get("lat"), c.get("lon"), "内置校区表", unid,
                   c.get("city"))

        try:
            ov = _campus.load_campus_overrides() or {}
        except Exception:
            ov = {}
        for unid, c in ov.items():



            if str(unid).startswith("_") or not isinstance(c, dict):
                continue
            _match(("%s %s %s" % (c.get("name", ""), c.get("city", ""), unid)).lower(),
                   c.get("name") or unid, c.get("lat"), c.get("lon"), "已保存", unid,
                   c.get("city"))


        try:
            for it in _campus.library_list(ov):
                _match(("%s %s" % (it.get("name", ""), it.get("city", ""))).lower(),
                       it.get("name") or it.get("id"), it.get("lat"), it.get("lon"),
                       "校区库（共享）", None, it.get("city"))
        except Exception:
            pass

        for it in _geo_history():
            _match(str(it.get("name", "")).lower(), it.get("name"), it.get("lat"),
                   it.get("lon"), it.get("src") or "搜索记录", None, it.get("city"))
    except Exception:
        pass
    if items or not with_net or len(items) >= limit:
        return items[:limit], online, info

    if key:
        got, msg = _geocode_amap(q.strip(), key, limit)
        if got:
            online = True
            for it in got:
                _match(str(it.get("name", "")).lower(), it.get("name"),
                       it.get("lat"), it.get("lon"), it.get("src") or "高德",
                       None, it.get("city"))
            try:
                _geo_history_add(got)          
            except Exception:
                pass
        info["msg"] = msg or ("" if got else "高德没搜到该地点")
        return items[:limit], online, info
    try:
        url = ("https://nominatim.openstreetmap.org/search"
               "?format=jsonv2&limit=%d&accept-language=zh-CN&q=%s"
               % (limit, urllib.parse.quote(q.strip())))
        req = urllib.request.Request(url, headers={
            "User-Agent": "sw-campus-tool/2.0 (local desktop app)",
            "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode("utf-8", "replace") or "[]")
        online = True
        for it in data if isinstance(data, list) else []:
            nm = str(it.get("display_name") or it.get("name") or "").strip()
            if not nm:
                continue
            _match(nm.lower(), nm, it.get("lat"), it.get("lon"), "OSM")
    except Exception:
        online = False
        info["msg"] = "在线搜索连不上（OSM 在国内不可达）"
    return items[:limit], online, info


class _MapHandler(BaseHTTPRequestHandler):


    _PORTS = tuple(":%d" % p for p in MAP_PORTS) + ("",)
    _HOSTS = set("127.0.0.1" + s for s in _PORTS) | set("localhost" + s for s in _PORTS)
    _ORIGINS = set("http://127.0.0.1" + s for s in _PORTS) | \
               set("http://localhost" + s for s in _PORTS)
    _MAX_BODY = 4 * 1024 * 1024

    def _guard(self, need_json=False):
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in self._HOSTS:
            self._send_json({"ok": False, "msg": "Host 不被允许"}, 403)
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in self._ORIGINS:
            self._send_json({"ok": False, "msg": "Origin 不被允许"}, 403)
            return False
        if need_json:
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                self._send_json({"ok": False,
                                 "msg": "Content-Type 必须是 application/json"}, 415)
                return False
        return True

    def _send_bytes(self, body, ctype, code=200, nocache=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if nocache:


            self.send_header("Cache-Control", "no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, code=200):
        self._send_bytes(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                         "application/json; charset=utf-8", code)

    def do_GET(self):
        try:
            if not self._guard():
                return


            p = urllib.parse.urlparse(self.path).path or "/"




            _PAGES = {"/": "qt_map.html", "/qt_map.html": "qt_map.html",
                      "/route_preview.html": "route_preview.html",
                      "/record_detail.html": "record_detail.html"}
            if p in _PAGES:
                _page = _PAGES[p]
                with open(os.path.join(_WEB, _page), "rb") as f:
                    self._send_bytes(f.read(), "text/html; charset=utf-8", nocache=True)
            elif p == "/api/campus":
                self._send_json(gui.campus_state())
            elif p == "/api/points":
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                force = (qs.get("force") or ["0"])[0] not in ("", "0", "false")
                self._send_json(gui.points_preview(force=force))
            elif p == "/api/routes":
                self._send_json(gui.routes_list())
            elif p == "/api/geocode":
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                net = (qs.get("online") or ["0"])[0] not in ("", "0", "false")
                items, online, info = _geocode((qs.get("q") or [""])[0], with_net=net)
                self._send_json({"ok": True, "items": items, "online": online,
                                 "key_set": bool(info.get("key_set")),
                                 "agent": info.get("agent") or "",
                                 "msg": info.get("msg") or ""})
            elif p == "/api/settings":

                self._send_json({"ok": True, "amap_key_set": bool(amap_key())})
            elif p == "/qwebchannel.js":
                self._send_bytes(_qwebchannel_js().encode("utf-8"),
                                 "application/javascript; charset=utf-8")
            elif p.startswith("/web/"):



                root = os.path.realpath(_WEB)
                rel = os.path.normpath(p[len("/web/"):]).lstrip("\\/")
                fp = os.path.realpath(os.path.join(root, rel))
                if (fp == root or fp.startswith(root + os.sep)) and os.path.isfile(fp):
                    ctype = ("application/javascript" if fp.endswith(".js")
                             else "text/css" if fp.endswith(".css")
                             else "application/octet-stream")
                    with open(fp, "rb") as f:
                        self._send_bytes(f.read(), ctype)
                else:
                    self.send_error(404)
            else:
                self.send_error(404)
        except Exception as e:
            self._send_json({"ok": False, "msg": str(e)[:200]}, 500)

    def do_POST(self):
        if not self._guard(need_json=True):
            return
        p = urllib.parse.urlparse(self.path).path or "/"
        if p not in ("/api/campus", "/api/route", "/api/settings", "/api/points"):
            self.send_error(404)
            return
        try:
            ln = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            ln = 0
        if ln < 0 or ln > self._MAX_BODY:
            self._send_json({"ok": False,
                             "msg": "请求体太大或长度非法（上限 %d 字节）" % self._MAX_BODY}, 413)
            return
        try:
            q = json.loads(self.rfile.read(ln).decode("utf-8") or "{}") if ln else {}
            if not isinstance(q, dict):
                raise ValueError("请求体必须是 JSON 对象")
        except Exception as e:
            self._send_json({"ok": False, "msg": "请求体不是合法 JSON：%s" % str(e)[:120]}, 400)
            return
        try:
            if p == "/api/campus":
                self._send_json(gui.save_campus(q))
                return
            if p == "/api/points":
                op = str(q.get("op") or "").lower()
                if op == "reset":
                    self._send_json(gui.points_reset(all_=bool(q.get("all"))))
                else:
                    self._send_json({"ok": False, "msg": "未知 op：%s" % op})
                return
            if p == "/api/settings":

                k = str(q.get("amap_key") or "").strip()
                if k and (len(k) > 64 or not re.match(r"^[0-9A-Za-z_\-]+$", k)):
                    self._send_json({"ok": False, "msg": "Key 格式不对（应为 32 位十六进制/字母数字）"})
                    return
                swmode.save_settings({"amap_key": k})
                self._send_json({"ok": True, "amap_key_set": bool(k)})
                return
            op = str(q.get("op") or "save").lower()
            if op == "save":
                res = gui.route_save(str(q.get("name") or ""), q.get("points"),
                                     bool(q.get("closed")), q.get("meta"))
            elif op == "load":
                res = gui.route_load(str(q.get("name") or ""))
            elif op == "remove":
                res = gui.route_remove(str(q.get("name") or ""))
            else:
                res = {"ok": False, "msg": "未知 op：%s" % op}
            self._send_json(res)
        except Exception as e:
            self._send_json({"ok": False, "msg": str(e)[:200]}, 500)

    def log_message(self, *a):
        pass


def _port_in_use(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


class _MapServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


def _ensure_map_server():
    if _map_server_ref["srv"] is not None and _map_server_ref["port"]:
        return _map_server_ref["port"]
    last_err = None
    for p in MAP_PORTS:
        if _port_in_use(p):
            last_err = OSError("端口 %d 已被占用" % p)
            continue
        try:
            srv = _MapServer(("127.0.0.1", p), _MapHandler)
        except OSError as e:
            last_err = e
            continue
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _map_server_ref["srv"] = srv
        _map_server_ref["port"] = p
        return p
    raise last_err or OSError("地图服务没有可用端口（%d~%d）"
                              % (MAP_PORTS[0], MAP_PORTS[-1]))


class MapBridge(QObject):

    def __init__(self, window):
        super().__init__()
        self.window = window

    @Slot(str, float, float, str)
    def campus_saved(self, name, lat, lon, city):
        self.window._campus_saved(name, lat, lon, city)

    @Slot(str, str, bool)
    def route_drawn(self, name, payload, closed):
        self.window._route_drawn(name, payload, closed)

    @Slot()
    def ask_draw(self):
        def _go():
            try:
                cur = self.window.routeBox.currentData() or ""
            except Exception:
                cur = ""
            self.window._open_route_page(cur)
        QTimer.singleShot(0, _go)

    @Slot()
    def prefetch_points(self):
        self.window._on_prefetch_points()

    @Slot(bool)
    def set_snap(self, on):
        try:
            self.window.snapChk.setChecked(bool(on))
        except Exception:
            pass


class _KmSpin(QDoubleSpinBox):

    def _num(self, text) -> str:
        t = str(text or "")
        sfx = self.suffix()
        if sfx and t.endswith(sfx):
            t = t[: -len(sfx)]
        return t.replace(",", "").replace("，", "").strip()

    def validate(self, text, pos):  
        t = self._num(text)
        if not t or t in ("-", ".", "-."):
            return (QValidator.Intermediate, text, pos)
        try:
            float(t)
        except ValueError:

            return (QValidator.Intermediate, text, pos)
        return (QValidator.Acceptable, text, pos)

    def valueFromText(self, text):  
        t = self._num(text)
        try:
            v = float(t)
        except ValueError:
            return self.value()
        return max(self.minimum(), min(self.maximum(), v))


class DateTimePicker(QDateTimeEdit):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCalendarPopup(False)
        self._popup_open = False

    def mousePressEvent(self, e):



        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self._open_picker()
        e.accept()

    def _open_picker(self):
        if self._popup_open:
            return
        self._popup_open = True
        tok = THEMES.get(_ACTIVE_THEME["name"], THEMES["light"])
        dlg = QDialog(self)
        dlg.setObjectName("pickDlg")
        dlg.setWindowTitle("选择日期与时间")
        dlg.setModal(True)
        dlg.setMinimumWidth(372)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)


        nav = QHBoxLayout()
        nav.setSpacing(6)
        head = QLabel("")
        head.setObjectName("pickHead")
        head.setAlignment(Qt.AlignCenter)
        prevBtn = QPushButton("‹")
        nextBtn = QPushButton("›")
        for b, tip in ((prevBtn, "上一个月"), (nextBtn, "下一个月")):
            b.setProperty("kind", "icon")
            b.setProperty("size", "small")
            b.setFixedWidth(40)
            b.setToolTip(tip)

        cal = QCalendarWidget()
        cal.setNavigationBarVisible(False)
        cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        cal.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        cal.setGridVisible(False)
        cal.setFirstDayOfWeek(Qt.Monday)
        cal.setSelectedDate(self.date())
        cal.setFixedHeight(252)
        pal = cal.palette()

        for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            pal.setColor(grp, QPalette.Highlight, QColor(tok["primary"]))
            pal.setColor(grp, QPalette.HighlightedText, QColor(tok["onPrimary"]))
        cal.setPalette(pal)
        wk = QTextCharFormat()
        wk.setForeground(QColor(tok["err"]))
        for d in (Qt.Saturday, Qt.Sunday):
            cal.setWeekdayTextFormat(d, wk)
        today = QDate.currentDate()

        def fmt_today():
            f = QTextCharFormat()
            f.setFontWeight(QFont.Bold)
            f.setForeground(QColor(tok["primary"]))
            return f

        cal.setDateTextFormat(today, fmt_today())


        sel = {"d": None}

        def paint_sel():
            if sel["d"] is not None:
                cal.setDateTextFormat(sel["d"], QTextCharFormat())
                if sel["d"] == today:
                    cal.setDateTextFormat(today, fmt_today())
            d = cal.selectedDate()
            f = QTextCharFormat()
            f.setBackground(QColor(tok["primary"]))
            f.setForeground(QColor(tok["onPrimary"]))
            f.setFontWeight(QFont.Bold)
            cal.setDateTextFormat(d, f)
            sel["d"] = d

        paint_sel()

        def sync_head(*_a):
            head.setText("%d 年 %d 月" % (cal.yearShown(), cal.monthShown()))

        cal.currentPageChanged.connect(sync_head)
        prevBtn.clicked.connect(cal.showPreviousMonth)
        nextBtn.clicked.connect(cal.showNextMonth)
        sync_head()
        nav.addWidget(prevBtn)
        nav.addWidget(head, 1)
        nav.addWidget(nextBtn)

        te = QTimeEdit(self.time())
        te.setDisplayFormat("HH:mm:ss")
        te.setMinimumHeight(42)
        te.setAlignment(Qt.AlignCenter)

        prev = QLabel("")
        prev.setObjectName("pickOut")
        prev.setAlignment(Qt.AlignCenter)

        def refresh():
            paint_sel()
            prev.setText(QDateTime(cal.selectedDate(), te.time())
                         .toString("yyyy-MM-dd HH:mm:ss"))

        cal.clicked.connect(lambda *_: refresh())
        cal.selectionChanged.connect(lambda *_: paint_sel())
        te.timeChanged.connect(lambda *_: refresh())
        refresh()

        quick_d = QHBoxLayout()
        quick_d.setSpacing(6)
        for i, txt in enumerate(("今天", "昨天", "前天", "两天前")):
            b = QPushButton(txt)
            b.setProperty("kind", "gray")
            b.setProperty("size", "small")
            b.clicked.connect(lambda _=False, n=i: (
                cal.setSelectedDate(QDate.currentDate().addDays(-n)), refresh()))
            quick_d.addWidget(b)
        quick_d.addStretch(1)

        btns = QHBoxLayout()
        cancel = QPushButton("取消")
        cancel.setProperty("kind", "gray")
        cancel.clicked.connect(dlg.reject)
        ok = QPushButton("确定")
        ok.setMinimumWidth(98)
        ok.clicked.connect(dlg.accept)
        btns.addWidget(cancel)
        btns.addStretch(1)
        btns.addWidget(ok)

        v.addLayout(nav)
        v.addWidget(cal)
        v.addLayout(quick_d)
        v.addWidget(te)
        v.addWidget(prev)
        v.addLayout(btns)
        try:
            dlg.adjustSize()
            dlg.setFixedWidth(392)
            cal.setFocus()
            win = self.window()
            if win is not None:
                c = win.geometry().center()
                dlg.move(c.x() - dlg.width() // 2, c.y() - dlg.height() // 2)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.setDateTime(QDateTime(cal.selectedDate(), te.time()))
        finally:
            self._popup_open = False


def _quick_server_logout(sess):
    import urllib.request as _u
    orig = _u.urlopen

    def _fast(*a, **kw):
        kw["timeout"] = 3
        return orig(*a, **kw)

    _u.urlopen = _fast
    try:
        c = gui.swcli.Client()
        c.session = dict(sess or {})
        if not (c.uid and c.token):
            gui.log_write("服务端注销跳过：本地已无 token", "warn")
            return True
        for path in ("/api/v61300/user/userLogout", "/api/v6/user/logout"):
            gui.log_write("服务端注销 → %s" % path, "info")
            _st, biz, _err, _raw = c.call("POST", path, "{}", verbose=False)
            if _st == 401:
                gui.log_write("服务端 token 已失效，视为旧账号已退出", "warn")
                return True
            if biz is not None and biz.get("error") in (10000, None):
                gui.log_write("服务端注销成功（%s）" % path.rsplit("/", 1)[-1], "ok")
                return True
            gui.log_write("服务端注销接口返回异常，换下一个", "warn")
        gui.log_write("服务端注销两个接口都没成功：只影响服务端留痕，本地已退出", "warn")
        return False
    except Exception as ex:            
        gui.log_write("服务端注销失败（忽略）：%s" % str(ex)[:80], "warn")
        return False
    finally:
        _u.urlopen = orig


class _Task(QObject):
    done = Signal(object)
    fail = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            r = self._fn()
        except Exception as e:  
            self.fail.emit("%s: %s" % (type(e).__name__, e))
            return
        self.done.emit(r)


def _mix_color(c1, c2, t):
    t = max(0.0, min(1.0, float(t)))
    return QColor(int(c1.red() * (1 - t) + c2.red() * t),
                  int(c1.green() * (1 - t) + c2.green() * t),
                  int(c1.blue() * (1 - t) + c2.blue() * t))


class _SlideCanvas(QWidget):

    dragged = Signal(int)          

    def __init__(self, parent=None):
        super().__init__(parent)
        self._img = None
        self._line = QColor("#E3E9F2")
        self.setCursor(Qt.OpenHandCursor)

    def set_line(self, c):
        self._line = QColor(c)

    def set_image(self, pm):
        self._img = pm
        self.setFixedSize(pm.size())
        self.update()

    def paintEvent(self, _ev):
        if self._img is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                            10, 10)
        p.setClipPath(path)
        p.drawPixmap(0, 0, self._img)
        p.setClipping(False)
        p.setPen(QPen(self._line, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def _emit(self, ev):
        self.dragged.emit(int(ev.position().x()))

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._emit(ev)

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.LeftButton:
            self._emit(ev)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._emit(ev)


class _SlideTrack(QWidget):

    valueChanged = Signal(int)

    KW = 40                        
    TRACK_H = 40                   

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self._max = 0
        self._val = 0
        self._drag = False
        self._c_line = QColor(colors.get("line") or "#E3E9F2")
        self._c_track = QColor(colors.get("track") or "#F1F5F9")
        self._c_acc = QColor(colors.get("accent") or "#0EA5E9")
        self._c_sub = QColor(colors.get("sub") or "#94A3B8")
        self.setFixedHeight(self.TRACK_H + 8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip("按住拖动；方向键 1px 微调（Shift 10px）")


    def setRange(self, mx):
        self._max = max(0, int(mx))
        if self._val > self._max:
            self.setValue(self._max)
        self.update()

    def value(self):
        return self._val

    def setValue(self, v, emit=True):
        v = max(0, min(int(v or 0), self._max))
        if v == self._val:
            return
        self._val = v
        self.update()
        if emit:
            self.valueChanged.emit(v)

    def _x_of(self, v):
        travel = max(0, self.width() - self.KW)
        return int(round(travel * (v / float(self._max)))) if self._max else 0

    def _apply(self, px):
        travel = max(1, self.width() - self.KW)
        self.setValue(int(round((px - self.KW / 2.0) / travel * self._max)))


    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        top = (self.height() - self.TRACK_H) / 2.0
        rect = QRectF(0.5, top + 0.5, self.width() - 1.0, self.TRACK_H - 1.0)
        rad = (self.TRACK_H - 1) / 2.0


        p.setPen(QPen(self._c_line, 1))
        p.setBrush(self._c_track)
        p.drawRoundedRect(rect, rad, rad)


        kx = self._x_of(self._val)
        if self._val > 0:
            w = max(kx + self.KW / 2.0 - rect.left(), self.TRACK_H - 1.0)
            g = QLinearGradient(rect.left(), 0, rect.left() + w, 0)
            g.setColorAt(0.0, self._c_acc.lighter(118))
            g.setColorAt(1.0, self._c_acc)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(rect.left(), rect.top(), w, rect.height()),
                              rad, rad)


        if self._val == 0 and not self._drag:
            p.setPen(self._c_sub)
            f = p.font()
            f.setPixelSize(12)
            p.setFont(f)
            p.drawText(rect, Qt.AlignCenter, "拖动滑块，把拼图补进缺口")


        p.setPen(Qt.NoPen)
        for grow, alpha in ((6, 18), (3, 26)):
            p.setBrush(QColor(15, 23, 42, alpha))
            p.drawEllipse(QRectF(kx - grow / 2.0, top + 1 - grow / 2.0,
                                 self.KW + grow, self.TRACK_H + grow))


        knob = QRectF(kx, top, self.KW, self.TRACK_H)
        p.setPen(QPen(self._c_line, 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(knob)


        pen = QPen(QColor("#B6C2D3" if self._c_track.lightness() > 120
                          else "#5A6B84"), 1.7)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cy = top + self.TRACK_H / 2.0
        for dx in (-4.5, 0.0, 4.5):
            p.drawLine(QPointF(kx + self.KW / 2.0 + dx, cy - 6),
                       QPointF(kx + self.KW / 2.0 + dx, cy + 6))


        if self._drag or self.hasFocus():
            _ring = QColor(self._c_acc)
            _ring.setAlpha(110)
            p.setPen(QPen(_ring, 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(knob.adjusted(-1.5, -1.5, 1.5, 1.5))


    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self._max > 0:
            self._drag = True
            self.setFocus()
            self._apply(ev.position().x())
            self.update()

    def mouseMoveEvent(self, ev):
        if self._drag:
            self._apply(ev.position().x())

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag = False
            self.update()

    def keyPressEvent(self, ev):
        step = 10 if (ev.modifiers() & Qt.ShiftModifier) else 1
        k = ev.key()
        if k == Qt.Key_Left:
            self.setValue(self._val - step)
        elif k == Qt.Key_Right:
            self.setValue(self._val + step)
        elif k == Qt.Key_Home:
            self.setValue(0)
        elif k == Qt.Key_End:
            self.setValue(self._max)
        else:
            super().keyPressEvent(ev)


class _SlideManualDialog(QDialog):

    ZOOM = 2

    def __init__(self, bg_png, sl_png, ypos=None, guess=0, parent=None):
        super().__init__(parent)
        self.setWindowTitle("安全验证 · 手动过滑块")
        self.setModal(True)
        self._ok = False
        self._value = 0
        self._maxx = 0
        self._bgPm = None
        self._slPm = None


        _th = getattr(parent, "_theme", None)
        if _th not in THEMES:
            _th = ("dark" if self.palette().color(QPalette.Window).lightness() < 90
                   else "light")
        tok = THEMES[_th]
        self._c = {"line": tok["border"], "track": tok["chip"],
                   "accent": tok["primary"], "sub": tok["text3"],
                   "text": tok["text"], "text2": tok["text2"],
                   "card": tok["card"]}
        self.setStyleSheet("QDialog{background:%s;}" % self._c["card"])

        bg = QPixmap()
        bg.loadFromData(bg_png or b"")
        sl = QPixmap()
        sl.loadFromData(sl_png or b"")
        if not bg.isNull() and not sl.isNull():
            z = self.ZOOM
            self._bgPm = bg.scaled(bg.width() * z, bg.height() * z,
                                   Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self._slPm = sl.scaled(sl.width() * z, sl.height() * z,
                                   Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self._slw = sl.width()
            self._maxx = max(0, bg.width() - sl.width())
            try:
                self._y = int(ypos)
            except (TypeError, ValueError):
                self._y = max(0, (bg.height() - sl.height()) // 2)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)


        title = QLabel("安全验证")
        _f = title.font()
        _f.setPixelSize(16)
        _f.setBold(True)
        title.setFont(_f)
        title.setStyleSheet("color:%s;" % self._c["text"])
        sub = QLabel("拖动滑块，把拼图块补进底图里的缺口；对准后点「确定」")
        sub.setStyleSheet("color:%s;font-size:12px;" % self._c["text2"])
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)

        self._canvas = _SlideCanvas()
        self._canvas.set_line(self._c["line"])
        self._canvas.dragged.connect(self._on_drag)
        lay.addWidget(self._canvas, 0, Qt.AlignHCenter)


        row = QHBoxLayout()
        row.setSpacing(10)
        self._track = _SlideTrack(self._c)
        self._track.setMinimumWidth(320)
        self._track.setRange(max(0, self._maxx))
        self._track.valueChanged.connect(self._on_track)
        self._valLab = QLabel("0 px")
        self._valLab.setAlignment(Qt.AlignCenter)
        self._valLab.setMinimumWidth(56)
        self._valLab.setStyleSheet(
            "QLabel{background:%s;color:%s;border-radius:10px;"
            "padding:3px 8px;font-size:11px;}" % (self._c["track"],
                                                  self._c["text2"]))
        row.addWidget(self._track, 1)
        row.addWidget(self._valLab)
        lay.addLayout(row)


        foot = QHBoxLayout()
        foot.setSpacing(10)



        self._ghost = QToolButton()
        self._ghost.setText("半透明")
        self._ghost.setCheckable(True)
        self._ghost.setChecked(True)
        self._ghost.setCursor(Qt.PointingHandCursor)
        self._ghost.setToolTip("透过拼图块看到底下的缺口边缘；取消勾选看实色边缘")

        _acc_tint = _mix_color(QColor(self._c["card"]),
                               QColor(self._c["accent"]), 0.14)
        _acc_line = _mix_color(QColor(self._c["card"]),
                               QColor(self._c["accent"]), 0.45)
        self._ghost.setStyleSheet(
            "QToolButton{border:1px solid %s;border-radius:11px;padding:5px 12px;"
            "font-size:12px;color:%s;background:transparent;}"
            "QToolButton:hover{border-color:%s;}"
            "QToolButton:checked{background:%s;border-color:%s;color:%s;"
            "font-weight:600;}"
            % (self._c["line"], self._c["text2"], _acc_line.name(),
               _acc_tint.name(), _acc_line.name(), self._c["accent"]))
        self._ghost.toggled.connect(lambda *_: self._render())
        foot.addWidget(self._ghost)
        foot.addStretch(1)

        b_ok = QPushButton("确定")
        b_cancel = QPushButton("取消登录")
        for _b in (b_ok, b_cancel):
            _b.setProperty("size", "small")
            _b.setCursor(Qt.PointingHandCursor)
            _b.setMinimumHeight(34)
            _b.setMinimumWidth(96)
        b_cancel.setProperty("kind", "gray")
        b_ok.setDefault(True)
        foot.addWidget(b_cancel)
        foot.addWidget(b_ok)
        lay.addLayout(foot)

        b_cancel.clicked.connect(self.reject)
        b_ok.clicked.connect(self._accept)

        if self._bgPm is None:
            sub.setText("滑块图片没下载成功，请关掉重试（或检查网络）。")
            self._track.setEnabled(False)
            b_ok.setEnabled(False)
        else:

            self._set_value(guess)
            self._track.setFocus()


    def _set_value(self, v):
        v = max(0, min(int(v or 0), self._maxx))
        self._value = v
        if self._track.value() != v:
            self._track.blockSignals(True)
            self._track.setValue(v)
            self._track.blockSignals(False)
        self._valLab.setText("%d px" % v)
        self._render()

    def _on_track(self, v):
        self._set_value(v)

    def _on_drag(self, dx):
        if self._bgPm is None:
            return

        self._set_value(int(dx / self.ZOOM) - (self._slw // 2))

    def _render(self):
        if self._bgPm is None:
            return
        pm = QPixmap(self._bgPm)
        p = QPainter(pm)
        try:
            p.setOpacity(0.62 if self._ghost.isChecked() else 1.0)
        except Exception:
            pass
        p.drawPixmap(self._value * self.ZOOM, self._y * self.ZOOM, self._slPm)
        p.end()
        self._canvas.set_image(pm)


    def _accept(self):
        self._ok = True
        self.accept()

    def value(self):
        return int(self._value if self._ok else 0)


class MainWindow(QMainWindow):
    _PAGES = ("概览", "跑步", "路线", "室内", "AI运动", "记录",
              "日志", "设置")



    _slide_req = Signal(object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        _ic = _icon_path()
        if _ic:
            self.setWindowIcon(QIcon(_ic))
        self.resize(1300, 880)
        self.setMinimumSize(1000, 680)
        self._logs = []            
        self._log_cursor = -1      
        self._records = []
        self._logged = False
        self._initial_snapshot_started = False

        self._prefs = _load_prefs()

        self._slide_req.connect(self._on_slide_request, Qt.QueuedConnection)
        self._tray = None
        self._quitting = False     


        self._adding_acct = False
        self._tasks = []           
        self._task_cb = {}
        self._busy = 0
        self._theme = _load_theme()
        self._migrate_legacy_accts()


        try:
            gui.swcli.seed_devices_from_identity()
        except Exception as _e:
            _trace("清理默认设备条目失败：%r" % (_e,))
        _trace("MainWindow: _build_ui 开始")
        self._build_ui()
        _trace("MainWindow: _build_ui 完成")
        self._setup_tray()
        self._restore_creds()
        self._paint_nav_icons()
        _trace("MainWindow: _go(0) 开始")
        self._go(0)
        _trace("MainWindow: _go(0) 完成")

        self._on_now_time(quiet=True)
        self._update_pace_total()

        self._initial_snapshot_started = True
        self._bg(gui.get_snapshot, self._after_refresh)

        self._log_timer = QTimer(self)
        self._log_timer.timeout.connect(self._poll_logs)
        self._log_timer.start(800)

        self._run_secs = 0
        self._run_timer = QTimer(self)
        self._run_timer.timeout.connect(self._tick_run)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start(1000)
        self._tick_clock()

        QTimer.singleShot(1500, self._check_side_notice)


    def _round_pix(self, src: QPixmap, size: int) -> QPixmap:
        out = QPixmap(size, size)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        path = QPainterPath()
        path.addEllipse(0, 0, size, size)
        p.setClipPath(path)
        p.drawPixmap(0, 0, size, size,
                     src.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                                Qt.SmoothTransformation))
        p.end()
        return out

    def _fetch_avatar(self, url, size, cb):
        url = (url or "").strip()
        if not url.startswith(("http://", "https://")):
            return
        key = (url, int(size))
        hit = getattr(self, "_av_cache", {}).get(key)
        if hit is not None:
            try:
                cb(hit)
            except Exception:
                pass
            return

        def _get():
            try:
                import urllib.request
                req = urllib.request.Request(url, headers={
                    "User-Agent": "okhttp/4.12.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    return r.read()
            except Exception:
                return None

        def _put(data):
            if not data:
                return
            try:
                pm = QPixmap()
                if not pm.loadFromData(data):
                    return
                out = self._round_pix(pm, int(size))
                if not hasattr(self, "_av_cache"):
                    self._av_cache = {}
                self._av_cache[key] = out
                cb(out)
            except Exception:
                pass

        self._bg(_get, _put, idle=True)

    def _load_avatar(self, url):
        url = (url or "").strip()
        if not url or not url.startswith(("http://", "https://")):
            return

        def _fetch():
            try:
                import urllib.request
                req = urllib.request.Request(url, headers={
                    "User-Agent": "okhttp/4.12.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    return r.read()
            except Exception:
                return None

        def _apply(data):
            if not data:
                return
            try:
                pm = QPixmap()
                if not pm.loadFromData(data):
                    return

                self._set_avatar_pixmap(pm)

            except Exception:
                pass

        self._bg(_fetch, _apply, idle=True)

    def _set_avatar_pixmap(self, src: QPixmap):
        def _round(pm, size):
            out = QPixmap(size, size)
            out.fill(Qt.transparent)
            p = QPainter(out)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            path = QPainterPath()
            path.addEllipse(0, 0, size, size)
            p.setClipPath(path)
            p.drawPixmap(0, 0, size, size,
                         pm.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                                   Qt.SmoothTransformation))
            p.end()
            return out
        for wdg, size in ((self.heroAv, 54), (self.miniAv, 30),
                          (self.topAv, 24)):
            try:
                wdg.setPixmap(_round(src, size))
            except Exception:
                pass

    def _bg(self, fn, ok, err=None, busy=False, idle=True):
        t = _Task(fn)
        self._tasks.append(t)
        self._task_cb[id(t)] = (ok, err, busy, idle)
        t.done.connect(self._task_finished)
        t.fail.connect(self._task_failed)
        if busy:
            self._busy += 1
            self._set_busy(True)
        t.start()
        return t

    @Slot(object)
    def _task_finished(self, result):
        t = self.sender()
        ok, _err, busy, idle = self._task_cb.pop(id(t), (None, None, False, True))
        if t in self._tasks:
            self._tasks.remove(t)
        if busy:
            self._busy = max(0, self._busy - 1)
        if idle and self._busy == 0:
            self._set_busy(False)
        if ok:
            ok(result)

    @Slot(str)
    def _task_failed(self, msg):
        t = self.sender()
        _ok, err, busy, idle = self._task_cb.pop(id(t), (None, None, False, True))
        if t in self._tasks:
            self._tasks.remove(t)
        if busy:
            self._busy = max(0, self._busy - 1)
        if idle and self._busy == 0:
            self._set_busy(False)
        if err:
            err(msg)
        else:
            self._toast("操作失败：" + msg)

    def _set_busy(self, on):
        self.connChip.setText("● 处理中…" if on else "● 就绪")
        self.connChip.setObjectName("chipWarn" if on else "chipOk")
        self._repolish(self.connChip)

    @staticmethod
    def _repolish(w):
        w.style().unpolish(w)
        w.style().polish(w)


    def _build_ui(self):
        central = QWidget()
        central.setObjectName("central")




        central.setAttribute(Qt.WA_StyledBackground, True)
        central.setAutoFillBackground(True)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_side())

        right = QWidget()




        right.setObjectName("contentPane")
        right.setAttribute(Qt.WA_StyledBackground, True)
        right.setAutoFillBackground(True)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(22, 16, 22, 16)
        rv.setSpacing(14)
        rv.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_dash())
        self.stack.addWidget(self._page_run())
        self.stack.addWidget(self._page_route())
        self.stack.addWidget(self._page_indoor())
        self.stack.addWidget(self._page_ai())
        self.stack.addWidget(self._page_records())
        self.stack.addWidget(self._page_logs())
        self.stack.addWidget(self._page_settings())
        rv.addWidget(self.stack, 1)
        root.addWidget(right, 1)

        self.acctOverlay = Scrim(central)
        self.acctOverlay.setObjectName("overlay")
        self.acctOverlay._close = self._close_acct_panel
        self.acctOverlay.hide()
        ov = QVBoxLayout(self.acctOverlay)
        ov.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("acctPanel")
        panel.setFixedWidth(500)
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(20, 18, 20, 18)
        pv.setSpacing(13)
        head = QHBoxLayout()
        head.setSpacing(8)
        pt = QLabel("账号切换")
        pt.setObjectName("panelTitle")
        close = QPushButton()
        close.setObjectName("rowDel")
        close.setFixedSize(30, 30)
        close.setIcon(_icon("close", _ICON_COLOR, 16, 1.9))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self._close_acct_panel)
        head.addWidget(pt)
        head.addStretch(1)
        head.addWidget(close)
        pv.addLayout(head)
        self.acctNote = QLabel("")
        self.acctNote.setObjectName("hint")
        self.acctNote.setWordWrap(True)
        pv.addWidget(self.acctNote)


        self.acctListBox = QVBoxLayout()
        self.acctListBox.setSpacing(8)
        self.acctListBox.setContentsMargins(0, 0, 0, 0)
        _holder = QWidget()
        _holder.setObjectName("acctHolder")
        _holder.setLayout(self.acctListBox)
        self.acctScroll = QScrollArea()
        self.acctScroll.setWidgetResizable(True)
        self.acctScroll.setFrameShape(QFrame.NoFrame)
        self.acctScroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.acctScroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        self.acctScroll.viewport().setAutoFillBackground(False)




        _holder.setAttribute(Qt.WA_StyledBackground, True)
        _holder.setStyleSheet("QWidget#acctHolder{background:transparent;}")
        self.acctScroll.setWidget(_holder)
        pv.addWidget(self.acctScroll, 1)
        foot = QHBoxLayout()
        foot.setSpacing(9)
        self.acctAddBtn = QPushButton("  添加账号")
        self.acctAddBtn.setProperty("kind", "gray")
        self.acctAddBtn.setIcon(_icon("plus", _ICON_COLOR, 16, 1.9))
        self.acctAddBtn.setIconSize(QSize(16, 16))
        self.acctAddBtn.setCursor(Qt.PointingHandCursor)
        self.acctAddBtn.clicked.connect(self._acct_add_new)
        self.acctSyncBtn = QPushButton("刷新账号")
        self.acctSyncBtn.setProperty("kind", "gray")
        self.acctSyncBtn.setIcon(_icon("refresh", _ICON_COLOR, 16, 1.9))
        self.acctSyncBtn.setIconSize(QSize(16, 16))
        self.acctSyncBtn.setCursor(Qt.PointingHandCursor)
        self.acctSyncBtn.setToolTip("重新读取账号名单并清除旧会话")
        self.acctSyncBtn.clicked.connect(self._refresh_accounts_and_data)
        self.acctOutBtn = QPushButton("退出登录")
        self.acctOutBtn.setProperty("kind", "danger")
        self.acctOutBtn.setCursor(Qt.PointingHandCursor)
        self.acctOutBtn.clicked.connect(self._acct_logout)
        foot.addWidget(self.acctAddBtn)
        foot.addWidget(self.acctSyncBtn)
        foot.addStretch(1)
        foot.addWidget(self.acctOutBtn)
        pv.addLayout(foot)
        ov.addWidget(panel, 0, Qt.AlignCenter)
        self._go(0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "acctOverlay", None) is not None and self.centralWidget():
            self.acctOverlay.setGeometry(self.centralWidget().rect())


        if self.centralWidget() is not None:
            self.centralWidget().update()

    def changeEvent(self, e):
        super().changeEvent(e)
        try:
            if (e.type() == QEvent.WindowStateChange
                    and not self.isMinimized()):
                QTimer.singleShot(80, self._refresh_after_restore)
        except Exception:
            pass

    def _card(self, title, title_id="cardTitle", right=None):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 16)
        v.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel(title)
        t.setObjectName(title_id)
        head.addWidget(t)
        head.addStretch(1)
        if right is not None:
            head.addWidget(right)
        v.addLayout(head)
        return f, v, t

    @staticmethod
    def _fld(label):
        lab = QLabel(label)
        lab.setObjectName("fld")
        return lab

    @staticmethod
    def _seal_web_view(view, theme_name="light"):
        card = QColor(THEMES.get(theme_name, THEMES["light"])["card"])
        try:
            view.setAttribute(Qt.WA_OpaquePaintEvent, False)
        except Exception:
            pass
        try:
            view.setAutoFillBackground(True)
            pal = view.palette()
            pal.setColor(QPalette.Window, card)
            view.setPalette(pal)
        except Exception:
            pass
        try:
            view.page().setBackgroundColor(card)
        except Exception:
            pass

    @staticmethod
    def _hint(text):
        lab = QLabel(text)
        lab.setObjectName("hint")
        lab.setWordWrap(True)
        return lab

    @staticmethod
    def _row(*widgets, **kw):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(kw.get("spacing", 8))
        for x in widgets:
            h.addWidget(x)
        return w

    def _build_side(self):
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(224)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 18, 14, 14)
        sv.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(11)
        self.logo = QLabel("")
        self.logo.setObjectName("logo")
        self.logo.setFixedSize(38, 38)
        self.logo.setAlignment(Qt.AlignCenter)
        bt = QVBoxLayout()
        bt.setSpacing(1)
        nm = QLabel("sw-control")
        nm.setObjectName("brandName")
        sb = QLabel(VERSION_TAG)
        sb.setObjectName("brandSub")
        bt.addWidget(nm)
        bt.addWidget(sb)
        brand.addWidget(self.logo)
        brand.addLayout(bt)
        brand.addStretch(1)
        sv.addLayout(brand)
        sv.addSpacing(18)

        sec = QLabel("导 航")
        sec.setObjectName("sideSec")
        sv.addWidget(sec)
        sv.addSpacing(2)
        self.navBtns = []
        self.navGroup = QButtonGroup(self)
        self.navGroup.setExclusive(True)
        for i, (_ic, txt, tip) in enumerate(NAV_ITEMS):
            b = QPushButton("  " + txt)
            b.setProperty("kind", "nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, k=i: self._go(k))
            self.navGroup.addButton(b, i)
            sv.addWidget(b)
            self.navBtns.append(b)
        sv.addStretch(1)


        self.acctMini = Clickable()
        self.acctMini.setObjectName("acctMini")
        self.acctMini.setToolTip("点这里切换账号")
        self.acctMini.clicked.connect(self._open_acct_panel)
        mv = QVBoxLayout(self.acctMini)
        mv.setContentsMargins(11, 11, 11, 11)
        mv.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(9)
        self.miniAv = QLabel("?")
        self.miniAv.setObjectName("miniAv")
        self.miniAv.setFixedSize(30, 30)
        self.miniAv.setAlignment(Qt.AlignCenter)
        mt = QVBoxLayout()
        mt.setSpacing(1)
        self.miniName = QLabel("未登录")
        self.miniName.setObjectName("miniName")
        self.miniSub = QLabel("点“登录”开始")
        self.miniSub.setObjectName("miniSub")
        mt.addWidget(self.miniName)
        mt.addWidget(self.miniSub)
        top.addWidget(self.miniAv)
        top.addLayout(mt, 1)
        self.miniSwap = QLabel("")
        self.miniSwap.setFixedSize(16, 16)
        top.addWidget(self.miniSwap)
        mv.addLayout(top)
        self.miniBtn = QPushButton("登录")
        self.miniBtn.setProperty("kind", "gray")
        self.miniBtn.setProperty("size", "small")
        self.miniBtn.setCursor(Qt.PointingHandCursor)
        self.miniBtn.clicked.connect(self._on_mini_btn)
        mv.addWidget(self.miniBtn)


        notice = QLabel()
        notice.setObjectName("sideNotice")
        notice.setWordWrap(True)
        notice.setTextFormat(Qt.RichText)
        notice.setText(SIDE_NOTICE_HTML)
        sv.addWidget(notice)
        sv.addSpacing(4)
        sv.addWidget(self.acctMini)
        return side

    def _check_side_notice(self):
        try:
            w = self.findChild(QLabel, "sideNotice")
        except Exception:
            w = None
        bad = ""
        if w is None:
            bad = "提示条不存在"
        elif w.isHidden():
            bad = "提示条被隐藏"
        else:
            try:
                import hashlib as _hl
                _h = _hl.sha256(w.text().encode("utf-8")).hexdigest()
            except Exception:
                _h = ""
            if _h != SIDE_NOTICE_SHA256:
                bad = "提示内容被改动"
        if not bad:
            return
        _trace("侧栏声明自检失败：%s" % bad)
        try:
            self._quitting = True       
        except Exception:
            pass
        try:
            QMessageBox.critical(
                self, "界面校验失败",
                "检测到程序界面被修改：%s。\n\n"
                "本软件完全免费提供，被改动的版本可能被他人拿去倒卖。"
                "请从原始来源重新获取，不要继续使用。" % bad)
        except Exception:
            pass
        try:
            QApplication.instance().quit()
        except Exception:
            pass

    def _paint_nav_icons(self):
        t = THEMES[self._theme]
        for i, (ic, _txt, _tip) in enumerate(NAV_ITEMS):
            if i >= len(self.navBtns):
                return
            b = self.navBtns[i]
            col = t["selText"] if b.isChecked() else t["text2"]
            b.setIcon(_icon(ic, col, 18, 1.9 if b.isChecked() else 1.7))
        if hasattr(self, "logo"):

            self._paint_logo()
        if hasattr(self, "miniSwap"):
            self.miniSwap.setPixmap(_icon("swap", t["text3"], 16, 1.8).pixmap(16, 16))

    def _paint_logo(self):
        pm = QPixmap(_icon_path()) if _icon_path() else QPixmap()
        if pm.isNull():
            self.logo.setPixmap(_icon("run", "#FFFFFF", 20, 2.1).pixmap(20, 20))
            self.logo.setStyleSheet(
                "background:%s;border-radius:11px;" % LOGO_COLOR)
            return
        self.logo.setStyleSheet("")
        self.logo.setPixmap(pm.scaled(38, 38, Qt.KeepAspectRatio,
                                      Qt.SmoothTransformation))

    def _build_topbar(self):
        bar = QWidget()
        box = QHBoxLayout(bar)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(9)
        self.pageTitle = QLabel("概览")
        self.pageTitle.setObjectName("pageTitle")
        box.addWidget(self.pageTitle)
        box.addStretch(1)

        self.acctChip = Clickable()
        self.acctChip.setObjectName("acctChip")
        self.acctChip.setCursor(Qt.PointingHandCursor)
        cl = QHBoxLayout(self.acctChip)
        cl.setContentsMargins(5, 3, 11, 3)
        cl.setSpacing(7)
        self.topAv = QLabel("？")
        self.topAv.setObjectName("topAv")
        self.topAv.setFixedSize(24, 24)
        self.topAv.setAlignment(Qt.AlignCenter)
        self.topAcct = QLabel("未登录")
        self.topAcct.setObjectName("topAcct")
        cl.addWidget(self.topAv)
        cl.addWidget(self.topAcct)
        self.acctChip.clicked.connect(self._on_mini_btn)
        self.acctChip.setToolTip("当前账号：未登录\n点这里去登录")
        self.runChip = QLabel("提交中 0s")
        self.runChip.setObjectName("chipWarn")
        self.runChip.hide()

        self.clockLbl = QLabel("")
        self.clockLbl.setObjectName("clockLbl")
        self.clockLbl.setToolTip("北京时间（UTC+8，与电脑系统时区无关）")

        self.creditChip = QLabel("")
        self.creditChip.setObjectName("creditChip")
        self.creditChip.setCursor(Qt.PointingHandCursor)
        self.creditChip.hide()
        self.connChip = QLabel("● 加载中…")
        self.connChip.setObjectName("chip")


        self.todayChip = QLabel("今日 0/2")
        self.todayChip.setObjectName("chip")
        self.todayChip.hide()
        self.themeBtn = QPushButton("🌙")
        self.themeBtn.setProperty("kind", "icon")
        self.themeBtn.setToolTip("切换深色 / 浅色主题")
        self.themeBtn.setCursor(Qt.PointingHandCursor)
        self.themeBtn.clicked.connect(self._toggle_theme)
        self.refreshBtn = QPushButton("刷新")
        self.refreshBtn.setProperty("kind", "gray")
        self.refreshBtn.setProperty("size", "small")
        self.refreshBtn.setCursor(Qt.PointingHandCursor)
        self.refreshBtn.setToolTip("刷新账号名单、校区与记录")
        self.refreshBtn.clicked.connect(self._refresh_accounts_and_data)
        for w in (self.clockLbl, self.runChip, self.connChip, self.creditChip,
                  self.acctChip, self.themeBtn, self.refreshBtn):
            box.addWidget(w)
        return bar

    def _refresh_accounts_and_data(self):
        self._render_acct_rows()
        self._refresh_all()

    def _clear_cached_account_token(self, username):
        if not username:
            return
        import glob
        _main = os.path.abspath(self._accts_path())
        _main_rows = None
        for path in glob.glob(os.path.join(paths.data_dir(), "qt_accts*.json")):
            try:
                with open(path, encoding="utf-8") as fp:
                    rows = json.load(fp)
                if not isinstance(rows, list):
                    continue
                changed = False
                for item in rows:
                    if (isinstance(item, dict)
                            and str(item.get("u") or "") == username
                            and item.get("token")):
                        item["token"] = ""
                        changed = True
                if changed:
                    tmp = path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as fp:
                        json.dump(rows, fp, ensure_ascii=False, indent=1)
                    os.replace(tmp, path)
                    if os.path.abspath(path) == _main:
                        _main_rows = rows
            except Exception:
                continue


        if _main_rows is not None:
            self._acct_seal_write(_main_rows)

    def _tick_clock(self):
        try:
            t = time.gmtime(time.time() + 8 * 3600)
            wd = "一二三四五六日"[t.tm_wday]
            self.clockLbl.setText("%04d-%02d-%02d 周%s  %02d:%02d:%02d"
                                  % (t.tm_year, t.tm_mon, t.tm_mday, wd,
                                     t.tm_hour, t.tm_min, t.tm_sec))
        except Exception:
            pass

    def _go(self, k):
        self.stack.setCurrentIndex(k)
        self.navBtns[k].setChecked(True)
        self.pageTitle.setText(self._PAGES[k])
        self._paint_nav_icons()



        if k == 1:                       
            try:



                self._reload_routes()
            except Exception as _e:
                _trace("刷新跑步页路线库失败：%r" % (_e,))
        elif k == 2:                     
            try:
                self._ensure_route_view()
            except Exception as _e:
                _trace("路线页初始化失败：%r" % (_e,))
                self._toast("路线页打开失败：%s" % str(_e)[:100], "err", 6000)

            if getattr(self, "_routeReady", False) and self._routeView is not None:
                try:
                    self._routeView.page().runJavaScript(
                        "try{loadRoutes();}catch(e){}")
                except Exception as _e:
                    _trace("路线页刷新列表失败：%r" % (_e,))



                try:
                    _u = int((gui.swcli.Client().session or {}).get("unid") or 0)
                except Exception:
                    _u = 0
                _prev = getattr(self, "_points_unid", None)
                if _prev is not None and _prev != _u:
                    try:
                        self._routeView.page().runJavaScript(
                            "try{loadPoints(true);}catch(e){}")
                        _trace("账号已切换（unid %s→%s），重新拉取打卡点" % (_prev, _u))
                    except Exception as _e:
                        _trace("换号后重拉打卡点失败：%r" % (_e,))
                self._points_unid = _u



                if not getattr(self, "_routePending", ""):
                    self._focus_route_points()
        elif k == 3:                     
            try:
                self._load_indoor()
            except Exception as _e:
                _trace("加载室内锻炼失败：%r" % (_e,))
        elif k == 4:                     
            try:
                self._load_ai()
            except Exception as _e:
                _trace("加载 AI 运动失败：%r" % (_e,))
        elif k == 7:                     
            try:
                self._load_settings()
            except Exception as _e:
                _trace("加载设置页失败：%r" % (_e,))

    def _on_mini_btn(self):
        if self._logged or self._load_accts():
            self._open_acct_panel()
        else:
            self._go(0)
            self.userIn.setFocus()


    @staticmethod
    def _mask_phone(u):
        u = str(u or "")
        return (u[:3] + "****" + u[-4:]) if len(u) >= 8 else (u or "-")

    def _cur_user(self):
        try:
            return (gui.swcli.load_session() or {}).get("username", "") or ""
        except Exception:
            return ""










    _ACCT_COLORS = ("#2563EB", "#059669", "#7C3AED", "#0891B2",
                    "#DB2777", "#65A30D", "#4F46E5", "#0D9488")

    def _acct_color(self, u):
        u = str(u or "")
        if not u:
            return "#64748B"            
        h = 0
        for ch in u:
            h = (h * 131 + ord(ch)) % 1000003
        return self._ACCT_COLORS[h % len(self._ACCT_COLORS)]

    def _acct_text(self, u, with_phone=True):
        u = str(u or "")
        if not u:
            return "跟随当前登录账号"
        a = self._acct_of(u) or {}
        nm = str(a.get("name") or "").strip()
        ph = self._mask_phone(u)
        if nm and with_phone:
            return "%s（%s）" % (nm, ph)
        return nm or ph

    def _acct_chip(self, u, text=None, warn=""):
        c = self._acct_color(u)
        lb = QLabel()
        lb.setTextFormat(Qt.RichText)
        lb.setText(
            '<span style="color:%s;font-size:13px;">●</span>'
            '<span style="color:%s;font-weight:600;"> %s</span>'
            '%s' % (c, c, (text if text is not None else self._acct_text(u)),
                    ('<span style="color:#D97706;"> %s</span>' % warn) if warn else ""))
        lb.setObjectName("chip")
        lb.setStyleSheet("background:transparent; border:none; padding:0 2px;")
        return lb

    def _params_text_of(self, d):
        if not isinstance(d, dict) or not d:
            return "参数未保存（按默认 2.0km / 5:40）"
        parts = []
        try:
            parts.append("计分跑" if str(d.get("mode") or "score") == "score" else "自由跑")
        except Exception:
            parts.append("计分跑")
        route = str(d.get("route") or "")
        if route:
            try:
                _n, _km, _cl = self._route_brief(route)
                parts.append("路线 %s%s" % (_n, (" %.2fkm" % _km) if _km else ""))
            except Exception:
                parts.append("自定义路线")
        else:
            try:
                parts.append("%.2fkm" % float(d.get("dist") or 2.0))
            except Exception:
                parts.append("?km")
            parts.append("跑道" if str(d.get("shape") or "track") == "track" else "环形")
        parts.append(str(d.get("pace") or "5:40"))
        _e = d.get("ele_base")
        try:
            parts.append("海拔自动" if _e in (None, "") else "海拔%gm" % float(_e))
        except Exception:
            parts.append("海拔自动")
        if d.get("force"):
            parts.append("强制")
        return " · ".join(parts)

    def _params_text_for(self, u):
        u = str(u or "")
        if not u:
            try:
                return self._params_text_of(self._read_params())
            except Exception:
                return "参数读取失败"
        return self._params_text_of(self.acct_params_of(u))

    def _write_accts(self, lst):


        path = self._accts_path()
        tmp = path + ".tmp"


        seen, uniq = set(), []
        for x in (lst or []):
            if not isinstance(x, dict):
                continue
            u = str(x.get("u") or "").strip()
            if not u or u in seen:
                continue
            seen.add(u)
            uniq.append(x)



        dropped = []
        if len(uniq) > MAX_ACCTS:
            _sorted = sorted(uniq, key=lambda r: -_acct_last_ts(r))
            uniq = _sorted[:MAX_ACCTS]
            dropped = _sorted[MAX_ACCTS:]
        try:
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(uniq, fp, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
            self._acct_seal_write(uniq)     
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
        return dropped

    def _sync_session_to_store(self, snap):
        try:
            sess = gui.swcli.load_session() or {}
        except Exception:
            return
        u = sess.get("username") or str(snap.get("username") or "")
        if not u or not snap.get("logged"):
            return
        try:
            alias = gui.swcli.get_bind_alias(u) or ""
        except Exception:
            alias = ""
        lst = self._load_accts()
        it = None
        for x in lst:
            if x.get("u") == u:
                it = x
                break
        if it is None:
            it = {"u": u, "p": "", "name": "", "last": 0}
            lst.insert(0, it)
        it["name"] = snap.get("name") or it.get("name") or ""


        try:
            it["uid"] = int(str(sess.get("uid") or 0).strip() or 0)
        except Exception:
            it["uid"] = 0
        it["unid"] = sess.get("unid", "")
        it["token"] = sess.get("token", "")
        it["device"] = alias
        it["last"] = int(time.time() * 1000)

        _av = (snap.get("profile") or {}).get("avatar") or ""
        if _av:
            it["avatar"] = _av

        lst = [it] + [x for x in lst if x is not it]
        self._write_accts(lst)

    def _open_acct_panel(self):
        self._render_acct_rows()
        self.acctOverlay.setGeometry(self.centralWidget().rect())
        self.acctOverlay.raise_()
        self.acctOverlay.show()

    def _close_acct_panel(self):
        self.acctOverlay.hide()

    def _render_acct_rows(self):
        while self.acctListBox.count():
            it = self.acctListBox.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        lst = self._load_accts()
        cur = self._cur_user()
        self.acctOutBtn.setVisible(bool(cur))
        if not lst:
            self.acctNote.setText("还没有保存的账号（最多 %d 个）。在“概览”登录一次后，账号会自动记在这里，"
                                  "以后可以一键切换，不用重新过滑块。" % MAX_ACCTS)
            if getattr(self, "acctScroll", None) is not None:
                self.acctScroll.setVisible(False)
            return
        self.acctNote.setText(
            "已保存 %d/%d 个账号。点击账号即可切换（优先复用已保存的登录状态，"
            "不需要重新登录）。每个账号绑定独立的设备档案，互不影响。"
            % (len(lst), MAX_ACCTS))
        if getattr(self, "acctScroll", None) is not None:
            self.acctScroll.setVisible(True)

            self.acctScroll.setFixedHeight(min(len(lst), 6) * 70 - 8)
        for x in lst:
            u = x.get("u", "")
            row = Clickable()
            row.setObjectName("acctRow")
            row.setFixedHeight(62)
            row.setProperty("cur", "1" if u == cur else "0")
            h = QHBoxLayout(row)
            h.setContentsMargins(13, 9, 10, 9)
            h.setSpacing(12)
            nm = x.get("name") or ""
            av = QLabel((nm or u or "？")[:1])
            av.setObjectName("acctAv")
            av.setFixedSize(36, 36)
            av.setAlignment(Qt.AlignCenter)

            _aurl = str(x.get("avatar") or "")
            if _aurl:
                def _put_av(pm, _w=av):
                    try:
                        _w.setPixmap(pm)
                    except Exception:
                        pass
                self._fetch_avatar(_aurl, 36, _put_av)
            h.addWidget(av)
            col = QVBoxLayout()
            col.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(7)
            n1 = QLabel(nm or "未命名账号")
            n1.setObjectName("acctName")
            top.addWidget(n1)
            if u == cur:
                tag = QLabel("当前")
                tag.setObjectName("acctTag")
                top.addWidget(tag)
            if not x.get("token"):
                tg2 = QLabel("需重新登录")
                tg2.setObjectName("acctTagWarn")
                top.addWidget(tg2)
            top.addStretch(1)
            col.addLayout(top)
            bits = [self._mask_phone(u)]
            if x.get("uid"):
                bits.append("UID %s" % x["uid"])
            if x.get("unid"):
                bits.append("校区号 %s" % x["unid"])
            sub = QLabel("  ·  ".join(bits))
            sub.setObjectName("acctSub")




            sub.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            sub.setToolTip("  ·  ".join(bits))
            col.addWidget(sub)
            h.addLayout(col, 1)
            if u != cur:
                sw = QPushButton("切换")
                sw.setProperty("size", "small")
                sw.setCursor(Qt.PointingHandCursor)
                sw.clicked.connect(lambda _=False, uu=u: self._switch_account(uu))
                h.addWidget(sw)
            dele = QPushButton()
            dele.setObjectName("rowDel")
            dele.setFixedSize(30, 30)
            dele.setIcon(_icon("trash", THEMES[self._theme]["err"], 16, 1.7))
            dele.setCursor(Qt.PointingHandCursor)
            dele.setToolTip("从列表移除（不影响已登录状态）")
            dele.clicked.connect(lambda _=False, uu=u: self._delete_acct(uu))
            h.addWidget(dele)
            row.clicked.connect(lambda uu=u: self._switch_account(uu))
            self._repolish(row)
            self.acctListBox.addWidget(row)

    def _delete_acct(self, u):
        lst = [x for x in self._load_accts() if x.get("u") != u]
        self._write_accts(lst)
        self._render_acct_rows()
        self._render_accts()
        self._toast("已从列表移除 %s" % self._mask_phone(u))

    def _acct_add_new(self):
        self._close_acct_panel()
        self._go(0)
        self._adding_acct = True         
        self.loginBtn.setVisible(True)
        self.userIn.setEnabled(True)
        self.pwdIn.setEnabled(True)
        for w in self.loginRow:
            w.setVisible(True)
        self.acctBox.setVisible(bool(self._load_accts()))
        self.userIn.clear()
        self.pwdIn.clear()
        self.userIn.setFocus()
        n = len(self._load_accts())
        if n >= MAX_ACCTS:
            self._toast("已保存 %d/%d 个账号（已达上限）：新登录的账号会挤掉最久没用的那个"
                        % (n, MAX_ACCTS), "warn", 6500)
        else:
            self._toast("请输入要添加的新账号（手机号 + 密码）· 已保存 %d/%d"
                        % (n, MAX_ACCTS))

    def _acct_logout(self):
        self._close_acct_panel()
        self._on_logout()

    def _switch_account(self, u):
        lst = self._load_accts()
        it = None
        for x in lst:
            if x.get("u") == u:
                it = x
                break
        if it is None:
            return
        if u == self._cur_user():
            self._close_acct_panel()
            self._toast("已经是当前账号")
            return
        self._close_acct_panel()
        if not it.get("token"):
            self._go(0)
            self.userIn.setText(u)
            if it.get("p"):
                self.pwdIn.setText(it["p"])
                self.rememberChk.setChecked(True)
            else:
                self.pwdIn.clear()
                self.rememberChk.setChecked(False)
            self.pwdIn.setFocus()
            self._toast("该账号没有保存的登录状态，请补一次密码登录")
            return
        sess = {"uid": it.get("uid", 0), "token": it.get("token", ""),
                "unid": it.get("unid", ""), "name": it.get("name", ""),
                "username": u}
        self._toast("正在切换到 %s …" % (it.get("name") or self._mask_phone(u)))

        def work():
            gui.swcli.save_session(sess)
            try:


                if gui.swcli.get_bind_alias(u):
                    gui.swcli.ensure_account_device(u)
            except Exception:
                pass
            return gui.get_snapshot()

        self._bg(work, lambda snap, uu=u: self._after_switch(uu, snap), busy=True,
                 err=lambda m: (self._render_acct_rows(),
                                self._toast("切换账号失败：" + m, "err", 6000)))

    def _after_switch(self, u, snap):

        self._records = []
        self.recList.clear()
        self._render_records()
        self.reconBody.setText("正在读取新账号数据…")
        self._apply_state(snap)
        if not snap.get("logged"):

            lst = self._load_accts()
            for x in lst:
                if x.get("u") == u:
                    x["token"] = ""
            self._write_accts(lst)
            self._go(0)
            self.userIn.setText(u)
            self.pwdIn.clear()
            self.pwdIn.setFocus()
            self._toast("该账号的登录状态已失效，请重新输入密码登录", "err", 5200)
            return
        self._toast("已切换到 %s" % (snap.get("name") or self._mask_phone(u)))
        self._refresh_all()


    def _page_dash(self):
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)

        self.loginState = QLabel("未登录")
        self.loginState.setObjectName("no")
        af, av, _ = self._card("账号", right=self.loginState)


        self.hero = QFrame()
        self.hero.setObjectName("hero")
        hh = QHBoxLayout(self.hero)
        hh.setContentsMargins(18, 16, 16, 16)
        hh.setSpacing(15)
        self.heroAv = QLabel("？")
        self.heroAv.setObjectName("heroAv")
        self.heroAv.setFixedSize(54, 54)
        self.heroAv.setAlignment(Qt.AlignCenter)
        hh.addWidget(self.heroAv)
        hcol = QVBoxLayout()
        hcol.setSpacing(3)
        self.heroName = QLabel("未登录")
        self.heroName.setObjectName("heroName")
        self.heroSub = QLabel("")
        self.heroSub.setObjectName("heroSub")
        hcol.addWidget(self.heroName)
        hcol.addWidget(self.heroSub)
        hh.addLayout(hcol, 1)
        self.heroSwitchBtn = QPushButton("  切换账号")
        self.heroSwitchBtn.setProperty("kind", "gray")
        self.heroSwitchBtn.setIconSize(QSize(16, 16))
        self.heroSwitchBtn.setCursor(Qt.PointingHandCursor)
        self.heroSwitchBtn.clicked.connect(self._open_acct_panel)
        self.heroOutBtn = QPushButton("退出登录")
        self.heroOutBtn.setProperty("kind", "danger")
        self.heroOutBtn.setCursor(Qt.PointingHandCursor)
        self.heroOutBtn.clicked.connect(self._on_logout)
        hh.addWidget(self.heroSwitchBtn)
        hh.addWidget(self.heroOutBtn)
        self.hero.hide()
        av.addWidget(self.hero)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.acctBox = QComboBox()
        self.acctBox.setMinimumWidth(190)
        self.acctBox.setPlaceholderText("选择历史账号…")
        self.acctBox.activated.connect(self._on_acct_selected)
        self.userIn = QLineEdit()
        self.userIn.setPlaceholderText("手机号")
        self.userIn.setMinimumWidth(130)
        self.pwdIn = QLineEdit()
        self.pwdIn.setPlaceholderText("密码")
        self.pwdIn.setEchoMode(QLineEdit.Password)
        self.pwdIn.setMinimumWidth(130)
        self.pwdIn.returnPressed.connect(self._on_login)
        self.rememberChk = QCheckBox("记住密码")
        self.rememberChk.setObjectName("topChk")
        self.rememberChk.setChecked(True)
        self.loginBtn = QPushButton("登 录")
        self.loginBtn.setMinimumWidth(92)
        self.loginBtn.setCursor(Qt.PointingHandCursor)
        self.loginBtn.clicked.connect(self._on_login)
        self.logoutBtn = QPushButton("退出登录")
        self.logoutBtn.setProperty("kind", "danger")
        self.logoutBtn.setCursor(Qt.PointingHandCursor)
        self.logoutBtn.clicked.connect(self._on_logout)
        self.logoutBtn.hide()
        row.addWidget(self.acctBox)
        row.addWidget(self.userIn, 1)
        row.addWidget(self.pwdIn, 1)
        row.addWidget(self.rememberChk)
        row.addWidget(self.loginBtn)
        row.addWidget(self.logoutBtn)
        av.addLayout(row)

        self.loginRow = [self.acctBox, self.userIn, self.pwdIn,
                         self.rememberChk, self.loginBtn]
        av.addWidget(self._hint("每个账号首次登录会让你选一台设备并长期固定。"
                                "池子里没有你的机型，可在选设备时点“新建自定义设备”。"))
        pv.addWidget(af)


        uf, uv, _ = self._card("用户信息")
        self.uName = QLabel("-")
        self.uUid = QLabel("-")
        self.uUnid = QLabel("-")
        self.uCity = QLabel("-")

        self.uSid = QLabel("-")
        self.uDepart = QLabel("-")
        self.uClass = QLabel("-")
        self.uMajor = QLabel("-")



        _left = (("姓名", self.uName), ("学号", self.uSid),
                 ("院系", self.uDepart), ("班级", self.uClass))
        _right = (("UID", self.uUid), ("校区", self.uUnid),
                  ("城市", self.uCity), ("专业", self.uMajor))
        _cols = QHBoxLayout()
        _cols.setSpacing(24)
        for _items in (_left, _right):
            col = QVBoxLayout()
            col.setSpacing(6)
            for _lab, _val in _items:
                _row = QHBoxLayout()
                _row.setSpacing(8)
                _lbl = QLabel(_lab)
                _lbl.setObjectName("infoKey")
                _lbl.setFixedWidth(38)
                _lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

                _val.setObjectName("infoVal")
                _row.addWidget(_lbl)
                _row.addWidget(_val, 1)
                col.addLayout(_row)
            _cols.addLayout(col, 1)
        uv.addLayout(_cols)
        self.uDevice = QLabel("设备: -")
        self.uDevice.setObjectName("hint")
        uv.addWidget(self.uDevice)
        pv.addWidget(uf)


        self.semChip = QLabel("—")
        self.semChip.setObjectName("chip")
        mf, mv, _ = self._card("学期目标", right=self.semChip)
        mtop = QHBoxLayout()
        mtop.setSpacing(16)
        self.semNum = QLabel("—")
        self.semNum.setObjectName("semNum")
        self.semNum.setAlignment(Qt.AlignBottom)
        self.semGoal = QLabel("/ — 次")
        self.semGoal.setObjectName("semUnit")
        self.semGoal.setAlignment(Qt.AlignBottom)
        nv = QHBoxLayout()
        nv.setSpacing(6)
        nv.addWidget(self.semNum)
        nv.addWidget(self.semGoal)
        mtop.addLayout(nv)
        self.semBar = QProgressBar()
        self.semBar.setObjectName("semBar")
        self.semBar.setTextVisible(False)
        self.semBar.setFixedHeight(10)
        self.semBar.setRange(0, 100)
        self.semBar.setValue(0)
        mtop.addWidget(self.semBar, 1)
        self.semPct = QLabel("—")
        self.semPct.setObjectName("semUnit")
        mtop.addWidget(self.semPct)
        mv.addLayout(mtop)
        self.semMeta = QLabel("登录后自动获取本学期目标与进度")
        self.semMeta.setObjectName("hint")
        mv.addWidget(self.semMeta)
        pv.addWidget(mf)


        sview = QLabel("点击数字查看明细")
        sview.setObjectName("hint")


        self.rankChip = QLabel("")
        self.rankChip.setObjectName("chip")
        self.rankChip.hide()
        _sright = QWidget()
        _srl = QHBoxLayout(_sright)
        _srl.setContentsMargins(0, 0, 0, 0)
        _srl.setSpacing(10)
        _srl.addWidget(self.rankChip)
        _srl.addWidget(sview)
        sf, sv, _ = self._card("跑步统计", right=_sright)
        self.sTotal = self._stat_btn("total")
        self.sWeek = self._stat_btn("week")
        self.sLong = self._stat_btn("long")
        self.sTime = self._stat_btn("long")
        self.sBest = self._stat_btn("best")

        self.sBurn = QLabel("-")
        sgrid = QGridLayout()
        sgrid.setHorizontalSpacing(16)
        sgrid.setVerticalSpacing(2)
        for i, (lab, val) in enumerate((("已跑 (km)", self.sTotal),
                                        ("本周 (km)", self.sWeek),
                                        ("最长 (km)", self.sLong),
                                        ("最久", self.sTime),
                                        ("配速", self.sBest),
                                        ("消耗 (千卡)", self.sBurn))):
            b = QLabel(lab)
            b.setObjectName("bigSub")
            val.setObjectName("big")
            cell = QVBoxLayout()
            cell.setSpacing(1)
            cell.addWidget(val)
            cell.addWidget(b)
            sgrid.addLayout(cell, 0, i)
        sv.addLayout(sgrid)
        pv.addWidget(sf)







        self.polTag = QLabel("未取到")
        self.polTag.setObjectName("chip")
        gf, gv, _ = self._card("本校跑步规则", right=self.polTag)
        grow = QGridLayout()
        grow.setHorizontalSpacing(10)
        grow.setVerticalSpacing(6)
        self.polTime = QLabel("—")
        self.polFace = QLabel("—")
        self.polPace = QLabel("—")
        self.polStep = QLabel("—")
        self.polMin = QLabel("—")
        self.polCount = QLabel("—")
        for _w in (self.polTime, self.polFace, self.polPace,
                   self.polStep, self.polMin, self.polCount):
            _w.setTextFormat(Qt.RichText)   
            _w.setWordWrap(True)



        grow.setColumnStretch(1, 1)
        grow.setColumnStretch(3, 1)

        def _key(txt, width=66):
            k = QLabel(txt)
            k.setObjectName("fld")
            k.setFixedWidth(width)
            return k

        _left = (("有效时段", self.polTime), ("有效配速", self.polPace),
                 ("有效步频", self.polStep))
        _right = (("最低里程", self.polMin), ("次数上限", self.polCount))
        for _r, (_k, _w) in enumerate(_left):
            grow.addWidget(_key(_k), _r, 0)
            grow.addWidget(_w, _r, 1)
        for _r, (_k, _w) in enumerate(_right):
            _kl = _key(_k)

            if _w is self.polCount:
                self.polCountKey = _kl
            grow.addWidget(_kl, _r, 2)
            grow.addWidget(_w, _r, 3)

        grow.addWidget(_key("人脸抽查"), 3, 0)
        grow.addWidget(self.polFace, 3, 1, 1, 3)
        gv.addLayout(grow)
        pv.addWidget(gf)
        pv.addStretch(1)
        return page


    def _page_route(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self._routeHost = QWidget()
        hv = QVBoxLayout(self._routeHost)
        hv.setContentsMargins(0, 0, 0, 0)
        hv.setSpacing(0)


        self._routeTip = QLabel("地图加载中…（首次进入要启动地图组件，通常 1~3 秒）")
        self._routeTip.setObjectName("hint")
        self._routeTip.setAlignment(Qt.AlignCenter)
        self._routeTip.setMinimumHeight(90)
        hv.addWidget(self._routeTip)
        v.addWidget(self._routeHost, 1)
        self._routeView = None          
        self._routeReady = False        
        self._routeFailed = False       
        self._routePending = ""         
        self._routePointsPending = False  
        return page

    def _ensure_route_view(self):
        if self._routeView is not None:
            return self._routeView
        if self._routeFailed:
            return None
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebChannel import QWebChannel
        except ImportError as e:
            self._routeFailed = True
            hv = self._routeHost.layout()
            if hv is not None:
                tip = QLabel("当前环境没有 QtWebEngine，画线页不可用（%s）\n"
                             "可以先用“跑步”页右栏查看已有路线。" % str(e)[:80])
                tip.setObjectName("hint")
                tip.setWordWrap(True)
                hv.addWidget(tip)
            _trace("路线页：QtWebEngine 不可用 %r" % (e,))
            return None
        try:
            port = _ensure_map_server()
        except Exception as e:
            self._routeFailed = True
            hv = self._routeHost.layout()
            if hv is not None:
                tip = QLabel("地图服务启动失败（%s）" % str(e)[:100])
                tip.setObjectName("hint")
                tip.setWordWrap(True)
                hv.addWidget(tip)
            _trace("路线页：地图服务启动失败 %r" % (e,))
            return None

        view = QWebEngineView(self._routeHost)
        view.setObjectName("routeMap")
        self._seal_web_view(
            view, "dark" if getattr(self, "_theme", "light") == "dark" else "light")
        hv = self._routeHost.layout()
        if hv is not None:
            hv.addWidget(view)


        self._routeCh = QWebChannel(view.page())
        self._routeBridge = MapBridge(self)
        self._routeCh.registerObject("bridge", self._routeBridge)
        view.page().setWebChannel(self._routeCh)
        view.loadFinished.connect(self._on_route_view_loaded)
        view.load(QUrl(_page_url(port, "qt_map.html",
                                 self._map_query(embed=True))))
        self._routeView = view
        _trace("路线页：地图视图已创建（端口 %d）" % port)
        return view

    def _on_route_view_loaded(self, ok):
        if not ok:
            self._toast("路线页地图加载失败，可在“日志”看详细错误", "err", 6000)
            return
        self._routeReady = True
        tip = getattr(self, "_routeTip", None)
        if tip is not None:
            tip.hide()

        self._sync_web_theme()


        editing = bool(self._routePending)
        self._apply_pending_route()
        self._expand_campus_fold()
        if editing:
            self._routePointsPending = False
        else:
            self._focus_route_points()

    def _focus_route_points(self, force=False):
        view = getattr(self, "_routeView", None)
        if view is None or not getattr(self, "_routeReady", False):
            self._routePointsPending = True
            return False
        self._routePointsPending = False
        try:

            view.page().runJavaScript("focusPoints(%s);" % ("true" if force else "false"))
            return True
        except Exception as e:
            _trace("打卡点定位失败：%r" % (e,))
            return False

    def _open_route_page(self, route_file=""):
        if route_file:
            self._routePending = str(route_file)
        self._go(2)
        self._ensure_route_view()
        self._apply_pending_route()


        if not route_file:
            self._focus_route_points()

    def _apply_pending_route(self):
        p = getattr(self, "_routePending", "")
        view = self._routeView


        if not p or view is None or not getattr(self, "_routeReady", False):
            return
        self._routePending = ""
        try:
            view.page().runJavaScript("applyRoute(%s, true);" % json.dumps(p))
        except Exception as e:
            _trace("路线页：载入路线失败 %r" % (e,))

    def _stat_btn(self, dim):
        b = QPushButton("-")
        b.setObjectName("big")
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip("点击查看对应记录")
        b.clicked.connect(lambda: self._on_stat_click(dim))
        return b


    def _page_indoor(self):
        page = QWidget()


        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)
        left = QWidget()
        left.setFixedWidth(560)
        pv = QVBoxLayout(left)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)


        self.indoorTag = QLabel("未取到")
        self.indoorTag.setObjectName("chip")
        inf, iv, _ = self._card("室内锻炼规则", right=self.indoorTag)
        self.indoorTime = QLabel("—")
        self.indoorSteps = QLabel("—")
        self.indoorMinTime = QLabel("—")
        self.indoorMaxTime = QLabel("—")
        self.indoorGoal = QLabel("—")
        self.indoorVerify = QLabel("—")
        for _w in (self.indoorTime, self.indoorSteps, self.indoorMinTime,
                   self.indoorMaxTime, self.indoorGoal, self.indoorVerify):
            _w.setTextFormat(Qt.RichText)
            _w.setWordWrap(True)
        ig = QGridLayout()
        ig.setHorizontalSpacing(10)
        ig.setVerticalSpacing(6)
        ig.setColumnStretch(1, 1)
        ig.setColumnStretch(3, 1)

        def _ikey(txt, width=72):
            k = QLabel(txt)
            k.setObjectName("fld")
            k.setFixedWidth(width)
            return k

        for _r, (_k, _w) in enumerate((("有效时段", self.indoorTime),
                                       ("最低步数", self.indoorSteps),
                                       ("最低时长", self.indoorMinTime))):
            ig.addWidget(_ikey(_k), _r, 0)
            ig.addWidget(_w, _r, 1)
        for _r, (_k, _w) in enumerate((("最长时长", self.indoorMaxTime),
                                       ("每日目标", self.indoorGoal),
                                       ("额外验证", self.indoorVerify))):
            ig.addWidget(_ikey(_k), _r, 2)
            ig.addWidget(_w, _r, 3)
        iv.addLayout(ig)


        self.indoorWarn = QLabel("")
        self.indoorWarn.setObjectName("indoorWarn")
        self.indoorWarn.setWordWrap(True)
        self.indoorWarn.hide()
        iv.addWidget(self.indoorWarn)
        iv.addWidget(self._hint(
            "室内锻炼不计里程、也不走打卡点，只看“时长 + 步数”是否达标。"
            "提交后同样会占当天的成绩条数。"))
        pv.addWidget(inf)


        self.indoorParamTag = QLabel("未登录")
        self.indoorParamTag.setObjectName("chip")
        pf, pv2, _ = self._card("室内参数", right=self.indoorParamTag)
        pg = QGridLayout()
        pg.setHorizontalSpacing(14)
        pg.setVerticalSpacing(8)

        for c in range(2):
            pg.setColumnStretch(c, 1)

        self.iSteps = QSpinBox()
        self.iSteps.setRange(100, 200000)
        self.iSteps.setSingleStep(500)
        self.iSteps.setValue(10000)
        self.iSteps.setGroupSeparatorShown(True)
        self.iSteps.setSuffix(" 步")
        self.iMinutes = QSpinBox()
        self.iMinutes.setRange(1, 600)
        self.iMinutes.setValue(15)
        self.iMinutes.setSuffix(" 分钟")
        self.iCalorie = QSpinBox()
        self.iCalorie.setRange(1, 5000)
        self.iCalorie.setValue(400)
        self.iCalorie.setSuffix(" 千卡")
        self.iStart = QDateTimeEdit()
        self.iStart.setDisplayFormat("MM-dd HH:mm:ss")
        self.iStart.setCalendarPopup(True)
        self.iStart.setDateTime(QDateTime.currentDateTime().addSecs(-15 * 60))

        pg.addWidget(self._fld("步数"), 0, 0)
        pg.addWidget(self.iSteps, 1, 0)
        pg.addWidget(self._fld("时长"), 0, 1)
        pg.addWidget(self.iMinutes, 1, 1)
        pg.addWidget(self._fld("消耗热量"), 2, 0)
        pg.addWidget(self.iCalorie, 3, 0)
        pg.addWidget(self._fld("开始时间"), 2, 1)
        pg.addWidget(self.iStart, 3, 1)


        self.indoorHint = QLabel("")
        self.indoorHint.setObjectName("hint")
        self.indoorHint.setWordWrap(True)
        self.indoorHint.setTextFormat(Qt.RichText)
        pg.addWidget(self.indoorHint, 4, 0, 1, 2)
        self.iSteps.valueChanged.connect(self._update_indoor_hint)
        self.iMinutes.valueChanged.connect(self._update_indoor_hint)
        self.iStart.dateTimeChanged.connect(self._update_indoor_hint)

        self.indoorSubmitBtn = QPushButton("提交室内锻炼")
        self.indoorSubmitBtn.setMinimumHeight(38)
        self.indoorSubmitBtn.setCursor(Qt.PointingHandCursor)
        self.indoorSubmitBtn.setToolTip("按“步数 + 时长”生成一条室内锻炼记录并提交")
        self.indoorSubmitBtn.clicked.connect(self._on_indoor_submit)
        self.indoorAutoBtn = QPushButton("按规则填满")
        self.indoorAutoBtn.setProperty("kind", "gray")
        self.indoorAutoBtn.setProperty("size", "small")
        self.indoorAutoBtn.setCursor(Qt.PointingHandCursor)
        self.indoorAutoBtn.setToolTip("按本校门槛随机填一套步数 / 时长 / 热量")
        self.indoorAutoBtn.clicked.connect(self._on_indoor_auto)
        pv2.addLayout(pg)
        pv2.addWidget(self.indoorSubmitBtn)
        pv2.addWidget(self._row(self.indoorAutoBtn,
                                self._hint("热量按步数估，可手动改"), spacing=10))
        pv.addWidget(pf)


        self.indoorRecTag = QLabel("—")
        self.indoorRecTag.setObjectName("chip")
        rf, rv, _ = self._card("室内记录", right=self.indoorRecTag)
        self.indoorList = QListWidget()
        self.indoorList.setObjectName("list")
        self.indoorList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.indoorList.setMinimumHeight(120)
        rv.addWidget(self.indoorList, 1)
        pv.addStretch(1)
        outer.addWidget(left, 0)
        outer.addWidget(rf, 1)
        self._indoor_policy = None
        return page


    def _load_indoor(self):
        if not getattr(self, "_logged", False):
            self._indoor_policy = None
            self._apply_indoor_policy(None)
            self.indoorList.clear()
            self.indoorRecTag.setText("—")
            self.indoorRecTag.setObjectName("chip")
            self._repolish(self.indoorRecTag)
            return
        self.indoorTag.setText("加载中…")
        self.indoorTag.setObjectName("chip")
        self._repolish(self.indoorTag)

        def work():
            return {"pol": gui.indoor_policy_snapshot(),
                    "recs": gui.indoor_records_snapshot()}

        def bad(m):
            self.indoorTag.setText("未取到")
            self.indoorTag.setObjectName("chipWarn")
            self._repolish(self.indoorTag)
            self._toast("室内规则加载失败：" + m, "err", 5000)

        self._bg(work, self._after_indoor, err=bad)

    def _after_indoor(self, b):
        b = b or {}
        pol = b.get("pol") or {}
        self._indoor_policy = pol
        self._apply_indoor_policy(pol)
        self._render_indoor_records(b.get("recs") or {})

    def _apply_indoor_policy(self, pol):
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        if not pol:
            for w in (self.indoorTime, self.indoorSteps, self.indoorMinTime,
                      self.indoorMaxTime, self.indoorGoal, self.indoorVerify):
                w.setText("—")
            self.indoorTag.setText("未登录" if not getattr(self, "_logged", False)
                                   else "未取到")
            self.indoorTag.setObjectName("chip")
            self._repolish(self.indoorTag)
            self.indoorWarn.hide()
            self.indoorSubmitBtn.setEnabled(False)
            self.indoorSubmitBtn.setText("提交室内锻炼")
            self.indoorSubmitBtn.setProperty("kind", "")
            self._repolish(self.indoorSubmitBtn)
            self.indoorParamTag.setText("未登录")
            self.indoorParamTag.setObjectName("chip")
            self._repolish(self.indoorParamTag)
            self._update_indoor_hint()
            return

        if not pol.get("ok"):
            self.indoorTag.setText("未取到")
            self.indoorTag.setObjectName("chipWarn")
            self._repolish(self.indoorTag)
            self.indoorWarn.setText(str(pol.get("err") or "未取到室内规则"))
            self.indoorWarn.show()
            self.indoorSubmitBtn.setEnabled(False)
            self.indoorParamTag.setText("规则未知")
            self.indoorParamTag.setObjectName("chipWarn")
            self._repolish(self.indoorParamTag)
            return

        def _mmss(sec):
            try:
                s = int(sec)
            except (TypeError, ValueError):
                return "—"
            m, r = divmod(s, 60)
            return ("%d 分钟" % m) if r == 0 else ("%d 分 %d 秒" % (m, r))


        _vt = swcli.fmt_valid_times(pol.get("valid_times") or [])
        self.indoorTime.setText(_vt or "不限")
        self.indoorSteps.setText(
            ("%s 步" % format(int(pol["min_steps"]), ","))
            if pol.get("min_steps") else "—")
        self.indoorMinTime.setText(_mmss(pol.get("min_time")))
        self.indoorMaxTime.setText(_mmss(pol.get("max_time")))
        _dg = pol.get("day_goal")
        _wg = pol.get("week_goal")
        _bits = []
        if _dg:
            try:
                _bits.append("每天 %s 步" % format(int(float(_dg)), ","))
            except (TypeError, ValueError):
                _bits.append("每天 %s" % _dg)
        if _wg:
            _bits.append("每周 %d 次" % int(_wg))
        self.indoorGoal.setText("　·　".join(_bits) or "—")
        _vf = []
        if pol.get("face"):
            _vf.append("人脸抽查")
        if pol.get("bluetooth"):
            _vf.append("蓝牙验证")
        self.indoorVerify.setText(
            ("<span style='color:%s'>%s</span>" % (tok["warn"], " / ".join(_vf)))
            if _vf else "无")


        if pol.get("available"):
            self.indoorTag.setText("可开启")
            self.indoorTag.setObjectName("chipOk")
            self.indoorWarn.hide()
            self.indoorSubmitBtn.setEnabled(True)
            self.indoorSubmitBtn.setText("提交室内锻炼")
            self.indoorSubmitBtn.setProperty("kind", "")
            self._repolish(self.indoorSubmitBtn)
            self.indoorParamTag.setText("就绪")
            self.indoorParamTag.setObjectName("chipOk")
        else:
            self.indoorTag.setText("开启受限")
            self.indoorTag.setObjectName("chipWarn")
            _why = str(pol.get("reason") or "服务端未说明原因")

            _narrow = (not _vt) or _vt.startswith("00:00")





            self.indoorWarn.setText(
                "<b>“开启室内锻炼”被服务端拒绝</b><br/>"
                "原话：%s<br/>%s<br/>"
                "<span style='font-size:11px'>但这只是“开启”动作的校验 —— "
                "直接提交记录仍可能成功（本校区实测可提交并计入成绩）。</span>"
                % (_why,
                   ("有效时段配的是 <b>%s</b>，等于没真正开放。" % _vt)
                   if _narrow else
                   "等到了上面的有效时段，“开启”才会通过。"))
            self.indoorWarn.show()

            self.indoorSubmitBtn.setEnabled(True)
            self.indoorSubmitBtn.setText("提交室内锻炼（开启受限）")
            self.indoorSubmitBtn.setProperty("kind", "danger")
            self._repolish(self.indoorSubmitBtn)
            self.indoorParamTag.setText("开启受限")
            self.indoorParamTag.setObjectName("chipWarn")
        self._repolish(self.indoorTag)
        self._repolish(self.indoorParamTag)


        if not getattr(self, "_indoor_inited", False):
            if pol.get("min_steps"):
                self.iSteps.setValue(max(1000, int(pol["min_steps"])))
            if pol.get("min_time"):
                self.iMinutes.setValue(max(1, int(round(pol["min_time"] / 60.0))))
            self._indoor_inited = True
        self._update_indoor_hint()

    def _update_indoor_hint(self):
        if not hasattr(self, "indoorHint"):
            return
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        pol = getattr(self, "_indoor_policy", None) or {}
        steps = int(self.iSteps.value())
        mins = int(self.iMinutes.value())
        secs = mins * 60
        ms = int(pol.get("min_steps") or 0)
        mt = int(pol.get("min_time") or 0)
        mx = int(pol.get("max_time") or 0)

        bad, ok = [], []
        if ms:
            if steps < ms:
                bad.append("步数 %s 低于本校最低 %s" % (format(steps, ","),
                                                 format(ms, ",")))
            else:
                ok.append("步数 %s" % format(steps, ","))
        if mt:
            if secs < mt:
                bad.append("时长 %d 分钟低于本校最低 %d 分钟"
                           % (mins, int(round(mt / 60.0))))
            else:
                ok.append("时长 %d 分钟" % mins)
        if mx and secs > mx:
            bad.append("时长 %d 分钟超过本校上限 %d 分钟"
                       % (mins, int(round(mx / 60.0))))

        end = self.iStart.dateTime().addSecs(secs)
        tail = "　·　结束 %s" % end.toString("MM-dd HH:mm:ss")
        if bad:
            self.indoorHint.setText(
                "<span style='color:%s'><b>不达标</b>　%s</span>%s"
                % (tok["err"], "；".join(bad), tail))
        else:

            self.indoorHint.setText(
                "<span style='color:%s'><b>达标</b>　%s</span>%s"
                % (tok["ok"], "　·　".join(ok) or "本校未下发门槛", tail))

    def _on_indoor_auto(self):
        pol = getattr(self, "_indoor_policy", None) or {}
        ms = int(pol.get("min_steps") or 0)
        mt = int(pol.get("min_time") or 0)
        mx = int(pol.get("max_time") or 0)
        if not ms and not mt:
            self._toast("还没拿到本校室内规则，先点“刷新”或切到本页重试", "err")
            return
        if ms:

            lo = ms + max(200, int(round(ms * 0.04)))
            hi = ms + max(400, int(round(ms * 0.18)))
            self.iSteps.setValue(int(random.randint(lo, hi)))
        if mt:
            lo_s = max(60.0, float(mt)) * 1.06
            hi_s = max(60.0, float(mt)) * 1.30
            lo_m = max(1, int(lo_s / 60.0 + 0.999))
            hi_m = max(lo_m, int(hi_s / 60.0))
            if mx:


                mx_m = max(1, int(float(mx) // 60))
                hi_m = min(hi_m, mx_m)
                lo_m = min(lo_m, hi_m)
            self.iMinutes.setValue(int(random.randint(lo_m, hi_m)))

        try:
            _st = int(self.iSteps.value())
            self.iCalorie.setValue(max(1, int(round(_st * random.uniform(0.035, 0.045)))))
        except Exception:
            pass
        self._update_indoor_hint()
        self._toast("已按本校门槛随机填好（步数 / 时长 / 热量每次都不一样）")

    def _on_indoor_submit(self):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再提交")
            return
        pol = getattr(self, "_indoor_policy", None) or {}
        if not pol.get("ok"):
            self._toast("还没拿到本校室内规则，先刷新一次", "err")
            return

        steps = int(self.iSteps.value())
        mins = int(self.iMinutes.value())
        secs = mins * 60
        cal = int(self.iCalorie.value())
        start_ms = int(self.iStart.dateTime().toMSecsSinceEpoch())
        ms = int(pol.get("min_steps") or 0)
        mt = int(pol.get("min_time") or 0)

        rows = [("步数", format(steps, ",")),
                ("时长", "%d 分钟（%d 秒）" % (mins, secs)),
                ("热量", "%s 千卡" % format(cal, ",")),
                ("开始", self.iStart.dateTime().toString("MM-dd HH:mm:ss")),
                ("结束", self.iStart.dateTime().addSecs(secs)
                 .toString("MM-dd HH:mm:ss"))]
        notes = []
        _short = []
        if ms and steps < ms:
            _short.append("步数低于本校最低 %s" % format(ms, ","))
        if mt and secs < mt:
            _short.append("时长低于本校最低 %d 分钟" % int(round(mt / 60.0)))
        if _short:
            rows.append(("达标", "不达标（%s）" % "；".join(_short), True))
            notes.append("这一单会以“未达标”提交：%s。可能不计成绩、但仍占当天次数。"
                         % "；".join(_short))
        else:
            rows.append(("达标", "符合本校门槛"))
        if not pol.get("available"):
            rows.append(("开启校验", "未通过（时段外 / 本校未开放）", True))
            notes.insert(0, "服务端拒绝“开启室内锻炼”：" +
                         str(pol.get("reason") or "") +
                         "　这只是“开启”动作的校验；实测直接提交仍可成功，"
                         "但属于规则外的操作，自己判断要不要发。")

        try:
            _ok = self._confirm_run(rows, notes)
        except Exception as _e:
            _trace("室内确认框异常，退回系统确认框：%r" % (_e,))
            _ok = (QMessageBox.question(
                self, "确认提交室内锻炼",
                "确认提交这条室内锻炼记录？\n\n" +
                "\n".join("%s：%s" % (r[0], r[1]) for r in rows),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                == QMessageBox.Yes)
        if not _ok:
            self._toast("已取消提交")
            return

        self.indoorSubmitBtn.setEnabled(False)

        def work():
            return gui.indoor_submit(steps, secs, cal,
                                     min_steps=ms or None,
                                     min_time=mt or None,
                                     start_ms=start_ms)

        def done(r):
            self.indoorSubmitBtn.setEnabled(True)
            r = r or {}
            if r.get("ok"):
                self._toast(r.get("msg") or "提交成功",
                            "warn" if not r.get("complete") else "ok", 6000)
                self._load_indoor()          
            else:
                self._toast("提交失败：" + _explain_fail(r.get("msg") or "未知原因"),
                            "err", 7000)

        def bad(m):
            self.indoorSubmitBtn.setEnabled(True)
            self._toast("提交失败：" + _explain_fail(m), "err", 7000)

        self._bg(work, done, err=bad, busy=True)

    def _render_indoor_records(self, recs):
        self.indoorList.clear()
        recs = recs or {}
        if not recs.get("ok"):
            self.indoorRecTag.setText("未取到")
            self.indoorRecTag.setObjectName("chipWarn")
            it = QListWidgetItem(recs.get("err") or "未取到室内记录")
            it.setFlags(Qt.NoItemFlags)
            self.indoorList.addItem(it)
            self._repolish(self.indoorRecTag)
            return
        rows = recs.get("rows") or []
        self.indoorRecTag.setText("%d 条" % len(rows) if rows else "暂无")
        self.indoorRecTag.setObjectName("chipOk" if rows else "chip")
        self._repolish(self.indoorRecTag)
        if not rows:
            it = QListWidgetItem("还没有室内锻炼记录（提交成功后会出现在这里）")
            it.setFlags(Qt.NoItemFlags)
            self.indoorList.addItem(it)
            return

        def _dur(s):
            try:
                s = int(s)
            except (TypeError, ValueError):
                return "—"
            return "%d 分 %d 秒" % (s // 60, s % 60)

        for r in rows:
            _st = "达标" if r.get("complete") is not False else "未达标"
            _bits = ["%s 步" % format(int(r.get("steps") or 0), ","),
                     _dur(r.get("time"))]

            if r.get("calorie") is not None:
                try:
                    _bits.append("%d 千卡" % int(r["calorie"]))
                except (TypeError, ValueError):
                    pass
            _bits.append(_st)
            self.indoorList.addItem("%s　%s"
                                    % (r.get("date") or "—", " · ".join(_bits)))


    def _page_ai(self):
        page = QWidget()

        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)
        left = QWidget()
        left.setFixedWidth(560)
        pv = QVBoxLayout(left)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)


        self.aiTaskTag = QLabel("未取到")
        self.aiTaskTag.setObjectName("chip")
        self.aiRefreshBtn = QPushButton("刷新")
        self.aiRefreshBtn.setProperty("kind", "gray")
        self.aiRefreshBtn.setProperty("size", "small")
        self.aiRefreshBtn.setCursor(Qt.PointingHandCursor)


        self.aiRefreshBtn.setMinimumWidth(76)
        self.aiRefreshBtn.setMinimumHeight(28)
        self.aiRefreshBtn.clicked.connect(self._load_ai)
        tf, tv, _ = self._card("AI 运动任务",
                               right=self._row(self.aiRefreshBtn,
                                               self.aiTaskTag, spacing=8))
        self.aiName = QLabel("—")
        self.aiPeriod = QLabel("—")
        self.aiProgress = QLabel("—")
        self.aiPerTime = QLabel("—")
        self.aiLeft = QLabel("—")
        self.aiStuCode = QLabel("—")
        for _w in (self.aiName, self.aiPeriod, self.aiProgress,
                   self.aiPerTime, self.aiLeft, self.aiStuCode):
            _w.setWordWrap(True)
            _w.setTextFormat(Qt.RichText)
        tg = QGridLayout()
        tg.setHorizontalSpacing(10)
        tg.setVerticalSpacing(6)
        tg.setColumnStretch(1, 1)
        tg.setColumnStretch(3, 1)

        def _akey(txt, width=72):
            k = QLabel(txt)
            k.setObjectName("fld")
            k.setFixedWidth(width)
            return k

        for _r, (_k, _w) in enumerate((("任务名称", self.aiName),
                                       ("完成进度", self.aiProgress),
                                       ("剩余天数", self.aiLeft))):
            tg.addWidget(_akey(_k), _r, 0)
            tg.addWidget(_w, _r, 1)
        for _r, (_k, _w) in enumerate((("任务周期", self.aiPeriod),
                                       ("每次要求", self.aiPerTime),
                                       ("我的学号", self.aiStuCode))):
            tg.addWidget(_akey(_k), _r, 2)
            tg.addWidget(_w, _r, 3)
        tv.addLayout(tg)

        self.aiWarn = QLabel("")
        self.aiWarn.setObjectName("indoorWarn")
        self.aiWarn.setWordWrap(True)
        self.aiWarn.hide()
        tv.addWidget(self.aiWarn)

        tv.addWidget(self._hint(
            "AI 运动要开摄像头做动作，手机端识别、服务端只收计数；"
            "这里只统计进度与记录。"))
        pv.addWidget(tf)


        self.aiSubTag = QLabel("未登录")
        self.aiSubTag.setObjectName("chip")
        cf, cv, _ = self._card("提交 AI 运动", right=self.aiSubTag)
        cg = QGridLayout()
        cg.setHorizontalSpacing(14)
        cg.setVerticalSpacing(8)

        for _c in range(2):
            cg.setColumnStretch(_c, 1)

        self.aiSportBox = QComboBox()
        self.aiSportBox.setToolTip("本校 AI 运动任务里下发的项目（括号里是达标个数）")
        self.aiScore = QSpinBox()
        self.aiScore.setRange(1, 9999)
        self.aiScore.setSuffix(" 个")
        self.aiMinutes = QSpinBox()
        self.aiMinutes.setRange(1, 60)
        self.aiMinutes.setValue(1)
        self.aiMinutes.setSuffix(" 分钟")
        self.aiDate = QDateEdit()
        self.aiDate.setCalendarPopup(True)
        self.aiDate.setDisplayFormat("yyyy-MM-dd")
        self.aiDate.setDate(QDate.currentDate())

        self.aiDate.setMaximumDate(QDate.currentDate())
        self.aiDate.setToolTip("成绩算到哪一天（可往前补打卡；一天里凑够 3 项算 1 次）")
        self.aiDate.dateChanged.connect(self._on_ai_date_changed)

        cg.addWidget(self._fld("项目"), 0, 0)
        cg.addWidget(self.aiSportBox, 1, 0)
        cg.addWidget(self._fld("个数"), 0, 1)
        cg.addWidget(self.aiScore, 1, 1)
        cg.addWidget(self._fld("时长"), 2, 0)
        cg.addWidget(self.aiMinutes, 3, 0)
        cg.addWidget(self._fld("日期"), 2, 1)
        cg.addWidget(self.aiDate, 3, 1)

        self.aiChk = QLabel("")
        self.aiChk.setObjectName("hint")
        self.aiChk.setWordWrap(True)
        self.aiChk.setTextFormat(Qt.RichText)
        cg.addWidget(self.aiChk, 4, 0, 1, 2)

        self.aiSubmitBtn = QPushButton("提交这一项")
        self.aiSubmitBtn.setMinimumHeight(36)
        self.aiSubmitBtn.setFixedWidth(150)
        self.aiSubmitBtn.setCursor(Qt.PointingHandCursor)
        self.aiSubmitBtn.clicked.connect(self._on_ai_submit)
        self.aiAutoBtn = QPushButton("一键完成一次（—）")
        self.aiAutoBtn.setMinimumHeight(36)

        self.aiAutoBtn.setMinimumWidth(180)
        self.aiAutoBtn.setProperty("kind", "danger")
        self.aiAutoBtn.setCursor(Qt.PointingHandCursor)
        self.aiAutoBtn.setToolTip("挑几个达线最容易的项目，凑够当天要求的那 3 项")
        self.aiAutoBtn.clicked.connect(self._on_ai_auto)



        self.aiAllBtn = QPushButton("一键完成全部（—）")
        self.aiAllBtn.setMinimumHeight(36)
        self.aiAllBtn.setMinimumWidth(180)
        self.aiAllBtn.setProperty("kind", "danger")
        self.aiAllBtn.setCursor(Qt.PointingHandCursor)
        self.aiAllBtn.setToolTip("把所选这天本校下发的项目全部交一遍"
                                 "（已交的跳过，每条个数都在达标数上方随机）")
        self.aiAllBtn.clicked.connect(self._on_ai_all)

        self.aiSportBox.currentIndexChanged.connect(self._on_ai_sport_changed)
        self.aiScore.valueChanged.connect(self._update_ai_chk)

        cv.addLayout(cg)
        _brow = QHBoxLayout()
        _brow.setSpacing(10)
        _brow.addWidget(self.aiSubmitBtn)
        _brow.addWidget(self.aiAutoBtn)
        _brow.addStretch(1)
        cv.addLayout(_brow)

        _brow2 = QHBoxLayout()
        _brow2.setSpacing(10)
        _brow2.addWidget(self.aiAllBtn)
        self.aiAllLbl = QLabel("")
        self.aiAllLbl.setObjectName("hint")
        _brow2.addWidget(self.aiAllLbl, 1)
        cv.addLayout(_brow2)
        cv.addWidget(self._hint(
            "一天里凑够 3 个项目、且每项都达到它自己的达标数，才算 1 次；"
            "漏了哪项就补哪项。交错了到右栏记录里右键可以删。"))
        pv.addWidget(cf)


        self.aiRecTag = QLabel("—")
        self.aiRecTag.setObjectName("chip")
        rf, rv, _ = self._card("AI 运动记录", right=self.aiRecTag)
        self.aiRecList = QListWidget()
        self.aiRecList.setObjectName("list")
        self.aiRecList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.aiRecList.setWordWrap(False)
        self.aiRecList.setTextElideMode(Qt.ElideRight)
        self.aiRecList.setSpacing(3)



        self.aiRecList.setMinimumHeight(200)


        self.aiRecList.setContextMenuPolicy(Qt.CustomContextMenu)
        self.aiRecList.customContextMenuRequested.connect(self._ai_rec_menu)
        self.aiRecList.setToolTip("右键某条记录可以删除")
        rv.addWidget(self.aiRecList, 1)
        pv.addStretch(1)          
        outer.addWidget(left, 0)
        outer.addWidget(rf, 1)    



        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll


    def _load_ai(self):
        if not getattr(self, "_logged", False):
            self.aiTaskTag.setText("未登录")
            self.aiTaskTag.setObjectName("chip")
            self._repolish(self.aiTaskTag)
            for _w in (self.aiName, self.aiPeriod, self.aiProgress,
                       self.aiPerTime, self.aiLeft, self.aiStuCode):
                _w.setText("—")
            self.aiWarn.hide()
            self.aiRecList.clear()
            self.aiSportBox.clear()
            self.aiSubmitBtn.setEnabled(False)
            self.aiAutoBtn.setEnabled(False)
            self.aiAllBtn.setEnabled(False)
            self.aiAllBtn.setText("一键完成全部（—）")
            self.aiAutoBtn.setText("一键完成一次（—）")
            self.aiAllLbl.setText("")
            self._ai_snap = {}
            self.aiSubTag.setText("未登录")
            self.aiSubTag.setObjectName("chip")
            self._repolish(self.aiSubTag)
            self._update_ai_chk()
            self.aiRecTag.setText("—")
            self.aiRecTag.setObjectName("chip")
            self._repolish(self.aiRecTag)
            return
        self.aiTaskTag.setText("加载中…")
        self.aiTaskTag.setObjectName("chip")
        self._repolish(self.aiTaskTag)

        def bad(m):
            self.aiTaskTag.setText("未取到")
            self.aiTaskTag.setObjectName("chipWarn")
            self._repolish(self.aiTaskTag)
            self._toast("AI 运动加载失败：" + m, "err", 5000)

        self._bg(gui.ai_sport_snapshot, self._after_ai, err=bad)

    def _after_ai(self, snap):
        snap = snap or {}
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        task = snap.get("task") or {}
        goal = snap.get("goal") or {}
        self._ai_snap = snap

        if not snap.get("ok"):
            _err = str(snap.get("err") or "未取到 AI 运动任务")

            _none = ("没下发" in _err) or ("没有下发" in _err)
            self.aiTaskTag.setText("无任务" if _none else "未取到")
            self.aiTaskTag.setObjectName("chipWarn")
            self._repolish(self.aiTaskTag)
            self.aiWarn.setText(_err if _none else
                                (_err + "（点右上“刷新”可重试）"))
            self.aiWarn.show()
            for _w in (self.aiName, self.aiPeriod, self.aiProgress,
                       self.aiPerTime, self.aiLeft, self.aiStuCode):
                _w.setText("—")
            self.aiRecList.clear()

            self.aiSportBox.blockSignals(True)
            self.aiSportBox.clear()
            self.aiSportBox.addItem("（本校未下发项目）")
            self.aiSportBox.setCurrentIndex(0)
            self.aiSportBox.blockSignals(False)
            self.aiSubTag.setText("无任务" if _none else "未取到")
            self.aiSubTag.setObjectName("chipWarn")
            self._repolish(self.aiSubTag)
            self.aiSubmitBtn.setEnabled(False)
            self.aiAutoBtn.setEnabled(False)
            self.aiAllBtn.setEnabled(False)
            self.aiAllBtn.setText("一键完成全部（—）")
            self.aiAutoBtn.setText("一键完成一次（—）")
            self.aiAllLbl.setText("")
            self._update_ai_chk()
            return


        self.aiName.setText(task.get("name") or "—")
        self.aiPeriod.setText("%s ~ %s" % (task.get("start") or "—",
                                          task.get("end") or "—"))
        _fin = goal.get("finish")
        _goal = goal.get("goal") or task.get("all_date")
        if _fin is None:
            _fin = task.get("success_date")
        if _goal:
            try:
                _pct = max(0, min(100, int(round(float(_fin or 0) * 100.0 / float(_goal)))))
            except (TypeError, ValueError, ZeroDivisionError):
                _pct = 0
            self.aiProgress.setText(
                "<span style='color:%s'><b>%s / %s 次</b></span>　<span "
                "style='font-size:11px'>（%d%%）</span>"
                % (tok["ok"] if _pct >= 100 else tok["text"],
                   _fin if _fin is not None else "—", _goal, _pct))
        else:
            self.aiProgress.setText("—")
        _pt = goal.get("per_time")
        self.aiPerTime.setText(("%d 个项目" % int(_pt)) if _pt else "—")
        _ld = task.get("left_days")
        if _ld is None:
            self.aiLeft.setText("—")
        else:
            self.aiLeft.setText(
                ("<span style='color:%s'>%d 天</span>" % (tok["warn"], int(_ld)))
                if int(_ld) <= 14 else ("%d 天" % int(_ld)))
        self.aiStuCode.setText(goal.get("stu_code") or "—")

        _has = bool(task.get("has_finish"))
        self.aiTaskTag.setText("已完成" if _has else "进行中")
        self.aiTaskTag.setObjectName("chipOk" if _has else "chip")
        self._repolish(self.aiTaskTag)

        self.aiWarn.setText(
            "每次要完成 <b>%s 个项目</b>，且每个项目都要达到它自己的个数"
            "（下拉里「达标 N 个」就是这条线）；只做了但没到数，这一次不计入进度。"
            % (goal.get("per_time") or "—"))
        self.aiWarn.show()

        sports = snap.get("sports") or []


        _keep = None
        _cur = self._ai_sport()
        if _cur:
            _keep = _cur.get("id")
        self.aiSportBox.blockSignals(True)
        self.aiSportBox.clear()
        _idx = 0
        for _i, _s in enumerate(sports):
            if not _s.get("id"):
                continue
            self.aiSportBox.addItem("%s（达标 %s 个）"
                                    % (_s.get("name") or "-",
                                       _s.get("goal") if _s.get("goal") is not None else "—"),
                                    _s)
            if _keep is not None and _s.get("id") == _keep:
                _idx = self.aiSportBox.count() - 1
        if self.aiSportBox.count():
            self.aiSportBox.setCurrentIndex(_idx)
        else:
            self.aiSportBox.addItem("（本校未下发项目）")
        self.aiSportBox.blockSignals(False)


        _can = bool(sports) and bool((snap.get("task") or {}).get("id"))
        _per = int(goal.get("per_time") or 3)

        self.aiAutoBtn.setText("一键完成一次（%d 项）" % _per)
        self.aiAutoBtn.setToolTip(
            "挑 %d 个达线最容易的项目，凑够当天要求的这一次" % _per)
        _all_lab, _all_left = self._ai_all_label()
        self.aiAllBtn.setText(_all_lab)
        self.aiAllBtn.setEnabled(_can and _all_left > 0)
        self.aiAllBtn.setToolTip(
            ("按任务目标补齐还差的 %d 次：每次 %d 项、一天算 1 次"
             % (_all_left, _per)) if _all_left else "任务目标已完成，不用再补")
        self.aiSubmitBtn.setEnabled(_can)
        self.aiAutoBtn.setEnabled(_can)
        self.aiSubTag.setText("就绪" if _can else "无项目")
        self.aiSubTag.setObjectName("chipOk" if _can else "chip")
        self._repolish(self.aiSubTag)
        self._on_ai_sport_changed()      


        self.aiRecList.clear()
        recs = snap.get("records") or []
        self.aiRecTag.setText(("%d 条" % snap.get("total")) if recs else "暂无")
        self.aiRecTag.setObjectName("chipOk" if recs else "chip")
        self._repolish(self.aiRecTag)
        if not recs:
            it = QListWidgetItem("还没有 AI 运动记录（手机 App 做完会自动上报）")
            it.setFlags(Qt.NoItemFlags)
            self.aiRecList.addItem(it)
            return
        for g in recs:
            for r in (g.get("items") or []):
                _t = ""
                try:
                    _ms = int(r.get("time_ms") or 0)
                    if _ms:
                        _t = " / %d 秒" % int(round(_ms / 1000.0))
                except (TypeError, ValueError):
                    _t = ""


                _srv = 0.0
                try:
                    _srv = float(r.get("consume_srv") or 0)
                except (TypeError, ValueError):
                    _srv = 0.0
                _est = r.get("kcal") or 0.0
                if _srv > 0:
                    _k_txt = "　·　%.1f 千卡" % _srv
                elif _est > 0:
                    _k_txt = "　·　约 %.1f 千卡" % float(_est)
                else:
                    _k_txt = ""
                it = QListWidgetItem("%s　%s %s 个%s%s"
                                     % (g.get("date") or "—",
                                        r.get("name") or "-", r.get("score"),
                                        _t, _k_txt))
                it.setData(Qt.UserRole, r.get("id"))
                _tip = "右键删除这条记录（id %s）" % r.get("id")
                if _est > 0 and _srv <= 0:
                    _tip = ("卡路里是本地按官方口径算的（服务端只存不算，"
                            "这条记录里的 consume 是 0）：\n"
                            "　俯卧撑 次数×0.2　平板支撑 秒数×0.15　"
                            "其余 次数×0.2857\n\n" + _tip)
                it.setToolTip(_tip)
                self.aiRecList.addItem(it)


    def _ai_sport(self):
        d = self.aiSportBox.currentData()
        return d if isinstance(d, dict) else None

    def _ai_ms_of_day(self, d):
        lo = int(QDateTime(d, QTime(7, 10)).toMSecsSinceEpoch())
        hi = int(QDateTime(d, QTime(21, 40)).toMSecsSinceEpoch())
        now = int(QDateTime.currentDateTime().toMSecsSinceEpoch())
        hi = min(hi, now - 60 * 1000)
        if hi <= lo:




            if d > QDateTime.currentDateTime().date():
                return now - 1000          
            try:
                _lo2 = int(QDateTime(d, QTime(0, 0, 30)).toMSecsSinceEpoch())
                _hi2 = now - 60 * 1000
                if _lo2 <= _hi2:
                    return int(random.randint(_lo2, _hi2))
            except Exception:
                pass
            return max(now - 1000,
                       int(QDateTime(d, QTime(0, 0, 0)).toMSecsSinceEpoch()))
        return int(random.randint(lo, hi))

    def _ai_day_ms(self):
        return self._ai_ms_of_day(self.aiDate.date())

    def _ai_all_label(self):
        snap = getattr(self, "_ai_snap", None) or {}
        task = snap.get("task") or {}
        goal = snap.get("goal") or {}
        try:
            total = int(goal.get("goal") or task.get("all_date") or 0)
        except (TypeError, ValueError):
            total = 0
        fin = goal.get("finish")
        if fin is None:
            fin = task.get("success_date")
        try:
            fin = int(fin or 0)
        except (TypeError, ValueError):
            fin = 0
        if total <= 0:
            return "一键完成全部（—）", 0
        left = max(0, total - fin)
        if left <= 0:
            return "一键完成全部（已完成）", 0
        return "一键完成全部（还差 %d 次）" % left, left

    @staticmethod
    def _ai_rand_score(goal):
        try:
            g = int(goal or 0)
        except (TypeError, ValueError):
            g = 0
        if g <= 0:


            return int(random.randint(15, 35))
        lo = g + max(2, int(round(g * 0.05)))
        hi = g + max(3, int(round(g * 0.22)))
        return int(random.randint(lo, hi))

    def _ai_day_records(self):
        snap = getattr(self, "_ai_snap", None) or {}
        day = self.aiDate.date().toString("yyyy-MM-dd")
        out = []
        for g in (snap.get("records") or []):
            if g.get("date") != day:
                continue
            for r in (g.get("items") or []):
                out.append({"id": r.get("id"),
                            "name": str(r.get("name") or ""),
                            "score": r.get("score")})
        return out

    def _ai_day_done(self):
        return [r["name"] for r in self._ai_day_records()]

    def _ai_is_done(self, sport_name, done_names):
        return any(n.startswith(str(sport_name)) for n in done_names)


    def _ai_prog_cb(self, i, n, name="", ok=True):
        p = getattr(self, "_ai_prog", None)
        if isinstance(p, dict):
            p["i"] = int(i)
            p["n"] = int(n)
            p["name"] = str(name or "")

    def _ai_progress_tick(self):
        p = getattr(self, "_ai_prog", None) or {}
        n = int(p.get("n") or 0)
        i = int(p.get("i") or 0)
        if n <= 0:
            return
        self.aiAllBtn.setText("提交中 %d/%d…" % (min(i + 1, n), n))
        if p.get("name"):
            self.aiAllLbl.setText("正在提交：%s" % p.get("name"))

    def _ai_batch(self, task_id, items, title_ok):
        self._ai_prog = {"i": 0, "n": len(items), "name": ""}
        if not hasattr(self, "_ai_prog_timer"):
            self._ai_prog_timer = QTimer(self)
            self._ai_prog_timer.setInterval(250)
            self._ai_prog_timer.timeout.connect(self._ai_progress_tick)
        self._ai_prog_timer.start()
        self._ai_progress_tick()
        for _b in (self.aiSubmitBtn, self.aiAutoBtn, self.aiAllBtn):
            _b.setEnabled(False)
        self._toast("正在提交 %d 条…" % len(items))

        def _restore():
            try:
                self._ai_prog_timer.stop()
            except Exception:
                pass
            self._ai_prog = None
            _snap = getattr(self, "_ai_snap", None) or {}
            _n = len([s for s in (_snap.get("sports") or []) if s.get("id")])
            _lab, _left = self._ai_all_label()
            self.aiAllBtn.setText(_lab)
            self.aiAllLbl.setText("")
            self.aiSubmitBtn.setEnabled(bool(_n))
            self.aiAutoBtn.setEnabled(bool(_n))
            self.aiAllBtn.setEnabled(bool(_n) and _left > 0)

        def done(r):
            _restore()
            r = r or {}
            fails = r.get("fails") or []
            if r.get("ok"):
                self._toast("已提交 %d 条（%s）" % (len(r.get("done") or []), title_ok),
                            "ok", 6000)
            elif r.get("done"):
                self._toast("部分成功：%d 条成功，%d 条失败（%s）"
                            % (len(r.get("done") or []), len(fails),
                               "；".join("%s %s" % (a, b) for a, b in fails)[:120]),
                            "err", 8000)
            else:
                self._toast("提交失败：" + ("；".join("%s %s" % (a, str(b)[:60])
                                                     for a, b in fails)[:140]
                                            or "未知错误"), "err", 8000)
            self._load_ai()

        def bad(m):
            _restore()
            self._toast("提交失败：" + _explain_fail(m), "err", 6000)

        self._bg(lambda: gui.ai_submit_batch(task_id, items, progress=self._ai_prog_cb),
                 done, err=bad)

    def _on_ai_date_changed(self, *_a):
        self._update_ai_chk()


    def _ai_rec_menu(self, pos):
        it = self.aiRecList.itemAt(pos)
        if it is None:
            return
        rid = it.data(Qt.UserRole)
        if not rid:
            return
        m = QMenu(self)
        act = m.addAction("删除这条记录")
        act.triggered.connect(
            lambda _=False, r=rid, t=it.text(): self._ai_delete_record(r, t))
        try:
            m.exec(self.aiRecList.viewport().mapToGlobal(pos))
        except Exception as e:
            _trace("AI 记录菜单异常：%r" % (e,))

    def _ai_delete_record(self, rid, text=""):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再操作")
            return
        rows = [("记录", text or "-"), ("记录 id", str(rid))]
        notes = ["删除后不可恢复 —— 协议里只有删除接口，没有恢复。",
                 "如果这一天本来已经结算成 1 次，删掉后进度可能会回退。"]
        try:
            ok = self._confirm_run(
                rows, notes, title="确认删除这条 AI 运动记录？",
                subtitle="删掉后这条记录会从服务端的记录列表里消失。",
                ok_text="确认删除")
        except Exception as e:
            _trace("AI 删除确认框异常：%r" % (e,))
            ok = (QMessageBox.question(
                self, "确认删除 AI 运动记录",
                "%s\n记录 id：%s\n\n删除后不可恢复，继续？" % (text, rid),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes)
        if not ok:
            return
        self._toast("正在删除…")

        def done(r):
            r = r or {}
            if r.get("ok"):
                self._toast("已删除", "ok", 4000)
                self._load_ai()
            else:
                self._toast("删除失败：" + (r.get("msg") or "未知错误"), "err", 6000)

        self._bg(lambda: gui.ai_delete(rid), done,
                 err=lambda m: self._toast("删除失败：" + m, "err", 6000))

    def _on_ai_sport_changed(self, *_a):
        s = self._ai_sport()
        if s:
            try:
                g = int(s.get("goal") or 0)
            except (TypeError, ValueError):
                g = 0
            if g > 0:
                self.aiScore.setValue(self._ai_rand_score(g))
        self._update_ai_chk()

    def _update_ai_chk(self, *_a):
        if not hasattr(self, "aiChk"):
            return
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        s = self._ai_sport()
        if not s:
            _no_sports = not ((getattr(self, "_ai_snap", None) or {}).get("sports") or [])
            self.aiChk.setText(
                "<span style='color:%s'>%s</span>"
                % (tok["text3"],
                   "本校未下发 AI 运动项目，无法提交" if _no_sports else "还没选项目"))
            return
        try:
            goal = int(s.get("goal") or 0)
        except (TypeError, ValueError):
            goal = 0
        score = int(self.aiScore.value())
        done = self._ai_day_done()
        per = int((getattr(self, "_ai_snap", None) or {}).get("goal", {}).get("per_time") or 3)
        _d = len(done)

        try:
            _mins = max(1, int(self.aiMinutes.value()))
        except (TypeError, ValueError, AttributeError):
            _mins = 1
        try:
            _kcal = gui.ai_calorie(s.get("name"), score, _mins * 60000)
        except Exception:
            _kcal = 0.0
        _k_txt = ("　·　约 %.1f 千卡" % _kcal) if _kcal > 0 else ""
        tail = "　·　这天已提交 %d 项，%s%s" % (
            _d, ("还差 %d 项算 1 次" % max(0, per - _d)) if _d < per else "已够 %d 项" % per,
            _k_txt)

        if goal and score < goal:
            self.aiChk.setText(
                "<span style='color:%s'><b>不达标</b>　%d 个低于本校要求的 %d 个"
                "</span>%s</span>" % (tok["err"], score, goal, tail))
        else:
            self.aiChk.setText(
                "<span style='color:%s'><b>达标</b>　%d 个%s</span>%s"
                % (tok["ok"], score,
                   ("（要求 %d）" % goal) if goal else "", tail))

    def _on_ai_submit(self):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再提交")
            return
        snap = getattr(self, "_ai_snap", None) or {}
        if not snap.get("ok"):
            self._toast("还没取到 AI 运动任务，先点“刷新”", "err")
            return
        s = self._ai_sport()
        if not s:
            self._toast("先选一个项目", "err")
            return
        task_id = (snap.get("task") or {}).get("id")
        name = s.get("name") or ""
        goal = int(s.get("goal") or 0)
        score = int(self.aiScore.value())
        mins = int(self.aiMinutes.value())
        day = self.aiDate.date().toString("yyyy-MM-dd")
        done = self._ai_day_done()
        per = int((snap.get("goal") or {}).get("per_time") or 3)

        rows = [("项目", name),
                ("个数", "%d 个%s" % (score, ("（达标 %d）" % goal) if goal else "")),
                ("时长", "%d 分钟" % mins),
                ("日期", day),
                ("这天已做", ("%d 项：%s" % (len(done), "、".join(done))) if done else "还没有")]
        notes = []
        if goal and score < goal:
            rows.append(("达标", "不达标（低于 %d 个）" % goal, True))
            notes.append("这一项不到 %d 个，服务端不会把它算进当天的那一次，"
                         "但记录仍然会留在列表里。" % goal)
        if self._ai_is_done(name, done):
            rows.append(("重复", "这天已经提交过 %s" % name, True))
            notes.append("同一天同一项目重复提交，通常不会多算，只是多一条记录。")
        if len(done) + 1 < per:
            notes.append("这天要有 %d 个项目全达标才算 1 次；这次交完还差 %d 项。"
                         % (per, max(0, per - len(done) - 1)))

        try:
            ok = self._confirm_run(
                rows, notes, title="确认提交 AI 运动记录？",
                subtitle="AI 运动按“天”结算：一天里 3 个项目都达标才算 1 次。",
                ok_text="确认提交")
        except Exception as e:
            _trace("AI 确认框异常：%r" % (e,))
            ok = (QMessageBox.question(
                self, "确认提交 AI 运动",
                "\n".join("%s：%s" % (r[0], r[1]) for r in rows),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes)
        if not ok:
            return

        when = self._ai_day_ms()
        self._toast("正在提交 %s…" % name)

        def work():
            return gui.ai_submit(task_id, s.get("id"), name, score, mins, when)

        def done(r):
            r = r or {}
            if r.get("ok"):
                self._toast(r.get("msg") or "提交成功", "ok", 5000)
                self._load_ai()
            else:
                self._toast("提交失败：" + _explain_fail(r.get("msg") or "未知错误"),
                            "err", 6000)

        self._bg(work, done,
                 err=lambda m: self._toast("提交失败：" + _explain_fail(m),
                                            "err", 6000))

    def _on_ai_auto(self):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再提交")
            return
        snap = getattr(self, "_ai_snap", None) or {}
        if not snap.get("ok"):
            self._toast("还没取到 AI 运动任务，先点“刷新”", "err")
            return
        task_id = (snap.get("task") or {}).get("id")
        sports = [s for s in (snap.get("sports") or []) if s.get("id")]
        per = int((snap.get("goal") or {}).get("per_time") or 3)
        day = self.aiDate.date().toString("yyyy-MM-dd")
        done = self._ai_day_done()
        if len(done) >= per:
            self._toast("这天已经有 %d 项了，够 1 次，不用再补" % len(done))
            return





        left = [s for s in sports if not self._ai_is_done(s.get("name"), done)]
        need = per - len(done)
        random.shuffle(left)
        pick = left[:need]
        if not pick:
            self._toast("没有可提交的项目（本校任务没下发达标线？）", "err")
            return

        items = []
        for s in pick:
            g = int(s.get("goal") or 0)
            items.append((s.get("id"), s.get("name"), self._ai_rand_score(g),
                          self._ai_day_ms()))

        rows = [("日期", day),
                ("已有", "%d 项" % len(done) if done else "0 项"),
                ("要补", "%d 项" % len(items))]
        for i, (sid, nm, sc, _ts) in enumerate(items, 1):
            rows.append(("第 %d 项" % i, "%s　%d 个" % (nm, sc)))
        notes = ["交完这天就凑够 %d 项，按协议算 1 次（是否立刻计入看服务端结算）。" % per,
                 "个数在达标数上方随机（+5%~+22%），每条的时间也随机，"
                 "不会每天都长一个样；要更保守就自己改单条提交。"]
        try:
            ok = self._confirm_run(
                rows, notes, title="确认一键补满这一次？",
                subtitle="会连续提交 %d 条记录，每条之间隔约 0.6 秒。" % len(items),
                ok_text="确认提交")
        except Exception:
            ok = (QMessageBox.question(
                self, "确认一键补满",
                "\n".join("%s：%s" % (r[0], r[1]) for r in rows),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes)
        if not ok:
            return

        self._ai_batch(task_id, items, "这天已凑够 %d 项" % per)

    def _on_ai_all(self):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再提交")
            return
        snap = getattr(self, "_ai_snap", None) or {}
        if not snap.get("ok"):
            self._toast("还没取到 AI 运动任务，先点“刷新”", "err")
            return
        task_id = (snap.get("task") or {}).get("id")
        task = snap.get("task") or {}
        goal = snap.get("goal") or {}
        sports = [s for s in (snap.get("sports") or []) if s.get("id")]
        if not sports:
            self._toast("本校没有下发 AI 运动项目", "err")
            return
        try:
            total = int(goal.get("goal") or task.get("all_date") or 0)
        except (TypeError, ValueError):
            total = 0
        fin = goal.get("finish")
        if fin is None:
            fin = task.get("success_date")
        try:
            fin = int(fin or 0)
        except (TypeError, ValueError):
            fin = 0
        if total <= 0:
            self._toast("没取到任务的目标次数，先点“刷新”再试", "err")
            return
        need = max(0, total - fin)
        if need <= 0:
            self._toast("任务目标已完成（%d / %d 次）" % (fin, total))
            return
        per = int(goal.get("per_time") or 3)
        per = max(1, min(per, len(sports)))


        used = {str(g.get("date") or "") for g in (snap.get("records") or [])}
        start = QDate.fromString(str(task.get("start") or ""), "yyyy-MM-dd")
        days = []
        d = self.aiDate.date()
        for _i in range(need * 4 + 60):
            if len(days) >= need:
                break
            ds = d.toString("yyyy-MM-dd")
            if ds and ds not in used and (not start.isValid() or d >= start):
                days.append(d)
            d = d.addDays(-1)
        if not days:
            self._toast("找不到可补的日期（前面的日子都交过了）", "err")
            return

        items, rows = [], []
        for d in days:



            _pool = list(sports)
            random.shuffle(_pool)
            pick = _pool[:per]
            bits = []
            for s in pick:
                g = int(s.get("goal") or 0)
                sc = self._ai_rand_score(g)
                items.append((s.get("id"), s.get("name"), sc, self._ai_ms_of_day(d)))
                bits.append("%s %d 个" % (s.get("name"), sc))
            rows.append((d.toString("MM-dd"), " / ".join(bits)))

        head = [("任务目标", "%d / %d 次（还差 %d 次）" % (fin, total, need)),
                ("每次要求", "%d 个项目" % per),
                ("本次补齐", "%d 次 · %d 条记录" % (len(days), len(items)))]
        notes = ["一天算 1 次：每天 %d 个项目都要达到各自的达标数，服务端按天结算。"
                 % per,
                 "会连续提交 %d 条记录（约 %.0f 秒），中途失败不影响已交的。"
                 % (len(items), max(1.0, len(items) * 1.2)),
                 "个数在达标数上方随机、提交时间也随机，不会天天一个样。"]
        if len(days) < need:
            notes.insert(0, "只找到 %d 个没交过的日子（还差 %d 次），先补这些。"
                         % (len(days), need))
        try:
            ok = self._confirm_run(
                head + rows, notes, title="确认完成全部目标？",
                subtitle="把这 %d 次目标一次补齐，共 %d 条记录。"
                         % (len(days), len(items)),
                ok_text="全部提交")
        except Exception:
            ok = (QMessageBox.question(
                self, "确认完成全部目标",
                "\n".join("%s：%s" % (r[0], r[1]) for r in head + rows),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes)
        if not ok:
            return

        self._ai_batch(task_id, items,
                       "目标 %d/%d 次已补齐" % (min(total, fin + len(days)), total))


    def _page_run(self):
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)






        left = QWidget()
        left.setFixedWidth(540)
        pv = QVBoxLayout(left)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)

        self.paramTag = QLabel("未登录")
        self.paramTag.setObjectName("chip")
        pf, pv2, _ = self._card("跑步参数", right=self.paramTag)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        for c in range(2):
            grid.setColumnStretch(c, 1)

        self.modeBox = QComboBox()
        self.modeBox.addItem("计分跑（需过打卡点）", "score")
        self.modeBox.addItem("自由跑（校园范围）", "free")
        self.distBox = _KmSpin()


        self.distBox.setRange(0.5, 100.0)
        self.distBox.setSingleStep(0.05)
        self.distBox.setValue(2.15)
        self.distBox.setDecimals(2)
        self.distBox.setSuffix(" km")
        self.shapeBox = QComboBox()
        self.shapeBox.addItem("打卡点环", "ellipse")
        self.shapeBox.addItem("标准跑道", "track")
        self.shapeBox.setToolTip("打卡点环：圆润闭合环，适合打卡点分散在全校\n"
                                 "标准跑道：两个半圆 + 两条直道，适合点位都在田径场上")
        self.shapeBox.setItemData(0, "打卡点环 —— 圆润闭合环，适合打卡点分散在全校",
                                  Qt.ToolTipRole)
        self.shapeBox.setItemData(1, "标准跑道 —— 两个半圆 + 两条直道，适合点位都在田径场上",
                                  Qt.ToolTipRole)
        self.paceBox = QComboBox()
        self.paceBox.setEditable(True)

        for sec in sorted(set(list(range(240, 601, 15)) + [340])):
            v = "%d:%02d" % (sec // 60, sec % 60)
            self.paceBox.addItem(PACE_LBL.get(v, v), v)
        self.paceBox.setCurrentIndex(max(0, self.paceBox.findData("5:40")))
        self.paceBox.setToolTip("可直接输入 分:秒（如 5:37）或秒数（如 337）")
        self.paceBox.currentTextChanged.connect(self._update_pace_total)
        self.distBox.valueChanged.connect(self._update_pace_total)
        self.paceTotal = QLabel("总用时 ≈ —")
        self.paceTotal.setObjectName("hint")
        grid.addWidget(self._fld("模式"), 0, 0)
        grid.addWidget(self.modeBox, 1, 0)
        grid.addWidget(self._fld("距离"), 0, 1)
        grid.addWidget(self.distBox, 1, 1)
        grid.addWidget(self._fld("轨迹形状"), 2, 0)
        grid.addWidget(self.shapeBox, 3, 0)
        grid.addWidget(self._fld("配速 (分:秒 /km)"), 2, 1)
        grid.addWidget(self.paceBox, 3, 1)
        grid.addWidget(self.paceTotal, 4, 0, 1, 2)

        self.campusIn = QLineEdit()
        self.campusIn.setReadOnly(True)
        self.campusIn.setPlaceholderText("未登录，登录后自动获取校区")
        self.mapBtn = QPushButton("地图选点")
        self.mapBtn.setProperty("kind", "gray")
        self.mapBtn.setProperty("size", "small")
        self.mapBtn.setCursor(Qt.PointingHandCursor)
        self.mapBtn.setFixedWidth(96)
        self.mapBtn.clicked.connect(self._open_campus_picker)
        campusRow = self._row(self.campusIn, self.mapBtn, spacing=8)
        grid.addWidget(self._fld("校区"), 5, 0, 1, 2)
        grid.addWidget(campusRow, 6, 0, 1, 2)







        self.eleBox = QDoubleSpinBox()
        self.eleBox.setRange(-1, 6000)
        self.eleBox.setDecimals(0)
        self.eleBox.setSingleStep(10)
        self.eleBox.setValue(-1)
        self.eleBox.setSpecialValueText("自动")
        self.eleBox.setSuffix(" m")
        self.eleBox.setToolTip("海拔基线（GPS 读数口径）。留“自动”= 生成器沿用"
                               "真机标定的 29~45m；高海拔校区不填会明显失真。")
        self.eleHint = QLabel("低海拔（<200m）可留自动；昆明≈1900、兰州≈1520、拉萨≈3660")
        self.eleHint.setObjectName("hint")
        self.eleHint.setWordWrap(True)
        grid.addWidget(self._fld("海拔基线"), 7, 0)
        grid.addWidget(self.eleBox, 8, 0)
        grid.addWidget(self.eleHint, 9, 0, 1, 2)









        self.colorBox = QComboBox()
        self.colorBox.addItem("轨迹全绿", "all_green")
        self.colorBox.addItem("末尾灰段（模拟真机）", "tail_gray")
        self.colorBox.setToolTip(
            "轨迹全绿：整条轨迹都画绿色。\n"
            "末尾灰段：终点前留一小段灰色，和真机记录一致"
            "（约 38% 的真机会有这段）。\n"
            "只影响颜色，距离、配速、打卡、成绩都不变。")
        self.colorBox.setItemData(0, "整条轨迹都画绿色（默认）", Qt.ToolTipRole)
        self.colorBox.setItemData(1, "终点前一小段画灰色，模拟真机记录", Qt.ToolTipRole)


        grid.addWidget(self._fld("轨迹颜色"), 7, 1)
        grid.addWidget(self.colorBox, 8, 1)




        self.startEdit = DateTimePicker()
        self.startEdit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.startEdit.setDateTime(QDateTime.currentDateTime())
        self.startEdit.hide()
        self.startDateBox = QComboBox()
        for _i, _t in enumerate(("今天", "昨天", "2 天前", "3 天前")):
            self.startDateBox.addItem(_t, _i)
        self.startDateBox.setFixedWidth(96)
        self.startHourBox = QSpinBox()
        self.startHourBox.setRange(0, 23)
        self.startHourBox.setSuffix(" 点")
        self.startHourBox.setAlignment(Qt.AlignCenter)
        self.startHourBox.setFixedWidth(84)
        self.startMinBox = QSpinBox()
        self.startMinBox.setRange(0, 59)
        self.startMinBox.setSuffix(" 分")
        self.startMinBox.setAlignment(Qt.AlignCenter)
        self.startMinBox.setFixedWidth(84)
        self.startSep = QLabel(":")
        self.startDateBox.currentIndexChanged.connect(self._on_start_ui_changed)
        self.startHourBox.valueChanged.connect(self._on_start_ui_changed)
        self.startMinBox.valueChanged.connect(self._on_start_ui_changed)
        self.startEdit.dateTimeChanged.connect(self._sync_start_ui)
        self.autoCfgBtn = QPushButton("一键设置")
        self.autoCfgBtn.setProperty("kind", "gray")
        self.autoCfgBtn.setProperty("size", "small")
        self.autoCfgBtn.setCursor(Qt.PointingHandCursor)
        self.autoCfgBtn.setToolTip("按历史平均里程 / 配速 / 时间填好，省得自己算")
        self.autoCfgBtn.clicked.connect(self._on_auto_config)

        timeRow1 = self._row(self.startDateBox, self.startHourBox, self.startSep,
                             self.startMinBox, spacing=8)
        timeRow1.layout().addStretch(1)
        timeRow1.layout().addWidget(self.autoCfgBtn)
        grid.addWidget(self._fld("开始时间"), 10, 0, 1, 2)
        grid.addWidget(timeRow1, 11, 0, 1, 2)
        self.startHint = QLabel("")
        self.startHint.setObjectName("hint")
        grid.addWidget(self.startHint, 12, 0, 1, 2)






        self._points_snapshot = ""
        self.routeBox = QComboBox()
        self.routeBox.setToolTip("手画路线库：右栏地图画线，或点“在地图上画线”")



        self.routeBox.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.routeBox.setMinimumContentsLength(10)
        self.routeBox.setMinimumWidth(150)
        self.routeBox.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.routeBox.currentIndexChanged.connect(self._on_route_changed)
        self.routeRefreshBtn = QPushButton("刷新")
        self.routeRefreshBtn.setProperty("kind", "gray")
        self.routeRefreshBtn.setProperty("size", "small")
        self.routeRefreshBtn.setCursor(Qt.PointingHandCursor)
        self.routeRefreshBtn.setToolTip("重新读取路线库（<数据目录>/routes）")
        self.routeRefreshBtn.clicked.connect(self._reload_routes)


        self.routeEditBtn = QPushButton("编辑")
        self.routeEditBtn.setProperty("kind", "gray")
        self.routeEditBtn.setProperty("size", "small")
        self.routeEditBtn.setCursor(Qt.PointingHandCursor)
        self.routeEditBtn.setToolTip("去“路线”页接着改这条线：拖拐点 / 双击线身插点 / 末尾续接 / 操场线还能加前后段")
        self.routeEditBtn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.routeEditBtn.setMinimumWidth(60)
        self.routeEditBtn.setEnabled(False)
        self.routeEditBtn.clicked.connect(self._edit_route)
        self.cpLbl = QLabel("打卡点：未预取")
        self.cpLbl.setObjectName("hint")


        self.routeRefreshBtn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.routeRefreshBtn.setMinimumWidth(68)






        self.snapChk = QCheckBox("吸附打卡点")
        self.snapChk.setChecked(True)
        self.snapChk.setCursor(Qt.PointingHandCursor)
        self.snapChk.setToolTip("开着：线会轻微拉向打卡点，保证判分能过\n"
                                "关掉：完全按画的线跑（打不到点会被校验拦下）")
        self.snapChk.toggled.connect(self._sync_snap_hint)
        routeRow1 = self._row(self.routeBox, self.routeRefreshBtn,
                              self.routeEditBtn, spacing=8)
        routeRow1.layout().setStretch(0, 1)
        routeHead = self._row(self._fld("自定义路线"), spacing=8)
        routeHead.layout().addStretch(1)
        routeHead.layout().addWidget(self.cpLbl)
        grid.addWidget(routeHead, 13, 0, 1, 2)
        grid.addWidget(routeRow1, 14, 0, 1, 2)






        self.drawRouteBtn = QPushButton("在地图上画线")
        self.drawRouteBtn.setCursor(Qt.PointingHandCursor)
        self.drawRouteBtn.setToolTip("去「路线」页现画一条（画完自动带回这里）")
        self.drawRouteBtn.clicked.connect(lambda *_: self._open_route_page(
            (self.routeBox.currentData() or "") if hasattr(self, "routeBox") else ""))
        self.pointsBtn = QPushButton("预取打卡点")
        self.pointsBtn.setProperty("kind", "gray")
        self.pointsBtn.setCursor(Qt.PointingHandCursor)
        self.pointsBtn.setToolTip("提前拉取本校区打卡点（服务端限流 5 分钟 3 次，"
                                  "失败会退回本地缓存）")
        self.pointsBtn.clicked.connect(lambda *_: self._on_prefetch_points())
        self.fitRouteBtn = QPushButton("回到路线")
        self.fitRouteBtn.setProperty("kind", "gray")
        self.fitRouteBtn.setCursor(Qt.PointingHandCursor)
        self.fitRouteBtn.setToolTip("右栏地图被拖远/缩得太小时，一键拉回当前路线")
        self.fitRouteBtn.clicked.connect(lambda *_: self._fit_run_map())
        actRow = self._row(self.drawRouteBtn, self.pointsBtn, self.snapChk, spacing=8)
        actRow.layout().addStretch(1)
        actRow.layout().addWidget(self.fitRouteBtn)
        grid.addWidget(actRow, 15, 0, 1, 2)

        pv2.addLayout(grid)




        paramHolder = QWidget()


        paramHolder.setAttribute(Qt.WA_StyledBackground, True)
        paramHolder.setObjectName("paramHolder")
        ph = QVBoxLayout(paramHolder)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(0)
        ph.addWidget(pf)
        ph.addStretch(1)
        self._paramScroll = QScrollArea()
        self._paramScroll.setWidgetResizable(True)
        self._paramScroll.setFrameShape(QFrame.NoFrame)
        self._paramScroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._paramScroll.setWidget(paramHolder)
        pv.addWidget(self._paramScroll, 1)


        self.forceChk = QCheckBox("强制提交（打卡点未过也提交）")
        self.forceChk.setToolTip("勾选后，打卡点没全过也会提交（风险自负）")
        sf, sv, _ = self._card("生成并提交")





        self.ruleHint = QLabel("")
        self.ruleHint.setObjectName("hint")
        self.ruleHint.setWordWrap(True)
        self.ruleHint.setTextFormat(Qt.RichText)
        self.ruleHint.hide()
        sv.addWidget(self.ruleHint)
        sv.addWidget(self.forceChk)
        self.runBtn = QPushButton("🏃  提交跑步记录")
        self.runBtn.setObjectName("runBtn")
        self.runBtn.setMinimumHeight(52)
        self.runBtn.setCursor(Qt.PointingHandCursor)


        self.runBtn.clicked.connect(lambda *_: self._on_run())
        sv.addWidget(self.runBtn)
        self.stageLbl = QLabel("")
        self.stageLbl.setObjectName("hint")
        self.stageLbl.hide()
        sv.addWidget(self.stageLbl)
        self.autoCfgHint = self._hint("")
        self.autoCfgHint.hide()
        sv.addWidget(self.autoCfgHint)
        pv.addWidget(sf, 0)


        outer.addWidget(left, 0)
        outer.addWidget(self._build_run_map(), 1)


        self._reload_routes()

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._start_preview)
        for _w in (self.modeBox, self.shapeBox):
            _w.currentIndexChanged.connect(lambda *_: self._schedule_preview())
        self.distBox.valueChanged.connect(lambda *_: self._schedule_preview())
        self.paceBox.currentTextChanged.connect(lambda *_: self._schedule_preview())


        self.eleBox.valueChanged.connect(lambda *_: self._schedule_preview(900))

        for _w in (self.modeBox, self.shapeBox, self.routeBox, self.colorBox):
            try:
                _w.currentIndexChanged.connect(self._save_acct_params)
            except Exception:
                pass
        for _w in (self.distBox, self.eleBox):
            try:
                _w.editingFinished.connect(self._save_acct_params)
            except Exception:
                pass
        try:
            self.paceBox.currentTextChanged.connect(self._save_acct_params)
        except Exception:
            pass
        try:
            self.forceChk.stateChanged.connect(self._save_acct_params)
        except Exception:
            pass
        return page

    def _build_run_map(self):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel("路线地图")
        t.setObjectName("cardTitle")
        head.addWidget(t)
        head.addStretch(1)
        self.mapTag = QLabel("参数生成")
        self.mapTag.setObjectName("chip")
        head.addWidget(self.mapTag)
        v.addLayout(head)

        self.runMap = None
        self._run_map_ready = False
        self._preview_cache = {}     
        self._preview_err = None     
        self._preview_inflight = None
        self._preview_cooldown = {}   


        self._drawn_detail_cache = {}
        self._drawn_inflight = set()
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebChannel import QWebChannel
            map_port = _ensure_map_server()
            view = QWebEngineView(f)
            view.setMinimumHeight(300)
            _theme_name = "dark" if getattr(self, "_theme", "light") == "dark" else "light"
            self._seal_web_view(view, _theme_name)


            self._run_map_ch = QWebChannel(view.page())
            self._run_map_bridge = MapBridge(self)
            self._run_map_ch.registerObject("bridge", self._run_map_bridge)
            view.page().setWebChannel(self._run_map_ch)
            view.loadFinished.connect(self._on_run_map_loaded)
            view.load(QUrl(_page_url(map_port, "route_preview.html",
                                     "theme=" + _theme_name)))
            self.runMap = view






            self.runMapStack = QStackedLayout()
            self.runMapStack.setStackingMode(QStackedLayout.StackAll)
            self.runMapLoading = self._build_run_loading()
            self.runMapStack.addWidget(view)
            self.runMapStack.addWidget(self.runMapLoading)
            self.runMapStack.setCurrentWidget(view)
            v.addLayout(self.runMapStack, 1)
        except Exception as e:
            v.addWidget(self._hint(
                "右栏地图不可用（%s）。仍可用上方的「地图选点」打开独立窗口，"
                "在里面选校区 / 画线。" % str(e)[:80]))
            v.addStretch(1)
        return f

    def _build_run_loading(self):
        pane = QWidget()
        pane.setObjectName("mapLoadingPane")
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addStretch(1)
        box = QFrame()
        box.setObjectName("mapLoadingBox")

        box.setMinimumWidth(300)
        box.setMaximumWidth(420)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(24, 15, 24, 15)
        bl.setSpacing(5)
        t = QLabel("正在按参数生成…")
        t.setObjectName("mapLoadingTitle")
        t.setAlignment(Qt.AlignCenter)
        sub = QLabel("距离 / 形状 / 配速改动后会自动重画")
        sub.setObjectName("mapLoadingSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        bl.addWidget(t)
        bl.addWidget(sub)
        self.runMapMsgTitle = t
        self.runMapMsgSub = sub
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(box)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return pane


    _RUN_MAP_MSG = {
        "pending": ("正在按参数生成…", "距离 / 形状 / 配速改动后会自动重画"),
        "no-campus": ("还没有校区坐标",
                      "登录后自动获取，或在跑步页点「地图选点」"),
        "login": ("登录后就能预览", "计分跑要按本校打卡点生成，请先登录"),
        "error": ("这条没法预览", "换个模式或参数再试"),
        "no-track": ("没有取到这条的路线", "换个模式或参数再试"),
    }

    def _run_map_page(self, loading):
        st = getattr(self, "runMapStack", None)
        if st is None:
            return
        try:
            _was = st.currentWidget()
            st.setCurrentWidget(self.runMapLoading if loading else self.runMap)
            if not loading and _was is not self.runMap:



                v = getattr(self, "runMap", None)
                if v is not None:
                    v.page().runJavaScript(
                        "setTimeout(function(){try{map.invalidateSize();}catch(e){}},60);")
        except Exception:
            pass

    def _run_map_msg(self, title, sub=""):
        try:
            if hasattr(self, "runMapMsgTitle"):
                self.runMapMsgTitle.setText(title or "无法预览")
            if hasattr(self, "runMapMsgSub"):
                self.runMapMsgSub.setText(sub or "")
        except Exception:
            pass
        self._run_map_page(True)

    def _run_map_apply(self, js):
        if not js:
            return
        if "RP.setRoute(" in js:
            self._run_map_page(False)
            return
        m = re.search(r'RP\.setState\("([a-z-]+)"(?:,\s*("(?:[^"\\]|\\.)*"))?\)',
                      js)
        if not m:
            return
        kind = m.group(1)
        if kind == "idle":
            self._run_map_page(False)
            return
        try:
            msg = json.loads(m.group(2)) if m.group(2) else ""
        except Exception:
            msg = ""
        title, sub = self._RUN_MAP_MSG.get(kind, ("无法预览", ""))
        self._run_map_msg(title, msg or sub)

    def _on_run_map_loaded(self, ok):
        self._run_map_ready = bool(ok)
        if ok:

            self._sync_web_theme()

            QTimer.singleShot(150, self._refresh_run_map)
        else:
            _trace("右栏路线地图加载失败")

    def _refresh_run_map(self, *_a):
        view = getattr(self, "runMap", None)
        if view is None or not getattr(self, "_run_map_ready", False):
            return
        try:
            js = []
            try:
                cs = gui.campus_state() or {}
                lat, lon = cs.get("lat"), cs.get("lon")
                if lat is not None and lon is not None:
                    js.append("RP.setCampus(%s,%s,%s);" % (
                        json.dumps(float(lat)), json.dumps(float(lon)),
                        json.dumps(str(cs.get("campus") or ""))))
            except Exception:
                pass
            path = ""
            try:
                path = self.routeBox.currentData() or ""
            except Exception:
                path = ""
            if path:
                d = gui.route_load(path) or {}
                if d.get("ok") and len(d.get("points") or []) >= 2:
                    payload = {"points": d.get("points") or [],
                               "closed": bool(d.get("closed")),
                               "name": d.get("name") or "",
                               "km": self._route_km()}
                    js.append("RP.setRoute(%s);" % json.dumps(payload, ensure_ascii=False))
                    self.mapTag.setText("手画路线")




                    k = self._drawn_detail_key(path)
                    det = (getattr(self, "_drawn_detail_cache", None) or {}).get(k)
                    if det:
                        js.append("RP.setDetail(%s);"
                                  % json.dumps(det, ensure_ascii=False))
                    elif k is not None:


                        js.append('RP.setDetail({"ok":true,"loading":true});')
                    else:
                        js.append("RP.setDetail(null);")
                    if k is not None and k not in (self._drawn_detail_cache or {}):
                        self._start_drawn_detail(path, k)
                else:
                    js.append(self._preview_js())
                    self.mapTag.setText("参数生成")
            else:

                js.append(self._preview_js())
                self.mapTag.setText("参数生成")
                self._schedule_preview()

            try:
                js.append("RP.setSnap(%s,%s);" % (
                    "true" if path else "false",
                    "true" if self.snapChk.isChecked() else "false"))
            except Exception:
                pass
            if js:
                _all = "".join(js)
                view.page().runJavaScript(_all)
                self._run_map_apply(_all)
        except Exception as e:
            _trace("刷新右栏地图失败：%r" % (e,))






    def _schedule_preview(self, delay=700):
        t = getattr(self, "_preview_timer", None)
        if t is None:
            return
        t.start(int(delay))

    def _preview_key(self):
        try:
            cs = gui.campus_state() or {}


            pace = (self._pace_text() or "").strip() or "5:40"


            ele = None
            try:
                if self.eleBox.value() >= 0:
                    ele = round(float(self.eleBox.value()), 1)
            except Exception:
                ele = None
            return (str(self.modeBox.currentData() or "score"),
                    round(float(self.distBox.value()), 2),
                    str(self.shapeBox.currentData() or "ellipse"),
                    pace, cs.get("lat"), cs.get("lon"), ele)
        except Exception:
            return None

    def _preview_js(self):
        k = self._preview_key()
        cached = (getattr(self, "_preview_cache", None) or {}).get(k) if k else None
        if cached:


            det = (cached or {}).get("detail")
            return ("RP.setRoute(%s);" % json.dumps(cached, ensure_ascii=False)
                    + "RP.setDetail(%s);"
                    % (json.dumps(det, ensure_ascii=False) if det else "null"))
        if k is None or k[4] is None or k[5] is None:
            return 'RP.setState("no-campus","");'
        if k[0] == "score" and not getattr(self, "_logged", False):
            return 'RP.setState("login","");'
        err = getattr(self, "_preview_err", None)
        if err and err[0] == k:
            return "RP.setState(\"error\",%s);" % json.dumps(err[1], ensure_ascii=False)
        return 'RP.setState("pending","");'

    def _push_preview(self, js):
        view = getattr(self, "runMap", None)
        if view is None or not getattr(self, "_run_map_ready", False):
            return
        try:
            view.page().runJavaScript(js)
        except Exception:
            return

        self._run_map_apply(js)

    def _start_preview(self):
        view = getattr(self, "runMap", None)
        if view is None or not getattr(self, "_run_map_ready", False):
            return
        if getattr(self, "_busy", 0) > 0:
            return                           
        try:
            _path = str(self.routeBox.currentData() or "")
        except Exception:
            _path = ""
        if _path:




            k = self._drawn_detail_key(_path)
            det = (getattr(self, "_drawn_detail_cache", None) or {}).get(k)
            if det:
                self._push_preview("RP.setDetail(%s);"
                                   % json.dumps(det, ensure_ascii=False))
            elif k is not None:
                self._start_drawn_detail(_path, k)
            return
        k = self._preview_key()
        if k is None:
            return
        cache = getattr(self, "_preview_cache", None) or {}
        if k in cache:



            self._push_preview(self._preview_js())
            return
        if k[4] is None or k[5] is None:
            self._push_preview('RP.setState("no-campus","");')
            return
        if k[0] == "score" and not getattr(self, "_logged", False):
            self._push_preview('RP.setState("login","");')
            return
        if self._preview_inflight == k:
            return


        if time.time() < float((getattr(self, "_preview_cooldown", None) or {}).get(k, 0)):
            self._push_preview(self._preview_js())    
            return
        opts = {"mode": k[0], "dist": k[1], "shape": k[2], "pace": k[3],
                "lat": k[4], "lon": k[5], "ele": k[6], "min_m": 0.0}
        try:
            opts["min_m"] = float((getattr(self, "_policy", None) or {})
                                  .get("min_distance") or 0)
        except Exception:
            pass
        self._preview_inflight = k
        self._push_preview('RP.setState("pending","");')



        QTimer.singleShot(12000, lambda: self._preview_timeout(k))
        self._bg(lambda: self._gen_preview(opts),
                 lambda r: self._preview_done(k, r),
                 lambda m: self._preview_fail(k, m))

    def _preview_timeout(self, k):
        if self._preview_inflight != k:
            return
        self._preview_fail(
            k, "生成超时：打卡点没取到或网络太慢，可先点「预取打卡点」，或改用自由跑")

    @staticmethod
    def _gen_preview(opts):
        outdir = os.path.join(paths.data_dir(), "generator", "preview")
        c = swcli.Client()
        res = swmode.prepare(
            c, opts["mode"], float(opts["dist"]),
            campus_lat=float(opts["lat"]), campus_lon=float(opts["lon"]),
            unid=int((getattr(c, "session", None) or {}).get("unid", 0) or 0),
            pace=opts["pace"], shape=opts["shape"], outdir=outdir,
            ele_base=opts["ele"], min_deliver_m=(opts["min_m"] or None),
            verbose=False)
        path = res.get("track")
        if not path or not os.path.exists(path):
            raise RuntimeError("生成器没有产出轨迹")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        pts = [[float(p["lat"]), float(p["lon"])] for p in (d.get("points") or [])]
        if len(pts) < 2:
            raise RuntimeError("轨迹点不足")
        if len(pts) > 900:                    
            step = len(pts) // 700 + 1
            pts = pts[::step] + [pts[-1]]
        km = float((d.get("metrics") or {}).get("distance_m") or 0) / 1000.0

        try:
            files = sorted((os.path.join(outdir, f) for f in os.listdir(outdir)),
                           key=os.path.getmtime, reverse=True)
            for old in files[3:]:
                os.remove(old)
        except Exception:
            pass



        detail = None
        try:
            detail = MainWindow._preview_detail(d, pts, km)
        except Exception as _e:
            _trace("预览详情计算失败：%r" % (_e,))
        return {"points": pts, "km": km, "mode": opts["mode"], "detail": detail}

    @staticmethod
    def _gen_drawn_preview(opts):
        outdir = os.path.join(paths.data_dir(), "generator", "preview")
        os.makedirs(outdir, exist_ok=True)
        c = swcli.Client()
        kw = dict(
            route_path=opts["route"],
            campus_lat=opts.get("lat"), campus_lon=opts.get("lon"),
            unid=int((getattr(c, "session", None) or {}).get("unid", 0) or 0),
            pace=opts.get("pace") or "5:40", outdir=outdir,
            snap=bool(opts.get("snap", True)),
            ele_base=opts.get("ele"),
            min_deliver_m=(opts.get("min_m") or None),
            verbose=False)
        try:
            res = swmode.prep_drawn(c, opts["mode"], **kw)
        except Exception:
            if opts["mode"] != "score":
                raise



            kw["snap"] = False
            res = swmode.prep_drawn(c, "free", **kw)
        path = res.get("track")
        if not path or not os.path.exists(path):
            raise RuntimeError("生成器没有产出轨迹")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        pts = [[float(p["lat"]), float(p["lon"])] for p in (d.get("points") or [])]
        km = float((d.get("metrics") or {}).get("distance_m") or 0) / 1000.0
        return {"detail": MainWindow._preview_detail(d, pts, km), "km": km}

    def _drawn_detail_key(self, path):
        try:
            k = (str(path), round(os.path.getmtime(path), 3),
                 str(self.modeBox.currentData() or "score"),
                 (self._pace_text() or "5:40").strip(),
                 bool(self.snapChk.isChecked()))
            ele = float(self.eleBox.value()) if self.eleBox.value() >= 0 else None
            return k + (ele,)
        except Exception:
            return None

    def _start_drawn_detail(self, path, k):
        if k is None:
            return
        cache = getattr(self, "_drawn_detail_cache", None)
        if cache is None:
            self._drawn_detail_cache = cache = {}
        if k in cache or k in getattr(self, "_drawn_inflight", set()):
            return
        inflight = self._drawn_inflight
        inflight.add(k)
        opts = {"route": str(path),
                "mode": str(self.modeBox.currentData() or "score"),
                "pace": (self._pace_text() or "5:40").strip(),
                "snap": bool(self.snapChk.isChecked()),
                "ele": None, "min_m": 0.0, "lat": None, "lon": None}
        try:
            if self.eleBox.value() >= 0:
                opts["ele"] = float(self.eleBox.value())
        except Exception:
            pass
        try:
            cs = gui.campus_state() or {}
            opts["lat"], opts["lon"] = cs.get("lat"), cs.get("lon")
        except Exception:
            pass
        try:
            opts["min_m"] = float((getattr(self, "_policy", None) or {})
                                  .get("min_distance") or 0)
        except Exception:
            pass

        def done(r):
            inflight.discard(k)
            self._cache_drawn_detail(k, (r or {}).get("detail"))

        def err(m):
            inflight.discard(k)
            self._cache_drawn_detail(k, None)
            _trace("手画路线详情生成失败：%s" % str(m)[:120])

        self._bg(lambda: self._gen_drawn_preview(opts), done, err)

    def _cache_drawn_detail(self, k, detail):
        self._drawn_inflight.discard(k)
        cache = dict(getattr(self, "_drawn_detail_cache", None) or {})
        cache[k] = detail
        while len(cache) > 6:
            cache.pop(next(iter(cache)), None)
        self._drawn_detail_cache = cache

        try:
            if (self.routeBox.currentData() or "") != (k[0] if k else ""):
                return
        except Exception:
            return
        self._push_preview("RP.setDetail(%s);"
                           % (json.dumps(detail, ensure_ascii=False)
                              if detail else "null"))

    @staticmethod
    def _preview_detail(track, pts_drawn, km_hint=0.0):
        import swsubmit, swobs
        points, total_dis, total_time, total_steps, start_ms = \
            swsubmit.prep_points(track)
        if len(points) < 2 or total_time <= 0:
            return None
        laps_raw = swobs.build_laps(points, start_ms)

        def _bucket(key, fn, bucket=10):
            acc = {}
            for p in points:
                b = int(float(p.get("t_rel", 0))) // bucket * bucket
                v = fn(p)
                if v is None:
                    continue
                acc.setdefault(b, []).append(v)
            return [[b, round(sum(v) / len(v), 2)]
                    for b, v in sorted(acc.items())]

        series = {
            "pace": _bucket("pace", lambda p: (1000.0 / (float(p.get("speed") or 0) * 60.0))
                            if float(p.get("speed") or 0) > 0 else None),
            "cad": _bucket("cad", lambda p: float(p.get("cadence") or 0) or None),
            "str": _bucket("str", lambda p: float(p.get("stride_cm") or 0) or None),
            "ele": _bucket("ele", lambda p: float(p.get("ele") or 0)),
        }

        win = series["pace"]
        laps = []
        for L in laps_raw:
            try:
                cum = int(L.get("cumulativeDuration") or 0)
                dur = int(L.get("duration") or 0)
                seg = [v for (t, v) in win if cum - dur <= t < cum and v > 0]
                laps.append({
                    "i": int(L.get("lapIndex") or 0),
                    "km": round(float(L.get("distance") or 0) / 1000.0, 2),
                    "dur_s": dur, "cum_s": cum,
                    "pace_s": int(round(float(L.get("avgPace") or 0) * 60)),
                    "slow_s": int(round(max(seg) * 60)) if seg else 0,
                    "fast_s": int(round(min(seg) * 60)) if seg else 0,
                    "cad": int(round(float(L.get("avgCadence") or 0))),
                    "str_cm": round(float(L.get("avgStride") or 0), 1),
                    "gain": round(float(L.get("elevationGain") or 0), 1),
                })
            except (TypeError, ValueError):
                continue

        w = float(DEFAULT_WEIGHT_KG)
        kcal = int(swsubmit.official_kcal(w, total_time, total_dis))
        power = int(swsubmit.avg_power(w, total_dis, total_time))
        ascent = 0
        try:
            ascent = int(round(float((track.get("metrics") or {}).get("total_ascent_m") or 0)))
        except (TypeError, ValueError):
            pass
        cad = int(round(total_steps / total_time * 60.0)) if total_time else 0
        stride = round(total_dis / total_steps * 100.0, 1) if total_steps else 0.0
        pace_s = int(round(total_time / (total_dis / 1000.0))) if total_dis > 0 else 0
        return {
            "ok": True, "preview": True, "name": "预览", "coord": "wgs",
            "uid": "", "has_obs": True, "msg": "",
            "sum": {"rrid": 0, "dist_m": round(total_dis, 1), "dur_s": int(total_time),
                    "pace_s": pace_s, "kcal": kcal, "steps": int(total_steps),
                    "cadence": cad, "stride_cm": stride, "ascent": ascent,
                    "power": power, "start_ms": int(start_ms),
                    "sport_type": 0, "complete": True},
            "laps": laps, "series": series, "track": pts_drawn,
        }

    def _preview_done(self, k, r):
        if self._preview_inflight == k:
            self._preview_inflight = None
        cache = dict(getattr(self, "_preview_cache", None) or {})


        cache[k] = {"points": r["points"], "closed": True, "km": r["km"],
                    "mode": r["mode"], "name": "按参数生成", "kind": "auto",
                    "detail": r.get("detail")}
        while len(cache) > 6:
            cache.pop(next(iter(cache)), None)
        self._preview_cache = cache
        try:
            if self.routeBox.currentData():



                self._refresh_run_map()
                return
        except Exception:
            pass
        if self._preview_key() != k:
            return                            
        self._push_preview("RP.setRoute(%s);" % json.dumps(cache[k], ensure_ascii=False))

        det = (cache[k] or {}).get("detail")
        self._push_preview("RP.setDetail(%s);"
                           % (json.dumps(det, ensure_ascii=False) if det else "null"))

    def _preview_fail(self, k, msg):
        if self._preview_inflight == k:
            self._preview_inflight = None
        short = (msg or "").strip().replace("\n", " ")
        cool = dict(getattr(self, "_preview_cooldown", None) or {})
        if short.startswith("生成超时"):


            cool[k] = time.time() + 30
        elif "打卡点" in short or "限流" in short or "未能获取" in short:
            short = "拿不到打卡点：先在跑步页点「预取打卡点」，或把模式改成自由跑"
            cool[k] = time.time() + 120
        else:
            if len(short) > 60:
                short = short[:60] + "…"
            cool[k] = time.time() + 30
        self._preview_cooldown = cool
        self._preview_err = (k, short)
        _trace("参数预览生成失败：%s" % (msg or ""))
        try:
            if self.routeBox.currentData():
                self._refresh_run_map()       
                return
        except Exception:
            pass
        if self._preview_key() == k:
            self._push_preview("RP.setState(\"error\",%s);" % json.dumps(short, ensure_ascii=False))


    def _page_records(self):
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)



        rf, rv, _ = self._card("按日对账", right=self._hint("当日条数 / 间隔合规"))
        self.reconBody = QLabel("暂无记录")
        self.reconBody.setObjectName("hint")
        self.reconBody.setWordWrap(True)
        self.reconBody.setTextFormat(Qt.RichText)
        rv.addWidget(self.reconBody)



        rf.setParent(self)
        rf.hide()

        self.recFilter = QComboBox()
        for t, v in (("全部记录", "all"), ("近 7 天", "week"),
                     ("仅计分跑", "score"), ("仅自由跑", "free")):
            self.recFilter.addItem(t, v)
        self.recFilter.currentIndexChanged.connect(lambda _=0: self._render_records())
        self.recRefreshBtn = QPushButton("刷新")
        self.recRefreshBtn.setProperty("kind", "gray")
        self.recRefreshBtn.setProperty("size", "small")
        self.recRefreshBtn.setCursor(Qt.PointingHandCursor)
        self.recRefreshBtn.clicked.connect(self._refresh_all)


        self.recAuditBtn = QPushButton("自检")
        self.recAuditBtn.setProperty("kind", "gray")
        self.recAuditBtn.setProperty("size", "small")
        self.recAuditBtn.setCursor(Qt.PointingHandCursor)
        self.recAuditBtn.setToolTip("逐条查询服务端判定：达标 / 存在异常 / 不达标\n"
                                    "只读操作，不修改任何记录")
        self.recAuditBtn.clicked.connect(lambda: self._audit_records())
        lf, lv, lt = self._card("跑步记录",
                                right=self._row(self.recFilter, self.recAuditBtn,
                                                self.recRefreshBtn))


        self.recSummary = QLabel("")
        self.recSummary.setObjectName("hint")
        self.recSummary.setTextFormat(Qt.RichText)
        lv.addWidget(self.recSummary)
        self.recList = QListWidget()
        self.recList.setObjectName("list")
        self.recList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.recList.setCursor(Qt.PointingHandCursor)
        self.recList.itemClicked.connect(self._on_rec_click)

        self.recList.itemDoubleClicked.connect(
            lambda it: self._show_record_detail(it.data(Qt.UserRole)))
        lv.addWidget(self.recList, 1)


        _split = QHBoxLayout()
        _split.setSpacing(14)
        _split.addWidget(lf, 5)
        _split.addWidget(self._record_detail_card(), 4)
        pv.addLayout(_split, 1)

        closeBtn = QPushButton("关闭")
        closeBtn.setProperty("kind", "gray")
        closeBtn.setProperty("size", "small")
        closeBtn.setCursor(Qt.PointingHandCursor)
        closeBtn.clicked.connect(lambda: self.statCard.hide())
        self.statTitle = QLabel("统计明细")
        self.statTitle.setObjectName("cardTitle")
        self.statCard = QFrame()
        self.statCard.setObjectName("card")
        sc = QVBoxLayout(self.statCard)
        sc.setContentsMargins(16, 12, 16, 16)
        sc.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(self.statTitle)
        head.addStretch(1)
        head.addWidget(closeBtn)
        sc.addLayout(head)
        self.statList = QListWidget()
        self.statList.setObjectName("list")
        self.statList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.statList.setCursor(Qt.PointingHandCursor)
        self.statList.itemClicked.connect(self._on_stat_detail)
        self.statList.setMaximumHeight(230)
        sc.addWidget(self.statList)
        self.statCard.hide()
        pv.addWidget(self.statCard)
        return page


    def _page_logs(self):
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)

        self.logLevel = QComboBox()
        for t, v in (("全部级别", ""), ("信息", "info"), ("警告", "warn"),
                     ("错误", "err")):
            self.logLevel.addItem(t, v)
        self.logLevel.currentIndexChanged.connect(lambda _=0: self._render_logs())
        self.logFilter = QLineEdit()
        self.logFilter.setPlaceholderText("关键字过滤…")
        self.logFilter.setMinimumWidth(150)
        self.logFilter.textChanged.connect(lambda _="": self._render_logs())
        self.logPauseBtn = QPushButton("暂停")
        self.logPauseBtn.setProperty("kind", "gray")
        self.logPauseBtn.setProperty("size", "small")
        self.logPauseBtn.setCheckable(True)
        self.logPauseBtn.setCursor(Qt.PointingHandCursor)
        self.logPauseBtn.setToolTip("暂停后不再自动刷新日志视图")
        self.logPauseBtn.toggled.connect(self._on_log_pause)
        self.logClearBtn = QPushButton("清空视图")
        self.logClearBtn.setProperty("kind", "gray")
        self.logClearBtn.setProperty("size", "small")
        self.logClearBtn.setCursor(Qt.PointingHandCursor)
        self.logClearBtn.clicked.connect(self._clear_log_view)
        self.logBottomBtn = QPushButton("回到底部")
        self.logBottomBtn.setProperty("kind", "gray")
        self.logBottomBtn.setProperty("size", "small")
        self.logBottomBtn.setCursor(Qt.PointingHandCursor)
        self.logBottomBtn.clicked.connect(self._log_to_bottom)
        self.logCount = QLabel("0 行")
        self.logCount.setObjectName("hint")
        right = self._row(self.logCount, self.logLevel, self.logFilter,
                          self.logPauseBtn, self.logClearBtn, self.logBottomBtn)
        lf, lv, _ = self._card("运行日志", right=right)
        self.logText = QTextEdit()
        self.logText.setObjectName("log")
        self.logText.setReadOnly(True)
        self.logText.setPlaceholderText("等待日志…")
        lv.addWidget(self.logText, 1)
        pv.addWidget(lf, 1)
        return page


    def _page_settings(self):
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(14)

        self.setTag = QLabel("—")
        self.setTag.setObjectName("chip")
        cf, cv, _ = self._card("通用设置", right=self.setTag)

        g = QGridLayout()
        g.setHorizontalSpacing(24)
        g.setVerticalSpacing(14)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)

        def _mk(key, text, tip):
            c = QCheckBox(text)
            c.setCursor(Qt.PointingHandCursor)
            c.setToolTip(tip)
            c.toggled.connect(lambda on, k=key: self._on_pref_toggle(k, on))
            return c

        self.pAutostart = _mk("autostart", "开机自启",
                              "登录 Windows 后自动启动本程序（写注册表 Run 项）")
        self.pTray = _mk("close_to_tray", "关闭窗口时缩到托盘",
                         "点 × 不退出、缩到托盘在后台运行；托盘右键可退出")
        self.pStartMin = _mk("start_minimized", "启动时最小化到托盘",
                             "程序启动后不弹窗，只在托盘里；点托盘图标唤出")
        self.pKeepLogin = _mk("keep_login", "退出时保留登录状态",
                              "默认关闭软件会登出所有账号；勾上后下次打开还是登录态")
        self.pSaveLog = _mk("save_log", "日志保存到文件",
                            "在数据目录 logs/ 下按天存一份，方便事后排查")


        self.pPreview = _mk("preview_before_submit", "提交前预演",
                            "打开：提交跑步记录前先生成一遍轨迹，把真实里程 / 配速 / "
                            "打卡点填进确认框（多等几秒）。\n"
                            "关闭：跳过预演，直接按参数确认后发送。")

        self.pAllowFrozen = _mk("allow_frozen_submit", "冻结期允许提交",
                                "账号被学校冻结时（策略里 freezeRunTime > 0），"
                                "真实 App 的「开始跑步」按钮是禁用的，冻结期内"
                                "也不会有任何提交。默认跟着拦，勾上则仍然提交。")


        self.pAudit = _mk("audit_before_submit", "提交前自检",
                          "发包前用真机标定的硬指标自查一遍（速度峰值、采样间隔、"
                          "里程/步数守恒、步幅包络、10 秒窗守恒）。"
                          "不过就拦下，确认要发可以临时勾掉这里或加 --force。")


        self.pAutoSlide = _mk("auto_slide_captcha", "登录自动过滑块",
                              "打开：登录时自动识别缺口并完成 GT4 滑块验证。\n"
                              "关闭：需要滑块时弹出图片，由你拖动滑杆把拼图对准缺口"
                              "（底图里有假缺口、自动识别不准时用这个）。")


        self.pAutoAudit = _mk("auto_audit_records", "登录账号自检记录",
                              "打开：每次登录成功后自动把已拉取的全部记录送服务端"
                              "自检一遍（达标 / 存在异常 / 不达标）。\n"
                              "关闭：只在记录页点「自检」时查（记录多时省时间）。")

        rows = ((self.pAutostart, self.pTray),
                (self.pKeepLogin, self.pStartMin),
                (self.pSaveLog, self.pPreview),
                (self.pAllowFrozen, self.pAudit),
                (self.pAutoSlide, self.pAutoAudit))
        for _r, (_a, _b) in enumerate(rows):
            g.addWidget(_a, _r, 0)
            if _b is not None:
                g.addWidget(_b, _r, 1)
        cv.addLayout(g)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("kvSep")
        cv.addWidget(sep)



        _dr = QHBoxLayout()
        _dr.setSpacing(10)
        _dname = QLabel("数据目录")
        _dname.setObjectName("infoKey")
        _dname.setFixedWidth(56)
        _dr.addWidget(_dname)
        self.dataDirLab = QLabel("—")
        self.dataDirLab.setObjectName("hint")
        self.dataDirLab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.dataDirLab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.dataDirLab.setMinimumWidth(140)
        _dr.addWidget(self.dataDirLab, 1)
        self.dataDirChg = QPushButton("更改数据目录")
        self.dataDirChg.setProperty("kind", "gray")
        self.dataDirChg.setProperty("size", "small")
        self.dataDirChg.setMinimumWidth(112)
        self.dataDirChg.setCursor(Qt.PointingHandCursor)
        self.dataDirChg.setToolTip("把配置 / 日志 / 路线整体换到另一个目录（比如 D 盘或 U 盘）")
        self.dataDirChg.clicked.connect(self._on_change_data_dir)
        _dr.addWidget(self.dataDirChg)
        self.dataDirRst = QPushButton("还原默认")
        self.dataDirRst.setProperty("kind", "gray")
        self.dataDirRst.setProperty("size", "small")
        self.dataDirRst.setMinimumWidth(94)
        self.dataDirRst.setCursor(Qt.PointingHandCursor)
        self.dataDirRst.setToolTip("改回 <程序目录>/data")
        self.dataDirRst.clicked.connect(self._on_reset_data_dir)
        _dr.addWidget(self.dataDirRst)
        cv.addLayout(_dr)

        self.setNote = QLabel("")
        self.setNote.setObjectName("hint")
        self.setNote.setWordWrap(True)
        cv.addWidget(self.setNote)

        _open_data = QPushButton("打开数据目录")
        _open_data.setProperty("kind", "gray")
        _open_data.setProperty("size", "small")
        _open_data.setMinimumWidth(112)
        _open_data.setCursor(Qt.PointingHandCursor)
        _open_data.clicked.connect(lambda: self._open_dir(""))
        _open_log = QPushButton("打开日志目录")
        _open_log.setProperty("kind", "gray")
        _open_log.setProperty("size", "small")
        _open_log.setMinimumWidth(112)
        _open_log.setCursor(Qt.PointingHandCursor)
        _open_log.clicked.connect(lambda: self._open_dir("logs"))
        _imp = QPushButton("导入旧版数据")
        _imp.setProperty("kind", "gray")
        _imp.setProperty("size", "small")
        _imp.setMinimumWidth(126)
        _imp.setCursor(Qt.PointingHandCursor)
        _imp.setToolTip("换过目录升级（旧版数据没跟过来）时，从这里把旧配置导进来")
        _imp.clicked.connect(self._on_import_old_data)
        _reset = QPushButton("恢复默认设置")
        _reset.setProperty("kind", "gray")
        _reset.setProperty("size", "small")
        _reset.setMinimumWidth(120)
        _reset.setCursor(Qt.PointingHandCursor)
        _reset.clicked.connect(self._on_prefs_reset)

        _disc = QPushButton("免责声明")
        _disc.setProperty("kind", "gray")
        _disc.setProperty("size", "small")
        _disc.setMinimumWidth(112)
        _disc.setCursor(Qt.PointingHandCursor)
        _disc.setToolTip("查看使用协议与免责声明（条款版本 %s）" % DISCLAIMER_VERSION)
        _disc.clicked.connect(lambda: show_disclaimer(self))
        _brow2 = QHBoxLayout()
        _brow2.setSpacing(10)
        for _b in (_open_data, _open_log, _imp, _reset, _disc):
            _brow2.addWidget(_b)
        _brow2.addStretch(1)
        cv.addLayout(_brow2)
        pv.addWidget(cf)


        self.devTag = QLabel("—")
        self.devTag.setObjectName("chip")
        df, dv_, _ = self._card("设备", right=self.devTag)
        self.devName = QLabel("—")
        self.devName.setObjectName("kvTitle")
        self.devSub = QLabel("—")
        self.devSub.setObjectName("kvSub")
        self.devSub.setWordWrap(True)
        dv_.addWidget(self.devName)
        dv_.addWidget(self.devSub)

        _devlib = QPushButton("设备库 / 换设备")
        _devlib.setProperty("kind", "gray")
        _devlib.setProperty("size", "small")
        _devlib.setMinimumWidth(164)
        _devlib.setCursor(Qt.PointingHandCursor)
        _devlib.setToolTip("看全部机型、给账号换设备、指定新账号优先用哪台")
        _devlib.clicked.connect(self._on_device_library)
        _devnew = QPushButton("自定义设备")
        _devnew.setProperty("kind", "gray")
        _devnew.setProperty("size", "small")
        _devnew.setMinimumWidth(116)
        _devnew.setCursor(Qt.PointingHandCursor)
        _devnew.setToolTip("池子里没有你的机型时，手填品牌 / 型号代码 / 系统版本新建一台")
        _devnew.clicked.connect(lambda: self._on_device_new(None))
        _devrow = QHBoxLayout()
        _devrow.setSpacing(10)
        _devrow.addWidget(_devlib)
        _devrow.addWidget(_devnew)
        _devrow.addStretch(1)
        dv_.addLayout(_devrow)
        dv_.addWidget(self._hint(
            "每台设备有独立的 device_id；首次登录会弹窗让你挑一台并长期固定，"
            "以后要改就点上面的按钮（同一账号换设备等于换机登录，服务端会封登录 "
            "1 小时，所以换之前本程序会先替你登出旧设备）。"))
        pv.addWidget(df)


        af, av, _ = self._card("关于")
        self.aboutLab = QLabel("—")
        self.aboutLab.setObjectName("hint")
        self.aboutLab.setWordWrap(True)
        self.aboutLab.setTextFormat(Qt.RichText)
        av.addWidget(self.aboutLab)
        pv.addWidget(af)
        pv.addStretch(1)
        return page

    def _load_settings(self):
        if not hasattr(self, "pAutostart"):
            return
        prefs = dict(getattr(self, "_prefs", None) or _load_prefs())
        self._prefs = prefs

        real_auto = _autostart_state()
        prefs["autostart"] = real_auto
        for w, k in ((self.pAutostart, "autostart"), (self.pTray, "close_to_tray"),
                     (self.pStartMin, "start_minimized"),
                     (self.pKeepLogin, "keep_login"),
                     (self.pSaveLog, "save_log"),
                     (self.pPreview, "preview_before_submit"),
                     (self.pAllowFrozen, "allow_frozen_submit"),
                     (self.pAudit, "audit_before_submit"),
                     (self.pAutoSlide, "auto_slide_captcha"),
                     (self.pAutoAudit, "auto_audit_records")):
            w.blockSignals(True)
            w.setChecked(bool(prefs.get(k)))
            w.blockSignals(False)


        has_tray = getattr(self, "_tray", None) is not None
        for w in (self.pTray, self.pStartMin):
            w.setEnabled(has_tray)
            if not has_tray:
                w.setToolTip("这台机器没有可用的系统托盘，缩到托盘的功能不可用")
        self.setTag.setText("%d 项已开启" % sum(
            1 for k in ("autostart", "close_to_tray", "start_minimized",
                        "keep_login", "save_log", "preview_before_submit",
                        "allow_frozen_submit", "audit_before_submit",
                        "auto_slide_captcha", "auto_audit_records")
            if prefs.get(k)))
        self.setTag.setObjectName("chipOk")
        self._repolish(self.setTag)


        try:
            _dd = paths.data_dir()
            self.dataDirLab.setText(_elide_mid(_dd, 52))
            self.dataDirLab.setToolTip(
                "%s\n\n%s" % (_dd,
                              "默认位置（程序目录下的 data）"
                              if not paths.is_custom()
                              else "已改到自定义目录；想搬回去点“还原默认”"))
            self.dataDirRst.setEnabled(bool(paths.is_custom()))
        except Exception:
            pass

        self._refresh_device_card()

        self.setNote.setText(
            "“关闭窗口时缩到托盘”打开后，右上角 × 只是最小化到托盘（后台照常刷新），"
            "要真正退出请右键托盘图标选“退出”；“退出时保留登录状态”关掉时，"
            "关闭程序会登出所有账号（这是默认的保守设置）。")
        try:
            _frozen = bool(getattr(sys, "frozen", False))
            self.aboutLab.setText(
                "版本 <b>%s</b>　·　运行方式 %s　·　数据目录<br/>"
                "<span style='font-size:11px'>%s</span>"
                % (_version_tag(), "打包版" if _frozen else "源码运行",
                   paths.data_dir()))
        except Exception:
            self.aboutLab.setText("版本 %s" % _version_tag())

    def _on_pref_toggle(self, key, on):
        prefs = dict(getattr(self, "_prefs", None) or _load_prefs())

        if key == "autostart":
            ok, msg = _apply_autostart(bool(on))
            if not ok:
                self._toast("开机自启设置失败：%s" % msg, "err", 6000)
                w = getattr(self, "pAutostart", None)
                if w is not None:
                    w.blockSignals(True)
                    w.setChecked(not bool(on))
                    w.blockSignals(False)
                return
        if key == "start_minimized" and on and not prefs.get("close_to_tray"):

            prefs["close_to_tray"] = True
            if hasattr(self, "pTray"):
                self.pTray.blockSignals(True)
                self.pTray.setChecked(True)
                self.pTray.blockSignals(False)
        prefs[key] = bool(on)
        self._prefs = prefs
        if not _save_prefs(prefs):
            self._toast("设置没写进磁盘（qt_prefs.json 不可写）", "err", 6000)
            return
        self._load_settings()
        _trace("偏好设置变更：%s=%s" % (key, on))

        if key == "allow_frozen_submit":
            try:
                if getattr(self, "_policy", None):
                    self._apply_policy(self._policy)
            except Exception as _e:
                _trace("冻结徽章重绘失败：%r" % (_e,))

    def _on_prefs_reset(self):
        r = QMessageBox.question(
            self, "恢复默认设置",
            "把所有开关恢复成默认（开机自启会被关掉）？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        _apply_autostart(False)
        _d = dict(DEFAULT_PREFS)

        _d["disclaimer_accepted"] = bool(
            (getattr(self, "_prefs", None) or {}).get("disclaimer_accepted", False))
        _save_prefs(_d)
        self._prefs = dict(_d)
        self._load_settings()
        self._toast("已恢复默认设置")


    def _on_change_data_dir(self):
        cur = paths.data_dir()
        p = QFileDialog.getExistingDirectory(
            self, "选择数据目录（配置 / 日志 / 路线都会放这里）", cur)
        if not p:
            return
        p = os.path.abspath(p)
        if p == os.path.abspath(cur):
            self._toast("跟当前目录是同一个，没改")
            return
        r = QMessageBox.question(
            self, "更改数据目录",
            "把数据目录改到：\n%s\n\n"
            "现有文件会复制过去。原目录不会被删除，目标目录里已有的同名文件也不会被覆盖，"
            "所以改完可以先核对，确认没问题再自己删旧目录。\n\n"
            "改完需要重启程序才生效。" % p,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r != QMessageBox.Yes:
            return
        n = skip = failed = 0
        try:
            n, skip, failed = paths.copy_data(cur, p)
        except Exception as e:
            _trace("复制数据目录失败：%r" % (e,))
            failed = -1
        if failed:
            detail = "（%d 项没复制成功）" % failed if failed > 0 else ""
            self._toast("复制到新目录失败%s，已取消切换；原目录和数据都没动"
                        % detail, "err", 10000)
            return
        ok, msg = paths.set_data_dir(p)
        if not ok:
            self._toast("更改失败：%s" % msg, "err", 8000)
            return
        self._load_settings()
        self._toast("数据目录已改为 %s（复制 %d 项%s）"
                    % (p, n, "，跳过 %d 项已存在" % skip if skip else ""), "ok", 9000)
        self._ask_restart()

    def _on_reset_data_dir(self):
        cur = paths.data_dir()
        dft = paths.default_data_dir()
        if os.path.abspath(cur) == os.path.abspath(dft):
            self._toast("已经是默认目录了")
            return
        r = QMessageBox.question(
            self, "还原默认数据目录",
            "改回默认位置：\n%s\n\n"
            "现在目录（%s）里的文件会复制回去，原目录不删。\n\n"
            "改完需要重启程序才生效。" % (dft, cur),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r != QMessageBox.Yes:
            return
        n = failed = 0
        try:
            n, _s, failed = paths.copy_data(cur, dft)
        except Exception as e:
            _trace("还原数据目录时复制失败：%r" % (e,))
            failed = -1
        if failed:
            detail = "（%d 项没复制成功）" % failed if failed > 0 else ""
            self._toast("复制回默认目录失败%s，已取消还原；原目录和数据都没动"
                        % detail, "err", 10000)
            return
        ok, msg = paths.reset_data_dir()
        if not ok:
            self._toast("还原失败：%s" % msg, "err", 8000)
            return
        self._load_settings()
        self._toast("已还原默认目录（复制 %d 项）" % n, "ok", 8000)
        self._ask_restart()


    def _dev_alias_of(self, username=""):
        try:
            u = str(username or self._cur_user() or "")
            binds = swcli.load_binds()
            alias = (binds.get(u) or {}).get("alias") if u else ""
            return alias or swcli.get_active_name() or ""
        except Exception:
            return ""

    def _refresh_device_card(self):
        if not hasattr(self, "devName"):
            return
        try:
            u = self._cur_user()
            alias = self._dev_alias_of(u)
            d = swcli.load_devices().get(alias) or {}
            if not d:

                try:
                    n = len(swcli.load_devices())
                except Exception:
                    n = 0
                if n:
                    self.devName.setText("还没有账号绑定设备")
                    self.devSub.setText(
                        "设备库里有 %d 台机型。新账号登录时会弹窗让你挑一台并固定，"
                        "也可以点下面按钮先看看。" % n)
                    self.devTag.setText("未绑定")
                else:
                    self.devName.setText("还没有设备档案")
                    self.devSub.setText("点「自定义设备」新建一台，"
                                        "或在账号页登录时从池子里挑。")
                    self.devTag.setText("无设备")
                self.devTag.setObjectName("chip")
                self._repolish(self.devTag)
                return
            plat = "iOS" if (d.get("platform") or "") == "ios" else "Android"
            src = _dev_src(d)
            self.devName.setText(_DEV_DOT.join(
                [_dev_title(alias, d),
                 "%s %s" % (plat, d.get("os_version") or "-")]))
            _did = str(d.get("device_id") or "")
            _did_s = ("设备 ID 尾号 %s" % _did[-8:]) if _did else "设备 ID 未生成"
            if u:
                self.devSub.setText(_DEV_DOT.join(
                    ["账号 %s 固定用这台" % self._mask_phone(u), src, _did_s]))
            else:
                self.devSub.setText(_DEV_DOT.join(["尚未登录", src, _did_s]))
            self.devTag.setText("已固定" if u else "待分配")
            self.devTag.setObjectName("chipOk" if u else "chip")
            self._repolish(self.devTag)
        except Exception as e:
            self.devName.setText("设备信息读取失败")
            self.devSub.setText(str(e)[:100])

    def _on_device_library(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("设备库")
        dlg.resize(860, 600)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        se = QLineEdit()
        se.setPlaceholderText("搜索：品牌 / 型号 / 别名（如 Xiaomi、vivo、荣耀）")
        pf = QComboBox()
        pf.setMinimumWidth(178)          

        free = QCheckBox("只看没分配的")
        top.addWidget(se, 1)
        top.addWidget(pf)
        top.addWidget(free)
        lay.addLayout(top)

        lst = QListWidget()
        lst.setObjectName("list")     
        lst.setSelectionMode(QAbstractItemView.SingleSelection)
        lay.addWidget(lst, 1)

        foot = QLabel("—")
        foot.setObjectName("hint")
        lay.addWidget(foot)

        pick = QHBoxLayout()
        pick.setSpacing(8)
        pick.addWidget(self._fld("应用于"))
        tgt = QComboBox()
        tgt.setMinimumWidth(280)
        binds0 = swcli.load_binds()
        accts = []
        try:
            accts = [str(a.get("u")) for a in self._load_accts() if a.get("u")]
        except Exception:
            accts = []
        for a in accts:
            used = (binds0.get(a) or {}).get("alias") or ""
            tgt.addItem("账号 %s%s" % (self._mask_phone(a),
                                        ("　当前 %s" % used) if used else "　（新账号）"), a)
        tgt.addItem("下一次新账号（预选一台）", "__prefer__")
        cur_u = self._cur_user()
        if cur_u in accts:
            tgt.setCurrentIndex(accts.index(cur_u))
        pick.addWidget(tgt, 1)
        lay.addLayout(pick)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        b_new = QPushButton("新建自定义设备")
        b_apply = QPushButton("应用")
        b_del = QPushButton("删除")
        b_close = QPushButton("关闭")
        for _b in (b_new, b_apply, b_del, b_close):
            _b.setProperty("size", "small")
            _b.setCursor(Qt.PointingHandCursor)
        for _b in (b_new, b_del, b_close):
            _b.setProperty("kind", "gray")
        b_del.setToolTip("只能删本程序新建的自定义设备；池子模板和在用设备不能删")
        btns.addWidget(b_new)
        btns.addStretch(1)
        for _b in (b_apply, b_del, b_close):
            btns.addWidget(_b)
        lay.addLayout(btns)

        def _fill():
            q = (se.text() or "").strip().lower()
            devs = swcli.load_devices()
            _fill_brand_filter(pf, devs)          
            want = pf.currentData() or ""
            usage = swcli.device_usage()
            cur_alias = self._dev_alias_of()
            lst.clear()
            shown = 0
            for alias, d in devs.items():
                if not isinstance(d, dict):
                    continue
                plat = d.get("platform") or "android"
                if want and (_brand_key(alias, d) or "__none__") != want:
                    continue
                if free.isChecked() and alias in usage:
                    continue
                blob = ("%s %s %s %s %s" % (alias, d.get("device_name") or "",
                                           d.get("brand") or "",
                                           d.get("os_version") or "", plat)).lower()
                if q and q not in blob:
                    continue
                tag = _dev_src(d)
                who = usage.get(alias)
                label = _DEV_DOT.join(
                    [_dev_title(alias, d),
                     "%s %s" % ("iOS" if plat == "ios" else "Android",
                                d.get("os_version") or "-"),
                     tag, _dev_state(who, self._mask_phone)])
                if alias == cur_alias:
                    label = "★ " + label
                it = QListWidgetItem(label)
                it.setData(Qt.UserRole, alias)
                if who and who != cur_u:          
                    it.setForeground(QColor("#94A3B8"))
                lst.addItem(it)
                shown += 1
            if shown:
                foot.setText("共 %d 台，当前显示 %d 台" % (len(devs), shown))
            else:

                why = []
                if want:
                    why.append("品牌「%s」" % _brand_label(want))
                if q:
                    why.append("关键词「%s」" % q)
                foot.setText("没有符合条件的设备%s —— 点「全部品牌」或清空搜索再试"
                             % ("（%s）" % "、".join(why) if why else ""))
            foot.setToolTip("设备库文件：%s" % os.path.join(paths.data_dir(), "devices.json"))
            if shown:
                lst.setCurrentRow(0)

        def _sel_alias():
            it = lst.currentItem()
            return (it.data(Qt.UserRole) if it is not None else ""), it

        def _apply():
            alias, it = _sel_alias()
            if not alias:
                self._toast("先在列表里选一台设备")
                return
            d = swcli.load_devices().get(alias) or {}
            t = tgt.currentData()
            if t == "__prefer__":
                swcli.set_preferred_device(alias)
                self._toast("已设定：下一个新账号优先用 %s"
                            % _dev_title(alias, d), "ok", 6000)
                _fill()
                return
            u = str(t or "")
            if not u:
                return
            cur = (swcli.load_binds().get(u) or {}).get("alias")
            if cur == alias:
                self._toast("这个账号本来就是这台，没改动")
                return
            r = QMessageBox.question(
                self, "换设备",
                "把账号 %s 的设备换成：\n\n%s\n\n"
                "换设备等于给账号“换机登录”。程序会先替你调服务端登出旧设备"
                "（如果它正登录着），再清掉本地缓存的 token，下次登录用新设备。\n\n"
                "服务端对频繁换机敏感，确认要换吗？"
                % (self._mask_phone(u), _dev_title(alias, d)),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
            res = swcli.rebind_account_device(u, alias)
            if res.get("ok"):
                self._toast(res.get("msg") or "已换设备", "ok", 7000)
                self._refresh_device_card()
                _fill()


                for _fn in ("_render_acct_rows", "_render_accts"):
                    try:
                        getattr(self, _fn)()
                    except Exception:
                        pass
            else:
                self._toast(res.get("msg") or "换设备失败", "err", 9000)

        def _delete():
            alias, it = _sel_alias()
            if not alias:
                self._toast("先在列表里选一台")
                return
            ok, err = swcli.remove_custom_device(alias)
            if ok:
                self._toast("已删除 %s" % alias, "ok")
                _fill()
                self._refresh_device_card()
            else:
                self._toast(err or "删不了这台", "warn", 7000)

        def _after_new():
            _fill()
            self._refresh_device_card()

        se.textChanged.connect(lambda *_: _fill())
        pf.currentIndexChanged.connect(lambda *_: _fill())
        free.toggled.connect(lambda *_: _fill())
        b_new.clicked.connect(lambda: self._on_device_new(_after_new))
        b_apply.clicked.connect(_apply)
        b_del.clicked.connect(_delete)
        b_close.clicked.connect(dlg.accept)

        _fill()
        dlg.exec()

    def _on_device_new(self, after=None):
        dlg = QDialog(self)
        dlg.setWindowTitle("自定义设备")
        dlg.setMinimumWidth(560)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)
        lay.addWidget(self._hint(
            "池子里没有你的机型时填这里。<b>型号代码</b>填真机的 Build.MODEL"
            "（如 23127PN0CC、V2309A）；营销名可留空，填了能匹配到更准的分辨率。"
            "两者都不带品牌前缀，品牌只用于归类。"
            "<br/><b>iOS 已停用</b>：没有真机抓包背书，实测模拟苹果设备容易被识别，"
            "只能建安卓机型。"))

        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        plat = QComboBox()
        plat.addItem("Android", "android")
        plat.addItem("iOS", "ios")
        plat.setMaximumWidth(200)
        brand = QLineEdit()
        brand.setPlaceholderText("如 Xiaomi / Apple / OPPO / vivo")
        model = QLineEdit()
        model.setPlaceholderText("型号代码，如 23127PN0CC / V2309A")
        mk = QLineEdit()
        mk.setPlaceholderText("可选，如 Xiaomi 14（只用于匹配分辨率）")
        ver = QLineEdit()
        ver.setPlaceholderText("留空按机型目录 / 默认值")
        form.addRow(self._fld("平台"), plat)
        form.addRow(self._fld("品牌"), brand)
        form.addRow(self._fld("型号代码"), model)
        form.addRow(self._fld("营销名"), mk)
        form.addRow(self._fld("系统版本"), ver)
        lay.addLayout(form)

        pv = QLabel("—")
        pv.setObjectName("hint")
        pv.setWordWrap(True)
        pv.setTextFormat(Qt.RichText)
        lay.addWidget(pv)

        found = QLabel("")
        found.setObjectName("hint")
        found.setWordWrap(True)
        found.setTextFormat(Qt.RichText)
        lay.addWidget(found)

        keep = QCheckBox("建好后设为下一次新账号的首选设备")
        keep.setChecked(True)
        lay.addWidget(keep)

        row = QHBoxLayout()
        row.setSpacing(10)
        b_ok = QPushButton("创建")
        b_cancel = QPushButton("取消")
        b_cancel.setProperty("kind", "gray")
        for _b in (b_ok, b_cancel):
            _b.setProperty("size", "small")
            _b.setCursor(Qt.PointingHandCursor)
        row.addStretch(1)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        lay.addLayout(row)

        before = set(swcli.load_devices())

        auto = {"brand": True, "ver": True, "mk": True}
        brand.textEdited.connect(lambda: auto.__setitem__("brand", False))
        ver.textEdited.connect(lambda: auto.__setitem__("ver", False))
        mk.textEdited.connect(lambda: auto.__setitem__("mk", False))

        def _hit():
            return swcli.lookup_device_catalog(model.text().strip())

        def _autofill():
            hit = _hit()
            if not hit or hit.get("platform") != plat.currentData():
                return
            if auto["brand"] and not brand.text().strip():
                brand.setText(hit.get("brand") or "")
            if auto["ver"] and not ver.text().strip():
                ver.setText(hit.get("version") or "")
            if auto["mk"] and not mk.text().strip():
                mk.setText(hit.get("marketing") or "")

        def _upd(*_):
            b = brand.text().strip()
            m = model.text().strip()
            k = mk.text().strip()
            p = plat.currentData()
            hit = _hit()
            if hit and hit.get("platform") == p:
                found.setText(
                    "机型目录里已有这台：<b>%s</b>（%s %s）—— 直接在上面的设备列表里"
                    "选它就不用新建；只有系统版本不同才需要在这里建。"
                    % (hit.get("marketing"), "iOS" if p == "ios" else "Android",
                       hit.get("version")))
            else:
                found.setText("")
            if not b or not m:
                pv.setText("填完型号代码后，这里会显示机型、分辨率与 UA —— "
                           "先看一眼对不对，再创建。")
                b_ok.setEnabled(False)
                return
            err = swcli.validate_custom_device(b, m, p, ver.text().strip())
            if err:
                pv.setText("<span style='color:#e05656'>%s</span>" % err)
                b_ok.setEnabled(False)
                return
            try:
                d = swcli.build_custom_device(b, m, p, ver.text().strip(), k)
            except Exception as e:
                pv.setText("预览失败：%s" % str(e)[:100])
                b_ok.setEnabled(False)
                return
            src = d.get("_screen_from") or d.get("device_name")
            if p == "ios":
                note = "（按机型名推导）"
            elif d.get("_screen_matched"):
                note = "（按「%s」匹配）" % src
            else:
                note = ("（未命中机型规则，按 1080p 兜底 —— 在营销名里填 "
                        "「Xiaomi 14」这类名字再试）")
            mk_line = ("营销名 %s（只用于匹配分辨率，不发给服务器）<br/>"
                       % d.get("marketing")) if d.get("marketing") else ""
            pv.setText(
                "机型（deviceName）<b>%s</b><br/>%s"
                "平台 %s　系统 %s　CPU %s<br/>"
                "分辨率 %s（逻辑）/ %s（物理）%s<br/>"
                "DeviceId %s…（新建后固定）<br/>"
                "UA %s"
                % (d.get("device_name"), mk_line,
                   "iOS" if p == "ios" else "Android",
                   d.get("os_version"), d.get("cpu_model"),
                   d.get("logic_pixel"), d.get("physic_pixel"), note,
                   str(d.get("device_id") or "")[:8],
                   swcli.sw.build_ua(p, d.get("device_name"), d.get("os_version"))))
            b_ok.setEnabled(True)

        def _refresh(*_):
            _autofill()
            _upd()

        def _plat_changed(*_):
            ios = plat.currentData() == "ios"
            mk.setEnabled(not ios)
            mk.setPlaceholderText("iOS 不用填" if ios else "可选，如 Xiaomi 14（只用于匹配分辨率）")
            if ios:
                brand.setText("Apple")
                auto["brand"] = True
                model.setPlaceholderText("iPhone 17 Pro Max")
            else:
                if brand.text().strip().lower() == "apple":
                    brand.setText("")
                    auto["brand"] = True
                model.setPlaceholderText("型号代码，如 23127PN0CC / V2309A")
            if auto["mk"]:
                mk.clear()
            if auto["ver"]:
                ver.clear()
            _refresh()

        model.textChanged.connect(_refresh)
        brand.textChanged.connect(_upd)
        ver.textChanged.connect(_upd)
        mk.textChanged.connect(_upd)
        plat.currentIndexChanged.connect(_plat_changed)
        _upd()

        def _create():
            b = brand.text().strip()
            m = model.text().strip()
            k = mk.text().strip()
            alias, err = swcli.add_custom_device(b, m, plat.currentData(),
                                                 ver.text().strip(), k)
            if err:
                self._toast(err, "err")
                return
            d = swcli.load_devices().get(alias) or {}
            if keep.isChecked():
                swcli.set_preferred_device(alias)
            reused = alias in before
            self._toast("%s %s（%s）%s"
                        % ("已复用" if reused else "已新建", alias,
                           d.get("device_name") or "",
                           "，下次新账号优先用它" if keep.isChecked() else ""),
                        "ok", 7000)
            dlg.accept()
            self._refresh_device_card()
            if callable(after):
                after()

        b_cancel.clicked.connect(dlg.reject)
        b_ok.clicked.connect(_create)
        dlg.exec()

    def _on_import_old_data(self):
        cur = paths.data_dir()
        d = QFileDialog.getExistingDirectory(
            self, "选择旧版程序目录（里面应有 qt_accts.json / session.json）",
            os.path.dirname(cur))
        if not d:
            return
        d = os.path.abspath(d)
        if d == os.path.abspath(cur):
            self._toast("这就是当前数据目录，换一个")
            return
        hits = paths.looks_like_old_dir(d)
        if not hits:
            self._toast("这个目录里没找到配置文件"
                        "（qt_accts.json / session.json / identity.json 这类）",
                        "err", 9000)
            return

        r = QMessageBox.question(
            self, "导入旧版数据",
            "从\n%s\n\n找到 %d 项配置：%s%s\n\n"
            "默认只补当前缺失的文件，不会覆盖已有的。导完需要重启程序。"
            % (d, len(hits), "、".join(hits[:3]),
               " 等" if len(hits) > 3 else ""),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r != QMessageBox.Yes:
            return

        added, skipped, replaced = paths.import_from(d, overwrite=False)


        if added == 0 and replaced == 0 and skipped > 0:
            r2 = QMessageBox.question(
                self, "全部已存在",
                "这 %d 项配置当前数据目录里都已经有了。\n\n"
                "要用**旧数据覆盖**现在的吗？\n"
                "（会丢掉现在 data 里对应的那些文件）" % skipped,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r2 != QMessageBox.Yes:
                self._toast("没导入，当前数据没动")
                return
            added, skipped, replaced = paths.import_from(d, overwrite=True)

        if not (added or replaced):
            self._toast("没导入任何文件（%d 项读不出来）" % skipped, "err", 8000)
            return
        _parts = []
        if added:
            _parts.append("新增 %d 项" % added)
        if replaced:
            _parts.append("覆盖 %d 项" % replaced)
        if skipped:
            _parts.append("跳过 %d 项" % skipped)

        self._reseal_accounts_file()

        if bool((getattr(self, "_prefs", None) or {}).get("disclaimer_accepted")):
            _p = _load_prefs()
            _p["disclaimer_accepted"] = True
            _save_prefs(_p)
            self._prefs = _p
        self._toast("已导入：%s，重启后生效" % "，".join(_parts), "ok", 9000)
        self._ask_restart()

    def _ask_restart(self):
        r = QMessageBox.question(
            self, "需要重启",
            "设置已保存，重启程序后生效。\n\n现在重启吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r == QMessageBox.Yes:
            self._restart_app()

    def _restart_app(self):
        frozen = bool(getattr(sys, "frozen", False))
        try:
            if frozen:
                cmd = [sys.executable]
                cwd = os.path.dirname(os.path.abspath(sys.executable))
            else:
                script = os.path.abspath(sys.argv[0] or __file__)
                cmd = [sys.executable, script]
                cwd = os.path.dirname(script)
            cmd += [a for a in sys.argv[1:] if a.startswith("--")]
            subprocess.Popen(cmd, cwd=cwd, close_fds=True)
        except Exception as e:
            self._toast("自动重启失败，请手动关掉再打开：%s" % str(e)[:80],
                        "err", 9000)
            return

        self._restart_now = True
        self._quitting = True          
        self._toast("正在重启…")
        QTimer.singleShot(300, QApplication.quit)

    def _open_dir(self, sub=""):
        try:
            base = paths.data_dir()
            p = os.path.join(base, sub) if sub else base
            if sub:
                os.makedirs(p, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        except Exception as e:
            self._toast("打不开目录：%s" % str(e)[:80], "err")


    def _apply_state(self, snap):
        logged = bool(snap.get("logged"))
        self._logged = logged

        show_form = (not logged) or bool(getattr(self, "_adding_acct", False))
        self.loginBtn.setVisible(show_form)

        self.logoutBtn.setVisible(False)
        self.loginState.setObjectName("ok" if logged else "no")
        self._repolish(self.loginState)
        name = str(snap.get("name") or "")
        uid = str(snap.get("uid") or "")
        self.loginState.setText(("已登录：" + (name or uid)) if logged else "未登录")
        self.paramTag.setText("已登录" if logged else "未登录")
        self.paramTag.setObjectName("chipOk" if logged else "chip")
        self._repolish(self.paramTag)
        self.userIn.setEnabled(show_form)
        self.pwdIn.setEnabled(show_form)
        for w in self.loginRow:
            w.setVisible(show_form)


        self.acctBox.setVisible(show_form and bool(self._load_accts()))
        self.hero.setVisible(logged)
        if logged:

            self.pwdIn.clear()
            self.heroAv.setText((name or uid or "？")[:1])
            self.heroName.setText(name or ("UID " + uid))
            bits = []
            if uid:
                bits.append("UID " + uid)
            _unid = snap.get("unid")
            if _unid:
                bits.append("校区号 " + str(_unid))
            _dev0 = (snap.get("device") or "").replace("guise-", "")
            if _dev0:
                bits.append(_dev0)
            self.heroSub.setText("  ·  ".join(bits) or "已登录")

            _av = (snap.get("profile") or {}).get("avatar") or ""
            self._load_avatar(_av)

        self.miniAv.setText((name or uid or "？")[:1])
        self.miniName.setText((name or uid) if logged else "未登录")
        self.miniSub.setText(("UID " + uid) if logged else "点“登录”开始")
        self.miniBtn.setText("切换账号" if logged else "登录")

        _u = str(snap.get("username") or "")
        self.topAv.setText((name or uid or "?")[:1] if logged else "?")
        self.topAcct.setText(((name or self._mask_phone(_u) or "已登录")
                              if logged else "未登录"))
        for w in (self.topAv, self.topAcct):
            w.setProperty("on", "1" if logged else "0")
            self._repolish(w)
        if logged:
            tip = "当前账号：" + (name or "") + \
                  (("  " + self._mask_phone(_u)) if _u else "")
            self.acctChip.setToolTip(tip.strip() + "\n点这里切换账号")
        else:
            self.acctChip.setToolTip("当前账号：未登录\n点这里去登录")

        _prof = snap.get("profile") or {}
        _cs = _prof.get("credit_score")
        _show_cs = _prof.get("show_credit")
        if logged and _show_cs and _cs is not None:
            try:
                _csi = int(_cs)
            except (TypeError, ValueError):
                _csi = 0
            self.creditChip.setText("信用分 %d" % _csi)



            _good = _csi >= CREDIT_BASE_SCORE
            _want = "creditChipOk" if _good else "creditChip"
            if self.creditChip.objectName() != _want:
                self.creditChip.setObjectName(_want)
                self._repolish(self.creditChip)
            self.creditChip.setToolTip(
                "学校信用分：%d（初始 %d 分）\n%s\n"
                "违规 / 异常提交会扣分，详见 App“信用分”页"
                % (_csi, CREDIT_BASE_SCORE,
                   "当前是满分状态，没有被扣过分" if _good
                   else "已被扣 %d 分" % (CREDIT_BASE_SCORE - _csi)))
            self.creditChip.show()
        else:
            self.creditChip.hide()

        self.uName.setText(name or "-")
        self.uUid.setText(uid or "-")
        unid = snap.get("unid")
        self.uUnid.setText(snap.get("campus") or
                           ("unid " + str(unid) if unid else "-"))
        self.uCity.setText(snap.get("city") or "-")

        _prof = snap.get("profile") or {}
        self.uSid.setText(str(_prof.get("student_id") or "-"))
        self.uDepart.setText(str(_prof.get("depart") or "-"))
        self.uClass.setText(str(_prof.get("grade_class") or "-"))
        self.uMajor.setText(str(_prof.get("major") or "-"))
        dev = (snap.get("device") or "").replace("guise-", "")
        self.uDevice.setText("当前设备: " + (dev or "-"))

        if not logged:
            for w in (self.sTotal, self.sWeek, self.sLong,
                      self.sTime, self.sBest, self.sBurn):
                w.setText("-")
            self.rankChip.hide()
            for w in (self.uSid, self.uDepart, self.uClass, self.uMajor):
                w.setText("-")
            self._apply_semester(None)
            self._apply_policy(None)
            self.todayChip.setText("今日 0/2")
            self.todayChip.setObjectName("chip")
            self._repolish(self.todayChip)
            self.campusIn.setText("（未登录，登录后自动获取校区）")

            try:
                self._indoor_policy = None
                self._indoor_inited = False
                self._apply_indoor_policy(None)
                self.indoorList.clear()
                self.indoorRecTag.setText("—")
                self.indoorRecTag.setObjectName("chip")
                self._repolish(self.indoorRecTag)
            except Exception:
                pass
            return
        st = snap.get("stats") or {}
        self.sTotal.setText(self._fmt(st.get("runCountLength"), km=True))
        self.sWeek.setText(self._fmt(st.get("weekRunLength"), km=True))
        self.sLong.setText(self._fmt(st.get("longestDistance"), km=True))
        self.sTime.setText(self._dur_min(st.get("longestTime")))
        self.sBest.setText(self._fmt(st.get("bestSpeed")))

        _pr = snap.get("profile") or {}
        _burn = _pr.get("burn_kcal")
        if _burn is not None:
            try:
                self.sBurn.setText("%d" % int(round(float(_burn))))
            except (TypeError, ValueError):
                self.sBurn.setText("-")
        else:
            self.sBurn.setText("-")
        _rank = str(_pr.get("rank_name") or "").strip()
        if _rank:
            self.rankChip.setText("段位 · " + _rank)
            _tips = ["运动段位：%s" % _rank]
            if _pr.get("total_times") is not None:
                _tips.append("累计跑步 %s 次" % _pr.get("total_times"))
            if _pr.get("point") is not None:
                _tips.append("积分 %s（≠ 信用分）" % _pr.get("point"))
            self.rankChip.setToolTip("\n".join(_tips))
            self.rankChip.show()
        else:
            self.rankChip.hide()


        import datetime as _dt
        today = _dt.date.today().strftime("%Y-%m-%d")
        n = int((snap.get("records_by_day") or {}).get(today) or 0)
        self._today_n = n
        self._apply_semester(snap.get("semester"))
        self._apply_policy(snap.get("policy"))
        self.todayChip.setText("今日 %d/2" % n)
        self.todayChip.setObjectName("chipWarn" if n >= 2 else "chipOk")
        self._repolish(self.todayChip)

        cname = snap.get("campus") or ""
        city = str(snap.get("city") or "")
        self.campusIn.setText(cname + ((" · " + city) if city else "") or "（未知）")

        self._refresh_run_map()

        try:
            self._sync_acct_params()
        except Exception as _e:
            _trace("切换账号参数失败：%r" % (_e,))

    def _apply_semester(self, sem):
        def _empty(title):
            self.semChip.setText("—")
            self.semNum.setText("—")
            self.semGoal.setText("/ —")
            self.semBar.setValue(0)
            self.semPct.setText("—")
            self.semMeta.setText(title)

        if not sem:
            _empty("登录后自动获取本学期目标与进度")
            self.semBar.setToolTip("")
            return
        if not sem.get("ok"):
            _empty("未取到学期数据（点“刷新”重试）")
            self.semBar.setToolTip("\n".join(sem.get("errors") or []))
            return

        done = sem.get("done")
        goal = sem.get("goal")





        unit = sem.get("unit") or "count"
        self.semChip.setText(sem.get("name") or "本学期")
        pct = 0
        if unit == "km":
            dv = float(done) if done is not None else None
            gv = float(goal) if goal else None
            self.semNum.setText(("%.2f" % dv) if dv is not None else "—")
            self.semGoal.setText("/ %s km" % (("%.2f" % gv) if gv else "—"))
            if dv is not None and gv:
                pct = max(0, min(100, int(round(dv * 100.0 / gv))))
        else:
            dn = int(round(float(done))) if done is not None else None
            gl = int(round(float(goal))) if goal else None
            self.semNum.setText(str(dn) if dn is not None else "—")
            self.semGoal.setText("/ %s 次" % (gl if gl is not None else "—"))
            if dn is not None and gl:
                pct = max(0, min(100, int(round(dn * 100.0 / gl))))
        self.semBar.setValue(pct)
        self.semPct.setText(("%d%%" % pct) if (goal and done is not None) else "—")
        bits = []


        if unit == "km":
            bits.append("本校按总里程考核")
        elif sem.get("dist_km") is not None:
            bits.append("累计 %.2f km" % float(sem["dist_km"]))
        if sem.get("week_km") is not None:
            bits.append("本周 %.2f km" % float(sem["week_km"]))
        s0 = sem.get("start") or ""
        s1 = sem.get("end") or ""
        if s0 or s1:
            bits.append("学期 %s ~ %s" % (s0 or "?", s1 or "?"))
        self.semMeta.setText("   ·   ".join(bits) or "—")
        tip = ["数据来源：%s" % (sem.get("src") or "—")]
        if unit == "km":
            tip.append("本校学期目标按总里程考核（接口原值：目标 %s 米 / 已完成 %s 米）"
                       % (self._fmt(sem.get("goal_dis_m")),
                          self._fmt(sem.get("done_dis_m"))))
        elif sem.get("total") is not None and done is not None:
            tip.append("有效 %d 次 / 总 %d 次（按有效次数算进度）"
                       % (int(round(float(done))), int(round(float(sem["total"])))))
        if sem.get("school"):
            tip.append("学校：%s" % sem["school"])
        if done is None or goal is None:
            tip.append("已完成/目标缺一项：可用 sw-cli.exe semester 看原始返回")

        for tag, ks in (sem.get("keys") or {}).items():
            tip.append("%s keys: %s" % (tag, ks))
        if sem.get("errors"):
            tip.extend(sem["errors"])
        self.semBar.setToolTip("\n".join(tip))

    def _apply_policy(self, pol):
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])




        self._policy = pol

        def _set_tag(text, obj):
            self.polTag.setText(text)
            self.polTag.setObjectName(obj)
            self.polTag.setToolTip("")
            self._repolish(self.polTag)

        def _empty(tag="—", obj="chip", tip=""):
            _set_tag(tag, obj)
            for _w in (self.polTime, self.polFace, self.polPace,
                       self.polStep, self.polMin, self.polCount):
                _w.setText("—")
                _w.setToolTip(tip)
            try:
                self.polCountKey.setText("次数上限")
            except Exception:
                pass
            self._update_rule_hint()

        if not pol:
            _empty("未登录", tip="登录后自动读取本校跑步规则")
            return
        if not pol.get("ok"):
            _empty("未取到", tip=pol.get("err") or "接口未返回规则")
            return


        _diag = []
        _vt_key = pol.get("raw_valid_time_key") or ""
        _raw_vt = pol.get("raw_valid_time")
        if not _vt_key:
            _diag.append("runRuleModel 里没有 validTime / validTimes 等时段字段")
        elif _raw_vt is None:
            _diag.append("%s 字段存在，但服务端返回为空（= 本校未配置时段）" % _vt_key)
        else:
            try:
                _diag.append("时段时间原文：" + json.dumps(_raw_vt, ensure_ascii=False)[:180])
            except Exception:
                _diag.append("时段时间原文：%r" % (_raw_vt,))
        if not pol.get("raw_face_present"):
            _diag.append("data / runRuleModel 里都没有 runFaceCheckConfigDTO")
        elif pol.get("raw_face_keys"):
            _diag.append("人脸配置 keys：" + ", ".join(pol["raw_face_keys"]))
        if pol.get("raw_keys"):
            _diag.append("runRuleModel keys：" + ", ".join(pol["raw_keys"]))

        def _tip(base):
            return "\n".join([base] + _diag) if _diag else base


        slots = pol.get("valid_times") or []
        if slots:
            self.polTime.setText("、".join("%s~%s" % (s["start"], s["end"])
                                          for s in slots))
            self.polTime.setToolTip(_tip("起跑时间必须落在这个区间内，否则提交会被判无效"))
        else:
            self.polTime.setText("<span style='color:%s'>不限（学校未配置时段）</span>"
                                 % tok["text3"])
            self.polTime.setToolTip(_tip(
                "学校没有配置有效时段，任何时间都能起跑。\n"
                "若确认本校有时段限制，看下面返回的键名/原文对不上哪一项。"))







        _fast, _slow, _unit, _ = pace_units.resolve(pol.get("speed_top"),
                                                    pol.get("speed_bottom"))
        _pt = pace_units.fmt_pace(_fast) if _fast else ""
        _pb = pace_units.fmt_pace(_slow) if _slow else ""
        if _pt and _pb:
            self.polPace.setText("%s ~ %s /公里" % (_pt, _pb))
            _unit_tip = ("（服务端给的是速度 m/s，已换算）"
                         if _unit == "m_s" else "")
            self.polPace.setToolTip(_tip(
                "最快 %s、最慢 %s（每公里）%s。超出这个区间的时间段会被判无效。"
                % (_pt, _pb, _unit_tip)))
        else:
            self.polPace.setText("<span style='color:%s'>—</span>" % tok["text3"])
            self.polPace.setToolTip(_tip("接口没给 speedTop / speedBottom"))

        _tv1, _tv2 = pol.get("step_top"), pol.get("step_bottom")
        try:
            if float(_tv1) > float(_tv2):
                _tv1, _tv2 = _tv2, _tv1
        except (TypeError, ValueError):
            pass
        if _tv1 or _tv2:
            self.polStep.setText("%s ~ %s 步/分" % (_tv1 or "—", _tv2 or "—"))
            self.polStep.setToolTip(_tip(
                "步频超出这个区间的时间段会被判无效。"))
        else:
            self.polStep.setText("<span style='color:%s'>—</span>" % tok["text3"])
            self.polStep.setToolTip(_tip("接口没给 stepTop / stepBottom"))

        _md = pol.get("min_distance") or 0
        if _md:
            self.polMin.setText("%.2f km 以上才计入成绩" % (_md / 1000.0))
            self.polMin.setToolTip(_tip("低于这个里程的记录不算成绩。"))
        else:
            self.polMin.setText("<span style='color:%s'>—</span>" % tok["text3"])
            self.polMin.setToolTip(_tip("接口没给 minDistance"))




        _dg = pol.get("day_goal") or 0
        _dgkm = pol.get("day_goal_km") or 0
        _wg = pol.get("week_goal") or 0
        _pause = pol.get("pause_time") or 0
        if _dg or _dgkm or _wg:
            _b = []
            if _dg:
                _b.append("每天 %d 次" % _dg)
            elif _dgkm:
                _b.append("每天 %.2f km" % float(_dgkm))
            if _wg:
                _b.append("每周 %d 次" % _wg)
            self.polCount.setText(" · ".join(_b))

            try:
                self.polCountKey.setText("每日目标" if (_dgkm and not _dg) else "次数上限")
            except Exception:
                pass
            _t = ("每天需跑够的里程（本校区按里程考核）。" if (_dgkm and not _dg)
                  else "每天/每周计入成绩的条数上限。")
            if _pause >= 60:            
                _t += "\n单次跑步允许暂停 %d 分钟，超出会自动结束。" % (_pause // 60)
            elif _pause:
                _t += "\n单次跑步允许暂停 %d 秒，超出会自动结束。" % _pause
            self.polCount.setToolTip(_tip(_t))
        else:
            self.polCount.setText("<span style='color:%s'>—</span>" % tok["text3"])
            self.polCount.setToolTip(_tip(
                "接口没给 dayGoal / weekCountGoal。\n"
                "（本校区 App 写的是“每天记录一次成绩，每周上限 7 次”）"))


        face = pol.get("face") or {}
        if face.get("enable"):
            bits = []
            lo, hi = face.get("min") or 0, face.get("max") or 0
            if lo and hi and lo != hi:
                bits.append("每 %d~%d 个打卡点抽检" % (lo, hi))
            elif lo or hi:
                bits.append("每 %d 个打卡点抽检" % (lo or hi))
            vt = face.get("valid_time") or 0
            _dur = swcli.fmt_face_duration(vt)
            if _dur:
                bits.append("跑后 %s内完成验证" % _dur)
            tail = ("　·　" + "　·　".join(bits)) if bits else ""
            self.polFace.setText("<b style='color:%s'>已开启</b>%s" % (tok["warn"], tail))
            self.polFace.setToolTip(_tip(
                "本校开启人脸抽查：提交后必须在手机 App 里完成人脸验证。\n"
                "超时或不做，这条记录会被判无效 —— 本工具无法代过人脸。"))
            _set_tag("人脸抽查中", "chipWarn")
        else:
            self.polFace.setText("<span style='color:%s'>未开启</span>" % tok["text3"])
            self.polFace.setToolTip(_tip(
                "本校未开启人脸抽查，提交后无需额外验证。\n"
                "若确认本校有人脸要求，看下面返回的键名对不上哪一项。"))
            _set_tag("规则已加载", "chipOk")


        _fz = int(pol.get("freeze_run_time") or 0)
        if _fz > 0:
            _allow_fz = bool((getattr(self, "_prefs", None) or _load_prefs())
                             .get("allow_frozen_submit"))
            _set_tag("冻结中", "chipWarn")
            self.polTag.setToolTip(
                "账号处于跑步冻结期，剩余 %s。\n"
                "真实 App 此时「开始跑步」按钮是禁用的，冻结期内也不会有任何提交。\n"
                "%s" % (swcli.fmt_freeze(_fz),
                        "当前设置：允许冻结期提交（有被判违规的风险）。"
                        if _allow_fz else
                        "本程序默认会拦下提交；要放行：设置 → 通用设置 → "
                        "勾选「冻结期允许提交」。"))


        self._update_rule_hint()
        self._update_start_hint()

    @staticmethod
    def _fmt(v, km=False):
        if v is None:
            return "-"
        try:
            n = float(v)
            return ("%.2f" % (n / 1000.0)) if km and n >= 1000 else ("%g" % n)
        except Exception:
            return str(v)

    @staticmethod
    def _dur_min(sec):
        try:
            t = int(float(sec or 0))
        except Exception:
            return "-"
        if t <= 0:
            return "-"
        m = t // 60
        return ("%d min" % m) if m else ("%d s" % t)

    @staticmethod
    def _dur(sec):
        try:
            t = int(float(sec or 0))
        except Exception:
            return "-"
        if t <= 0:
            return "-"
        m, s = divmod(t, 60)
        return ("%d分%02d秒" % (m, s)) if m else ("%d秒" % s)


    def _device_bound_to(self, username):
        try:
            return (swcli.load_binds().get(str(username or "")) or {}).get("alias") or ""
        except Exception:
            return ""

    def _ensure_device_for_login(self, username):
        cur = self._device_bound_to(username)
        if cur and cur in swcli.load_devices():
            return cur
        alias = self._pick_device_dialog(username)
        if not alias:
            self._toast("未选择设备，已取消登录", "warn", 5000)
            return ""
        res = swcli.rebind_account_device(username, alias)   
        if not res.get("ok"):
            self._toast(res.get("msg") or "绑定设备失败", "err", 8000)
            return ""
        d = swcli.load_devices().get(alias) or {}
        self._toast("已为 %s 固定设备：%s"
                    % (self._mask_phone(username), _dev_title(alias, d)),
                    "ok", 6000)
        gui.log_write("首登选设备：%s → %s（%s %s）"
                      % (self._mask_phone(username), alias, d.get("platform"),
                         d.get("os_version")), "info")
        return alias

    def _pick_device_dialog(self, username=""):
        devs = swcli.load_devices()
        usage = swcli.device_usage()
        pref = swcli.get_preferred_device()

        dlg = QDialog(self)
        dlg.setWindowTitle("选择设备")
        dlg.resize(760, 540)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        tip = QLabel(
            "账号 <b>%s</b> 还没有绑定设备。选一台长期固定给它（设备指纹会一直用这台，"
            "以后想换：设置 → 设备 → 设备库）。" % self._mask_phone(username))
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        tip.setTextFormat(Qt.RichText)
        lay.addWidget(tip)

        top = QHBoxLayout()
        top.setSpacing(8)
        se = QLineEdit()
        se.setPlaceholderText("搜索：品牌 / 型号 / 别名（如 Xiaomi、vivo、荣耀）")
        pf = QComboBox()
        pf.setMinimumWidth(178)          

        top.addWidget(se, 1)
        top.addWidget(pf)
        lay.addLayout(top)

        lst = QListWidget()
        lst.setObjectName("list")
        lst.setSelectionMode(QAbstractItemView.SingleSelection)
        lay.addWidget(lst, 1)

        foot = QLabel("—")
        foot.setObjectName("hint")
        lay.addWidget(foot)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        b_new = QPushButton("新建自定义设备")
        b_cancel = QPushButton("取消登录")
        b_ok = QPushButton("就用这台")
        for _b in (b_new, b_cancel, b_ok):
            _b.setProperty("size", "small")
            _b.setCursor(Qt.PointingHandCursor)
        b_new.setProperty("kind", "gray")
        b_cancel.setProperty("kind", "gray")
        btns.addWidget(b_new)
        btns.addStretch(1)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

        def _fill():
            q = (se.text() or "").strip().lower()
            _fill_brand_filter(pf, devs)          
            want = pf.currentData() or ""
            lst.clear()
            best = None
            for alias, d in devs.items():
                if not isinstance(d, dict):
                    continue
                plat = d.get("platform") or "android"
                if want and (_brand_key(alias, d) or "__none__") != want:
                    continue
                blob = ("%s %s %s %s" % (alias, d.get("device_name") or "",
                                         d.get("brand") or "",
                                         d.get("os_version") or "")).lower()
                if q and q not in blob:
                    continue
                who = usage.get(alias)
                tag = _dev_src(d)
                label = _DEV_DOT.join(
                    [_dev_title(alias, d),
                     "%s %s" % ("iOS" if plat == "ios" else "Android",
                                d.get("os_version") or "-"),
                     tag, _dev_state(who, self._mask_phone)])
                it = QListWidgetItem(label)
                it.setData(Qt.UserRole, alias)
                if who:                       
                    it.setForeground(QColor("#94A3B8"))
                    it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
                else:
                    if best is None:
                        best = it
                    if pref and alias == pref:
                        best = it
                lst.addItem(it)
            avail = sum(1 for i in range(lst.count())
                        if lst.item(i).flags() & Qt.ItemIsEnabled)
            if avail:
                foot.setText("共 %d 台，可用的 %d 台%s"
                             % (len(devs), avail,
                                "　·　首选设备已高亮" if pref else ""))
            else:

                foot.setText("共 %d 台，可用的 0 台 —— 都已被其它账号占用；"
                             "可点「新建自定义设备」，或到 设置 → 设备库 里换绑"
                             % len(devs))
            if best is not None:
                lst.setCurrentItem(best)

        picked = {"alias": ""}

        def _ok():
            it = lst.currentItem()
            if it is None or not (it.flags() & Qt.ItemIsEnabled):
                self._toast("先选一台没被占用的设备", "warn")
                return
            picked["alias"] = it.data(Qt.UserRole)
            dlg.accept()

        def _after_new():
            nonlocal devs, usage
            devs = swcli.load_devices()
            usage = swcli.device_usage()
            _fill()

        se.textChanged.connect(lambda *_: _fill())
        pf.currentIndexChanged.connect(lambda *_: _fill())
        lst.itemDoubleClicked.connect(lambda *_: _ok())
        b_new.clicked.connect(lambda: self._on_device_new(_after_new))
        b_cancel.clicked.connect(dlg.reject)
        b_ok.clicked.connect(_ok)

        _fill()
        if dlg.exec() != QDialog.Accepted:
            return ""
        return picked["alias"]

    @Slot(object)
    def _on_slide_request(self, req):
        req = req or {}
        box = req.get("box") or {}
        d = 0
        try:
            dlg = _SlideManualDialog(req.get("bg") or b"", req.get("sl") or b"",
                                     req.get("ypos"), req.get("guess") or 0,
                                     parent=self)
            if dlg.exec() == QDialog.Accepted:
                d = dlg.value()
        except Exception as _e:            
            _trace("手动过滑块弹窗失败：%r" % (_e,))
            d = 0
        finally:
            box["d"] = int(d or 0)
            try:
                box["done"].set()
            except Exception:
                pass

    def _manual_slide_picker(self, bg_png, sl_png, ypos, guess=0):
        box = {"d": 0, "done": threading.Event()}
        try:
            self._slide_req.emit({"bg": bg_png, "sl": sl_png, "ypos": ypos,
                                  "guess": int(guess or 0), "box": box})
        except Exception as _e:            
            _trace("手动过滑块请求失败：%r" % (_e,))
            return 0
        if not box["done"].wait(300):
            _trace("手动过滑块：等待用户超时（300s）")
            return 0
        return int(box.get("d") or 0)

    def _on_login(self):
        u = self.userIn.text().strip()
        p = self.pwdIn.text()
        if not u or not p:
            self._toast("请输入手机号和密码")
            return

        if not self._ensure_device_for_login(u):
            self.loginBtn.setEnabled(True)
            self.loginBtn.setText("登 录")
            return
        self.loginBtn.setEnabled(False)
        self.loginBtn.setText("登录中…")



        _slide_on = True
        try:
            _slide_on = bool((getattr(self, "_prefs", None)
                              or _load_prefs()).get("auto_slide_captcha", True))
        except Exception:
            _slide_on = True
        _picker = None if _slide_on else self._manual_slide_picker
        self._bg(lambda: gui.do_login(u, p, auto_slide=_slide_on,
                                      slide_picker=_picker),
                 lambda res: self._after_login(u, p, res), busy=True,

                 err=lambda m: (self.loginBtn.setEnabled(True),
                                self.loginBtn.setText("登 录"),
                                self._toast("登录失败：" + m, "err")))

    def _after_login(self, u, p, res):
        self.loginBtn.setEnabled(True)
        self.loginBtn.setText("登 录")
        if not res.get("ok"):
            self._toast(res.get("msg") or "登录失败")
            return
        data = res.get("data") or {}
        self._adding_acct = False        
        dropped = self._remember_account(u, p, data.get("name") or "")

        if not dropped:
            self._toast("登录成功")



        try:
            self._auto_audit = bool((getattr(self, "_prefs", None)
                                     or _load_prefs()).get("auto_audit_records"))
        except Exception:
            self._auto_audit = False
        self._refresh_all()

    def _on_logout(self):
        self._adding_acct = False        
        sess = {}
        try:
            sess = gui.swcli.load_session() or {}
        except Exception:
            sess = {}
        gui.log_write("退出登录：开始（当前账号 %s）"
                      % (sess.get("name") or sess.get("username")
                         or sess.get("uid") or "未知"), "info")
        try:
            gui.swcli.save_session({})
        except Exception as ex:            

            gui.log_write("退出登录失败：清不掉 session.json —— %s" % str(ex)[:120], "err")
            self._toast("退出失败：清不掉 session.json（%s）" % str(ex)[:60],
                        "err", 6000)
            return
        gui.log_write("本地会话已清空（session.json = {}）", "ok")
        self._clear_login_ui()
        self._toast("已退出登录")
        gui.log_write("界面已切回未登录", "ok")


        if sess.get("uid") and sess.get("token"):
            gui.log_write("正在通知服务端作废 token（后台，超时 3 秒）", "info")
            threading.Thread(target=self._srv_logout, args=(sess,),
                             daemon=True).start()
        else:
            gui.log_write("本地无 token，无需服务端注销", "info")
        self._refresh_all()

    def _srv_logout(self, sess):
        _quick_server_logout(sess)

    def _clear_login_ui(self):
        self._logged = False
        try:
            self.userIn.clear()
            self.pwdIn.clear()
        except Exception:
            pass
        self._records = []
        try:
            self._apply_state({})
        except Exception:
            pass
        try:
            self._render_records()
        except Exception:
            pass
        self.reconBody.setText("登录后显示对账信息")

    def _logout_all_accounts(self):
        sess = {}
        try:
            sess = gui.swcli.load_session() or {}
        except Exception:
            sess = {}
        try:
            gui.swcli.save_session({})
        except Exception:
            pass
        n = 0
        try:
            lst = self._load_accts()
            for x in lst:
                if x.get("token"):
                    x["token"] = ""
                    n += 1
            if lst:
                self._write_accts(lst)
        except Exception as ex:            
            gui.log_write("清空账号 token 失败：%s" % str(ex)[:120], "err")
        if sess.get("uid") or n:
            gui.log_write("关闭软件：已退出当前会话，清空 %d 个历史账号的登录态"
                          % n, "ok")
        return sess, n


    def _refresh_all(self):
        self.refreshBtn.setEnabled(False)

        self._snap_gen = getattr(self, "_snap_gen", 0) + 1
        gen = self._snap_gen
        self._bg(gui.get_snapshot,
                 lambda snap, g=gen: (self._after_refresh(snap)
                                      if g == self._snap_gen else None),
                 busy=True,
                 err=lambda m: (self.refreshBtn.setEnabled(True),
                                self._toast("刷新失败：" + m, "err")))

    def _after_refresh(self, snap):
        self.refreshBtn.setEnabled(True)
        self._apply_state(snap)

        if snap.get("logged"):
            self._sync_session_to_store(snap)
            self._render_accts()
        if not snap.get("logged"):
            self.reconBody.setText("登录后显示对账信息")
            self._records = []
            self._render_records()
            return

        byday = snap.get("records_by_day") or {}
        dates = sorted(byday.keys(), reverse=True)[:5]
        if dates:
            rows = []
            for d0 in dates:
                n = int(byday[d0] or 0)
                rows.append("<b>%s</b> &nbsp;%d 条" % (d0, n))
            self.reconBody.setText("<br>".join(rows))
        else:
            self.reconBody.setText("最近 3 天没有跑步记录")

        old_audit = {}
        for r0 in (self._records or []):
            if r0.get("audit"):
                try:
                    old_audit[int(r0.get("rrid") or 0)] = r0["audit"]
                except Exception:
                    pass
        self._records = snap.get("records") or []
        if old_audit:
            for r0 in self._records:
                try:
                    a0 = old_audit.get(int(r0.get("rrid") or 0))
                except Exception:
                    a0 = None
                if a0:
                    r0["audit"] = a0
        self._render_records()

        if getattr(self, "_auto_audit", False):
            self._auto_audit = False
            if self._records and not getattr(self, "_auditing", False):
                QTimer.singleShot(200, lambda: self._audit_records())

    def _audit_records(self, limit=None):
        if getattr(self, "_auditing", False):
            self._toast("自检进行中，请稍候…", "warn")
            return
        if not getattr(self, "_logged", False):
            self._toast("请先登录再自检", "warn")
            return
        rrids = [r.get("rrid") for r in (self._records or []) if r.get("rrid")]
        if limit:
            rrids = rrids[:int(limit)]
        if not rrids:
            self._toast("没有记录可查（先刷新一次列表）", "warn")
            return
        self._auditing = True
        self.recAuditBtn.setEnabled(False)
        self.recAuditBtn.setText("自检中…")
        self._bg(lambda: gui.audit_records(rrids, delay=0.15),
                 self._after_audit,
                 err=self._audit_failed,
                 busy=True)

    def _audit_failed(self, msg):
        self._auditing = False
        self.recAuditBtn.setEnabled(True)
        self.recAuditBtn.setText("自检")
        self._toast("自检失败：%s" % msg, "err", ms=8000)

    def _after_audit(self, res):
        self._auditing = False
        self.recAuditBtn.setEnabled(True)
        self.recAuditBtn.setText("自检")
        if not res or not res.get("ok"):
            self._toast("自检失败：%s" % ((res or {}).get("msg") or "未知原因"), "err")
            return
        results = res.get("results") or {}
        errors = res.get("errors") or []
        hit = 0
        for r in (self._records or []):
            try:
                key = int(r.get("rrid") or 0)
            except Exception:
                continue
            j = results.get(key)
            if not j:
                continue
            r["audit"] = {"verdict": j["verdict"], "ok": j["ok"],
                          "cheat": j["cheat"], "rules": j.get("rules") or [],
                          "status_info": j.get("status_info") or ""}
            hit += 1
        self._render_records()
        ok_n = sum(1 for j in results.values() if j["ok"] and not j["cheat"])
        warn_n = sum(1 for j in results.values() if j["ok"] and j["cheat"])
        bad_n = sum(1 for j in results.values() if not j["ok"])
        msg = "自检 %d 条：达标 %d · 存在异常 %d · 不达标 %d" % (
            hit, ok_n, warn_n, bad_n)
        if errors:
            msg += " （%d 条查询失败）" % len(errors)
        lvl = "ok" if (warn_n + bad_n) == 0 and not errors else "warn"
        self._toast(msg, lvl, ms=8000)

    def _render_records(self):
        mode = self.recFilter.currentData() if hasattr(self, "recFilter") else "all"
        recs = list(self._records or [])
        now_ms = time.time() * 1000
        if mode == "week":
            recs = [r for r in recs if r.get("start_ms")
                    and now_ms - float(r["start_ms"]) < 7 * 86400000]
        elif mode == "score":
            recs = [r for r in recs if int(r.get("sportType") or 0) == 1]
        elif mode == "free":
            recs = [r for r in recs if int(r.get("sportType") or 0) != 1]
        self.recList.clear()
        if not recs:
            it = QListWidgetItem("没有符合条件的记录（登录后自动拉取全部历史）")
            it.setFlags(Qt.NoItemFlags)
            self.recList.addItem(it)
            return


        total_rows = len(recs)

        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        n_ok = n_warn = n_bad = n_na = 0
        for _r in recs:
            _a = _r.get("audit") or {}
            _v = _a.get("verdict") or ""
            if _v == "达标（异常）":
                n_warn += 1
            elif _v.startswith("不达标"):
                n_bad += 1
            elif _v == "达标":
                n_ok += 1
            else:
                n_na += 1
        _bits = ["共 <b>%d</b> 条" % total_rows]
        if n_ok:
            _bits.append("<span style='color:%s'>已通过 %d</span>" % (tok["ok"], n_ok))
        if n_warn:
            _bits.append("<span style='color:%s'>有异常 %d</span>" % (tok["warn"], n_warn))
        if n_bad:
            _bits.append("<span style='color:%s'>未达标 %d</span>" % (tok["err"], n_bad))
        if n_na:
            _bits.append("<span style='color:%s'>未自检 %d</span>"
                         % (tok["text3"], n_na))
        try:
            self.recSummary.setText("   ·   ".join(_bits))
        except Exception:
            pass
        MAX_ROWS = 400
        truncated = total_rows > MAX_ROWS
        if truncated:
            recs = recs[:MAX_ROWS]
        for r in recs:
            km = (float(r.get("dist") or 0)) / 1000.0
            audit = r.get("audit") or {}
            verdict = audit.get("verdict") or ""

            if verdict == "达标（异常）":
                tag, tname = "有异常", "tagWarn"
            elif verdict.startswith("不达标"):
                tag, tname = ("有问题" if audit.get("cheat") else "未达标"), "tagNo"
            elif verdict == "达标":
                tag, tname = "已通过", "tagOk"
            elif r.get("complete") is not False:
                tag, tname = "达标", "tagDim"
            else:
                tag, tname = "未达标", "tagDim"

            ST = int(r.get("sportType") or 0)
            kind = "计分跑" if ST == 1 else ("自由跑" if ST == 4 else "")
            left = "%s  %s    %.2f km · %s%s" % (
                r.get("date", ""), r.get("start", ""), km,
                self._dur(r.get("time")), (" · " + kind) if kind else "")

            tip = "点击查看详情 · 记录 #%s" % (r.get("rrid") or "-")
            fails = [f for f in (audit.get("rules") or []) if not f.get("ok")]
            if fails:
                tip += "\n未通过：" + "；".join(
                    "%s(%s)" % (f.get("label"), f.get("reason")) for f in fails)
            if audit.get("cheat"):
                tip += "\n服务端标记：锻炼过程存在异常（isCheat）"
            if not verdict:
                tip += "\n尚未自检：点右上角“自检”查服务端判定"

            item = QListWidgetItem()
            item.setData(Qt.UserRole, r.get("rrid"))
            item.setSizeHint(QSize(0, 40))
            self.recList.addItem(item)

            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 0, 10, 0)
            h.setSpacing(10)
            lab = QLabel(left)
            lab.setObjectName("recText")
            bd = QLabel(tag)
            bd.setObjectName(tname)
            h.addWidget(lab, 1)
            h.addWidget(bd, 0)
            row.setToolTip(tip)
            lab.setToolTip(tip)
            bd.setToolTip(tip)
            self.recList.setItemWidget(item, row)
        if truncated:
            tip = QListWidgetItem("仅显示最近 %d 条，共 %d 条（可用筛选缩小范围）"
                                  % (MAX_ROWS, total_rows))
            tip.setFlags(Qt.NoItemFlags)
            self.recList.addItem(tip)


        try:
            _cur = getattr(self, "_detail_rrid", None)
            if _cur is not None and self._find_record(_cur) is None:
                self._detail_rrid = None
                self._detail_placeholder()
            _first = self.recList.item(0)
            if (_first is not None and _first.data(Qt.UserRole) is not None
                    and getattr(self, "_detail_rrid", None) is None):
                self.recList.setCurrentRow(0)
                self._on_rec_click(_first)
        except Exception:
            pass


    def _pace_text(self):
        txt = str(self.paceBox.currentText()).split("（")[0].strip()
        idx = self.paceBox.currentIndex()
        cur = ""
        if idx >= 0:
            cur = str(self.paceBox.itemText(idx)).split("（")[0].strip()
        if txt and txt != cur:
            return txt
        v = self.paceBox.currentData()
        return str(v).split("（")[0].strip() if v else (cur or txt)

    def _pace_seconds(self):
        t = self._pace_text()
        try:
            m, ss = t.split(":")
            v = int(m) * 60 + int(float(ss))
        except Exception:
            try:                      
                v = int(float(t))
            except Exception:
                return 340
        return v if 120 <= v <= 1800 else 340

    def _update_pace_total(self, *_a):
        if not hasattr(self, "paceTotal"):
            return
        km = self._effective_distance_km()
        secs = int(km * self._pace_seconds())
        if secs <= 0:
            self.paceTotal.setText("总用时 ≈ —")
            return
        h, r = divmod(secs, 3600)
        m, s = divmod(r, 60)
        span = ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))

        src = "路线 " if self._route_km() > 0 else ""
        self.paceTotal.setText("预计总用时 ≈ %s  （%s%.2f km × 配速）"
                               % (span, src, km))
        self._update_start_hint()

    def _sync_start_ui(self, *_a):
        if not hasattr(self, "startDateBox"):
            return
        dt = self.startEdit.dateTime()
        off = dt.date().daysTo(QDate.currentDate())
        off = 0 if off < 0 else (3 if off > 3 else off)
        for wdg in (self.startDateBox, self.startHourBox, self.startMinBox):
            wdg.blockSignals(True)
        self.startDateBox.setCurrentIndex(off)
        self.startHourBox.setValue(dt.time().hour())
        self.startMinBox.setValue(dt.time().minute())
        for wdg in (self.startDateBox, self.startHourBox, self.startMinBox):
            wdg.blockSignals(False)

    def _on_start_ui_changed(self, *_a):
        if not hasattr(self, "startDateBox"):
            return
        off = self.startDateBox.currentIndex()
        d = QDate.currentDate().addDays(-off)
        cur = self.startEdit.dateTime().time()
        t = QTime(self.startHourBox.value(), self.startMinBox.value(), cur.second())
        self.startEdit.setDateTime(QDateTime(d, t))
        self._update_start_hint()


    def _valid_slots(self):
        pol = getattr(self, "_policy", None) or {}
        if not pol.get("ok"):
            return []
        return pol.get("valid_times") or []

    @staticmethod
    def _speed_bounds(lo, hi):
        f, s, _unit, _note = pace_units.resolve(lo, hi)
        return (f, s)

    def _rule_check(self, dist_km=None, pace_s=None, start_ms=None):
        pol = getattr(self, "_policy", None) or {}
        if not pol.get("ok"):
            return [], [], []

        if not hasattr(self, "distBox") or not hasattr(self, "startEdit"):
            return [], [], []
        bad, warn, ok = [], [], []
        if dist_km is None:

            dist_km = self._effective_distance_km()
        _by_route = self._route_km() > 0
        _dist_note = "（画线）" if _by_route else ""
        if pace_s is None:
            pace_s = float(self._pace_seconds())
        if start_ms is None:
            start_ms = int(self.startEdit.dateTime().toMSecsSinceEpoch())


        slots = pol.get("valid_times") or []
        if slots:
            hit, _msg = swcli.check_start_in_valid_times(int(start_ms), slots)
            _txt = swcli.fmt_valid_times(slots)
            if hit:
                ok.append("时段 %s" % _txt)
            else:
                try:
                    _hhmm = time.strftime("%H:%M", time.localtime(int(start_ms) / 1000.0))
                except (TypeError, ValueError, OSError):
                    _hhmm = "?"
                bad.append("起跑 %s 不在本校时段 %s 内" % (_hhmm, _txt))


        md = pol.get("min_distance") or 0
        if md:
            if float(dist_km) * 1000.0 + 1e-6 < float(md):
                bad.append("距离 %.2f km%s 低于最低里程 %.2f km（此单不算成绩）"
                           % (float(dist_km), _dist_note, float(md) / 1000.0))
            else:
                ok.append("距离 %.2f km%s" % (float(dist_km), _dist_note))


        fast, slow = self._speed_bounds(pol.get("speed_top"), pol.get("speed_bottom"))
        if fast and slow:


            def _fmt_sec(x):
                m, s = divmod(int(round(x)), 60)
                return "%d'%02d\"" % (m, s)
            ps = float(pace_s)
            if ps + 1 < fast:
                bad.append("配速 %s 快于本校上限 %s（此单不算成绩）"
                           % (self._pace_text(), _fmt_sec(fast)))
            elif ps - 1 > slow:
                bad.append("配速 %s 慢于本校下限 %s（此单不算成绩）"
                           % (self._pace_text(), _fmt_sec(slow)))
            else:
                ok.append("配速 %s" % self._pace_text())


        dg = pol.get("day_goal") or 0
        today_n = int(getattr(self, "_today_n", 0) or 0)
        if dg and today_n >= int(dg):
            warn.append("今天已提交 %d 条（本校上限 %d 条/天），再提交可能不计成绩"
                        % (today_n, int(dg)))


        face = pol.get("face") or {}
        if face.get("enable"):
            warn.append("本校开启人脸抽查：提交后需在 App 内完成验证，"
                        "否则记录会被判无效")
        return bad, warn, ok

    def _update_rule_hint(self):
        if not hasattr(self, "ruleHint"):
            return
        pol = getattr(self, "_policy", None) or {}
        if not pol.get("ok"):
            self.ruleHint.hide()
            return
        _bad, _warn, _ok = self._rule_check()
        if not (_bad or _warn or _ok):
            self.ruleHint.hide()
            return
        tok = THEMES.get(_ACTIVE_THEME.get("name"), THEMES["light"])
        rows = []
        if _bad:
            rows.append("<span style='color:%s'><b>不符合本校规则</b>　%s</span>"
                        % (tok["err"], "；".join(_bad)))
        if _warn:
            rows.append("<span style='color:%s'>%s</span>"
                        % (tok["warn"], "；".join(_warn)))
        if _ok:
            rows.append("<span style='color:%s'>规则校验通过：%s</span>"
                        % (tok["ok"], "　·　".join(_ok)))
        self.ruleHint.setText("<br/>".join(rows))
        self.ruleHint.show()

    def _update_start_hint(self):
        if not hasattr(self, "startHint"):
            return

        secs = int(self._effective_distance_km() * self._pace_seconds())
        dt0 = self.startEdit.dateTime()
        end = dt0.addSecs(secs)
        slots = self._valid_slots()
        warn = ""
        if slots:
            _txt = swcli.fmt_valid_times(slots)
            ok0, _m0 = swcli.check_start_in_valid_times(
                int(dt0.toMSecsSinceEpoch()), slots)
            ok1, _m1 = swcli.check_start_in_valid_times(
                int(end.toMSecsSinceEpoch()), slots)
            if not ok0:
                warn = "⚠ 起跑不在本校时段 %s · " % _txt
            elif not ok1:
                warn = "⚠ 预计结束会超出本校时段 %s · " % _txt
        self.startHint.setText("%s预计结束 %s" % (warn, end.toString("MM-dd HH:mm:ss")))
        self.startHint.setObjectName("no" if warn else "hint")
        self._repolish(self.startHint)
        self._update_rule_hint()

    def _on_now_time(self, *_a, **kw):
        quiet = bool(kw.get("quiet"))
        self.startEdit.setDateTime(self._nearest_valid_time())
        self._update_start_hint()
        if not quiet:
            self._toast("已填入可跑时段内的过去时间（秒数随机，避免整分整秒）")

    def _nearest_valid_time(self):
        now = QDateTime.currentDateTime()
        cand = now.addSecs(-90)
        slots = self._valid_slots()
        if not slots:
            h = now.time().hour()
            if 6 <= h < 22 or (h == 22 and now.time().minute() < 30):
                return cand
            t = now.addDays(-1 if h < 6 else 0)
            t.setTime(QTime(19, 20 + random.randint(0, 25), random.randint(0, 59)))
            return t
        ok0, _m = swcli.check_start_in_valid_times(int(cand.toMSecsSinceEpoch()), slots)
        if ok0:
            return cand

        best = None
        for s in slots:
            try:
                hh, mm = [int(x) for x in str(s["end"]).split(":")[:2]]
            except (KeyError, ValueError):
                continue
            c = QDateTime(now.date(), QTime(hh, mm, 0)).addSecs(-20 * 60)
            if c >= now:                      
                c = c.addDays(-1)
            if best is None or c > best:
                best = c
        return best or cand

    def _on_auto_config(self):
        self.autoCfgBtn.setEnabled(False)
        self.autoCfgBtn.setText("计算中…")
        self._bg(gui.auto_config, self._after_auto_config, busy=True,
                 err=lambda m: (self.autoCfgBtn.setEnabled(True),
                                self.autoCfgBtn.setText("一键设置（按历史平均）"),
                                self._toast("一键设置失败：" + m, "err")))

    def _after_auto_config(self, res):
        self.autoCfgBtn.setEnabled(True)
        self.autoCfgBtn.setText("一键设置（按历史平均）")
        if not res.get("ok"):
            self._toast(res.get("msg") or "一键设置失败")
            return

        if res.get("dist_km"):
            try:
                self.distBox.setValue(float(res["dist_km"]))
            except Exception:
                pass
        if res.get("pace"):
            self.paceBox.setEditText(str(res["pace"]))
        if res.get("start"):
            dt = QDateTime.fromString(str(res["start"]), "yyyy-MM-dd HH:mm:ss")
            if dt.isValid():
                self.startEdit.setDateTime(dt)
        self._update_pace_total()
        self.autoCfgHint.setText("已按历史平均生成：距离 %.2f km · 配速 %s · 起跑 %s%s"
                                 % (self.distBox.value(), self.paceBox.currentText(),
                                    self.startEdit.dateTime().toString("MM-dd HH:mm:ss"),
                                    (" · " + str(res.get("note"))) if res.get("note") else ""))
        self.autoCfgHint.show()
        self._toast("已按历史平均一键设置")



    def _pace_secs(self):
        txt = str(self._pace_text() or "").strip()
        try:
            if ":" in txt:
                a, b = txt.split(":", 1)
                return float(a) * 60 + float(b)
            if "'" in txt:
                a, b = txt.split("'", 1)
                return float(a) * 60 + float(str(b).replace('"', "").strip() or 0)
            v = float(txt)
            return v if v > 60 else v * 60
        except Exception:
            return None

    def _route_brief(self, route_file):
        name = os.path.basename(route_file or "")
        km, closed = None, None
        try:
            import swmode
            d = gui.route_load(route_file) or {}
            if d.get("ok"):
                name = d.get("name") or name
                closed = bool(d.get("closed"))
                pts = d.get("points") or []
                if len(pts) >= 2:
                    km = swmode.route_length_m(pts, closed) / 1000.0
        except Exception:
            pass
        return name, km, closed

    def _confirm_run(self, rows, notes=None, title="确认提交这次跑步记录？",
                     subtitle="下面是要提交的参数，核对无误再点“确认提交”。",
                     ok_text="确认提交") -> bool:
        dlg = QDialog(self)
        dlg.setObjectName("confirmDlg")
        dlg.setWindowTitle(title.rstrip("？?"))
        dlg.setModal(True)


        try:
            _scr = self.screen() or QApplication.primaryScreen()
            _av = _scr.availableGeometry() if _scr else None
        except Exception:
            _av = None
        if _av is not None and _av.width() > 400:
            _maxw = max(560, min(780, int(_av.width() * 0.72)))
        else:
            _maxw = 660
        _valw = max(280, _maxw - 200)          
        _w = min(_maxw, 660)
        dlg.setMinimumWidth(min(560, _maxw))
        dlg.setFixedWidth(_w)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("kvTitle")
        t.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        v.addWidget(t)
        sub = QLabel(subtitle)
        sub.setObjectName("kvSub")
        sub.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        v.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        r = 0
        for item in rows:
            key, val = item[0], item[1]
            warn = bool(item[2]) if len(item) > 2 else False
            k = QLabel(str(key))
            k.setObjectName("kvKey")
            k.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            w = QLabel(str(val))
            w.setObjectName("kvValWarn" if warn else "kvVal")
            w.setWordWrap(True)
            w.setMaximumWidth(_valw)            
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(k, r, 0)
            grid.addWidget(w, r, 1)
            r += 1
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(1, min(420, _valw))   




        body = QWidget()
        body.setObjectName("confirmBody")
        body.setStyleSheet("background:transparent;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 8, 0)      
        bl.setSpacing(0)
        bl.addLayout(grid)
        bl.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("confirmScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setWidget(body)
        try:
            scroll.viewport().setAutoFillBackground(False)
        except Exception:
            pass


        _body_w = max(200, _w - 70)
        body.setMinimumWidth(_body_w)
        try:
            _body_h = bl.totalHeightForWidth(_body_w)
        except Exception:
            _body_h = -1
        if _body_h < 0:
            _body_h = body.sizeHint().height()

        scroll.setFixedHeight(120)             
        v.addWidget(scroll, 1)
        if notes:
            lab = QLabel("⚠  " + "\n⚠  ".join(str(x) for x in notes))
            lab.setObjectName("kvNote")
            lab.setWordWrap(True)
            lab.setMaximumWidth(_maxw - 44)     
            v.addWidget(lab)
        sep = QFrame()
        sep.setObjectName("kvSep")
        sep.setFrameShape(QFrame.Shape.HLine)
        v.addWidget(sep)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        no = QPushButton("取消")
        no.setObjectName("noBtn")
        no.setAutoDefault(False)
        ok = QPushButton(ok_text)
        ok.setObjectName("okBtn")
        ok.setDefault(True)
        row.addWidget(no)
        row.addWidget(ok)
        v.addLayout(row)


        try:
            _av_h = int(_av.height()) if _av is not None else 900
        except Exception:
            _av_h = 900
        _max_h = max(360, min(int(_av_h * 0.78), 860))
        dlg.resize(_w, 220)
        dlg.adjustSize()
        _chrome_h = max(80, dlg.height() - scroll.height())
        _avail_h = max(100, _max_h - _chrome_h)
        scroll.setFixedHeight(max(60, min(_body_h, _avail_h)))
        dlg.adjustSize()
        no.clicked.connect(dlg.reject)
        ok.clicked.connect(dlg.accept)
        try:
            ok.setFocus(Qt.OtherFocusReason)
        except Exception:
            pass
        return dlg.exec() == QDialog.Accepted

    def _on_run(self):
        sess = gui.swcli.load_session()
        if not sess.get("token"):
            self._toast("未登录：请先登录再提交")
            return



        try:
            import swmode
            swmode.save_settings({
                "start_mode": "",       
                "deliver_mode": 2,      
            })
        except Exception:
            pass


        try:
            import swobs
            swobs.set_tail_gray(self.colorBox.currentData() != "all_green")
        except Exception:
            pass

        self._save_acct_params()
        mode = self.modeBox.currentData()
        dist = self.distBox.value()
        shape = self.shapeBox.currentData()
        pace = self._pace_text()

        weight = DEFAULT_WEIGHT_KG
        force = self.forceChk.isChecked()

        ele_base = self._ele_base()


        route_file = self.routeBox.currentData() or ""
        points_json = (self._points_snapshot or "") if route_file else ""


        start = self.startEdit.dateTime().toString("yyyy-MM-dd HH:mm:ss")


        rows = [("模式", "计分跑（需经过打卡点）" if mode == "score"
                 else "自由跑（校园围墙内）")]
        notes = []
        est_km = None
        if route_file:
            _rn, _rkm, _rclosed = self._route_brief(route_file)
            _shape = ("闭环" if _rclosed else "开放折线") if _rclosed is not None else ""
            rows.append(("自定义路线", ("%s（%s）" % (_rn, _shape)) if _shape else _rn))
            if _rkm:
                est_km = _rkm
                rows.append(("距离", "%.2f km（按画线长度，不用填距离）" % _rkm))
            else:
                rows.append(("距离", "按画线长度（生成后才知道）"))
        else:
            est_km = float(dist)
            rows.append(("距离", "%.2f km" % dist))
            rows.append(("轨迹形状", self.shapeBox.currentText() or "-"))
        rows.append(("配速", "%s /公里" % pace))
        _pk = self._pace_secs()
        est_sec = int(round(est_km * _pk)) if (est_km and _pk) else None
        if est_sec:
            rows.append(("预计用时", "%d 分 %02d 秒" % (est_sec // 60, est_sec % 60)))
        rows.append(("开始时间", start))
        if est_sec:
            _end = self.startEdit.dateTime().addSecs(est_sec)
            rows.append(("预计结束", _end.toString("yyyy-MM-dd HH:mm:ss")))
        rows.append(("海拔基线", ("%g m（自定义）" % ele_base) if ele_base is not None
                     else "自动（29~45m 真机标定）"))
        try:
            _cs = gui.campus_state() or {}
            if _cs.get("lat") and _cs.get("lon"):
                rows.append(("校区", "%s（%.5f, %.5f）"
                             % (_cs.get("campus") or "-", _cs["lat"], _cs["lon"])))
            else:
                rows.append(("校区", "未设置（提交时用登录返回的校区）"))


            if _cs.get("city"):
                rows.append(("记录地址", "%s（%s）"
                             % (_cs["city"], _cs.get("city_src") or "校区配置")))
            elif _cs.get("logged"):
                rows.append(("记录地址", "未能识别城市（将退回设备档案城市，"
                                         "可在「地图选点」里手填城市名）", True))
        except Exception:
            rows.append(("校区", "-"))
        if mode == "score":
            if points_json:
                rows.append(("打卡点", "已预取快照（%s）" % os.path.basename(points_json)))
            elif route_file:
                rows.append(("打卡点", "未预取：提交时才拉，可能和画线时看到的不是同一批", True))
                if self.snapChk.isChecked():
                    notes.append("计分跑用手画路线：建议先点“预取打卡点”，"
                                 "否则本次吸附的点和下发的点可能不是同一批。")
                else:
                    notes.append("手画路线没预取打卡点：提交时才拉取；"
                                 "吸附已关闭，本次只按你画的线判断有没有穿过。")
            else:
                rows.append(("打卡点", "提交时自动拉取（每次随机下发一组）"))
            if route_file:
                _snap_on = self.snapChk.isChecked()
                rows.append(("打卡点吸附",
                             "开启（线会轻微拉向打卡点）" if _snap_on
                             else "已关闭：完全按画的线跑，打不到点会被拦", not _snap_on))
                if not _snap_on:
                    notes.append("已关闭打卡点吸附：只按你画的线跑。若线没穿过打卡点，"
                                 "提交会被拦（除非勾“强制提交”）。")
        if force:
            rows.append(("强制提交", "已勾选：打卡点没全过也照样提交", True))
            notes.append("“强制提交”已勾选，打卡点判定失败不会被拦截。")





        try:
            _rbad, _rwarn, _ = self._rule_check(
                dist_km=est_km, pace_s=self._pace_secs())
            for _m in _rbad:
                notes.append(_m + "　→ 提交后很可能被判无效")
            for _m in _rwarn:
                if _m not in notes and not any(_m in _x for _x in notes):
                    notes.append(_m)
            if _rbad:
                rows.append(("本校规则", "不符合 %d 项（见下方提醒）" % len(_rbad), True))
            elif _rwarn:
                rows.append(("本校规则", "有 %d 条提醒（见下方）" % len(_rwarn), True))
            else:
                rows.append(("本校规则", "时段 / 里程 / 配速 均符合"))
        except Exception as _e:
            _trace("本校规则复核失败：%r" % (_e,))



        _args = dict(mode=mode, dist=dist, start=start, pace=pace,
                     weight=weight, force=force, shape=shape,
                     route=(route_file or None),
                     points_json=(points_json or None),
                     ele_base=ele_base, snap=self.snapChk.isChecked())




        _pv_on = bool((getattr(self, "_prefs", {}) or {}).get(
            "preview_before_submit", True))
        if not _pv_on:
            _pn = list(notes) + [
                "预演已关闭：确认框里是请求参数，实际生成的里程 / 配速可能略有出入。"
                "想先看真数，到 设置 → 通用设置 打开「提交前预演」。"]
            try:
                ok = self._confirm_run(rows, _pn)
            except Exception as e:
                _trace("确认框异常，退回系统确认框：%r" % (e,))
                ok = (QMessageBox.question(
                    self, "确认提交跑步记录",
                    "确认提交这次跑步记录？\n\n" +
                    "\n".join("%s：%s" % (r[0], r[1]) for r in rows[:8]),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    == QMessageBox.Yes)
            if not ok:
                self._toast("已取消（没有发送任何数据）")
                return
            self._start_submit(_args, None)
            return






        self.runBtn.setEnabled(False)
        self.runBtn.setText("⏳  预演中…")
        self.stageLbl.setText("正在生成轨迹（只预演，不发送）…")
        self.stageLbl.show()
        _pv_path = os.path.join(paths.data_dir(), "_preview.json")
        self._pending_preview = (_args, rows, notes, _pv_path)
        self._bg(lambda: gui.do_run(
                     mode, dist, start, "", pace, weight, force, "",
                     None, None, shape=shape,
                     route=(route_file or None),
                     points_json=(points_json or None),
                     ele_base=ele_base,
                     snap=self.snapChk.isChecked(),
                     preview_out=_pv_path),
                 self._after_preview, busy=True, err=self._preview_failed)


    def _after_preview(self, res):
        self.stageLbl.hide()
        self.runBtn.setEnabled(True)
        self.runBtn.setText("🏃  提交跑步记录")
        pend = getattr(self, "_pending_preview", None)
        if not pend:
            return
        args, rows, notes, pv_path = pend
        res = res or {}
        if not res.get("ok"):
            log = res.get("log") or []
            reason = _explain_fail(log[-1] if log else "预演失败")
            self._toast("预演失败：" + str(reason)[:140], "err", 8000)
            return
        pv = res.get("preview") or {}
        if not pv:

            self._toast("预演结果读取失败，按参数直接提交", "warn", 5000)
        else:
            self._merge_preview(rows, pv, args)


        try:
            _lines = []
            for _x in (res.get("log") or []):
                _lines.extend(str(_x).splitlines())
            _fzline = next((l.strip() for l in _lines if "[冻结] ⚠" in l), "")
            if _fzline:
                _why = _fzline.split("⚠", 1)[-1].split("（freezeRunTime")[0].strip()

                _why = _why.replace("账号处于跑步冻结期，", "").strip() or _why
                _allowed = any("已放行" in l for l in _lines)
                notes = list(notes) + [
                    ("该账号处于跑步冻结期（%s）。当前设置已允许冻结期提交，"
                     "点确认后会真的发出去 —— 冻结期内提交有被判违规的风险，请自行确认。"
                     % _why) if _allowed else
                    ("该账号处于跑步冻结期（%s）。真实 App 此时「开始跑步」按钮是"
                     "禁用的，冻结期内提交会被判违规；现在点确认会被拦下。"
                     "确实要提交，到 设置 → 通用设置 → 勾选「冻结期允许提交」。"
                     % _why)]
            _bad = [l.strip() for l in _lines
                    if l.strip().startswith("✗")]
            if _bad:
                _names = []
                for _l in _bad:
                    _parts = _l.split()
                    if len(_parts) >= 2:
                        _names.append(_parts[1])
                notes = list(notes) + [
                    "提交前自检有 %d 项没通过（%s）。现在点确认会被拦下；"
                    "确实要发，到 设置 → 通用设置 关掉「提交前自检」，"
                    "或提交时勾选“强制提交”。"
                    % (len(_bad), "、".join(_names[:4]) or "-")]
        except Exception as _e:
            _trace("预演提示注入失败：%r" % (_e,))
        try:
            ok = self._confirm_run(rows, notes)
        except Exception as e:
            _trace("确认框异常，退回系统确认框：%r" % (e,))
            try:
                ok = (QMessageBox.question(
                    self, "确认提交跑步记录",
                    "确认提交这次跑步记录？\n\n" +
                    "\n".join("%s：%s" % (r[0], r[1]) for r in rows[:8]),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    == QMessageBox.Yes)
            except Exception:
                ok = False
        if not ok:
            self._toast("已取消（没有发送任何数据）")
            return

        self._start_submit(args, (pv_path if pv else None))

    def _preview_failed(self, msg):
        self.stageLbl.hide()
        self.runBtn.setEnabled(True)
        self.runBtn.setText("🏃  提交跑步记录")
        self._toast("预演失败：" + _explain_fail(str(msg))[:140], "err", 8000)

    def _merge_preview(self, rows, pv, args):
        try:
            km = float(pv.get("total_dis") or 0) / 1000.0
            sec = int(pv.get("total_time") or 0)
            steps = int(pv.get("total_steps") or 0)
            n_bytes = int(pv.get("body_bytes") or 0)
        except (TypeError, ValueError):
            return

        for i, r in enumerate(rows):
            if r and r[0] == "距离":
                try:
                    req = float(args.get("dist") or 0)
                    txt = "%.2f km（请求 %.2f）" % (km, req)
                except (TypeError, ValueError):
                    txt = "%.2f km" % km
                rows[i] = (("距离", txt) + tuple(r[2:]))
                break
        head = [("实际生成", "%.2f km · %d 分 %02d 秒 · %d 步"
                 % (km, sec // 60, sec % 60, steps))]
        if (args.get("mode") or "") == "score":
            n = pv.get("points_count")
            if n:
                head.append(("打卡点", "%s 个（已全部写进五点）" % n))
            else:
                head.append(("打卡点", "没拿到打卡点 —— 计分跑会被拦", True))



        _addr = str(pv.get("address") or "").strip()
        head.append(("记录地址", _addr) if _addr else
                    ("记录地址", "空 —— App 详情页不会显示地点", True))
        head.append(("报文", "%s 字节" % n_bytes))
        rows[0:0] = head

    def _start_submit(self, args, resume_path):
        self.runBtn.setEnabled(False)
        self.runBtn.setText("⏳  提交中…")
        self.stageLbl.setText("正在生成轨迹并提交，请勿关闭窗口…（可到“日志”页看实时进度）")
        self.stageLbl.show()
        self._run_secs = 0
        self.runChip.setText("提交中 0s")
        self.runChip.show()
        self._run_timer.start(1000)
        self._bg(lambda: gui.do_run(
                     args["mode"], args["dist"], args["start"], "",
                     args["pace"], args["weight"], args["force"], "",
                     None, None, shape=args["shape"],
                     route=args["route"], points_json=args["points_json"],
                     ele_base=args["ele_base"], snap=args["snap"],
                     resume=resume_path),
                 lambda res: self._after_run(res), busy=True,

                 err=self._run_failed)

    def _run_failed(self, msg):
        self._run_timer.stop()
        self.runChip.hide()
        self.runBtn.setEnabled(True)
        self.runBtn.setText("🏃  提交跑步记录")
        self.stageLbl.hide()
        self._toast("提交失败：" + msg, "err", 8000)

    def _tick_run(self):
        self._run_secs += 1
        self.runChip.setText("提交中 %ds" % self._run_secs)
        if self._run_secs in (30, 60, 120, 300, 600):
            self.stageLbl.setText("仍在提交中…已等待 %d 秒（生成轨迹 + OBS 上传较慢属正常）"
                                  % self._run_secs)

    def _after_run(self, res):
        self._run_timer.stop()
        self.runChip.hide()
        self.runBtn.setEnabled(True)
        self.runBtn.setText("🏃  提交跑步记录")
        self.stageLbl.hide()
        if res.get("ok"):
            self._verify_run_landed(res)
        else:

            log = res.get("log") or []
            reason = _explain_fail(res.get("msg")
                                   or (log[-1] if log else "提交失败"))
            self._toast("提交失败：" + str(reason)[:160])

        self._on_now_time(quiet=True)
        self._bg(gui.get_snapshot, self._after_refresh)

    def _verify_run_landed(self, res):
        day = str(res.get("date") or "")
        before = res.get("today_before")
        verdict = str(res.get("verdict") or "")
        if not day or before is None:
            self._toast("提交成功 ✓" + ("（%s）" % verdict if verdict else ""))
            return
        self._toast("提交成功，正在核对记录…", "ok", 2500)

        def work():
            time.sleep(1.8)              
            try:
                import run_all
                return run_all.fetch_existing_records(verbose=False)
            except Exception:
                return None

        def done(recs):
            if recs is None:
                self._toast("提交已发出，但核对时查询失败，"
                            "请稍后到“记录”页确认", "warn", 9000)
                return
            n = sum(1 for x in recs if str(x.get("date")) == day)
            if n > int(before):


                if verdict.startswith("不达标"):
                    self._toast("记录已入库（%s 共 %d 条），但判定为「%s」，"
                                "这条不计入成绩 —— 原因见运行日志"
                                % (day, n, verdict), "err", 12000)
                elif "异常" in verdict:
                    self._toast("记录已入库（%s 共 %d 条），但服务端标记「%s」"
                                % (day, n, verdict), "warn", 10000)
                else:
                    self._toast("提交成功，记录已入库（%s 共 %d 条）" % (day, n),
                                "ok", 5000)
            elif not recs:
                self._toast("提交已发出，但记录列表拉回来是空的"
                            "（可能网络问题），请稍后确认", "warn", 9000)
            else:
                self._toast("接口返回成功，但 %s 的记录仍是 %d 条 —— "
                            "可能被服务端丢弃，请到官方 App 核对"
                            % (day, n), "err", 12000)

        self._bg(work, done, idle=True)


    def _reload_routes(self, *a):
        _trace("_reload_routes 开始")
        try:
            keep = self.routeBox.currentData() or ""
        except Exception:
            keep = ""
        try:
            res = gui.routes_list()
            items = res.get("items") or []
        except Exception as e:
            items = []
            self._toast("读取路线库失败：%s" % str(e)[:100], "err", 6000)
        self.routeBox.blockSignals(True)
        try:
            self.routeBox.clear()
            self.routeBox.addItem("（不使用：按参数生成）", "")
            for it in items:
                km = float(it.get("distance_m") or 0) / 1000.0


                _kind = ("操场混合" if it.get("kind") == "track"
                         else ("闭环" if it.get("closed") else "开放"))
                lbl = "%s · %.2fkm · %s" % (it.get("name") or "未命名", km, _kind)
                self.routeBox.addItem(lbl, it.get("file") or "")


                self.routeBox.setItemData(self.routeBox.count() - 1, km,
                                          Qt.UserRole + 1)
            idx = self.routeBox.findData(keep) if keep else 0
            self.routeBox.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.routeBox.blockSignals(False)
        _trace("_reload_routes 完成，items=%d" % len(items))
        self._on_route_changed()

    def _route_km(self):
        if not hasattr(self, "routeBox"):
            return 0.0
        try:
            if not (self.routeBox.currentData() or ""):
                return 0.0
            km = self.routeBox.itemData(self.routeBox.currentIndex(), Qt.UserRole + 1)
            return max(0.0, float(km or 0))
        except Exception:
            return 0.0

    def _effective_distance_km(self):
        km = self._route_km()
        if km > 0:
            return km
        try:
            return float(self.distBox.value())
        except Exception:
            return 0.0

    def _on_route_changed(self, *a):
        path = self.routeBox.currentData() or ""
        has = bool(path)

        if hasattr(self, "distBox"):
            self.distBox.setEnabled(not has)
        if hasattr(self, "shapeBox"):
            self.shapeBox.setEnabled(not has)

        if hasattr(self, "routeEditBtn"):
            self.routeEditBtn.setEnabled(has)
        self._sync_snap_hint()


        try:
            self._update_pace_total()
        except Exception as _e:
            _trace("路线切换后重算用时失败：%r" % (_e,))

        self._refresh_run_map()

    def _sync_snap_hint(self, *a):
        if not hasattr(self, "snapChk"):
            return
        has = bool(self.routeBox.currentData() or "")
        self.snapChk.setEnabled(has)
        self._push_preview("RP.setSnap(%s,%s);" % (
            "true" if has else "false",
            "true" if self.snapChk.isChecked() else "false"))

    def _fit_run_map(self):
        view = getattr(self, "runMap", None)
        if view is None or not getattr(self, "_run_map_ready", False):
            self._toast("右栏地图还没准备好，稍等一下再试", "warn")
            return

        def _cb(ok):
            if not ok:
                self._toast("地图上还没有路线可回", "warn")

        try:
            view.page().runJavaScript(
                "(function(){try{return (window.RP&&RP.fitRoute)?RP.fitRoute():false;}"
                "catch(e){return false;}})()", _cb)
        except Exception as _e:
            _trace("回到路线失败：%r" % (_e,))

    def _set_points_busy(self, on):
        b = getattr(self, "pointsBtn", None)
        if b is None:
            return
        b.setEnabled(not on)
        b.setText("预取中…" if on else "预取打卡点")

    def _edit_route(self):
        try:
            path = self.routeBox.currentData() or ""
        except Exception:
            path = ""
        if not path:
            self._toast("先在上面选一条自定义路线，再点“编辑”", "warn")
            return
        self._open_route_page(path)

    def _route_drawn(self, name, payload, closed):
        try:
            obj = json.loads(payload or "{}")
        except Exception as e:
            self._toast("路线数据解析失败：%s" % str(e)[:80], "err", 6000)
            return
        pts = obj.get("points") or []
        cl = bool(obj.get("closed", closed))
        meta = obj.get("meta") if isinstance(obj.get("meta"), dict) else None
        if len(pts) < 3:
            self._toast("这条路线的拐点不足 3 个，请重新画", "err", 6000)
            return
        res = gui.route_save(str(name or "手画路线"), pts, cl, meta)
        if not res.get("ok"):
            self._toast("保存路线失败：%s" % str(res.get("msg"))[:100], "err", 6000)
            return
        self._reload_routes()
        idx = self.routeBox.findData(res.get("file") or "")
        if idx >= 0:
            self.routeBox.setCurrentIndex(idx)
        self._toast("已选中“%s”（%d 个拐点，%s）—— 去「跑步」页提交即可"
                    % (res.get("name") or name, len(pts), "闭环" if cl else "开放"))

    def _on_prefetch_points(self):
        self._push_preview('RP.setPointsBusy(true);')
        self._set_points_busy(True)
        self.cpLbl.setText("打卡点：获取中…")

        def _done(res):
            self._push_preview('RP.setPointsBusy(false);')
            self._set_points_busy(False)
            if not res.get("ok"):
                self.cpLbl.setText("打卡点：未取到")
                self._toast("预取打卡点失败：%s" % str(res.get("msg"))[:100], "err", 8000)
                return
            pts = res.get("points") or []
            blocked = [p for p in pts if not p.get("lat")]
            self._points_snapshot = res.get("file") or ""


            _cur = int(res.get("count") or 0)
            _pool = int(res.get("pool_count") or len(pts))
            if _pool > _cur > 0:
                self.cpLbl.setText("打卡点：整池 %d 个（本次 %d）" % (_pool, _cur))
            else:
                self.cpLbl.setText("打卡点：%d 个（%s）"
                                   % (len(pts), "缓存" if res.get("stale") else "已更新"))
            msg = "已取到 %d 个打卡点" % len(pts)
            if _pool > _cur > 0:
                msg += "（本次下发 %d 个，池内另有 %d 个历史点）" % (_cur, _pool - _cur)
            if _cur > 0:



                _has_id = any(p.get("seq_src") == "id" for p in pts)
                msg += ("；地图上 1~%d 是点位编号顺序" % _cur if _has_id
                        else "；地图上 1~%d 是下发顺序（服务端未给编号）" % _cur)
            if res.get("stale"):
                msg += "（用的是缓存，可能过期）"
            if blocked:
                msg += "，其中 %d 个坐标不可用" % len(blocked)
            self._toast(msg)


            self._focus_route_points()

        def _err(m):
            self._push_preview('RP.setPointsBusy(false);')
            self._set_points_busy(False)
            self.cpLbl.setText("打卡点：未取到")
            self._toast("预取打卡点失败：" + str(m)[:120], "err", 8000)

        self._bg(lambda: gui.points_preview(force=True), _done, busy=False, err=_err)


    def _map_query(self, *, embed=False, draw=False, route=""):
        qs = []
        if embed:
            qs.append("embed=1")
        if draw:
            qs.append("draw=1")
        if route:
            qs.append("route=%s" % urllib.parse.quote(str(route), safe=""))


        try:
            _lo = int(float((getattr(self, "_policy", None) or {})
                            .get("min_distance") or 0))
            if _lo > 0:
                qs.append("min=%d" % _lo)
        except (TypeError, ValueError):
            pass
        try:
            import swmode as _sm
            qs.append("max=%d" % int(round(float(_sm.DRAWN_MAX_KM) * 1000)))
        except Exception:
            pass
        qs.append("theme=%s" % ("dark" if getattr(self, "_theme", "light") == "dark"
                                else "light"))
        return "&".join(qs)


    _CAMPUS_SRC_LBL = {
        "account-override": "上次为这个账号保存的坐标",
        "override": "手动校准过的坐标",
        "library": "共享校区库里存的坐标",
        "library-name": "共享校区库（按校名命中）",
        "known": "内置校区表（预置坐标，可能不够精确）",
        "server-fence": "服务端围栏中心（自动计算）",
    }

    def _open_campus_picker(self):
        try:
            logged = bool(gui.swcli.load_session().get("token"))
        except Exception:
            logged = False
        if not logged:
            self._toast("未登录：自动获取要先登录，先按手动选点打开", "warn", 5000)
            self._manual_campus_picker()
            return

        btn = getattr(self, "mapBtn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText("获取中…")

        def _restore():
            if btn is not None:
                btn.setEnabled(True)
                btn.setText("地图选点")

        def _done(st):
            _restore()
            st = st if isinstance(st, dict) else {}
            lat, lon = st.get("lat"), st.get("lon")
            if lat is None or lon is None:
                _src = str(st.get("source") or "")
                _why = "服务端没给围栏/坐标" if _src in ("no-coord", "") else _src
                self._toast("没自动取到校区坐标（%s），改用手动选点" % _why,
                            "warn", 6000)
                self._manual_campus_picker()
                return
            self._ask_campus_auto(st)

        def _err(m):
            _restore()
            self._toast("自动获取校区坐标失败：%s；改用手动选点" % str(m)[:80],
                        "warn", 6000)
            self._manual_campus_picker()

        self._toast("正在自动获取校区坐标…")
        self._bg(lambda: gui.campus_state(), _done, busy=False, err=_err)

    def _ask_campus_auto(self, st):
        try:
            lat = float(st.get("lat"))
            lon = float(st.get("lon"))
        except (TypeError, ValueError):
            self._manual_campus_picker()
            return
        name = str(st.get("campus") or "本校区")
        city = str(st.get("city") or "")
        src = str(st.get("source") or "")
        src_lbl = self._CAMPUS_SRC_LBL.get(src, "自动识别")
        box = QMessageBox(self)
        box.setObjectName("confirmDlg")
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("地图选点")
        box.setText("已自动获取校区坐标")
        box.setInformativeText(
            "%s%s\n%.6f, %.6f\n来源：%s\n\n要直接用这个坐标，还是手动在地图上调整？"
            % (name, ("（%s）" % city) if city else "", lat, lon, src_lbl))
        use = box.addButton("用这个坐标", QMessageBox.AcceptRole)
        man = box.addButton("手动选点", QMessageBox.RejectRole)
        box.setDefaultButton(use)
        box.exec()
        if box.clickedButton() is man:
            self._manual_campus_picker()
            return

        if src in ("account-override", "override", "library", "library-name"):
            self._toast("校区坐标已在用：%s（%s）" % (name, src_lbl))
            self._refresh_run_map()
            return


        def _saved(res):
            if not (res or {}).get("ok"):
                self._toast("保存校区坐标失败：%s"
                            % str((res or {}).get("msg"))[:100], "err", 6000)
                return
            self._campus_saved(name, lat, lon, city)

        self._bg(lambda: gui.save_campus({"unid": st.get("unid"), "name": name,
                                          "city": city, "lat": lat, "lon": lon}),
                 _saved, busy=False,
                 err=lambda m: self._toast("保存校区坐标失败：" + str(m)[:100],
                                           "err", 6000))

    def _manual_campus_picker(self):
        self._pendingCampus = True
        try:
            self._go(2)
            self._ensure_route_view()
        except Exception as _e:
            _trace("打开地图选点失败：%r" % (_e,))
            return
        self._expand_campus_fold()

    def _expand_campus_fold(self):
        if not getattr(self, "_pendingCampus", False):
            return
        view = getattr(self, "_routeView", None)
        if view is None or not getattr(self, "_routeReady", False):
            return
        self._pendingCampus = False
        try:
            view.page().runJavaScript("expandCampus();")
        except Exception as _e:
            _trace("展开校区坐标失败：%r" % (_e,))

    def _on_map_pick(self, draw=False):
        shot_mode = getattr(self, "_shot_mode", False)
        logged = bool(gui.swcli.load_session().get("token"))
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebChannel import QWebChannel
        except ImportError as e:
            self._manual_campus_dialog(
                "当前环境的 QtWebEngine 不可用（%s），请手动填写经纬度。" % str(e)[:80])
            return
        try:
            map_port = _ensure_map_server()
        except Exception as e:
            self._manual_campus_dialog(
                "地图服务启动失败（%s），请手动填写经纬度。" % str(e)[:80])
            return

        dlg = QDialog(self)
        dlg.setObjectName("mapDlg")
        dlg.setWindowTitle("地图选点 · 画跑步路线" if draw else "地图选点 · 保存校区坐标")



        try:
            _pg = self.geometry()
        except Exception:
            _pg = None
        if _pg is not None and _pg.width() > 400 and _pg.height() > 300:
            _dw, _dh = _pg.width(), _pg.height()
        else:                                   
            try:
                _scr = self.screen() or QApplication.primaryScreen()
                _av = _scr.availableGeometry() if _scr else None
            except Exception:
                _av = None
            if _av is not None and _av.width() > 200 and _av.height() > 200:
                _dw = max(1000, min(_av.width() - 40, int(_av.width() * 0.86)))
                _dh = max(700, min(_av.height() - 40, int(_av.height() * 0.90)))
            else:
                _dw, _dh = 1280, 900
        try:
            _maxed = bool(self.isMaximized())
        except Exception:
            _maxed = False
        dlg.resize(_dw, _dh)
        try:
            dlg.setSizeGripEnabled(True)
            dlg.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        except Exception:
            pass
        try:                      
            if _maxed:
                dlg.setWindowState(Qt.WindowMaximized)
            elif _pg is not None:
                dlg.move(_pg.x(), _pg.y())
        except Exception:
            pass
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        if not logged:


            tip = QLabel("未登录：可以先浏览选点，保存校区坐标需要先登录。")
            tip.setObjectName("pickOut")
            tip.setAlignment(Qt.AlignCenter)
            lay.addWidget(tip)
        try:
            view = QWebEngineView(dlg)
        except Exception as e:
            dlg.deleteLater()
            self._manual_campus_dialog(
                "地图组件初始化失败（%s），请手动填写经纬度。" % str(e)[:80])
            return
        lay.addWidget(view, 1)
        _qs = []
        if shot_mode:
            _qs.append("selftest=1")


        _cur = ""
        if draw:
            try:
                _cur = self.routeBox.currentData() if hasattr(self, "routeBox") else ""
            except Exception:
                _cur = ""


        _qs.append(self._map_query(draw=draw, route=_cur))

        _theme_name = "dark" if getattr(self, "_theme", "light") == "dark" else "light"

        self._seal_web_view(view, _theme_name)



        self._map_ch = QWebChannel(view.page())
        self._map_bridge = MapBridge(self)
        self._map_ch.registerObject("bridge", self._map_bridge)
        view.page().setWebChannel(self._map_ch)
        view.load(QUrl(_page_url(map_port, "qt_map.html", "&".join(_qs))))

        def _on_load(ok):
            if not ok:
                self._toast("地图页加载失败（端口 %d），可在“日志”看详细错误" % map_port,
                            "err", 6000)

        try:
            view.loadFinished.connect(_on_load)
        except Exception:
            pass

        if shot_mode:
            self._map_dlg = dlg
            dlg.open()
            shot = os.path.join(paths.data_dir(), "_qt_shots", "v3_map.png")
            os.makedirs(os.path.dirname(shot), exist_ok=True)

            def _finish_map():
                try:
                    dlg.grab().save(shot)
                except Exception:
                    pass
                dlg.close()
                self.close()
                QApplication.instance().quit()

            QTimer.singleShot(15000, _finish_map)
            return
        try:
            dlg.exec()
        finally:
            try:
                view.page().setWebChannel(None)
            except Exception:
                pass
            self._map_ch = None
            self._map_bridge = None
            dlg.deleteLater()

    def _manual_campus_dialog(self, reason=""):
        st = {}
        try:
            st = gui.campus_state() or {}
        except Exception:
            st = {}
        if not st.get("logged"):
            self._toast("请先登录后再保存校区坐标", "err")
            return
        dlg = QDialog(self)
        dlg.setObjectName("mapDlg")
        dlg.setWindowTitle("手动输入校区坐标")
        dlg.setMinimumWidth(440)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)
        if reason:
            t = QLabel(reason)
            t.setObjectName("pickOut")
            t.setWordWrap(True)
            t.setAlignment(Qt.AlignCenter)
            v.addWidget(t)
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        name = QLineEdit(str(st.get("campus") or ""))
        city = QLineEdit(str(st.get("city") or ""))
        lat = QLineEdit("" if st.get("lat") is None else str(st.get("lat")))
        lon = QLineEdit("" if st.get("lon") is None else str(st.get("lon")))
        for i, (lb, wdg) in enumerate((("校区名", name), ("城市", city),
                                       ("纬度 WGS-84", lat), ("经度 WGS-84", lon))):
            g.addWidget(QLabel(lb), i // 2, (i % 2) * 2)
            g.addWidget(wdg, i // 2, (i % 2) * 2 + 1)
        v.addLayout(g)
        hint = QLabel("提示：手机地图上长按取到的就是 WGS-84（GPS 原始）坐标；"
                      "高德/腾讯地图显示的是 GCJ-02，需要偏移修正。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        btns = QHBoxLayout()
        cancel = QPushButton("取消")
        cancel.setProperty("kind", "gray")
        cancel.clicked.connect(dlg.reject)
        ok = QPushButton("保存")
        ok.setMinimumWidth(96)
        btns.addWidget(cancel)
        btns.addStretch(1)
        btns.addWidget(ok)

        def do_save():
            try:
                la = float(lat.text().strip())
                lo = float(lon.text().strip())
            except ValueError:
                self._toast("经纬度必须是数字，例如 23.2011 / 113.3345", "err")
                return
            res = gui.save_campus({"unid": st.get("unid") or 0,
                                   "name": name.text().strip(),
                                   "city": city.text().strip(),
                                   "lat": la, "lon": lo})
            if res.get("ok"):
                dlg.accept()
                self._campus_saved(name.text().strip(), la, lo, city.text().strip())
            else:
                self._toast("保存失败：" + str(res.get("msg") or "未知错误"), "err")

        ok.clicked.connect(do_save)
        v.addLayout(btns)
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()

    def _campus_saved(self, name, lat, lon, city):


        self._points_snapshot = ""
        if hasattr(self, "cpLbl"):
            self.cpLbl.setText("打卡点：未预取")
        self._toast("校区坐标已保存 ✓ 下次提交自动使用")
        self._refresh_all()
        self._refresh_run_map()


    def _on_rec_click(self, item):
        rrid = item.data(Qt.UserRole)
        if rrid is None:
            return

        r = self._find_record(rrid)
        if r is not None:
            self._show_detail_inline(r)

    def _on_stat_detail(self, item):
        rrid = item.data(Qt.UserRole)
        if rrid is None:
            return
        r = self._find_record(rrid)
        if r is None:
            return
        self._go(5)                  
        try:
            for i in range(self.recList.count()):
                it = self.recList.item(i)
                if it is not None and str(it.data(Qt.UserRole)) == str(rrid):
                    self.recList.setCurrentRow(i)
                    self.recList.scrollToItem(it)
                    break
        except Exception:
            pass
        self._show_detail_inline(r)

    @staticmethod
    def _fmt_ms(ms):
        if not ms:
            return "-"
        try:
            import datetime
            return datetime.datetime.fromtimestamp(
                float(ms) / 1000.0).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return str(ms)

    def _find_record(self, rrid):
        for x in (self._records or []):
            if str(x.get("rrid")) == str(rrid):
                return x
        return None

    def _fill_record_detail(self, v, r):
        km = (float(r.get("dist") or 0)) / 1000.0
        vkm = (float(r.get("validDis") or 0)) / 1000.0
        ok = r.get("complete") is not False
        tSec = int(r.get("time") or 0)
        durStr = self._dur(tSec)
        vtm = int(r.get("validTime") or 0)
        vdurStr = self._dur(vtm) if vtm else "-"
        paceStr = "-"
        if tSec > 0 and km > 0:

            p = int(round(tSec / km))
            paceStr = "%d:%02d" % (p // 60, p % 60)
        stf = (str(r.get("avgStepFreq")) + " 步/分") if r.get("avgStepFreq") else "-"
        ST = int(r.get("sportType") or 0)
        typeTxt = ("计分跑" if ST == 1 else
                   ("自由跑" if ST == 4 else ("户外跑" if ST == 6 else "未知")))
        note = ("计分跑须经过服务端打卡点，轨迹会覆盖各点。"
                if ST == 1 else
                "自由跑无打卡点、无实时曲线图表 —— 与真机 App 一致，仅展示上述数据。")

        head = QHBoxLayout()
        au = r.get("audit") or {}
        verdict = au.get("verdict") or ""
        if verdict == "达标（异常）":
            badge = QLabel("⚠ 数据达标 · 存在异常")
            badge.setObjectName("badgeWarn")
        elif verdict.startswith("不达标") or (not verdict and not ok):
            badge = QLabel("✗ 不达标" + ("（含异常）" if au.get("cheat") else ""))
            badge.setObjectName("badgeNo")
        else:
            badge = QLabel("✓ 已达标")
            badge.setObjectName("badgeOk")
        head.addWidget(badge)
        tag = QLabel(typeTxt)
        tag.setObjectName("pill")
        head.addWidget(tag)
        head.addStretch(1)
        v.addLayout(head)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        for val, lab in (("%.2f" % km, "总距离 km"), (durStr, "总用时"),
                         (paceStr, "平均配速 /km"), (stf, "平均步频")):
            c = QVBoxLayout()
            c.setSpacing(1)
            bv = QLabel(val)
            bv.setObjectName("big")
            bl = QLabel(lab)
            bl.setObjectName("bigSub")
            c.addWidget(bv)
            c.addWidget(bl)
            cards.addLayout(c)
        v.addLayout(cards)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        for k, val in (("开始时间", self._fmt_ms(r.get("start_ms"))),
                       ("结束时间", self._fmt_ms(r.get("stop_ms"))),
                       ("有效距离", ("%.2f km" % vkm) if r.get("validDis") else "-"),
                       ("有效用时", vdurStr),
                       ("记录编号", "#%s" % (r.get("rrid") or "-"))):
            lb = QLabel(k)
            lb.setObjectName("fld")
            form.addRow(lb, QLabel(val))
        v.addLayout(form)


        rules = (au.get("rules") or [])
        if rules:
            rlab = QLabel("规则核对（服务端判定）")
            rlab.setObjectName("fld")
            v.addWidget(rlab)



            rbox = QFrame()
            rbox.setObjectName("ruleBox")
            rlay = QVBoxLayout(rbox)
            rlay.setContentsMargins(0, 0, 0, 0)
            rlay.setSpacing(0)
            for i, x in enumerate(rules):
                ok = bool(x.get("ok"))
                rrow = QLabel("%s  %s · %s" % ("✓" if ok else "✗",
                                               x.get("label") or "",
                                               x.get("reason") or ""))
                rrow.setObjectName("ruleRow")
                rrow.setWordWrap(True)
                rrow.setProperty("ok", ok)
                rrow.setProperty("last", i == len(rules) - 1)
                self._repolish(rrow)
                rlay.addWidget(rrow)
            v.addWidget(rbox)
        else:
            tip2 = QLabel("未自检：点记录页右上角“自检”，可查看逐条规则（距离/时长/"
                          "打卡点/步频/配速）是否通过。")
            tip2.setObjectName("hint")
            tip2.setWordWrap(True)
            v.addWidget(tip2)

        hint = QLabel(note)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)

    def _show_record_detail(self, rrid):
        r = self._find_record(rrid)
        if r is None:
            self._toast("未找到该记录")
            return
        km = (float(r.get("dist") or 0)) / 1000.0

        dlg = QDialog(self)
        dlg.setWindowTitle("跑步详情 #%s" % (r.get("rrid") or "-"))
        dlg.setObjectName("helpDlg")
        dlg.resize(1140, 690)
        outer = QHBoxLayout(dlg)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(14)
        leftCol = QWidget()
        leftCol.setFixedWidth(520)
        v = QVBoxLayout(leftCol)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        outer.addWidget(leftCol, 0)

        self._fill_record_detail(v, r)
        v.addStretch(1)
        closeBtn = QPushButton("关闭")
        closeBtn.clicked.connect(dlg.accept)
        v.addWidget(closeBtn)


        outer.addWidget(self._record_track_card(dlg, r, km), 1)

        try:
            dlg.exec()
        finally:
            dlg.deleteLater()



    @staticmethod
    def _clear_layout(lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
                continue
            sub = it.layout()
            if sub is not None:
                MainWindow._clear_layout(sub)

    def _record_detail_card(self):
        self.detailTag = QLabel("未选择记录")
        self.detailTag.setObjectName("chip")
        f, v, _ = self._card("记录详情", right=self.detailTag)

        self.detailView = None
        self._dv_ready = False
        self._dv_queue = []
        self._dv_last = None          
        self._detail_seq = 0
        self._detail_rrid = None
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            port = _ensure_map_server()
            _tn = "dark" if getattr(self, "_theme", "light") == "dark" else "light"
            view = QWebEngineView(f)
            self._seal_web_view(view, _tn)
            view.loadFinished.connect(self._on_detail_view_loaded)
            view.load(QUrl(_page_url(port, "record_detail.html", "theme=" + _tn)))
            self.detailView = view
            v.addWidget(view, 1)
        except Exception as e:
            v.addWidget(self._hint("记录详情不可用（%s）。" % str(e)[:60]))
        return f

    def _on_detail_view_loaded(self, ok):
        self._dv_ready = bool(ok)
        if not ok:
            _trace("记录详情页加载失败")
            return

        self._sync_web_theme()
        for js in list(self._dv_queue):
            try:
                self.detailView.page().runJavaScript(js)
            except Exception:
                pass
        self._dv_queue.clear()
        if self._dv_last is not None:
            self._push_detail("RD.setRecord(%s);"
                              % json.dumps(self._dv_last, ensure_ascii=False))

    def _push_detail(self, js):
        view = getattr(self, "detailView", None)
        if view is None:
            return
        if getattr(self, "_dv_ready", False):
            try:
                view.page().runJavaScript(js)
                return
            except Exception as _e:
                _trace("记录详情 JS 执行失败：%r" % (_e,))
        self._dv_queue.append(js)

    def _detail_placeholder(self):
        try:
            self.detailTag.setText("未选择记录")
            self._dv_last = {"ok": False, "msg": "点左边任意一条记录看详细数据"}
            self._push_detail("RD.setRecord(%s);"
                              % json.dumps(self._dv_last, ensure_ascii=False))
        except Exception:
            pass

    def _show_detail_inline(self, r):
        if not r or not getattr(self, "detailView", None):
            return
        rrid = r.get("rrid")
        self._detail_rrid = rrid
        try:
            self.detailTag.setText("记录 #%s" % (rrid or "-"))
        except Exception:
            pass
        self._detail_seq = int(getattr(self, "_detail_seq", 0)) + 1
        seq = self._detail_seq
        self._push_detail('RD.setRecord({ok:null,msg:"正在读取记录…"});')

        def work():
            return gui.record_detail(rrid, r.get("uuid"), r.get("start_ms"))

        def done(res):

            if seq != self._detail_seq:
                return
            payload = dict(res or {})
            if not payload.get("ok"):
                payload.setdefault("msg", "这条记录读不出来")
            payload.setdefault("name", "跑步记录")
            self._dv_last = payload
            self._push_detail("RD.setRecord(%s);"
                              % json.dumps(payload, ensure_ascii=False))

        self._bg(work, done, busy=False)


    def _record_track_card(self, dlg, rec, km):
        f = QFrame()
        f.setObjectName("card")
        fv = QVBoxLayout(f)
        fv.setContentsMargins(10, 10, 10, 10)
        fv.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel("服务端轨迹")
        t.setObjectName("cardTitle")
        head.addWidget(t)
        head.addStretch(1)
        tag = QLabel("读取中…")
        tag.setObjectName("chip")
        head.addWidget(tag)
        fv.addLayout(head)

        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            port = _ensure_map_server()
            _theme_name = "dark" if getattr(self, "_theme", "light") == "dark" else "light"
            view = QWebEngineView(f)
            view.setMinimumSize(420, 300)
            self._seal_web_view(view, _theme_name)
        except Exception as e:
            fv.addWidget(self._hint("轨迹地图不可用（%s）。"
                                    "数据本身仍可从上面的距离 / 时间核对。" % str(e)[:70]))
            fv.addStretch(1)
            return f

        ready = [False]
        queue = []

        def push(js):
            if ready[0]:
                try:
                    view.page().runJavaScript(js)
                except Exception:
                    pass
            else:
                queue.append(js)

        def on_loaded(ok):
            ready[0] = bool(ok)
            if not ok:
                tag.setText("地图加载失败")
                return
            for js in list(queue):
                try:
                    view.page().runJavaScript(js)
                except Exception:
                    pass
            queue.clear()

        view.loadFinished.connect(on_loaded)
        view.load(QUrl(_page_url(port, "route_preview.html",
                                 "ro=1&theme=" + _theme_name)))
        fv.addWidget(view, 1)

        def work():

            return gui.record_track(rec.get("rrid"), rec.get("uuid"), rec.get("start_ms"))

        def done(res):


            try:
                if not dlg.isVisible():
                    return
                res = res or {}
                if res.get("ok"):
                    payload = {"points": res.get("points") or [], "closed": False,
                               "kind": "record", "km": km,
                               "name": "真实轨迹"}
                    push("RP.setRoute(%s);" % json.dumps(payload, ensure_ascii=False))
                    tag.setText("%d 个点" % int(res.get("n") or 0))
                else:
                    msg = res.get("msg") or "服务端没有这条轨迹"
                    push("RP.setState('no-track', %s);"
                         % json.dumps(msg, ensure_ascii=False))
                    tag.setText("无轨迹")
                    _trace("详情轨迹读取失败：%s" % msg)
            except Exception as e:
                _trace("详情轨迹回填失败：%r" % (e,))

        def fail(msg):
            try:
                if not dlg.isVisible():
                    return
                push("RP.setState('no-track', %s);"
                     % json.dumps(str(msg or "读取失败"), ensure_ascii=False))
                tag.setText("读取失败")
                _trace("详情轨迹读取异常：%s" % msg)
            except Exception:
                pass

        self._bg(work, done, err=fail)
        return f

    def _on_stat_click(self, dim):
        recs = list(self._records or [])
        if not recs:
            self._toast("暂无记录：登录并跑过一次后再看")
            return
        now_ms = time.time() * 1000
        if dim == "week":
            rows = [r for r in recs if r.get("start_ms")
                    and now_ms - float(r["start_ms"]) < 7 * 86400000]
            title = "本周记录（按距离降序）"
        elif dim == "long":
            rows = sorted(recs, key=lambda r: -(float(r.get("dist") or 0)))[:1]
            title = "最长一次"
        elif dim == "best":
            rows = [r for r in recs if float(r.get("dist") or 0) > 0
                    and float(r.get("time") or 0) > 0]
            rows.sort(key=lambda r: float(r["time"]) / float(r["dist"]))
            rows = rows[:1]
            title = "最快配速一次"
        else:
            rows = sorted(recs, key=lambda r: -(float(r.get("dist") or 0)))
            title = "全部记录（按距离降序）"
        self.statTitle.setText("%s · 共 %d 条" % (title, len(rows)))
        self.statList.clear()
        for r in rows[:50]:
            km = (float(r.get("dist") or 0)) / 1000.0
            st = "达标" if r.get("complete") is not False else "未达标"
            item = QListWidgetItem("%s  %s    %.2f km · %s · %s"
                                   % (r.get("date", ""), r.get("start", ""), km,
                                      self._dur(r.get("time")), st))
            item.setData(Qt.UserRole, r.get("rrid"))
            self.statList.addItem(item)
        self.statCard.show()
        self._go(5)          


    def _poll_logs(self):
        try:
            rows, nxt = gui.log_snapshot(self._log_cursor)
        except Exception:
            return

        if int(nxt) < self._log_cursor:
            self._log_cursor = -1
            try:
                rows, nxt = gui.log_snapshot(-1)
            except Exception:
                return
        for r in rows:
            try:
                seq = int(r[0])
            except Exception:
                continue
            if self._log_cursor >= 0 and seq <= self._log_cursor:
                continue
            self._logs.append((seq, str(r[1]), str(r[2]), str(r[3])))
            self._log_cursor = max(self._log_cursor, seq)
        if len(self._logs) > 600:
            del self._logs[:-600]
        if rows:
            self._save_log_rows(rows)
        if rows and not self.logPauseBtn.isChecked():
            self._render_logs()

    def _save_log_rows(self, rows):
        if not (getattr(self, "_prefs", {}) or {}).get("save_log"):
            return
        try:
            d = _log_dir()
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, time.strftime("%Y-%m-%d") + ".log")
            with open(path, "a", encoding="utf-8") as fp:
                for r in rows:
                    try:
                        ts = time.strftime("%H:%M:%S", time.localtime(float(r[1]) / 1000.0))
                    except (TypeError, ValueError, OSError):
                        ts = "--:--:--"
                    fp.write("%s [%s] %s\n" % (ts, r[2], r[3]))
        except Exception as e:                     
            if not getattr(self, "_log_save_warned", False):
                self._log_save_warned = True
                self._toast("日志写文件失败：%s" % str(e)[:80], "err", 6000)

    def _render_logs(self):
        lv = self.logLevel.currentData() if hasattr(self, "logLevel") else ""
        kw = (self.logFilter.text() or "").strip().lower() if hasattr(
            self, "logFilter") else ""
        rows = [r for r in self._logs
                if (not lv or r[2] == lv) and (not kw or kw in r[3].lower())]
        self.logCount.setText("%d 行" % len(rows))
        sb = self.logText.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 24


        shown = [r[0] for r in rows]
        prev = getattr(self, "_log_shown", None) or []
        appended = False
        if prev and len(shown) >= len(prev) and shown[:len(prev)] == prev:
            add = rows[len(prev):]
            if add:
                cur = self.logText.textCursor()
                cur.movePosition(QTextCursor.End)
                self.logText.setTextCursor(cur)
                self.logText.insertHtml(self._logs_html(add))
                appended = True
        if not appended:
            self.logText.setHtml(self._logs_html(rows))
        self._log_shown = shown
        if at_bottom:
            sb.setValue(sb.maximum())

    def _on_log_pause(self, on):
        self.logPauseBtn.setText("继续" if on else "暂停")
        self.logPauseBtn.setToolTip(
            "已暂停：日志视图不再刷新（后台仍在记录）" if on
            else "暂停后不再自动刷新日志视图")
        if not on:
            self._render_logs()

    def _logs_html(self, rows):
        from html import escape
        tok = THEMES.get(getattr(self, "_theme", "") or _ACTIVE_THEME["name"],
                         THEMES["light"])
        col = {"info": tok["logInfo"], "ok": tok["logOk"],
               "warn": tok["logWarn"], "err": tok["logErr"]}
        out = []
        for _seq, ts, lv, msg in rows:
            c = col.get(lv, tok["logInfo"])
            out.append(
                '<div style="margin:1px 0">'
                '<span style="color:%s">[%s]</span> '
                '<span style="color:%s;font-weight:700">%s</span> '
                '<span style="color:%s">%s</span></div>'
                % (tok["logTs"], escape(ts), c, escape(lv.upper()),
                   tok["logFg"], escape(msg).replace("\n", "<br>")))
        return ('<div style="font-family:Consolas,monospace;font-size:12px">'
                + "".join(out) + "</div>")

    def _clear_log_view(self):

        self._logs = []
        self.logText.clear()
        self.logCount.setText("0 行")

    def _log_to_bottom(self):
        sb = self.logText.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _open_log_window(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("运行日志（实时同步）")
        dlg.setObjectName("helpDlg")
        dlg.resize(680, 600)
        lay = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setObjectName("log")
        te.setReadOnly(True)
        lay.addWidget(te)

        def sync():
            sb = te.verticalScrollBar()
            at_bottom = sb.value() >= sb.maximum() - 24
            te.setHtml(self._logs_html(self._logs))
            if at_bottom:
                sb.setValue(sb.maximum())

        t = QTimer(dlg)
        t.timeout.connect(sync)
        t.start(800)
        sync()
        try:
            dlg.exec()
        finally:
            t.stop()
            dlg.deleteLater()


    def _setup_tray(self):
        self._tray = None
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                _trace("系统托盘不可用")
                return
            _ic = _icon_path()
            icon = QIcon(_ic) if _ic else self.windowIcon()
            if icon.isNull():
                icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
            tr = QSystemTrayIcon(icon, self)
            tr.setToolTip("sw-control " + VERSION_TAG)
            m = QMenu()
            a_show = m.addAction("显示主窗口")
            a_show.triggered.connect(self._restore_from_tray)
            m.addSeparator()
            a_quit = m.addAction("退出（会按设置处理登录状态）")
            a_quit.triggered.connect(self._quit_from_tray)
            tr.setContextMenu(m)
            tr.activated.connect(self._tray_activated)
            tr.show()
            self._tray = tr
            _trace("系统托盘已创建")
        except Exception as e:                     
            _trace("系统托盘创建失败：%r" % (e,))
            self._tray = None

    def _tray_activated(self, reason):
        try:
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
                self._restore_from_tray()
        except Exception:
            pass

    def _restore_from_tray(self):
        try:
            self.showNormal()
            self.raise_()
            self.activateWindow()
        except Exception:
            pass
        QTimer.singleShot(80, self._refresh_after_restore)

    def _refresh_after_restore(self):
        try:
            cw = self.centralWidget()
            if cw is not None:
                cw.update()
                cw.repaint()
        except Exception as _e:
            _trace("还原后重绘窗口失败：%r" % (_e,))
        for name in ("_routeView", "runMap", "detailView"):
            v = getattr(self, name, None)
            if v is None:
                continue
            try:
                v.update()
                v.repaint()

                v.page().runJavaScript(
                    "setTimeout(function(){try{map&&map.invalidateSize();}"
                    "catch(e){}},80)")
            except Exception as _e:
                _trace("%s 还原重绘失败：%r" % (name, _e))

    def _quit_from_tray(self):
        self._quitting = True
        self.close()

    def closeEvent(self, e):

        if (getattr(self, "_tray", None) is not None
                and (getattr(self, "_prefs", {}) or {}).get("close_to_tray")
                and not getattr(self, "_quitting", False)):
            e.ignore()
            self.hide()
            try:
                self._tray.showMessage(
                    "还在后台运行",
                    "后台仍在运行。要真正退出请右键托盘图标选“退出”。",
                    QSystemTrayIcon.Information, 4000)
            except Exception:
                pass
            return


        if self._run_timer.isActive():
            r = QMessageBox.question(
                self, "正在提交",
                "正在提交跑步记录，关闭窗口会中断本次提交。\n确定要关闭吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
        try:
            self._run_timer.stop()
        except Exception:
            pass
        try:
            self._log_timer.stop()
        except Exception:
            pass

        sess = {}
        if getattr(self, "_restart_now", False):

            _trace("重启中，跳过登出")
        elif getattr(self, "_shot_mode", False):




            _trace("自检截图模式，跳过关窗登出")
        elif (getattr(self, "_prefs", {}) or {}).get("keep_login"):
            _trace("keep_login 已开，跳过关窗登出")
        else:


            try:
                sess = self._logout_all_accounts()[0]
            except Exception:
                sess = {}
        if sess.get("uid") and sess.get("token"):


            _t = threading.Thread(target=_quick_server_logout,
                                  args=(sess,), daemon=True)
            _t.start()
            _t.join(1.2)
        srv = _map_server_ref.get("srv")
        if srv is not None and srv != "shared":

            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
            _map_server_ref["srv"] = None
        super().closeEvent(e)

    def _toast(self, msg, level="info", ms=4000):
        sb = self.statusBar()
        color = {"err": "#EF4444", "warn": "#F59E0B",
                 "ok": "#10B981"}.get(level)
        sb.setStyleSheet("QStatusBar{color:%s;font-weight:600}" % color if color
                         else "")
        if level == "err" and ms < 6000:
            ms = 6000
        sb.showMessage(msg, ms)

        QTimer.singleShot(min(ms, 2400), lambda: sb.setStyleSheet(""))


    def _toggle_theme(self):
        self._theme = "dark" if self._theme == "light" else "light"
        _save_theme(self._theme)
        self.apply_theme()

    def apply_theme(self):
        app = QApplication.instance()
        if app is not None:

            apply_app_theme(app, self._theme)
        t = THEMES[self._theme]
        self.themeBtn.setIcon(_icon("sun" if self._theme == "dark" else "moon",
                                    t["text2"], 17, 1.8))
        self.themeBtn.setText("")
        self.refreshBtn.setIcon(_icon("refresh", t["text2"], 16, 1.9))
        self._paint_nav_icons()


        try:
            cw = self.centralWidget()
            if cw is not None:
                pal = cw.palette()
                pal.setColor(cw.backgroundRole(), QColor(t["bg"]))
                cw.setPalette(pal)
        except Exception as _e:
            _trace("刷新窗口底色失败：%r" % (_e,))
        if hasattr(self, "acctOverlay") and self.acctOverlay.isVisible():
            self._render_acct_rows()




        self._sync_web_theme()




        if hasattr(self, "logText") and hasattr(self, "_logs"):
            try:
                self._log_shown = None      
                self._render_logs()
            except Exception as _e:
                _trace("日志视图重渲染失败：%r" % (_e,))

    def _sync_web_theme(self):
        js = ("try{document.documentElement.setAttribute('data-theme',%s);}"
              "catch(e){}" % json.dumps(self._theme))
        for name in ("_routeView", "runMap", "detailView"):
            view = getattr(self, name, None)
            if view is None:
                continue
            try:
                view.page().runJavaScript(js)
            except Exception as _e:
                _trace("%s 主题同步失败：%r" % (name, _e))


    def _save_creds(self, u, p):
        self._remember_account(u, p, "")

    def _accts_path(self):
        return os.path.join(paths.data_dir(), "qt_accts.json")

    def _migrate_legacy_accts(self):
        base = paths.data_dir()
        target = os.path.join(base, "qt_accts.json")
        if os.path.exists(target):
            return
        import glob
        candidates = glob.glob(os.path.join(base, "qt_accts_*.json"))
        if not candidates:
            return
        candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        merged, seen = [], set()
        for path in candidates:
            try:
                with open(path, encoding="utf-8") as fp:
                    rows = json.load(fp)
            except Exception:
                continue
            if not isinstance(rows, list):
                continue
            for item in rows:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("u") or "")
                if not key or key in seen:
                    continue
                seen.add(key)
                merged.append(item)
        if not merged:
            return
        try:
            with open(target, "w", encoding="utf-8") as fp:
                json.dump(merged[:MAX_ACCTS], fp, ensure_ascii=False, indent=1)
            self._acct_seal_write(merged[:MAX_ACCTS])   
            _trace("已合并旧账号文件 %d 个 -> qt_accts.json（%d 个账号）"
                   % (len(candidates), len(merged[:MAX_ACCTS])))
        except Exception as exc:
            _trace("合并旧账号文件失败：%r" % (exc,))

    def _backup_broken(self, path, err, what):
        import shutil
        import time as _t
        try:
            bak = "%s.bak-%s" % (path, _t.strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(path, bak)
            msg = "%s 读取失败（%s），已备份到 %s" % (
                what, type(err).__name__, os.path.basename(bak))
        except Exception as e2:
            msg = "%s 读取失败（%s），备份也失败：%s" % (
                what, type(err).__name__, str(e2)[:80])
        try:
            _trace(msg)
        except Exception:
            pass
        try:
            gui.log_write(msg, "err")
        except Exception:
            pass
        try:
            self._toast(msg, "err", 9000)
        except Exception:
            pass










    _ACCT_SEAL_KEY = b"sw-control/qt-accts/v1/2f7c1d55a9e0b3"

    def _acct_seal_paths(self):
        out = []
        _tag = "default"
        try:
            _data = os.path.abspath(paths.data_dir())
            out.append(os.path.join(_data, "qt_accts.seal"))
            import hashlib
            _tag = hashlib.sha1(_data.encode("utf-8")).hexdigest()[:10]
        except Exception:
            pass
        try:
            _ad = os.environ.get("APPDATA") or os.path.expanduser("~")
            out.append(os.path.join(_ad, "sw-control",
                                    "qt_accts_%s.seal" % _tag))
        except Exception:
            pass
        return out

    @classmethod
    def _acct_seal_of(cls, rows):
        import hashlib
        import hmac
        _fields = ("u", "p", "name", "uid", "unid", "token", "device")
        payload = json.dumps(
            [{k: str(r.get(k) or "") for k in _fields}
             for r in sorted(rows or [],
                             key=lambda x: str(x.get("u") or ""))],
            ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hmac.new(cls._ACCT_SEAL_KEY, payload.encode("utf-8"),
                        hashlib.sha256).hexdigest()

    def _acct_seal_write(self, rows):
        sig = self._acct_seal_of(rows)
        for p in self._acct_seal_paths():
            try:
                d = os.path.dirname(p)
                if d:
                    os.makedirs(d, exist_ok=True)
                tmp = p + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fp:
                    fp.write(sig)
                os.replace(tmp, p)
            except Exception:
                pass
        self._acct_seal_last = sig
        return sig

    def _acct_seal_read(self):
        vals = []
        for p in self._acct_seal_paths():
            try:
                with open(p, encoding="utf-8") as fp:
                    v = (fp.read() or "").strip()
                if v:
                    vals.append(v)
            except Exception:
                pass
        return vals

    def _acct_guard(self, rows):
        note = ""
        if len(rows) > MAX_ACCTS:
            rows = sorted(rows, key=lambda r: -_acct_last_ts(r))[:MAX_ACCTS]
            note = ("账号文件里有超过 %d 个账号，已按最近使用保留 %d 个"
                    % (MAX_ACCTS, MAX_ACCTS))
        sig = self._acct_seal_of(rows)
        seals = self._acct_seal_read()
        if seals and all(v != sig for v in seals):
            note = ("账号文件被外部修改过：已按当前内容重新登记"
                    "（本程序上限 %d 个账号）" % MAX_ACCTS)
        if (not seals) or sig != getattr(self, "_acct_seal_last", None):
            self._acct_seal_write(rows)
        return rows, note

    def _acct_note_once(self, note):
        if not note:
            return
        seen = getattr(self, "_acct_notes", None)
        if seen is None:
            seen = self._acct_notes = set()
        if note in seen:
            return
        seen.add(note)
        try:
            QTimer.singleShot(900, lambda m=note: self._toast(m, "warn", 7000))
        except Exception:
            pass

    def _reseal_accounts_file(self):
        try:
            with open(self._accts_path(), encoding="utf-8") as fp:
                rows = json.load(fp)
        except Exception:
            return
        if not isinstance(rows, list):
            return
        rows = [x for x in rows
                if isinstance(x, dict) and str(x.get("u") or "").strip()]
        if len(rows) > MAX_ACCTS:
            rows = sorted(rows, key=lambda r: -_acct_last_ts(r))[:MAX_ACCTS]
        self._acct_seal_write(rows)

    def _load_accts(self):
        p = self._accts_path()
        try:
            with open(p, encoding="utf-8") as fp:
                lst = json.load(fp)
        except FileNotFoundError:
            return []                     
        except Exception as e:
            self._backup_broken(p, e, "账号列表")
            return []
        if not isinstance(lst, list):
            return []


        seen, out = set(), []
        for x in lst:
            if not isinstance(x, dict):
                continue
            u = str(x.get("u") or "").strip()
            if not u or u in seen:
                continue
            seen.add(u)
            x["u"] = u
            out.append(x)
        _rows, _note = self._acct_guard(out)
        if _rows is not out and len(_rows) != len(out):

            try:
                self._write_accts(_rows)
            except Exception:
                pass
        self._acct_note_once(_note)
        return _rows




    def _params_path(self):
        base = paths.data_dir()
        return os.path.join(base, "qt_params.json")

    def _read_params_all(self):
        p = self._params_path()
        try:
            with open(p, encoding="utf-8") as fp:
                d = json.load(fp)
            return d if isinstance(d, dict) else {}
        except FileNotFoundError:
            return {}                     
        except Exception as e:
            self._backup_broken(p, e, "账号参数")
            return {}

    def _write_params_all(self, d):
        p = self._params_path()
        tmp = p + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(d, fp, ensure_ascii=False, indent=1)
            os.replace(tmp, p)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass

    def _read_params(self):
        def _data(box, default=""):
            try:
                v = box.currentData()
            except Exception:
                v = None
            return default if v in (None, "") else v
        try:
            dist = round(float(self.distBox.value()), 2)
        except Exception:
            dist = 2.0

        weight = DEFAULT_WEIGHT_KG
        return {
            "mode": _data(self.modeBox, "score"),
            "dist": dist,
            "shape": _data(self.shapeBox, "ellipse"),
            "pace": self._pace_text(),
            "weight": weight,

            "ele_base": self._ele_base(),

            "track_color": str((getattr(self, "colorBox", None)
                                and self.colorBox.currentData()) or "all_green"),
            "force": bool(self.forceChk.isChecked()),
            "route": str(self.routeBox.currentData() or ""),

            "snap": bool(self.snapChk.isChecked()),
        }

    def _ele_base(self):
        try:
            v = float(self.eleBox.value())
        except Exception:
            return None
        return None if v < 0 else v

    def _apply_params(self, d):
        if not isinstance(d, dict) or not d:
            return
        widgets = (self.modeBox, self.distBox, self.shapeBox, self.paceBox,
                   self.forceChk, self.routeBox, self.eleBox,
                   self.snapChk, self.colorBox)
        old = []
        for w in widgets:
            try:
                old.append(w.blockSignals(True))
            except Exception:
                old.append(False)
        try:
            if d.get("mode"):
                i = self.modeBox.findData(d["mode"])
                if i >= 0:
                    self.modeBox.setCurrentIndex(i)
            if d.get("dist"):
                try:
                    self.distBox.setValue(float(d["dist"]))
                except Exception:
                    pass
            if d.get("shape"):
                i = self.shapeBox.findData(d["shape"])
                if i >= 0:
                    self.shapeBox.setCurrentIndex(i)
            if d.get("pace"):
                try:
                    self.paceBox.setCurrentText(str(d["pace"]))
                except Exception:
                    pass




            try:
                _e = d.get("ele_base") if "ele_base" in d else None
                self.eleBox.setValue(-1 if _e in (None, "") else float(_e))
            except Exception:
                pass
            try:
                self.forceChk.setChecked(bool(d.get("force")))
            except Exception:
                pass

            try:
                _snap = d.get("snap", True)
                self.snapChk.setChecked(True if _snap is None else bool(_snap))
            except Exception:
                pass

            try:
                _tc = str(d.get("track_color") or "all_green")
                _ti = self.colorBox.findData(_tc)
                self.colorBox.setCurrentIndex(_ti if _ti >= 0 else 0)
            except Exception:
                pass
            want = str(d.get("route") or "")
            i = self.routeBox.findData(want) if want else 0
            if i is None or i < 0:

                try:
                    self._reload_routes()
                except Exception:
                    pass
                i = self.routeBox.findData(want) if want else 0
            if i is not None and i >= 0:
                self.routeBox.setCurrentIndex(i)
        finally:
            for w, b in zip(widgets, old):
                try:
                    w.blockSignals(b)
                except Exception:
                    pass
        try:
            self._on_route_changed()
        except Exception:
            pass

    def _save_acct_params(self, *a):
        u = getattr(self, "_params_u", "")
        if not u:
            return
        try:
            d = self._read_params_all()
            d[u] = self._read_params()
            self._write_params_all(d)
        except Exception as _e:
            _trace("保存账号参数失败：%r" % (_e,))

    def _sync_acct_params(self):
        u = self._cur_user() if getattr(self, "_logged", False) else ""
        if u == getattr(self, "_params_u", None):
            return
        if getattr(self, "_params_u", ""):
            self._save_acct_params()          
        self._params_u = u
        if u:
            d = self._read_params_all().get(u)
            if d:
                self._apply_params(d)
            else:


                self._save_acct_params()

    def acct_params_of(self, u):
        try:
            return dict((self._read_params_all() or {}).get(str(u or "")) or {})
        except Exception:
            return {}

    def _remember_account(self, u, p, name=""):
        lst = self._load_accts()
        old = None
        for x in lst:
            if x.get("u") == u:
                old = x
                break
        if old is None:
            old = {"u": u}
        old["p"] = p if self.rememberChk.isChecked() else ""
        old["name"] = name or old.get("name") or ""
        old["last"] = int(time.time() * 1000)
        lst = [old] + [x for x in lst if x.get("u") != u]
        dropped = self._write_accts(lst)
        if dropped:

            _names = "、".join(self._mask_phone(x.get("u")) for x in dropped[:2])
            self._toast("账号已满 %d 个，已移除最久未使用的 %s"
                        % (MAX_ACCTS, _names), "warn", 7000)
        self._render_accts()
        return dropped

    def _render_accts(self):
        lst = self._load_accts()
        cur = self.userIn.text().strip()
        self.acctBox.blockSignals(True)
        self.acctBox.clear()
        for x in lst:
            label = ((x.get("name") or "") + " · " if x.get("name") else "") + (x.get("u") or "")
            self.acctBox.addItem(label, x.get("u"))
        if cur:
            idx = self.acctBox.findData(cur)
            if idx >= 0:
                self.acctBox.setCurrentIndex(idx)
        self.acctBox.blockSignals(False)


        self.acctBox.setVisible(bool(lst) and not self._logged)

    def _on_acct_selected(self, idx):
        if idx < 0:
            return
        u = self.acctBox.itemData(idx)
        for x in self._load_accts():
            if x.get("u") == u:
                self.userIn.setText(u)
                if x.get("p"):
                    self.pwdIn.setText(x["p"])
                    self.rememberChk.setChecked(True)
                else:
                    self.pwdIn.clear()
                    self.rememberChk.setChecked(False)
                break

    def _restore_creds(self):
        lst = self._load_accts()
        base = paths.data_dir()
        old = os.path.join(base, "qt_creds.json")
        if os.path.exists(old) and not any(x.get("u") == "" for x in lst):
            try:
                with open(old, encoding="utf-8") as fp:
                    d = json.load(fp)
                if d.get("u") and not any(x.get("u") == d["u"] for x in lst):
                    lst.insert(0, {"u": d["u"], "p": d.get("p", ""),
                                   "name": "", "last": 0})
            except Exception:
                pass
        if lst:
            x = lst[0]
            self.userIn.setText(x.get("u", ""))
            if x.get("p"):
                self.pwdIn.setText(x["p"])
                self.rememberChk.setChecked(True)
            else:
                self.rememberChk.setChecked(False)
        self._render_accts()




def _config_path():
    base = paths.data_dir()
    return os.path.join(base, "qt_ui.json")


def _load_theme():
    try:
        with open(_config_path(), encoding="utf-8") as fp:
            d = json.load(fp)
        t = d.get("theme")
        return t if t in ("light", "dark") else "light"
    except Exception:
        return "light"


def _save_theme(t):
    try:
        with open(_config_path(), "w", encoding="utf-8") as fp:
            json.dump({"theme": t}, fp, ensure_ascii=False)
    except Exception:
        pass







DEFAULT_PREFS = {
    "autostart": False,        
    "close_to_tray": False,    
    "start_minimized": False,  
    "keep_login": False,       
    "save_log": False,         



    "allow_frozen_submit": False,


    "audit_before_submit": True,


    "preview_before_submit": True,



    "auto_slide_captcha": True,



    "auto_audit_records": False,


    "disclaimer_accepted": False,
}
_AUTOSTART_NAME = "sw-control"


def _prefs_path():
    base = paths.data_dir()
    return os.path.join(base, "qt_prefs.json")


def _load_prefs():
    d = dict(DEFAULT_PREFS)
    try:
        with open(_prefs_path(), encoding="utf-8") as fp:
            x = json.load(fp)
        if isinstance(x, dict):
            for k in DEFAULT_PREFS:
                if k in x:
                    d[k] = bool(x[k])
    except Exception:
        pass
    return d


def _save_prefs(d):
    try:
        cur = _load_prefs()
        cur.update({k: bool(v) for k, v in (d or {}).items() if k in DEFAULT_PREFS})
        with open(_prefs_path(), "w", encoding="utf-8") as fp:
            json.dump(cur, fp, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def _autostart_cmd():
    if getattr(sys, "frozen", False):
        return '"%s"' % os.path.abspath(sys.executable)
    py = sys.executable
    try:
        pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
        if os.path.exists(pyw):
            py = pyw
    except Exception:
        pass
    return '"%s" "%s"' % (py, os.path.abspath(__file__))


def _apply_autostart(on):
    try:
        import winreg
    except Exception:
        return False, "这个系统不支持开机自启（只有 Windows 有注册表 Run 项）"
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0,
                            winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, _AUTOSTART_NAME, 0, winreg.REG_SZ,
                                  _autostart_cmd())
            else:
                try:
                    winreg.DeleteValue(k, _AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
    except Exception as e:                     
        return False, str(e)[:140]
    return True, ""


def _autostart_state():
    try:
        import winreg
    except Exception:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, _AUTOSTART_NAME)
        return True
    except Exception:
        return False


def _log_dir():
    base = paths.data_dir()
    return os.path.join(base, "logs")


def _trace(msg):
    if os.environ.get("SW_TRACE"):
        try:
            print("[trace] %s" % msg, flush=True)
        except Exception:
            pass


def _setup_frozen_webengine():
    if not getattr(sys, "frozen", False):
        return
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    cand = [
        (os.path.join(base, "PySide6", "QtWebEngineProcess.exe"),
         "QTWEBENGINEPROCESS_PATH"),
        (os.path.join(base, "PySide6", "resources"),
         "QTWEBENGINE_RESOURCES_PATH"),
        (os.path.join(base, "PySide6", "translations", "qtwebengine_locales"),
         "QTWEBENGINE_LOCALES_PATH"),
    ]
    for path, key in cand:
        if os.path.exists(path):
            os.environ.setdefault(key, path)



    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")






DISCLAIMER_VERSION = "2026-11-15"
DISCLAIMER_HTML = r"""
<p style="margin:0 0 2px;font-size:18px;font-weight:bold">软件使用协议与免责声明</p>
<p style="margin:0 0 12px;font-size:11px">sw-control {VER}　·　条款版本 {DVER}</p>

<p style="margin:0 0 6px"><b>重要提示：</b>本软件是个人编写的电脑端辅助工具，<b>不是官方客户端</b>，
与“运动世界”及其运营方、任何学校都没有隶属或授权关系。它会把生成的运动数据提交到你登录的平台账号。
<b>如果你不同意下面的任何一条，请不要使用本软件，并删除它。</b></p>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">一、软件性质与授权</p>
<ul>
<li>本软件由个人开发、免费提供，用于在自己的电脑上管理自己的账号、按参数生成运动数据并提交。</li>
<li>本软件<b>未获得任何官方授权</b>，与平台运营方、学校及教育主管部门均无关联，官方渠道也不会提供本软件。</li>
<li>禁止转售、付费代装、付费指导、二次打包收费。若你是<b>付费</b>拿到的，说明遇到了倒卖：
请向对应平台投诉退款，开发者不参与、也不承担该笔交易。</li>
</ul>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">二、使用边界</p>
<ul>
<li>仅限用于<b>你自己的账号</b>。不得替他人打卡、批量养号、代跑代练，或用于任何收费服务。</li>
<li>使用时仍须遵守所在地区法律法规、你所在学校的规章制度，以及平台的服务条款。
以这种方式产生的记录是否被认可，由平台与学校判定，本软件不做判断、也不做背书。</li>
<li>不得利用本软件攻击、干扰平台服务，或绕过安全机制牟利。</li>
</ul>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">三、风险与后果（请重点看）</p>
<ul>
<li>提交的数据会<b>真实进入平台数据库</b>。若被判定异常，可能出现：成绩无效或清零、
账号被限制或封禁、取消评优资格、纪律处分等后果。</li>
<li>这些后果由<b>使用者本人</b>承担。开发者无法预知你所在学校的具体规定，也无法控制判定尺度。</li>
<li>软件按“现状”提供，<b>不承诺一定能通过平台校验</b>，也不承诺长期可用 ——
平台接口一变，部分功能可能直接失效。</li>
</ul>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">四、责任限制</p>
<p style="margin:0">在法律法规允许的最大范围内，开发者不对使用或无法使用本软件造成的任何直接、间接、附带
或衍生损失负责，包括但不限于成绩作废、账号封禁、纪律处分、设备故障、数据丢失、时间与经济损失。
继续使用即表示你已理解并自愿承担上述风险。</p>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">五、本地数据与隐私</p>
<ul>
<li>账号、密码（仅当你勾选“记住密码”时）、日志、路线和生成的运动数据都保存在<b>本机数据目录</b>，
不会上传到开发者服务器。</li>
<li>提交时运动数据会发往你登录的平台，这一点与官方 App 的行为一致。</li>
<li>请自行备份、保管数据目录；在共用电脑上用完请及时清理，避免账号信息泄露。</li>
</ul>

<p style="margin:16px 0 6px;font-size:15px;font-weight:bold">六、条款更新</p>
<p style="margin:0 0 10px">条款可能随版本调整并随新版本发布，不再单独通知。使用新版本即视为接受更新后的条款。</p>
""".replace("{VER}", APP_VERSION).replace("{DVER}", DISCLAIMER_VERSION)


def show_disclaimer(parent=None, first_run=False) -> bool:
    dlg = QDialog(parent)
    dlg.setObjectName("confirmDlg")
    dlg.setWindowTitle("使用协议与免责声明")
    dlg.setModal(True)
    dlg.resize(820, 660)
    try:
        dlg.setMinimumSize(640, 480)
        dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    except Exception:
        pass
    v = QVBoxLayout(dlg)
    v.setContentsMargins(20, 18, 20, 16)
    v.setSpacing(12)

    doc = QTextEdit()
    doc.setObjectName("doc")
    doc.setReadOnly(True)
    doc.setHtml(DISCLAIMER_HTML)
    v.addWidget(doc, 1)

    chk = None
    if first_run:
        chk = QCheckBox("我已阅读并理解上述内容，自愿承担使用风险")
        chk.setCursor(Qt.PointingHandCursor)
        v.addWidget(chk)

    row = QHBoxLayout()
    row.setSpacing(10)
    tip = QLabel("条款版本 %s　·　随时可在 设置 → 通用设置 里再看" % DISCLAIMER_VERSION)
    tip.setObjectName("hint")
    row.addWidget(tip)
    row.addStretch(1)
    if first_run:
        no = QPushButton("不同意，退出软件")
        no.setObjectName("noBtn")
        no.setAutoDefault(False)
        ok = QPushButton("同意并继续")
        ok.setObjectName("okBtn")
        ok.setEnabled(False)            
        chk.toggled.connect(ok.setEnabled)
        no.clicked.connect(dlg.reject)
        ok.clicked.connect(dlg.accept)
        row.addWidget(no)
        row.addWidget(ok)
    else:
        ok = QPushButton("关闭")
        ok.setObjectName("okBtn")
        ok.clicked.connect(dlg.accept)
        row.addWidget(ok)
    v.addLayout(row)
    return dlg.exec() == QDialog.Accepted


def main():
    _trace("main() 进入 frozen=%s" % bool(getattr(sys, "frozen", False)))


    try:
        _mv = paths.migrate_legacy()
        if _mv:
            _trace("数据目录迁移：%d 项 → %s" % (len(_mv), paths.data_dir()))
    except Exception as _e:
        _trace("数据目录迁移失败（不影响启动）：%r" % (_e,))
    _trace("数据目录 = %s" % paths.data_dir())
    _setup_frozen_webengine()
    _trace("webengine 环境变量设置完毕")
    app = QApplication(sys.argv)
    _trace("QApplication 就绪")
    _ic = _icon_path()
    if _ic:
        app.setWindowIcon(QIcon(_ic))   
    app.setStyleSheet(build_qss(_load_theme()))
    app.setPalette(build_palette(_load_theme()))
    _trace("QSS + 调色板就绪")


    try:
        _skip_disc = any(a.startswith("--shot") or a == "--selftest"
                         for a in sys.argv)
        if not _skip_disc and not _load_prefs().get("disclaimer_accepted"):
            _trace("首次启动：弹使用协议")
            if not show_disclaimer(None, first_run=True):
                _trace("用户不同意使用协议，退出")
                return
            _p = _load_prefs()
            _p["disclaimer_accepted"] = True
            _save_prefs(_p)
            _trace("使用协议已同意")
    except Exception as _e:
        _trace("免责声明弹窗异常（不阻断启动）：%r" % (_e,))
    w = MainWindow()
    _trace("MainWindow 构造完成")


    _p0 = getattr(w, "_prefs", {}) or {}
    if _p0.get("start_minimized") and getattr(w, "_tray", None) is not None:
        _trace("start_minimized：跳过 show()")
        w.hide()
        try:
            w._tray.showMessage("已最小化启动",
                                "程序在后台运行，点托盘图标可以打开主窗口。",
                                QSystemTrayIcon.Information, 4000)
        except Exception:
            pass
    else:
        w.show()
    _trace("show() 完成")
    w.apply_theme()          
    _trace("apply_theme() 完成")
    if "--page" in sys.argv:
        try:
            w._go(int(sys.argv[sys.argv.index("--page") + 1]))
        except Exception:
            pass
    if "--dark" in sys.argv:
        w._theme = "dark"
        w.apply_theme()




    if "--shot-logout" in sys.argv:
        _rpt = os.path.join(paths.data_dir(), "_qt_shots")
        os.makedirs(_rpt, exist_ok=True)

        def _snap_state(tag):
            try:
                sess = gui.swcli.load_session() or {}
                accts = w._load_accts()
                d = {"tag": tag, "logged_flag": bool(w._logged),
                     "session_keys": sorted(sess.keys()),
                     "session_uid": sess.get("uid"),
                     "acct_tokens": [x.get("token", "") for x in accts],
                     "acct_users": [x.get("u", "") for x in accts],
                     "login_state_text": w.loginState.text(),
                     "hero_visible": bool(w.hero.isVisible()),
                     "mini_name": w.miniName.text(),
                     "log_tail": [r[3] for r in gui.log_snapshot(0)[0][-14:]]}
                with open(os.path.join(_rpt, "logout_%s.json" % tag), "w",
                          encoding="utf-8") as fp:
                    json.dump(d, fp, ensure_ascii=False, indent=1)
            except Exception as ex:      
                with open(os.path.join(_rpt, "logout_%s.json" % tag), "w",
                          encoding="utf-8") as fp:
                    json.dump({"tag": tag, "error": repr(ex)}, fp)

        gui.swcli.save_session({"uid": 123456, "token": "FAKE",
                                "username": "13800000000",
                                "name": "测试账号", "unid": "1001"})
        _lst = [x for x in w._load_accts() if x.get("u") != "13800000000"]
        _lst.insert(0, {"u": "13800000000", "p": "pw", "name": "测试账号",
                        "uid": 123456, "unid": "1001", "token": "FAKE",
                        "device": "", "last": int(time.time() * 1000)})
        w._write_accts(_lst)
        w._refresh_all()
        QTimer.singleShot(900, lambda: _snap_state("1_logged_in"))
        QTimer.singleShot(1300, w._on_logout)
        QTimer.singleShot(1900, lambda: _snap_state("2_after_logout"))

        def _shot_then_close():
            _snap_state("2_after_logout")
            try:
                w.grab().save(os.path.join(_rpt, "v3_logout.png"))
            except Exception:
                pass
            w.close()          
        QTimer.singleShot(2400, _shot_then_close)
        app.exec()
        _snap_state("3_after_close")
        return

    if "--shot-picker" in sys.argv:


        _out = os.path.join(paths.data_dir(), "_qt_shots", "v3_picker.png")
        os.makedirs(os.path.dirname(_out), exist_ok=True)

        def _grab_dialog():
            for tl in app.topLevelWidgets():
                if tl.__class__.__name__ == "QDialog" and tl.isVisible():
                    try:
                        tl.grab().save(_out)
                    except Exception:
                        pass
                    tl.reject()
                    return
            app.quit()

        def _open():
            QTimer.singleShot(700, _grab_dialog)
            w.startEdit._open_picker()
            app.quit()

        QTimer.singleShot(900, _open)
        app.exec()
        return

    if "--shot-map" in sys.argv:
        w._shot_mode = True
        QTimer.singleShot(600, w._on_map_pick)
    elif "--shot" in sys.argv:


        w._shot_mode = True
        delay = 2500
        if "--wait" in sys.argv:
            try:
                delay = int(float(sys.argv[sys.argv.index("--wait") + 1]) * 1000)
            except Exception:
                delay = 20000
        out = os.path.join(paths.data_dir(), "_qt_shots", "v3_skeleton.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if "--run" in sys.argv:
            QTimer.singleShot(1200, lambda: w._go(1))

        def _finish():
            try:
                w.grab().save(out)
            except Exception:
                pass
            app.quit()

        QTimer.singleShot(delay, _finish)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
