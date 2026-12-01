"""좌우 뒤바뀜 바로잡기(analysis.find_swap_frames / apply_swaps) 테스트.

잡음 없는 3D 마네킹 좌표에, 실제 MediaPipe 가 마네킹 영상에서 보였던 실수를 일부러 넣어요.
  - 55~58, 62~63 프레임: 몸 전체(팔·다리) 좌우가 통째로 바뀜
  - 84 프레임부터 끝까지: 다리만 좌우가 바뀐 채로 계속됨
"""
import numpy as np
import pytest

from app.analysis import (SWAP_GROUPS, Sides, analyze, apply_swaps, fill_gaps, find_swap_frames,
                          speed)
from app.mannequin import PitchSpec, ground_truth, make_bodies, to_sequence

WHOLE_BODY = [55, 56, 57, 58, 62, 63]
LEGS_FROM = 84


def _swap(arr, frames, group):
    for l, r in SWAP_GROUPS[group]:
        arr[frames, l], arr[frames, r] = arr[frames, r].copy(), arr[frames, l].copy()


def _with_mistakes(seq):
    for arr in (seq.img, seq.world, seq.vis):
        _swap(arr, WHOLE_BODY, "팔")
        _swap(arr, WHOLE_BODY, "다리")
        _swap(arr, list(range(LEGS_FROM, arr.shape[0])), "다리")
    return seq


@pytest.fixture(scope="module")
def mannequin():
    spec = PitchSpec()
    bodies = make_bodies(spec)
    return spec, bodies, ground_truth(bodies, spec)


def test_clean_motion_needs_no_fix(mannequin):
    spec, bodies, _ = mannequin
    swaps = find_swap_frames(to_sequence(bodies, spec).img)
    assert all(not v.any() for v in swaps.values())


def test_finds_exactly_the_swapped_frames(mannequin):
    spec, bodies, _ = mannequin
    seq = _with_mistakes(to_sequence(bodies, spec))
    swaps = find_swap_frames(fill_gaps(seq.img))
    assert np.flatnonzero(swaps["팔"]).tolist() == WHOLE_BODY
    assert np.flatnonzero(swaps["다리"]).tolist() == WHOLE_BODY + list(range(LEGS_FROM, seq.n_frames))


def test_fix_restores_original_coordinates(mannequin):
    spec, bodies, _ = mannequin
    clean = to_sequence(bodies, spec)
    bad = _with_mistakes(to_sequence(bodies, spec))
    swaps = find_swap_frames(bad.img)
    # 이미지 좌표·3D 좌표·보이는 정도 모두 원래대로 돌아와야 해요.
    assert np.allclose(apply_swaps(bad.img, swaps), clean.img)
    assert np.allclose(apply_swaps(bad.world, swaps), clean.world)
    assert np.allclose(apply_swaps(bad.vis, swaps), clean.vis)


def test_mistakes_would_break_release_without_fix(mannequin):
    """넣은 실수가 실제로 해로운지 확인 (안 그러면 아래 테스트가 의미가 없어요)."""
    spec, bodies, truth = mannequin
    bad = _with_mistakes(to_sequence(bodies, spec))
    wrist = Sides.for_hand("R").throw_wrist
    fake_peak = int(np.argmax(speed(bad.img[:, wrist], spec.fps)))
    assert abs(fake_peak - truth["release"]) > 5


def test_analysis_survives_swaps(mannequin):
    spec, bodies, truth = mannequin
    r = analyze(_with_mistakes(to_sequence(bodies, spec)), "R")
    found = {k: v["frame"] for k, v in r["moments"].items()}
    for key in truth:
        assert abs(found[key] - truth[key]) <= 2, (key, found, truth)
    clean = analyze(to_sequence(bodies, spec), "R")["metrics"]
    for key, value in clean.items():
        assert r["metrics"][key] == pytest.approx(value, abs=1.0), key
    assert r["quality"]["swap_fixed_frames"] == len(WHOLE_BODY) + len(bodies) - LEGS_FROM


def test_whole_video_swapped_keeps_mediapipe_labels():
    """처음부터 끝까지 좌우가 바뀌어 있으면 '이어짐'만으로는 알 수 없어요.
    그럴 땐 억지로 뒤집지 않고 MediaPipe 가 붙인 이름을 그대로 둬야 해요."""
    spec = PitchSpec()
    seq = to_sequence(make_bodies(spec), spec)
    _swap(seq.img, list(range(seq.n_frames)), "팔")
    swaps = find_swap_frames(seq.img)
    assert not swaps["팔"].any()
