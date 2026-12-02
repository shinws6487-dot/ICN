"""영상·장면 이미지 파일이 서버에서 사라진 기록 테스트.

서버가 켜진 채로 backend/data 를 지우면, Windows 에서는 쓰는 중인 DB 파일만 못 지우고
영상·사진 파일만 지워져요. 그러면 기록은 남는데 사진 주소가 깨져서 비교 화면에 사진이 안 나왔어요.
이제는 사라진 파일 주소를 보내지 않고, files_missing 으로 화면에 안내하게 해요.
"""
import pytest

from app import worker
from app.config import FRAME_DIR, VIDEO_DIR
from app.demo_motion import make_sequence
from helpers import make_video, new_client, signup, upload


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def two_records(tmp_path):
    video = tmp_path / "pitch.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    ids = [upload(c, video).json()["id"] for _ in range(2)]
    return c, ids


def _delete_files(detail):
    """그 기록의 영상·사진 파일만 지워요 (DB 는 그대로)."""
    (VIDEO_DIR / detail["video_url"].rsplit("/", 1)[1]).unlink()
    for m in detail["moments"].values():
        (FRAME_DIR / m["image_url"].rsplit("/", 1)[1]).unlink()


def test_files_present_by_default(two_records):
    c, ids = two_records
    a = c.get(f"/api/analyses/{ids[0]}").json()
    assert a["files_missing"] is False
    assert a["video_url"] and all(m["image_url"] for m in a["moments"].values())
    assert c.get(a["moments"]["foot_plant"]["image_url"]).status_code == 200


def test_missing_files_are_reported_instead_of_broken_links(two_records):
    c, ids = two_records
    _delete_files(c.get(f"/api/analyses/{ids[0]}").json())

    gone = c.get(f"/api/analyses/{ids[0]}").json()
    assert gone["files_missing"] is True
    assert gone["video_url"] is None
    assert all(m["image_url"] is None for m in gone["moments"].values())
    # 지표·피드백은 그대로 남아요.
    assert gone["metrics"]["stride_pct"] is not None and gone["feedback"]

    listed = {a["id"]: a for a in c.get("/api/analyses").json()}
    assert listed[ids[0]]["files_missing"] is True and listed[ids[0]]["thumbnail_url"] is None
    assert listed[ids[1]]["files_missing"] is False

    # 비교 API 도 깨진 주소 대신 None 과 files_missing 을 보내요.
    cmp = c.get(f"/api/compare?before={ids[0]}&after={ids[1]}").json()
    assert cmp["before"]["files_missing"] is True
    assert cmp["before"]["moments"]["foot_plant"]["image_url"] is None
    assert cmp["after"]["moments"]["foot_plant"]["image_url"]
