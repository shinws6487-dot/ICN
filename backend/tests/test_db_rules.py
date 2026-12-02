"""DB 규칙(제약조건) 테스트 — 수업 05강.

API 가 입력을 먼저 검사하지만, 코드 실수로 이상한 값이 들어가려 해도 DB 가 한 번 더 막는지 확인해요.
"""
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.db import engine, init_db
from app.models import Analysis, Group, Membership, Post, User


@pytest.fixture()
def db():
    init_db()
    with Session(engine) as s:
        yield s
        s.rollback()   # 실패한 넣기는 되돌려요 (TCL 의 ROLLBACK)


def _user(db) -> User:
    import secrets
    u = User(username=f"rule{secrets.token_hex(3)}", nickname="규칙", password_hash="x")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_foreign_key_is_checked(db):
    """없는 팀(id 999999)에 글을 쓰려고 하면 DB 가 막아요."""
    u = _user(db)
    db.add(Post(group_id=999999, author_id=u.id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_analysis_kind_must_be_pitch_or_bat(db):
    u = _user(db)
    db.add(Analysis(user_id=u.id, kind="golf"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_progress_must_be_between_0_and_100(db):
    u = _user(db)
    db.add(Analysis(user_id=u.id, progress=150))
    with pytest.raises(IntegrityError):
        db.commit()


def test_membership_role_and_group_kind_are_checked(db):
    u = _user(db)
    db.add(Group(name="잘못된 팀", kind="pro", invite_code="RULE01", owner_id=u.id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    g = Group(name="규칙 팀", kind="club", invite_code="RULE02", owner_id=u.id)
    db.add(g)
    db.commit()
    db.add(Membership(group_id=g.id, user_id=u.id, role="king"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_good_values_still_work(db):
    u = _user(db)
    a = Analysis(user_id=u.id, kind="bat", hand="L", status="done", progress=100)
    db.add(a)
    db.commit()
    assert a.id is not None
