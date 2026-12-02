"""로그인·회원가입 횟수 제한과 https 쿠키 테스트.

5G 터널처럼 앱을 인터넷 주소로 열면 누구나 로그인 화면까지 올 수 있어요.
비밀번호를 계속 바꿔 넣거나, 계정을 마구 만드는 걸 막아야 해요.
"""
from fastapi.testclient import TestClient

from app.main import app
from helpers import new_client, signup


def _login(c, username, password):
    return c.post("/api/auth/login", json={"username": username, "password": password})


def test_wrong_password_is_blocked_after_ten_tries():
    c = new_client()
    u = signup(c)
    for _ in range(10):
        assert _login(c, u["username"], "wrong-pass").status_code == 401
    r = _login(c, u["username"], "password123")       # 같은 곳에서는 맞는 비밀번호여도 잠시 막혀요
    assert r.status_code == 429
    assert "너무 여러 번" in r.json()["detail"] and int(r.headers["Retry-After"]) > 0


def test_correct_logins_are_not_counted():
    c = new_client()
    u = signup(c)
    for _ in range(15):
        assert _login(c, u["username"], "password123").status_code == 200


def test_lock_is_per_username():
    c = new_client()
    a, b = signup(c, "투수A"), signup(c, "투수B")
    for _ in range(10):
        _login(c, a["username"], "wrong-pass")
    assert _login(c, a["username"], "password123").status_code == 429
    assert _login(c, b["username"], "password123").status_code == 200   # 다른 아이디는 괜찮아요


def _client_from(ip: str) -> TestClient:
    """다른 인터넷 연결(IP)에서 접속한 것처럼 보이는 테스트 클라이언트.
    (11.x 는 사설 주소가 아니라서 IP 제한에 그대로 쓰여요)"""
    return TestClient(app, client=(ip, 50000))


def test_someone_else_cannot_lock_the_owner_out():
    """남이 내 아이디로 10번 틀려도, 그 사람 IP 만 막히고 나는 내 IP 에서 들어갈 수 있어요."""
    owner = _client_from("11.0.0.1")
    u = signup(owner)
    attacker = _client_from("11.0.0.66")
    for _ in range(10):
        assert _login(attacker, u["username"], "wrong-pass").status_code == 401
    assert _login(attacker, u["username"], "password123").status_code == 429   # 공격한 쪽은 막혀요
    assert _login(owner, u["username"], "password123").status_code == 200      # 주인은 괜찮아요


def test_spreading_guesses_over_many_ips_is_still_limited(monkeypatch):
    """IP 를 바꿔 가며 한 아이디를 찔러 봐도, 아이디 전체 횟수(실제 1시간 100번)에 걸려요.
    테스트가 오래 걸리지 않게 한도를 15번으로 줄여서 확인해요."""
    from app.routers.auth import LOGIN_LIMIT_USER
    monkeypatch.setattr(LOGIN_LIMIT_USER, "max_failures", 15)
    u = signup(_client_from("11.0.0.1"))
    for i in range(15):                                  # 15개 IP 에서 1번씩 → IP 별 제한에는 안 걸려요
        assert _login(_client_from(f"11.0.1.{i}"), u["username"], "wrong-pass").status_code == 401
    r = _login(_client_from("11.0.2.1"), u["username"], "password123")
    assert r.status_code == 429


def test_signup_is_limited_per_ip_but_mistakes_do_not_count():
    c = new_client()
    # 입력 오류(400)나 이미 있는 아이디(409)는 세지 않아요.
    for _ in range(5):
        assert c.post("/api/auth/signup", json={"username": "AB", "nickname": "x", "password": "1"}).status_code == 400
    first = signup(c)
    dup = c.post("/api/auth/signup", json={"username": first["username"], "nickname": "다른", "password": "password123"})
    assert dup.status_code == 409
    for _ in range(19):                                # 첫 가입 포함 20개까지 돼요
        signup(c)
    r = c.post("/api/auth/signup", json={"username": "toomany01", "nickname": "많아요", "password": "password123"})
    assert r.status_code == 429 and "계정을 너무 많이" in r.json()["detail"]


def test_cookie_is_secure_only_on_https():
    http = new_client()
    r = http.post("/api/auth/signup", json={"username": "httpuser01", "nickname": "일반", "password": "password123"})
    assert r.status_code == 201 and "Secure" not in r.headers["set-cookie"]   # 같은 와이파이 http 주소도 돼야 해요

    https = TestClient(app, base_url="https://testserver")
    r = https.post("/api/auth/signup", json={"username": "httpsuser1", "nickname": "보안", "password": "password123"})
    assert r.status_code == 201
    assert "Secure" in r.headers["set-cookie"]
    assert https.get("/api/auth/me").status_code == 200   # https 에서는 쿠키가 그대로 오가요
