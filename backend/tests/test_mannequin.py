"""3D 마네킹(app/mannequin.py) 테스트. 영상 전체를 그리면 느려서 한두 프레임만 그려 봐요."""
import numpy as np
import pytest

from app.analysis import analyze
from app.mannequin import (FOREARM, SHANK, THIGH, UPPER_ARM, Camera, PitchSpec, _background,
                           ground_truth, make_bodies, render_frame, to_sequence)


@pytest.fixture(scope="module")
def right():
    spec = PitchSpec()
    return spec, make_bodies(spec)


def test_bone_lengths_stay_the_same(right):
    """팔꿈치·무릎을 역기구학으로 구하니까 뼈 길이가 프레임마다 변하지 않아야 해요."""
    _, bodies = right
    for a, b, length in [("r_sh", "r_el", UPPER_ARM), ("r_el", "r_wr", FOREARM),
                         ("l_hip", "l_kn", THIGH), ("l_kn", "l_an", SHANK)]:
        d = [np.linalg.norm(body.j[a] - body.j[b]) for body in bodies]
        assert np.allclose(d, length, atol=1e-6), (a, b)


def test_ground_truth_order(right):
    spec, bodies = right
    t = ground_truth(bodies, spec)
    assert t["leg_lift"] < t["foot_plant"] <= t["max_er"] <= t["release"]
    assert t["release"] == 73


def test_feet_stay_on_ground_after_plant(right):
    spec, bodies = right
    plant = ground_truth(bodies, spec)["foot_plant"]
    ys = [b.j["l_an"][1] for b in bodies[plant:]]
    assert max(ys) - min(ys) < 0.01


def test_clean_coordinates_give_truth(right):
    """잡음 없는 마네킹 좌표로 분석하면 정답과 거의 같아야 해요 (분석 로직 자체 확인)."""
    spec, bodies = right
    truth = ground_truth(bodies, spec)
    found = {k: v["frame"] for k, v in analyze(to_sequence(bodies, spec), "R")["moments"].items()}
    for key in truth:
        assert abs(found[key] - truth[key]) <= 2, (key, found, truth)


def test_left_handed_is_mirrored():
    spec = PitchSpec(hand="L")
    r = analyze(to_sequence(make_bodies(spec), spec), "L")
    assert r["quality"]["direction"] == -1
    right = PitchSpec()
    r_r = analyze(to_sequence(make_bodies(right), right), "R")
    assert r["metrics"]["stride_pct"] == pytest.approx(r_r["metrics"]["stride_pct"], abs=0.5)


def test_30fps_truth_is_half_of_60fps():
    spec = PitchSpec(fps=30)
    t = ground_truth(make_bodies(spec), spec)
    assert t["release"] == 37            # 73 / 2 = 36.5 → 가장 가까운 프레임


def test_render_draws_a_person(right):
    _, bodies = right
    cam = Camera(width=320, height=180)
    bg = _background(cam, ss=1)
    frame = render_frame(bodies[0], cam, bg, ss=1)
    assert frame.shape == (180, 320, 3)
    changed = np.abs(frame.astype(int) - bg.astype(int)).sum(axis=2) > 40
    assert 0.02 < changed.mean() < 0.3   # 사람이 화면 일부를 차지해요
