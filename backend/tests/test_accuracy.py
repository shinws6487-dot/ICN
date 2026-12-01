"""정확도 확인 도구(app/accuracy.py) 테스트. 가짜 투구 동작으로 돌려요."""
import numpy as np

from app.accuracy import compare_to_labels, find_side_swaps, signal_traces, summarize
from app.analysis import L_ANKLE, R_ANKLE, analyze
from app.demo_motion import make_sequence


def test_compare_to_labels_counts_ms_and_skips_unknown():
    found = {"leg_lift": 35, "foot_plant": 55, "max_er": 62, "release": 65}
    labels = {"hand": "R", "leg_lift": 34, "foot_plant": 50, "max_er": None}
    c = compare_to_labels(found, labels, fps=60, tolerance_ms=50)
    assert set(c) == {"leg_lift", "foot_plant"}          # 정답이 없는 순간은 빠져요
    assert c["leg_lift"]["diff_frames"] == 1
    assert c["leg_lift"]["ok"] is True                   # 1프레임 = 16.7ms
    assert c["foot_plant"]["diff_ms"] == 83.3
    assert c["foot_plant"]["ok"] is False                # 5프레임 = 83ms > 50ms


def test_summarize_averages_across_videos():
    a = compare_to_labels({"release": 70}, {"release": 68}, fps=30)   # +66.7ms
    b = compare_to_labels({"release": 50}, {"release": 51}, fps=30)   # -33.3ms
    s = summarize([a, b])["release"]
    assert s["count"] == 2 and s["ok"] == 1
    assert s["mean_abs_ms"] == 50.0
    assert s["mean_signed_ms"] == 16.7                   # 평균적으로 조금 늦게 잡는 버릇


def test_no_swaps_in_clean_motion():
    seq = make_sequence("R")
    assert all(not v for v in find_side_swaps(seq, 600).values())


def test_detects_injected_left_right_swap():
    seq = make_sequence("R")
    # 발 착지 뒤(두 발이 멀리 떨어진 때) 60~64 프레임에서 왼발·오른발을 일부러 바꿔요.
    swapped = seq.img[60:65, [L_ANKLE, R_ANKLE]].copy()
    seq.img[60:65, L_ANKLE], seq.img[60:65, R_ANKLE] = swapped[:, 1], swapped[:, 0]
    frames = find_side_swaps(seq, 600)["발목"]
    assert frames == [60, 65]                            # 바뀌는 순간과 되돌아오는 순간


def test_signal_traces_match_moments():
    seq = make_sequence("R")
    r = analyze(seq, "R")
    t = signal_traces(seq, "R", r["quality"]["body_height_px"])
    assert all(len(v) == seq.n_frames for v in t.values())
    assert all(np.isfinite(v).all() for v in t.values())
    # 무릎 높이 그래프의 꼭대기가 '다리 들기'와 같은 곳이어야 해요.
    assert abs(int(np.argmax(t["knee_h"])) - r["moments"]["leg_lift"]["frame"]) <= 1
