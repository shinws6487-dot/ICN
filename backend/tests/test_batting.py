"""타격(스윙) 분석 테스트.

3D 마네킹 스윙(app/swing_mannequin.py)은 정답을 알아서
- 핵심 순간 4개(로드·앞발 착지·컨택·팔로스루)를 정답과 2프레임 안으로 찾는지
- 지표가 마네킹을 바꾼 방향대로 움직이는지 (보폭↑, 머리 이동↑, 빠른 스윙 → 손 속도↑)
- 피드백·이전 기록 고르기·비교·장면 댓글이 투구와 섞이지 않는지 확인해요.
"""
import numpy as np
import pytest

from app import worker
from app.analysis import AnalysisError, prepare
from app.batting import SWING_METRIC_KEYS, analyze_swing, compute_swing_metrics
from app.demo_motion import make_sequence
from app.feedback import build_feedback, compute_deltas
from app.mannequin import to_sequence
from app.swing_mannequin import SwingSpec, make_swing_bodies, swing_ground_truth
from helpers import make_video, new_client, signup, upload

VARIANTS = [{}, {"fps": 30}, {"hand": "L"}, {"camera_yaw": 15}, {"swing_frames": 9},
            {"swing_frames": 15}, {"stride": 0.20}, {"stride": 0.06}]


def run(**kw):
    spec = SwingSpec(**kw)
    bodies = make_swing_bodies(spec)
    seq = to_sequence(bodies, spec)
    return spec, bodies, seq, analyze_swing(seq, spec.hand)


@pytest.fixture(scope="module")
def results():
    return {i: run(**v) for i, v in enumerate(VARIANTS)}


@pytest.mark.parametrize("i", range(len(VARIANTS)))
def test_swing_moments_match_truth(results, i):
    spec, bodies, _, r = results[i]
    truth = swing_ground_truth(bodies, spec)
    found = {k: v["frame"] for k, v in r["moments"].items()}
    assert list(found) == ["load", "foot_plant", "contact", "follow"]
    for key in truth:
        assert abs(found[key] - truth[key]) <= 2, (VARIANTS[i], key, found, truth)
    assert truth["load"] < truth["foot_plant"] < truth["contact"] < truth["follow"]


@pytest.mark.parametrize("i", range(len(VARIANTS)))
def test_metrics_close_to_truth_moments(results, i):
    """정답 순간에서 잰 지표와 거의 같아야 해요 (순간을 조금 틀려도 지표가 크게 안 흔들리는지)."""
    spec, bodies, seq, r = results[i]
    truth = swing_ground_truth(bodies, spec)
    img, world = prepare(seq)[:2]
    q = r["quality"]
    ideal = compute_swing_metrics(img, world, truth, q["direction"], q["body_height_px"], seq.fps)
    limits = {"stride_pct": 2.0, "head_move_pct": 2.0, "hand_speed": 0.3, "hip_shoulder_sep": 4.0}
    assert set(r["metrics"]) == set(SWING_METRIC_KEYS)
    for key, lim in limits.items():
        assert abs(r["metrics"][key] - ideal[key]) <= lim, (VARIANTS[i], key, r["metrics"], ideal)


def test_left_handed_batter_is_mirrored(results):
    right, left = results[0][3], results[2][3]
    assert right["quality"]["direction"] == 1 and left["quality"]["direction"] == -1
    for key in SWING_METRIC_KEYS:
        assert left["metrics"][key] == pytest.approx(right["metrics"][key], abs=0.5), key


def test_metrics_follow_the_motion():
    base = run()[3]["metrics"]
    assert run(stride=0.20)[3]["metrics"]["stride_pct"] > base["stride_pct"] + 5
    assert run(head_shift=0.0)[3]["metrics"]["head_move_pct"] < base["head_move_pct"] - 2
    assert run(swing_frames=9)[3]["metrics"]["hand_speed"] > base["hand_speed"] + 0.5
    small, big = run(separation=10)[3]["metrics"], run(separation=35)[3]["metrics"]
    assert small["hip_shoulder_sep"] < base["hip_shoulder_sep"] < big["hip_shoulder_sep"]


def test_no_swing_is_reported():
    """서 있기만 한 영상은 스윙을 못 찾았다고 알려 줘요."""
    spec = SwingSpec()
    bodies = make_swing_bodies(spec)
    still = [bodies[0]] * len(bodies)
    with pytest.raises(AnalysisError, match="스윙을 찾지 못했어요"):
        analyze_swing(to_sequence(still, spec), "R")


def test_low_fps_tip_talks_about_contact(results):
    tips = results[1][3]["quality"]["warnings"]
    assert any("컨택 순간과 손 속도가" in t for t in tips)


def test_render_draws_batter_with_bat():
    from app.mannequin import Camera, _background, render_frame
    spec = SwingSpec(width=320, height=180)
    b = make_swing_bodies(spec)[0]
    assert b.bat is not None and not b.glove and not b.has_ball
    cam = Camera(320, 180)
    bg = _background(cam, ss=1)
    frame = render_frame(b, cam, bg, ss=1)
    changed = np.abs(frame.astype(int) - bg.astype(int)).sum(axis=2) > 40
    assert 0.02 < changed.mean() < 0.3


# ---------------------------------------------------------------------------
# 피드백
# ---------------------------------------------------------------------------
PREV = {"stride_pct": 45.0, "head_move_pct": 5.0, "hand_speed": 3.4, "hip_shoulder_sep": 22.0}


def test_swing_feedback_cards():
    cur = {"stride_pct": 52.0, "head_move_pct": 5.5, "hand_speed": 3.0, "hip_shoulder_sep": 30.0}
    cards = {c["title"]: c for c in build_feedback(cur, PREV, kind="bat")}
    assert cards["보폭이 넓어졌어요"]["tag"] == "change"
    assert cards["손 속도가 느려졌어요"]["tag"] == "check"
    assert "3.4키/초 → 3.0키/초" in cards["손 속도가 느려졌어요"]["body"]
    assert cards["상·하체 분리가 커진 것 같아요"]["tag"] == "check"   # 추정 지표
    assert "머리 이동" in cards["비슷하게 유지된 지표"]["body"]
    # 투구 카드(팔 각도·투구폼)는 나오지 않아요
    assert not any("팔 각도" in t or "투구폼" in t for t in cards)


def test_swing_deltas_use_swing_metrics():
    d = compute_deltas({**PREV, "hand_speed": 3.8}, PREV, "bat")
    assert set(d) == set(SWING_METRIC_KEYS)
    assert d["hand_speed"]["changed"] and d["hand_speed"]["delta"] == 0.4


# ---------------------------------------------------------------------------
# 업로드 → 분석 → 비교 → 팀 공유 (API)
# ---------------------------------------------------------------------------
@pytest.fixture()
def fake_pose(monkeypatch):
    swing = run()[2]
    pitch = make_sequence("R")
    current = {"seq": swing}
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: current["seq"])
    return current, swing, pitch


def test_upload_swing_and_keep_kinds_apart(tmp_path, fake_pose):
    current, swing, pitch = fake_pose
    video = tmp_path / "swing.mp4"
    make_video(video)
    c = new_client()
    signup(c)

    current["seq"] = pitch
    p1 = upload(c, video).json()["id"]                          # 투구
    current["seq"] = swing
    r = upload(c, video, kind="bat", pitch_type="아무거나", arm_style="over", pitch_count="50")
    assert r.status_code == 201, r.text
    b1 = r.json()["id"]
    b2 = upload(c, video, kind="bat").json()["id"]

    bat1 = c.get(f"/api/analyses/{b1}").json()
    assert bat1["kind"] == "bat" and bat1["status"] == "done", bat1["error"]
    assert set(bat1["metrics"]) == set(SWING_METRIC_KEYS)
    assert list(bat1["moments"]) == ["load", "foot_plant", "contact", "follow"]
    # 타격에는 구종·투구폼·투구 수가 없어요 (보내도 무시해요)
    assert bat1["pitch_type"] == "" and bat1["chosen_arm_style"] == "auto"
    assert bat1["condition"]["pitch_count"] is None
    assert bat1["previous"] is None                             # 앞의 투구 기록과 비교하지 않아요

    bat2 = c.get(f"/api/analyses/{b2}").json()
    assert bat2["previous"]["id"] == b1                          # 타격은 타격끼리
    assert c.get(f"/api/compare?before={b1}&after={b2}").status_code == 200
    mixed = c.get(f"/api/compare?before={p1}&after={b2}")
    assert mixed.status_code == 400 and "서로 비교할 수 없어요" in mixed.json()["detail"]

    kinds = {a["id"]: a["kind"] for a in c.get("/api/analyses").json()}
    assert kinds == {p1: "pitch", b1: "bat", b2: "bat"}


def test_bad_kind_is_rejected(tmp_path):
    video = tmp_path / "v.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    assert upload(c, video, kind="run").status_code == 400


def test_scene_comments_follow_the_video_kind(tmp_path, fake_pose):
    video = tmp_path / "swing.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    a_id = upload(c, video, kind="bat").json()["id"]
    g = c.post("/api/groups", json={"name": "타격 연습반", "kind": "club"}).json()
    post = c.post(f"/api/groups/{g['id']}/posts", json={"body": "스윙 봐 주세요", "analysis_id": a_id}).json()
    ok = c.post(f"/api/posts/{post['id']}/comments", json={"body": "컨택 좋아요", "moment": "contact"})
    assert ok.status_code == 201
    bad = c.post(f"/api/posts/{post['id']}/comments", json={"body": "릴리스?", "moment": "release"})
    assert bad.status_code == 400 and "타격 장면" in bad.json()["detail"]
    feed = c.get(f"/api/groups/{g['id']}/posts").json()
    assert feed[0]["analysis"]["kind"] == "bat"
