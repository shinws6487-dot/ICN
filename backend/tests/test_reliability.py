"""분석 신뢰도(app/reliability.py) 테스트."""
import pytest

from app import worker
from app.analysis import analyze
from app.demo_motion import make_sequence
from app.feedback import build_feedback
from app.mannequin import PitchSpec, make_bodies, to_sequence
from app.reliability import assess
from helpers import make_video, new_client, signup, upload

GOOD = dict(fps=60, detected_rate=1.0, key_visibility=0.95, body_ratio=0.7, clipped=False,
            unclear_moments=0, swap_ratio=0.0, depth_missing=False)


def test_clean_video_is_high():
    assert assess(**GOOD) == {"grade": "high", "score": 100, "reasons": []}


def test_30fps_alone_is_medium():
    r = assess(**{**GOOD, "fps": 30})
    assert r["grade"] == "medium" and r["score"] == 75
    assert "30프레임" in r["reasons"][0]


def test_many_problems_make_it_low_with_biggest_reason_first():
    r = assess(**{**GOOD, "fps": 30, "clipped": True, "body_ratio": 0.2, "unclear_moments": 1})
    assert r["grade"] == "low"
    assert "30프레임" in r["reasons"][0]            # 가장 많이 깎은 이유가 맨 앞
    assert len(r["reasons"]) == 4


@pytest.mark.parametrize("fps, grade", [(60, "high"), (30, "medium")])
def test_mannequin_reliability(fps, grade):
    spec = PitchSpec(fps=fps)
    r = analyze(to_sequence(make_bodies(spec), spec), "R")
    assert r["quality"]["reliability"]["grade"] == grade


def test_low_reliability_card_comes_first():
    quality = {"reliability": {"grade": "low", "score": 40, "reasons": ["사람이 화면에서 작게 나왔어요"]},
               "warnings": []}
    cards = build_feedback({"stride_pct": 70}, None, quality)
    assert cards[0]["title"] == "이번 영상은 분석 신뢰도가 낮아요"
    assert "작게 나왔어요" in cards[0]["body"]
    medium = {"reliability": {"grade": "medium", "score": 70, "reasons": ["x"]}, "warnings": []}
    assert build_feedback({"stride_pct": 70}, None, medium)[0]["title"] == "첫 기록이 저장됐어요"


def test_api_shows_reliability(tmp_path, monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose", lambda path, on_progress=None: make_sequence("R"))
    video = tmp_path / "v.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    a_id = upload(c, video).json()["id"]
    detail = c.get(f"/api/analyses/{a_id}").json()
    assert detail["reliability"] == "high"
    assert detail["quality"]["reliability"]["score"] == 100
    assert c.get("/api/analyses").json()[0]["reliability"] == "high"
