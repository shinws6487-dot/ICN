"""새 댓글 알림 테스트 (권한 포함)."""
import time

import pytest

from helpers import new_client, signup


@pytest.fixture()
def team():
    """팀장(코치), 선수, 바깥 사람. 선수가 글을 하나 써 둬요."""
    coach, player, outsider = new_client(), new_client(), new_client()
    signup(coach, "김코치")
    signup(player, "에이스")
    signup(outsider, "구경꾼")
    g = coach.post("/api/groups", json={"name": "알림 테스트 팀", "kind": "academy"}).json()
    player.post("/api/groups/join", json={"invite_code": g["invite_code"]})
    post = player.post(f"/api/groups/{g['id']}/posts", json={"body": "폼 봐 주세요"}).json()
    return {"coach": coach, "player": player, "outsider": outsider, "group": g, "post": post}


def _comment(client, post_id, body):
    r = client.post(f"/api/posts/{post_id}/comments", json={"body": body})
    assert r.status_code == 201, r.text


def test_comment_on_my_post_is_a_new_notification(team):
    assert team["player"].get("/api/notifications").json() == {"unread": 0, "items": []}
    _comment(team["coach"], team["post"]["id"], "토요일에 머리 위치 봐요")

    n = team["player"].get("/api/notifications").json()
    assert n["unread"] == 1
    item = n["items"][0]
    assert item["author"] == "김코치" and item["body"] == "토요일에 머리 위치 봐요" and item["why"] == "my_post"
    assert item["group_name"] == "알림 테스트 팀" and item["unread"] is True
    # 내가 단 댓글은 나에게 알리지 않아요.
    assert team["coach"].get("/api/notifications").json()["unread"] == 0


def test_mark_read_clears_unread_but_keeps_list(team):
    _comment(team["coach"], team["post"]["id"], "좋아요")
    assert team["player"].post("/api/notifications/read").status_code == 204
    n = team["player"].get("/api/notifications").json()
    assert n["unread"] == 0 and len(n["items"]) == 1 and n["items"][0]["unread"] is False

    time.sleep(0.01)
    _comment(team["coach"], team["post"]["id"], "하나 더")
    assert team["player"].get("/api/notifications").json()["unread"] == 1


def test_replies_reach_people_who_commented(team):
    _comment(team["coach"], team["post"]["id"], "토요일에 같이 봐요")
    _comment(team["player"], team["post"]["id"], "네!")
    coach_n = team["coach"].get("/api/notifications").json()
    assert coach_n["unread"] == 1 and coach_n["items"][0]["why"] == "commented"


def test_outsiders_and_former_members_get_nothing(team):
    _comment(team["coach"], team["post"]["id"], "팀 안 이야기")
    assert team["outsider"].get("/api/notifications").json() == {"unread": 0, "items": []}

    # 선수가 팀을 나가면 그 팀의 알림도 안 보여요.
    me = team["player"].get("/api/auth/me").json()
    r = team["player"].delete(f"/api/groups/{team['group']['id']}/members/{me['id']}")
    assert r.status_code == 204
    assert team["player"].get("/api/notifications").json()["items"] == []


def test_requires_login():
    c = new_client()
    assert c.get("/api/notifications").status_code == 401
    assert c.post("/api/notifications/read").status_code == 401
