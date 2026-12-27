from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "generator")
for _p in (GEN, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from rungen import (  
    RunningGenerator, RunnerProfile, RouteMode, SHAPE_TRACK, SHAPE_ELLIPSE,
)


START = (30.5, 104.0)

START_TIME = "2026-11-09 06:30:00"
SEED = 20261109


CPS = [
    ("A", 30.5008, 104.0008, 30.0),
    ("B", 30.5008, 104.0024, 30.0),
    ("C", 30.4992, 104.0024, 30.0),
]


def make_generator(**kw) -> RunningGenerator:
    args = dict(
        start=START,
        distance_km=2.0,
        start_time=START_TIME,
        checkpoints=list(CPS),
        profile=RunnerProfile(),
        mode=RouteMode.LOOP,
        sample_interval_s=5.0,
        seed=SEED,
        noise_sigma_m=1.0,
        shape=SHAPE_TRACK,
    )
    args.update(kw)
    return RunningGenerator(**args)


@pytest.fixture(scope="session")
def rec_track():
    return make_generator().generate()


@pytest.fixture(scope="session")
def rec_free():
    return make_generator(checkpoints=[], distance_km=1.5,
                          shape=SHAPE_ELLIPSE).generate()


@pytest.fixture(scope="session")
def rec_duration():
    return make_generator(checkpoints=list(CPS[:1]), target_duration_s=600).generate()


@pytest.fixture(scope="session")
def track_dict(rec_track):
    return rec_track.to_dict()


@pytest.fixture(scope="session")
def payload(track_dict):
    pytest.importorskip("Crypto", reason="提交体需要 pycryptodome")
    import swsubmit

    body, meta = swsubmit.build_record_body(
        track_dict, uid=12345, unid=1001, policy=1_700_000_000,
        policy_ts=0, min_distance=2000, weight=62.0,
    )
    return body, meta
