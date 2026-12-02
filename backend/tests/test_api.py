"""로그인 + 내 분석 흐름 테스트: 업로드 → 분석 → 결과 → 두 번째 업로드 → 비교 → 삭제.

MediaPipe 대신 가짜 관절 데이터(app/demo_motion.py)를 넣어서, 모델 파일 없이도 돌아가요.
"""
import pytest

from app import worker
from app.demo_motion import make_sequence
from helpers import make_video, new_client, signup, upload


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def video_file(tmp_path):
    path = tmp_path / "pitch.mp4"
    make_video(path)
    return path


def test_auth_flow():
    c = new_client()
    assert c.get("/api/auth/me").status_code == 401
    u = signup(c, "강속구")
    assert c.get("/api/auth/me").json()["nickname"] == "강속구"
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401

    bad = c.post("/api/auth/login", json={"username": u["username"], "password": "wrong-pass"})
    assert bad.status_code == 401
    ok = c.post("/api/auth/login", json={"username": u["username"], "password": "password123"})
    assert ok.status_code == 200
    assert c.get("/api/auth/me").status_code == 200


def test_signup_validation():
    c = new_client()
    r = c.post("/api/auth/signup", json={"username": "AB", "nickname": "x", "password": "1"})
    assert r.status_code == 400
    u = signup(c)
    dup = new_client().post("/api/auth/signup",
                            json={"username": u["username"], "nickname": "다른", "password": "password123"})
    assert dup.status_code == 409


def test_requires_login(video_file):
    c = new_client()
    assert c.get("/api/analyses").status_code == 401
    assert upload(c, video_file).status_code == 401


def test_full_flow(video_file):
    c = new_client()
    signup(c)
    r = upload(c, video_file, memo="불펜 40구째")
    assert r.status_code == 201, r.text
    first_id = r.json()["id"]

    d = c.get(f"/api/analyses/{first_id}").json()
    assert d["status"] == "done", d["error"]
    assert set(d["metrics"]) == {"stride_pct", "hip_shoulder_sep", "trunk_tilt", "arm_angle"}
    assert d["feedback"][0]["title"] == "첫 기록이 저장됐어요"
    img = d["moments"]["foot_plant"]["image_url"]
    assert img and c.get(img).status_code == 200
    assert c.get(d["video_url"]).status_code == 200

    second_id = upload(c, video_file).json()["id"]
    d2 = c.get(f"/api/analyses/{second_id}").json()
    assert d2["previous"]["id"] == first_id

    cmp = c.get(f"/api/compare?before={first_id}&after={second_id}").json()
    assert cmp["comparison"]["deltas"]["stride_pct"]["delta"] == 0.0

    assert [i["id"] for i in c.get("/api/analyses").json()] == [second_id, first_id]

    assert c.delete(f"/api/analyses/{first_id}").status_code == 204
    assert c.get(f"/api/analyses/{first_id}").status_code == 404
    assert c.get(f"/api/analyses/{second_id}").json()["previous"] is None


def test_other_users_cannot_see_my_records(video_file):
    me, other = new_client(), new_client()
    signup(me)
    signup(other)
    a_id = upload(me, video_file).json()["id"]
    d = me.get(f"/api/analyses/{a_id}").json()

    assert other.get(f"/api/analyses/{a_id}").status_code == 404
    assert other.get("/api/analyses").json() == []
    assert other.get(d["moments"]["release"]["image_url"]).status_code == 404
    assert other.get(d["video_url"]).status_code == 404
    assert new_client().get(d["video_url"]).status_code == 401   # 로그인 안 한 사람

    # 다른 사람 기록은 내 '이전 기록'으로 잡히지 않아요.
    o_id = upload(other, video_file).json()["id"]
    assert other.get(f"/api/analyses/{o_id}").json()["previous"] is None


def test_rejects_wrong_file_type(tmp_path):
    c = new_client()
    signup(c)
    p = tmp_path / "note.txt"
    p.write_text("hello")
    with open(p, "rb") as f:
        r = c.post("/api/analyses", files={"video": ("note.txt", f, "text/plain")})
    assert r.status_code == 400


def test_failed_analysis_shows_reason(video_file, monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R", detect_ratio=0.1))
    c = new_client()
    signup(c)
    a_id = upload(c, video_file).json()["id"]
    d = c.get(f"/api/analyses/{a_id}").json()
    assert d["status"] == "failed"
    assert "사람을" in d["error"]

