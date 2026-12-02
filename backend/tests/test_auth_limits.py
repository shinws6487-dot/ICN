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
    r = _login(c, u["username"], "password123")       # 맞는 비밀번호여도 잠시 막혀요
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
