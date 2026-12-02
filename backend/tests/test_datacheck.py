"""데이터 점검·백업(app/datacheck.py) 테스트."""
import sqlite3

import pytest

from app import worker
from app.config import DB_PATH, FRAME_DIR, VIDEO_DIR
from app.datacheck import backup, check_data, remove_orphans
from app.db import engine
from app.demo_motion import make_sequence
from helpers import make_video, new_client, signup, upload
from sqlmodel import Session


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def one_record(tmp_path):
    video = tmp_path / "pitch.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    a_id = upload(c, video).json()["id"]
    return c.get(f"/api/analyses/{a_id}").json()


def _report():
    with Session(engine) as s:
        return check_data(s)


def test_finds_records_whose_files_were_deleted(one_record):
    assert one_record["id"] not in _report().missing
    frame = FRAME_DIR / one_record["moments"]["release"]["image_url"].rsplit("/", 1)[1]
    frame.unlink()
    assert _report().missing[one_record["id"]] == [frame.name]


def test_orphan_files_are_found_and_only_they_are_removed(one_record):
    stray_video = VIDEO_DIR / "stray_test.mp4"
    stray_frame = FRAME_DIR / "a999999_dead_release.jpg"
    stray_video.write_bytes(b"x")
    stray_frame.write_bytes(b"x")
    report = _report()
    assert stray_video in report.orphan_videos and stray_frame in report.orphan_frames
    used = VIDEO_DIR / one_record["video_url"].rsplit("/", 1)[1]
    assert used not in report.orphan_videos

    remove_orphans(report)
    assert not stray_video.exists() and not stray_frame.exists()
    assert used.exists()                                # 쓰고 있는 파일은 그대로


def test_backup_copies_db_and_files(one_record, tmp_path):
    dest = backup(tmp_path / "backups")
    copied = sqlite3.connect(dest / DB_PATH.name)
    assert copied.execute("select count(*) from analysis").fetchone()[0] >= 1
    copied.close()
    video_name = one_record["video_url"].rsplit("/", 1)[1]
    assert (dest / VIDEO_DIR.name / video_name).exists()
    assert any((dest / FRAME_DIR.name).iterdir())
