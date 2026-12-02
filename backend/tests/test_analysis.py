import numpy as np
import pytest

from app.analysis import AnalysisError, analyze
from app.demo_motion import make_sequence


def test_finds_key_moments_in_order():
    r = analyze(make_sequence("R"), "R")
    m = {k: v["frame"] for k, v in r["moments"].items()}
    assert 32 <= m["leg_lift"] <= 38
    assert 52 <= m["foot_plant"] <= 60
    assert 61 <= m["release"] <= 67
    assert m["leg_lift"] < m["foot_plant"] <= m["max_er"] <= m["release"]
    assert r["quality"]["direction"] == 1


def test_metrics_close_to_truth():
    met = analyze(make_sequence("R"), "R")["metrics"]
    assert met["stride_pct"] == pytest.approx(80, abs=6)
    assert met["hip_shoulder_sep"] == pytest.approx(35, abs=3)
    assert met["trunk_tilt"] > 0           # 앞으로 기울어짐
    assert -90 <= met["arm_angle"] <= 90


def test_left_handed_mirror_gives_same_metrics():
    r = analyze(make_sequence("R"), "R")
    l = analyze(make_sequence("L"), "L")
    assert l["quality"]["direction"] == -1
    for k in ("stride_pct", "trunk_tilt", "arm_angle"):
        assert l["metrics"][k] == pytest.approx(r["metrics"][k], abs=1.0)


def test_handles_missing_frames():
    r = analyze(make_sequence("R", detect_ratio=0.85, seed=3), "R")
    assert 50 <= r["moments"]["foot_plant"]["frame"] <= 62
    assert r["metrics"]["stride_pct"] == pytest.approx(80, abs=8)


def test_rejects_video_without_person():
    with pytest.raises(AnalysisError):
        analyze(make_sequence("R", detect_ratio=0.2, seed=1), "R")


def test_no_nan_in_output():
    r = analyze(make_sequence("R"), "R")
    for v in r["metrics"].values():
        assert v is None or np.isfinite(v)


def test_missing_model_message(tmp_path):
    from app.pose import PoseError, extract_pose
    with pytest.raises(PoseError, match="download_model"):
        extract_pose(tmp_path / "x.mp4", model_path=tmp_path / "none.task")
