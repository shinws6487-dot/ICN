""".env 설정 파일과 배포 스위치 테스트 — 수업 10강(배포 설정)·14강(.env 금고)."""
import os

from fastapi.testclient import TestClient

from app.config import api_doc_urls, load_env_file
from app.main import app


def test_env_file_is_read(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "# 주석은 건너뛰어요\n"
        "\n"
        "PN_TEST_PLAIN=hello\n"
        'PN_TEST_QUOTED="공백 있는 값"\n'
        "PN_TEST_EQUALS=a=b\n"
        "줄에 등호가 없으면 무시\n",
        encoding="utf-8",
    )
    for k in ("PN_TEST_PLAIN", "PN_TEST_QUOTED", "PN_TEST_EQUALS"):
        monkeypatch.delenv(k, raising=False)
    loaded = load_env_file(env)
    assert os.environ["PN_TEST_PLAIN"] == "hello"
    assert os.environ["PN_TEST_QUOTED"] == "공백 있는 값"     # 따옴표는 떼요
    assert os.environ["PN_TEST_EQUALS"] == "a=b"             # 첫 번째 = 에서만 나눠요
    assert set(loaded) == {"PN_TEST_PLAIN", "PN_TEST_QUOTED", "PN_TEST_EQUALS"}
    for k in loaded:
        monkeypatch.delenv(k)


def test_existing_environment_wins_over_env_file(tmp_path, monkeypatch):
    """서버 회사 화면에서 넣은 환경 변수가 .env 보다 먼저예요."""
    env = tmp_path / ".env"
    env.write_text("PN_TEST_WIN=from-file\n", encoding="utf-8")
    monkeypatch.setenv("PN_TEST_WIN", "from-server")
    assert load_env_file(env) == {}
    assert os.environ["PN_TEST_WIN"] == "from-server"


def test_missing_env_file_is_fine(tmp_path):
    assert load_env_file(tmp_path / "없는파일.env") == {}


def test_deploy_hides_api_docs():
    assert api_doc_urls(True) == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert api_doc_urls(False)["docs_url"] == "/docs"


def test_docs_are_open_while_developing():
    c = TestClient(app)
    assert c.get("/docs").status_code == 200          # 개발할 때는 /docs 에서 API 를 시험해요
    assert c.get("/api/health").json() == {"ok": True, "deploy": False}
