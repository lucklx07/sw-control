from __future__ import annotations

import json
import os
import tempfile
import time

import paths

LEDGER_NAME = "submitted_records.jsonl"
SCHEMA = 1


def ledger_path() -> str:
    return os.path.join(paths.data_dir(), LEDGER_NAME)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _read_rows() -> list:
    p = ledger_path()
    if not os.path.exists(p):
        return []
    rows = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                v = json.loads(line)
            except Exception:
                continue
            if isinstance(v, dict):
                rows.append(v)
    return rows


def read_all(limit: int = 0) -> list:
    try:
        rows = _read_rows()
    except OSError:
        return []
    return rows[-limit:] if limit and limit > 0 else rows


def _write_all(rows: list) -> None:
    p = ledger_path()
    d = os.path.dirname(p) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ledger-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")))
                f.write("\n")
        os.replace(tmp, p)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def append(entry: dict) -> str:
    e = dict(entry or {})
    e.setdefault("v", SCHEMA)
    e.setdefault("submitted_at", _now_ms())
    rrid = e.get("rrid")
    try:
        rows = _read_rows()
    except OSError:

        p = ledger_path()
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")))
            f.write("\n")
        return p
    if rrid is not None:
        for old in rows:
            if str(old.get("rrid")) == str(rrid):
                for k, v in e.items():
                    if v is not None:
                        old[k] = v
                _write_all(rows)
                return ledger_path()
    rows.append(e)
    _write_all(rows)
    return ledger_path()


def find(rrid):
    try:
        key = str(int(rrid))
    except (TypeError, ValueError):
        return None
    for e in read_all():
        try:
            if str(int(e.get("rrid") or 0)) == key:
                return e
        except (TypeError, ValueError):
            continue
    return None


def patch(rrid, **fields) -> bool:
    try:
        rows = _read_rows()
    except OSError:
        return False
    hit = False
    key = str(rrid)
    for e in rows:
        if str(e.get("rrid")) == key:
            e.update(fields)
            hit = True
    if hit:
        try:
            _write_all(rows)
        except OSError:
            return False
    return hit
