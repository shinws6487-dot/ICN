"""서버가 켜질 때 DB 에 빠진 칸을 자동으로 추가하는지(app/db.py add_missing_columns) 테스트.

models.py 에 칸을 새로 만든 뒤 예전 DB 로 서버를 켜는 상황을,
임시 DB 에서 칸을 하나 지워서 흉내 내요.
"""
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlmodel import Session, SQLModel

from app import models  # noqa: F401  (테이블 정의 등록)
from app.db import SchemaError, add_missing_columns
from app.models import Analysis, User


@pytest.fixture()
def old_db(tmp_path):
    """지금 models.py 대로 만든 임시 DB (테스트마다 칸을 지워서 '예전 DB'로 만들어요)."""
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        u = User(username="old01", nickname="예전", password_hash="x")
        s.add(u)
        s.commit()
        s.add(Analysis(user_id=u.id, pitch_type="커브", status="done"))
        s.commit()
    yield engine
    engine.dispose()


def _drop(engine, table, column):
    with engine.begin() as conn:
        conn.execute(text(f'ALTER TABLE "{table}" DROP COLUMN "{column}"'))


def _columns(engine, table):
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_nothing_to_add_on_up_to_date_db(old_db):
    assert add_missing_columns(old_db) == []


def test_adds_missing_column_and_keeps_old_records(old_db):
    """이번에 실제로 난 오류: 예전 DB 에 analysis.chosen_arm_style 칸이 없었어요."""
    _drop(old_db, "analysis", "chosen_arm_style")
    assert "chosen_arm_style" not in _columns(old_db, "analysis")

    assert add_missing_columns(old_db) == ["analysis.chosen_arm_style"]

    with Session(old_db) as s:
        a = s.get(Analysis, 1)
        assert a.pitch_type == "커브"             # 기존 기록은 그대로
        assert a.chosen_arm_style == "auto"       # 새 칸에는 models.py 의 기본값
    assert add_missing_columns(old_db) == []      # 두 번 돌려도 괜찮아요


def test_adds_optional_column_as_empty(old_db):
    _drop(old_db, "analysis", "error")            # Optional[str] = None 인 칸
    assert add_missing_columns(old_db) == ["analysis.error"]
    with Session(old_db) as s:
        assert s.get(Analysis, 1).error is None


def test_numeric_default_is_filled(old_db):
    # int = 0 인 칸. (progress 는 CHECK 규칙이 걸려 있어 SQLite 가 칸 지우기를 막아서 step 으로 시험해요)
    _drop(old_db, "analysis", "step")
    add_missing_columns(old_db)
    with Session(old_db) as s:
        assert s.get(Analysis, 1).step == 0


def test_required_column_without_default_gives_clear_message(old_db):
    """기본값이 없는 필수 칸은 기존 기록에 넣을 값이 없어서 자동으로 못 넣어요."""
    _drop(old_db, "comment", "body")              # body: str (기본값 없음)
    with pytest.raises(SchemaError, match="comment.body"):
        add_missing_columns(old_db)
