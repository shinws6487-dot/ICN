"""컨디션(투구 수·피로도·통증) 기록 테스트."""
import pytest

from app import worker
from app.demo_motion import make_sequence
from app.feedback import condition_cards
from helpers import make_video, new_client, signup, upload


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def video(tmp_path):
    path = tmp_path / "pitch.mp4"
    make_video(path)
    return path


def test_condition_is_saved_and_shown(video):
    c = new_client()
    signup(c)
    r = upload(c, video, pitch_count="20", fatigue="good")
    assert r.status_code == 201, r.text
    first = c.get(f"/api/analyses/{r.json()['id']}").json()
    assert first["condition"] == {"pitch_count": 20, "fatigue": "good", "pain": False}

    r2 = upload(c, video, pitch_count="70", fatigue="tired", pain="1")
    second = c.get(f"/api/analyses/{r2.json()['id']}").json()
    assert second["condition"] == {"pitch_count": 70, "fatigue": "tired", "pain": True}
    titles = [card["title"] for card in second["feedback"]]
    # 통증 카드가 맨 앞, 그다음 컨디션 차이 안내
    assert titles[0] == "통증이 있다고 기록했어요"
    assert "컨디션이 지난번과 달라요" in titles
    body = next(card["body"] for card in second["feedback"] if card["title"] == "컨디션이 지난번과 달라요")
    assert "20구째·좋음" in body and "70구째·피곤" in body

    cmp = c.get(f"/api/compare?before={first['id']}&after={second['id']}").json()
    assert any(card["title"] == "컨디션이 지난번과 달라요" for card in cmp["comparison"]["summary"])


def test_condition_is_optional(video):
    c = new_client()
    signup(c)
    a = c.get(f"/api/analyses/{upload(c, video).json()['id']}").json()
    assert a["condition"] == {"pitch_count": None, "fatigue": None, "pain": False}
    assert all(card["title"] != "통증이 있다고 기록했어요" for card in a["feedback"])


@pytest.mark.parametrize("form", [{"pitch_count": "0"}, {"pitch_count": "많이"}, {"pitch_count": "999"},
                                  {"fatigue": "sleepy"}])
def test_bad_condition_values_are_rejected(video, form):
    c = new_client()
    signup(c)
    assert upload(c, video, **form).status_code == 400


def test_small_differences_do_not_make_a_card():
    same = {"pitch_count": 30, "fatigue": "normal", "pain": False}
    close = {"pitch_count": 45, "fatigue": "normal", "pain": False}
    assert condition_cards(close, same) == []          # 15구 차이·같은 피로도는 안 알려요
    assert condition_cards({"pitch_count": None, "fatigue": None, "pain": False}, same) == []
