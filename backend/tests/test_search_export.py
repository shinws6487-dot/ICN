"""내 기록 검색(수업 21강 검색 API)과 CSV 내려받기(수업 08강 표 다루기) 테스트."""
import csv
import io

import pytest

from app import worker
from app.demo_motion import make_sequence
from helpers import make_video, new_client, signup, upload


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def player(tmp_path):
    """기록 3개(직구 2·커브 1)를 가진 선수."""
    path = tmp_path / "pitch.mp4"
    make_video(path)
    c = new_client()
    signup(c)
    upload(c, path, memo="불펜 첫날", pitch_count="10", fatigue="good")
    upload(c, path, pitch_type="커브", memo="토요일 레슨")
    upload(c, path, memo="100% 힘으로")
    return c


def _memos(c, **params) -> list[str]:
    r = c.get("/api/analyses", params=params)
    assert r.status_code == 200, r.text
    return [a["memo"] for a in r.json()]


def test_search_by_memo_or_pitch_type(player):
    assert _memos(player, q="레슨") == ["토요일 레슨"]
    assert _memos(player, q="커브") == ["토요일 레슨"]          # 구종으로도 찾아요
    assert len(_memos(player)) == 3                              # 검색어가 없으면 전부
    assert _memos(player, q="없는말") == []


def test_percent_sign_is_searched_as_a_letter(player):
    """% 는 SQL LIKE 에서 '아무 글자'라는 뜻이라, 글자 그대로 찾게 바꿔야 해요."""
    assert _memos(player, q="100%") == ["100% 힘으로"]
    assert _memos(player, q="%") == ["100% 힘으로"]


def test_filter_by_kind(player):
    assert len(_memos(player, kind="pitch")) == 3
    assert _memos(player, kind="bat") == []
    assert player.get("/api/analyses", params={"kind": "golf"}).status_code == 400


def test_search_never_shows_other_peoples_records(player):
    other = new_client()
    signup(other)
    assert _memos(other, q="레슨") == []


def _csv_rows(c, **params):
    r = c.get("/api/analyses/export.csv", params=params)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")                     # 엑셀이 한글을 알아보는 표시
    return list(csv.reader(io.StringIO(text.lstrip("﻿"))))


def test_export_csv_has_header_and_one_row_per_record(player):
    rows = _csv_rows(player)
    head, body = rows[0], rows[1:]
    assert head[:4] == ["기록번호", "날짜", "종류", "손"]
    assert "보폭(%)" in head and "팔 각도(지면 기준)(°)" in head
    assert len(body) == 3
    first = dict(zip(head, body[0]))                      # 오래된 기록이 첫 줄
    assert first["메모"] == "불펜 첫날"
    assert first["투구 수"] == "10" and first["피로"] == "좋음" and first["손"] == "우투"
    assert float(first["보폭(%)"]) > 0


def test_export_bat_uses_batting_columns(player):
    rows = _csv_rows(player, kind="bat")
    assert rows[0][-5:] == ["보폭(%)", "머리 이동(%)", "손 속도(키/초)", "상·하체 분리 각도(°)", "메모"]
    assert len(rows) == 1                                 # 타격 기록은 없어서 머리줄만


def test_export_needs_login_and_is_only_mine(player):
    assert new_client().get("/api/analyses/export.csv").status_code == 401
    other = new_client()
    signup(other)
    assert len(_csv_rows(other)) == 1                     # 남의 기록은 안 들어가요
