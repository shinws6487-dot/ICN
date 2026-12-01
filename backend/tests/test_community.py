"""커뮤니티 테스트: 팀 만들기 → 초대 코드로 참여 → 영상 공유 → 댓글·좋아요 → 권한."""
import pytest

from app import worker
from app.demo_motion import make_sequence
from helpers import make_video, new_client, signup, upload


@pytest.fixture(autouse=True)
def fake_pose(monkeypatch):
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: make_sequence("R"))


@pytest.fixture()
def team(tmp_path):
    """팀장(코치 역할 아님), 팀원, 바깥 사람 3명과 팀 하나."""
    owner, member, outsider = new_client(), new_client(), new_client()
    o = signup(owner, "감독님")
    m = signup(member, "에이스")
    signup(outsider, "구경꾼")
    g = owner.post("/api/groups", json={"name": "오산 주말야구단", "kind": "club"}).json()
    joined = member.post("/api/groups/join", json={"invite_code": g["invite_code"].lower()})
    assert joined.status_code == 200 and joined.json()["my_role"] == "member"
    video = tmp_path / "v.mp4"
    make_video(video)
    return {"owner": owner, "member": member, "outsider": outsider, "group": g,
            "owner_id": o["id"], "member_id": m["id"], "video": video}


def test_create_and_join(team):
    g = team["owner"].get(f"/api/groups/{team['group']['id']}").json()
    assert g["member_count"] == 2
    assert [x["role"] for x in g["members"]] == ["owner", "member"]
    assert team["member"].get("/api/groups").json()[0]["name"] == "오산 주말야구단"
    bad = team["outsider"].post("/api/groups/join", json={"invite_code": "ZZZZZZ"})
    assert bad.status_code == 404


def test_share_video_comment_like(team):
    gid = team["group"]["id"]
    member = team["member"]
    a_id = upload(member, team["video"]).json()["id"]

    post = member.post(f"/api/groups/{gid}/posts",
                       json={"body": "보폭 좀 봐 주세요", "analysis_id": a_id})
    assert post.status_code == 201, post.text
    pid = post.json()["id"]

    # 팀장은 공유된 영상과 장면 이미지를 볼 수 있어요.
    owner = team["owner"]
    detail = owner.get(f"/api/posts/{pid}").json()
    assert detail["analysis"]["metrics"]["stride_pct"] > 0
    assert detail["analysis"]["previous"] is None      # 다른 기록 정보는 숨김
    assert owner.get(detail["analysis"]["moments"]["release"]["image_url"]).status_code == 200
    assert owner.get(detail["analysis"]["video_url"]).status_code == 200
    # 공유는 '보기'만 허용 — 남의 분석 기록 API 는 여전히 못 봐요.
    assert owner.get(f"/api/analyses/{a_id}").status_code == 404

    c = owner.post(f"/api/posts/{pid}/comments", json={"body": "앞발이 좋아요", "moment": "foot_plant"})
    assert c.status_code == 201 and c.json()["author"]["role"] == "owner"
    assert owner.post(f"/api/posts/{pid}/comments", json={"body": "x", "moment": "bad"}).status_code == 400

    like = owner.post(f"/api/posts/{pid}/like").json()
    assert like == {"liked": True, "like_count": 1}
    assert owner.post(f"/api/posts/{pid}/like").json() == {"liked": False, "like_count": 0}

    feed = member.get(f"/api/groups/{gid}/posts").json()
    assert feed[0]["comment_count"] == 1 and feed[0]["analysis"]["thumbnail_url"]


def test_outsider_sees_nothing(team):
    gid = team["group"]["id"]
    a_id = upload(team["member"], team["video"]).json()["id"]
    pid = team["member"].post(f"/api/groups/{gid}/posts", json={"analysis_id": a_id}).json()["id"]
    detail = team["member"].get(f"/api/posts/{pid}").json()

    out = team["outsider"]
    assert out.get(f"/api/groups/{gid}").status_code == 404
    assert out.get(f"/api/groups/{gid}/posts").status_code == 404
    assert out.get(f"/api/posts/{pid}").status_code == 404
    assert out.post(f"/api/posts/{pid}/comments", json={"body": "hi"}).status_code == 404
    assert out.get(detail["analysis"]["video_url"]).status_code == 404


def test_cannot_share_someone_elses_analysis(team):
    gid = team["group"]["id"]
    a_id = upload(team["member"], team["video"]).json()["id"]
    r = team["owner"].post(f"/api/groups/{gid}/posts", json={"analysis_id": a_id})
    assert r.status_code == 404


def test_roles_and_moderation(team):
    gid, owner, member = team["group"]["id"], team["owner"], team["member"]
    # 팀원은 역할을 못 바꾸고, 팀장은 코치로 지정할 수 있어요.
    assert member.patch(f"/api/groups/{gid}/members/{team['member_id']}", json={"role": "coach"}).status_code == 403
    assert owner.patch(f"/api/groups/{gid}/members/{team['member_id']}", json={"role": "coach"}).json()["role"] == "coach"

    pid = member.post(f"/api/groups/{gid}/posts", json={"body": "질문 있어요"}).json()["id"]
    assert member.get(f"/api/posts/{pid}").json()["author"]["role"] == "coach"
    # 팀장은 다른 사람 글도 지울 수 있어요.
    assert owner.delete(f"/api/posts/{pid}").status_code == 204

    # 초대 코드 바꾸기: 예전 코드는 더 이상 안 돼요.
    old = team["group"]["invite_code"]
    new = owner.post(f"/api/groups/{gid}/invite-code").json()["invite_code"]
    assert new != old
    assert team["outsider"].post("/api/groups/join", json={"invite_code": old}).status_code == 404


def test_leave_removes_my_posts_and_access(team):
    gid, member = team["group"]["id"], team["member"]
    a_id = upload(member, team["video"]).json()["id"]
    member.post(f"/api/groups/{gid}/posts", json={"analysis_id": a_id})
    assert member.delete(f"/api/groups/{gid}/members/{team['member_id']}").status_code == 204
    assert team["owner"].get(f"/api/groups/{gid}/posts").json() == []
    assert member.get(f"/api/groups/{gid}").status_code == 404
    # 팀장은 나갈 수 없어요.
    assert team["owner"].delete(f"/api/groups/{gid}/members/{team['owner_id']}").status_code == 400


def test_deleting_analysis_keeps_post_text(team):
    gid, member = team["group"]["id"], team["member"]
    a_id = upload(member, team["video"]).json()["id"]
    pid = member.post(f"/api/groups/{gid}/posts", json={"body": "오늘 투구", "analysis_id": a_id}).json()["id"]
    assert member.delete(f"/api/analyses/{a_id}").status_code == 204
    p = team["owner"].get(f"/api/posts/{pid}").json()
    assert p["analysis"] is None and p["body"] == "오늘 투구"


def test_delete_group(team):
    gid = team["group"]["id"]
    assert team["member"].delete(f"/api/groups/{gid}").status_code == 403
    assert team["owner"].delete(f"/api/groups/{gid}").status_code == 204
    assert team["member"].get("/api/groups").json() == []


def test_invite_code_guessing_is_blocked(team):
    """초대 코드를 10번 틀리면 잠시 막혀요. 막힌 동안은 맞는 코드를 넣어도 안 돼요
    (안 그러면 막힌 상태에서도 계속 찔러 볼 수 있으니까요)."""
    outsider = team["outsider"]
    for _ in range(10):
        assert outsider.post("/api/groups/join", json={"invite_code": "ZZZZZZ"}).status_code == 404
    r = outsider.post("/api/groups/join", json={"invite_code": team["group"]["invite_code"]})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert "너무 여러 번" in r.json()["detail"]
    # 팀에는 들어가지 못했어요.
    assert outsider.get(f"/api/groups/{team['group']['id']}").status_code in (403, 404)


def test_invite_limit_is_per_person_and_per_ip(team):
    """한 사람이 막혀도 다른 사람은 들어갈 수 있어요. 하지만 같은 IP 에서
    계정을 바꿔 가며 30번 틀리면 그 IP 전체가 잠시 막혀요."""
    from app.routers.community import JOIN_LIMIT_USER
    for _ in range(10):
        team["outsider"].post("/api/groups/join", json={"invite_code": "ZZZZZZ"})
    newcomer = new_client()
    signup(newcomer, "새내기")
    assert newcomer.post("/api/groups/join",
                         json={"invite_code": team["group"]["invite_code"]}).status_code == 200

    JOIN_LIMIT_USER.reset()          # 사람별 제한은 풀고 IP 제한만 확인해요
    attackers = []
    for i in range(3):
        c = new_client()
        signup(c, f"대입{i}")
        attackers.append(c)
        for _ in range(10):
            c.post("/api/groups/join", json={"invite_code": "ZZZZZZ"})
    fresh = new_client()
    signup(fresh, "다른계정")
    assert fresh.post("/api/groups/join",
                      json={"invite_code": team["group"]["invite_code"]}).status_code == 429


def test_failure_limiter_forgets_old_failures(monkeypatch):
    from app import ratelimit
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    lim = ratelimit.FailureLimiter(max_failures=2, window_seconds=60)
    assert lim.try_attempt("k") == 0
    assert lim.try_attempt("k") == 0
    assert lim.try_attempt("k") > 0          # 2번 틀렸으니 막혀요
    now[0] += 61                             # 1분이 지나면 다시 시도할 수 있어요
    assert lim.try_attempt("k") == 0


def test_correct_codes_do_not_count_as_failures():
    """맞는 코드로 들어가면 미리 적어 둔 실패가 지워져야 해요."""
    from app.ratelimit import FailureLimiter
    lim = FailureLimiter(max_failures=2, window_seconds=60)
    for _ in range(5):
        assert lim.try_attempt("k") == 0
        lim.forgive("k")                     # 매번 맞았다고 치면 절대 안 막혀요


def test_simultaneous_guesses_cannot_slip_through():
    """요청 50개를 동시에 보내도 정확히 한도(10번)만 통과해야 해요."""
    import threading
    from app.ratelimit import FailureLimiter
    lim = FailureLimiter(max_failures=10, window_seconds=60)
    passed = []
    start = threading.Barrier(50)

    def guess():
        start.wait()                         # 50개가 한꺼번에 출발
        if lim.try_attempt("attacker") == 0:
            passed.append(1)

    threads = [threading.Thread(target=guess) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(passed) == 10


def test_client_ip_key_groups_ipv6_and_skips_proxy_addresses():
    from app.ratelimit import client_ip_key
    # IPv6: 같은 회선(/64) 안에서 주소를 바꿔도 같은 사람으로 봐요.
    assert client_ip_key("2a00:1450:1:2::1") == client_ip_key("2a00:1450:1:2:ffff::9")
    assert client_ip_key("2a00:1450:1:2::1") != client_ip_key("2a00:1450:1:3::1")
    # 프록시·내부 주소로는 막지 않아요 (모든 사용자가 같이 막히니까요).
    for host in ("127.0.0.1", "::1", "10.0.0.5", "192.168.0.10", "::ffff:127.0.0.1", None):
        assert client_ip_key(host) is None, host
    assert client_ip_key("8.8.8.8") == "ip:8.8.8.8"
