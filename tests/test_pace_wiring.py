from __future__ import annotations

import ast
import inspect
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import swmode  



@pytest.mark.parametrize("name", ["prepare", "prep_drawn",
                                  "gen_free_track", "gen_score_track"])
def test_pace_params_accepted(name):
    params = inspect.signature(getattr(swmode, name)).parameters
    assert "pace_fast" in params, "%s 缺 pace_fast 形参" % name
    assert "pace_slow" in params, "%s 缺 pace_slow 形参" % name



@pytest.mark.parametrize("name", ["prepare", "prep_drawn",
                                  "gen_free_track", "gen_score_track"])
def test_pace_params_forwarded(name):
    src = inspect.getsource(getattr(swmode, name))
    ok = ("_pace_range_args(pace_fast, pace_slow)" in src
          or "pace_fast=pace_fast" in src)
    assert ok, "%s 收了 pace_fast/pace_slow 却没交给生成器" % name


def _gen_calls(fn) -> list:
    tree = ast.parse(inspect.getsource(fn))
    out = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in ("gen_score_track", "gen_free_track")):
            out.append((node.lineno, node.func.id, {k.arg for k in node.keywords}))
    return out


def test_prepare_covers_every_generator_call():
    calls = _gen_calls(swmode.prepare)
    assert len(calls) >= 3, "prepare 的生成调用少于预期，用例需要跟着改：%s" % calls
    for lineno, fname, kws in calls:
        assert "pace_fast" in kws and "pace_slow" in kws, \
            "prepare:%d 的 %s 没传配速区间" % (lineno, fname)


def test_prep_drawn_appends_pace_range():
    tree = ast.parse(inspect.getsource(swmode.prep_drawn))
    hit = [n for n in ast.walk(tree)
           if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
           and n.func.id == "_pace_range_args"]
    assert hit, "prep_drawn 没把 pace_fast/pace_slow 拼进生成器命令行"



def test_swcli_calls_match_callee_signature():
    path = os.path.join(ROOT, "swcli.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    bad = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                and f.value.id == "swmode"):
            continue
        fn = getattr(swmode, f.attr, None)
        if fn is None:
            continue
        allowed = set(inspect.signature(fn).parameters)
        for kw in node.keywords:
            if kw.arg and kw.arg not in allowed:
                bad.append("swcli:%d swmode.%s(..., %s=)"
                           % (node.lineno, f.attr, kw.arg))
    assert not bad, "传了被调方不接受的参数：%s" % "；".join(bad)



def test_prep_drawn_builds_pace_flags(tmp_path, monkeypatch):
    route = tmp_path / "route.json"
    route.write_text(json.dumps({
        "closed": True,
        "points": [[23.0000, 116.0000], [23.0010, 116.0000],
                   [23.0010, 116.0010], [23.0000, 116.0010]],
    }), encoding="utf-8")

    captured = {}

    def fake_run_gen(cmd, outdir=None, verbose=True):
        captured["cmd"] = list(cmd)
        return str(tmp_path / "track.json")

    monkeypatch.setattr(swmode, "_run_gen", fake_run_gen)
    monkeypatch.setattr(swmode, "verify_drawn",
                        lambda *a, **k: {"warn": [], "notes": [], "ok": True})

    res = swmode.prep_drawn(None, "free", str(route), outdir=str(tmp_path),
                            pace_fast=250.0, pace_slow=620.0, verbose=False)
    assert res["track"].endswith("track.json")

    cmd = captured["cmd"]
    assert "--pace-fast" in cmd and "--pace-slow" in cmd, cmd
    assert cmd[cmd.index("--pace-fast") + 1] == "250"
    assert cmd[cmd.index("--pace-slow") + 1] == "620"


def test_prep_drawn_without_range_adds_nothing(tmp_path, monkeypatch):
    route = tmp_path / "route.json"
    route.write_text(json.dumps({
        "closed": True,
        "points": [[23.0000, 116.0000], [23.0010, 116.0000],
                   [23.0010, 116.0010], [23.0000, 116.0010]],
    }), encoding="utf-8")

    captured = {}

    def fake_run_gen(cmd, outdir=None, verbose=True):
        captured["cmd"] = list(cmd)
        return str(tmp_path / "t.json")

    monkeypatch.setattr(swmode, "_run_gen", fake_run_gen)
    monkeypatch.setattr(swmode, "verify_drawn",
                        lambda *a, **k: {"warn": [], "notes": [], "ok": True})

    swmode.prep_drawn(None, "free", str(route), outdir=str(tmp_path), verbose=False)
    assert "--pace-fast" not in captured["cmd"]
