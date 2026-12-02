"""코치 과제 테스트 (권한 포함)."""
from datetime import date, timedelta

import pytest

from helpers import new_client, signup


@pytest.fixture()
def team():
    """팀장(코치), 선수 둘, 바깥 사람."""
    coach, a, b, outsider = new_client(), new_client(), new_client(), new_client()
    signup(coach, "김코치")
    ua, ub, uo = signup(a, "에이스"), signup(b, "막내"), signup(outsider, "구경꾼")
    g = coach.post("/api/groups", json={"name": "과제 테스트 팀", "kind": "academy"}).json()
    for c in (a, b):
        c.post("/api/groups/join", json={"invite_code": g["invite_code"]})
    return {"coach": coach, "a": a, "b": b, "outsider": outsider, "g": g,
            "a_id": ua["id"], "b_id": ub["id"], "out_id": uo["id"]}


def _assign(client, gid, **kw):
    payload = {"title": "앞발 착지 연습 영상 올리기", "body": "토요일 전까지 측면 영상 1개",
               "due_date": (date.today() + timedelta(days=3)).isoformat(), **kw}
    return client.post(f"/api/groups/{gid}/assignments", json=payload)


def test_coach_assigns_to_all_members_by_default(team):
    r = _assign(team["coach"], team["g"]["id"])
    assert r.status_code == 201, r.text
    batch = r.json()
    assert [x["user"]["nickname"] for x in batch["assignees"]] == ["막내", "에이스"]   # 코치 자신은 빼요
    assert batch["done_count"] == 0 and batch["due_date"]


def test_only_staff_can_assign_and_only_to_members(team):
    gid = team["g"]["id"]
    assert _assign(team["a"], gid).status_code == 403
    assert _assign(team["outsider"], gid).status_code == 404
    assert _assign(team["coach"], gid, assignee_ids=[team["out_id"]]).status_code == 400
    assert _assign(team["coach"], gid, title="").status_code == 400
    assert _assign(team["coach"], gid, due_date=(date.today() - timedelta(days=1)).isoformat()).status_code == 400


def test_members_see_only_their_own(team):
    gid = team["g"]["id"]
    _assign(team["coach"], gid)
    mine = team["a"].get("/api/assignments/mine").json()
    assert len(mine) == 1 and mine[0]["author"]["nickname"] == "김코치" and mine[0]["done_at"] is None
    seen_by_a = team["a"].get(f"/api/groups/{gid}/assignments").json()
    assert seen_by_a["is_staff"] is False
    assert [x["user"]["nickname"] for x in seen_by_a["batches"][0]["assignees"]] == ["에이스"]
    seen_by_coach = team["coach"].get(f"/api/groups/{gid}/assignments").json()
    assert seen_by_coach["is_staff"] and len(seen_by_coach["batches"][0]["assignees"]) == 2
    assert team["outsider"].get("/api/assignments/mine").json() == []
    assert team["outsider"].get(f"/api/groups/{gid}/assignments").status_code == 404


def test_only_the_assignee_marks_done(team):
    gid = team["g"]["id"]
    _assign(team["coach"], gid)
    a_item = team["a"].get("/api/assignments/mine").json()[0]
    assert team["b"].post(f"/api/assignments/{a_item['id']}/done", json={}).status_code == 404
    assert team["coach"].post(f"/api/assignments/{a_item['id']}/done", json={}).status_code == 404

    r = team["a"].post(f"/api/assignments/{a_item['id']}/done", json={"note": "3개 찍었어요"})
    assert r.status_code == 200 and r.json()["done_at"]
    batch = team["coach"].get(f"/api/groups/{gid}/assignments").json()["batches"][0]
    assert batch["done_count"] == 1
    done = next(x for x in batch["assignees"] if x["user"]["nickname"] == "에이스")
    assert done["done_note"] == "3개 찍었어요"

    assert team["a"].post(f"/api/assignments/{a_item['id']}/undo").json()["done_at"] is None


def test_new_assignment_is_a_notification(team):
    _assign(team["coach"], team["g"]["id"])
    n = team["a"].get("/api/notifications").json()
    assert n["unread"] == 1
    assert n["items"][0]["type"] == "assignment" and n["items"][0]["author"] == "김코치"
    assert team["coach"].get("/api/notifications").json()["unread"] == 0


def test_leaving_or_deleting_cleans_up(team):
    gid = team["g"]["id"]
    batch = _assign(team["coach"], gid).json()["batch"]
    # 선수가 팀을 나가면 받은 과제도 사라져요
    assert team["a"].delete(f"/api/groups/{gid}/members/{team['a_id']}").status_code == 204
    assert team["a"].get("/api/assignments/mine").json() == []
    # 과제 삭제는 팀장·코치만
    assert team["b"].delete(f"/api/groups/{gid}/assignments/{batch}").status_code == 403
    assert team["coach"].delete(f"/api/groups/{gid}/assignments/{batch}").status_code == 204
    assert team["b"].get("/api/assignments/mine").json() == []
    # 과제가 있는 팀도 지울 수 있어요
    _assign(team["coach"], gid)
    assert team["coach"].delete(f"/api/groups/{gid}").status_code == 204
