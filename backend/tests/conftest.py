import os
import sys
import tempfile
from pathlib import Path

# 테스트는 임시 폴더에 DB와 파일을 만들어요 (실제 data 폴더를 건드리지 않게).
os.environ.setdefault("PITCH_NOTE_DATA_DIR", tempfile.mkdtemp(prefix="pitch_note_test_"))
# 내 PC 의 backend/.env (배포 스위치 등)가 테스트에 섞이지 않게 읽지 않아요.
os.environ["PITCH_NOTE_ENV_FILE"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.db import init_db  # noqa: E402

init_db()


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_join_limits():
    """테스트끼리 '틀린 초대 코드 횟수'가 이어지지 않게 매번 지워요.
    (테스트 클라이언트는 모두 같은 IP 로 보여서, 안 지우면 다른 테스트가 막힐 수 있어요)"""
    from app.routers.ai import AI_LIMIT_USER
    from app.routers.auth import LOGIN_LIMIT_IP, LOGIN_LIMIT_USER, LOGIN_LIMIT_USER_IP, SIGNUP_LIMIT_IP
    from app.routers.community import JOIN_LIMIT_IP, JOIN_LIMIT_USER
    for limiter in (JOIN_LIMIT_USER, JOIN_LIMIT_IP, LOGIN_LIMIT_USER_IP, LOGIN_LIMIT_USER, LOGIN_LIMIT_IP,
                    SIGNUP_LIMIT_IP, AI_LIMIT_USER):
        limiter.reset()
    yield
