from __future__ import annotations

import os
import shutil
import sys
from glob import glob


DEFAULT_SUBDIR = "data"

POINTER_NAME = "data_dir.txt"


_CACHE = {}



LEGACY_FILES = (
    "session.json",         
    "identity.json",        
    "devices.json",         
    "device_bind.json",     
    "active_device.txt",    
    "campus.json",          
    "policy_dump.json",     
    "qt_accts.json",        
    "qt_params.json",       
    "qt_prefs.json",        
    "qt_ui.json",           
    "schedule.json",        
    "points_snapshot.json", 
    "geocode_history.json", 
    "settings.json",        
)


LEGACY_DIRS = (
    "logs",        
    "routes",      
    "_qt_shots",   
)



def _base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def res_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", _base_dir())
    return _base_dir()


def default_data_dir() -> str:
    return os.path.join(_base_dir(), DEFAULT_SUBDIR)


def pointer_file() -> str:
    return os.path.join(_base_dir(), POINTER_NAME)



def configured_dir() -> str:
    try:
        with open(pointer_file(), encoding="utf-8") as fp:
            s = fp.read().strip().strip('"').strip("'")
        return s or ""
    except Exception:
        return ""


def _ensure_dir(p: str) -> bool:
    try:
        os.makedirs(p, exist_ok=True)
        probe = os.path.join(p, ".write_test")
        with open(probe, "w", encoding="utf-8") as fp:
            fp.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def data_dir() -> str:
    hit = _CACHE.get("data")
    if hit:
        return hit

    p = configured_dir() or default_data_dir()
    p = os.path.abspath(os.path.expanduser(p))
    if not _ensure_dir(p):
        p = default_data_dir()
        _ensure_dir(p)          
    _CACHE["data"] = p
    return p


def is_custom() -> bool:
    return bool(configured_dir())


def set_data_dir(p: str) -> tuple:
    p = (p or "").strip().strip('"').strip("'")
    if not p:
        return False, "路径为空"
    p = os.path.abspath(os.path.expanduser(p))
    if len(p) < 4 or p == os.path.abspath(os.sep):
        return False, "不能直接用盘符根目录（请选一个子文件夹）"
    if not _ensure_dir(p):
        return False, "目录不可写：%s" % p
    try:
        with open(pointer_file(), "w", encoding="utf-8", newline="") as fp:
            fp.write(p)
    except Exception as e:
        return False, "路牌写不进去：%s" % e
    _CACHE.pop("data", None)
    return True, p


def reset_data_dir() -> tuple:
    try:
        f = pointer_file()
        if os.path.exists(f):
            os.remove(f)
        _CACHE.pop("data", None)
        return True, default_data_dir()
    except Exception as e:
        return False, str(e)



def copy_data(src: str = "", dst: str = "") -> tuple:
    s = os.path.abspath(src or data_dir())
    d = os.path.abspath(dst)
    if not d or s == d or not os.path.isdir(s):
        return 0, 0, 0
    n = skip = failed = 0
    for root, _dirs, files in os.walk(s):
        rel = os.path.relpath(root, s)
        out = d if rel == "." else os.path.join(d, rel)
        try:
            os.makedirs(out, exist_ok=True)
        except Exception:
            failed += len(files)
            continue
        for f in files:
            sp = os.path.join(root, f)
            dp = os.path.join(out, f)
            if os.path.exists(dp):
                skip += 1
                continue
            try:
                shutil.copy2(sp, dp)
                n += 1
            except Exception:
                failed += 1
    return n, skip, failed



def looks_like_old_dir(d: str) -> list:
    hits = []
    try:
        for name in LEGACY_FILES:
            if os.path.isfile(os.path.join(d, name)):
                hits.append(name)
    except Exception:
        return []
    return hits


def import_from(src: str, overwrite: bool = False) -> tuple:
    s = os.path.abspath(src or "")
    tgt = os.path.abspath(data_dir())
    if not s or not os.path.isdir(s):
        return 0, 0, 0
    if s == tgt:
        return 0, 0, 0
    if not _ensure_dir(tgt):
        return 0, 0, 0

    added = skipped = replaced = 0

    def _one(sp, dp):
        nonlocal added, skipped, replaced
        if not os.path.exists(sp):
            return
        exists = os.path.exists(dp)
        if exists and not overwrite:
            skipped += 1
            return
        try:
            if os.path.isdir(sp):
                shutil.copytree(sp, dp, dirs_exist_ok=True)
            else:
                shutil.copy2(sp, dp)
            if exists:
                replaced += 1
            else:
                added += 1
        except Exception:
            skipped += 1

    for name in LEGACY_FILES:
        _one(os.path.join(s, name), os.path.join(tgt, name))
    for src_file in glob(os.path.join(s, "qt_accts_*.json")):
        _one(src_file, os.path.join(tgt, os.path.basename(src_file)))
    for name in LEGACY_DIRS:
        _one(os.path.join(s, name), os.path.join(tgt, name))
    _one(os.path.join(s, "generator", "output"),
         os.path.join(tgt, "generator", "output"))
    return added, skipped, replaced



def migrate_legacy(target: str = "") -> list:
    tgt = os.path.abspath(target or data_dir())
    base = os.path.abspath(_base_dir())
    if tgt == base:
        return []              
    if not _ensure_dir(tgt):
        return []

    moved = []

    def _one(src, dst, name):
        if not os.path.exists(src) or os.path.exists(dst):
            return False
        try:
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
                shutil.rmtree(src, ignore_errors=True)
            else:
                shutil.copy2(src, dst)
                if os.path.getsize(src) == os.path.getsize(dst):
                    os.remove(src)
            moved.append(name)
            return True
        except Exception:
            return False

    for name in LEGACY_FILES:
        _one(os.path.join(base, name), os.path.join(tgt, name), name)

        try:
            for f in os.listdir(base):
                if f.startswith(name + ".bak-"):
                    _one(os.path.join(base, f), os.path.join(tgt, f), f)
        except Exception:
            pass
    for src_file in glob(os.path.join(base, "qt_accts_*.json")):
        name = os.path.basename(src_file)
        _one(src_file, os.path.join(tgt, name), name)

    for name in LEGACY_DIRS:
        _one(os.path.join(base, name), os.path.join(tgt, name), name + "/")



    _one(os.path.join(base, "generator", "output"),
         os.path.join(tgt, "generator", "output"), "generator/output/")

    return moved
