"""SQLite 데이터베이스 연결."""
import logging

from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from .config import DB_PATH

log = logging.getLogger(__name__)

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    # FastAPI는 여러 스레드에서 DB를 쓰므로 이 옵션이 필요해요.
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def _turn_on_foreign_keys(dbapi_conn, _record) -> None:
    """참조키(FOREIGN KEY) 검사를 켜요. (수업 05강 '제약조건')

    models.py 에 foreign_key="user.id" 처럼 적어 두어도, SQLite 는 이 스위치를 켜기 전까지는
    검사를 안 해요. 켜 두면 '없는 팀에 글 쓰기', '지운 회원의 글' 같은 고아 데이터가 생길 때
    DB 가 바로 막아 줘요 (IntegrityError). DB 에 새로 연결할 때마다 한 번씩 켜야 해요."""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


class SchemaError(RuntimeError):
    """빠진 칸을 자동으로 추가할 수 없을 때 (사람이 직접 처리해야 해요)."""


def _default_sql(column) -> str | None:
    """models.py 에 적은 기본값(숫자·문자·참거짓)을 SQL 글자로 바꿔요. 없거나 함수면 None."""
    default = column.default
    if default is None or not default.is_scalar:
        return None
    value = default.arg
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return None


def add_missing_columns(bind: Engine) -> list[str]:
    """models.py 에는 있는데 DB 파일에는 없는 칸을 찾아서 추가해요.

    create_all 은 '새 테이블'만 만들고, 이미 있는 테이블에 새 칸은 넣어 주지 않아요.
    그래서 models.py 에 칸을 추가하면 예전 DB 로는 'no such column' 오류가 났어요.
    이제 서버가 켜질 때 빠진 칸을 넣어 주니, backend/data 를 지우지 않아도 돼요.

    할 수 있는 것: 칸 '추가'만 (기존 기록에는 models.py 의 기본값이 들어가요)
    못 하는 것:   칸 이름 바꾸기·지우기·종류 바꾸기 → 이럴 땐 직접 처리해야 해요
    돌려주는 값: 추가한 칸 목록 (예: ["analysis.chosen_arm_style"])
    """
    insp = inspect(bind)
    added: list[str] = []
    with bind.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue                      # 새 테이블은 create_all 이 만들어요
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                default = _default_sql(column)
                if not column.nullable and default is None:
                    raise SchemaError(
                        f"DB 에 {table.name}.{column.name} 칸이 없는데, 기본값이 없어서 자동으로 추가할 수 없어요. "
                        f"models.py 에 기본값을 정하거나, backend/data 를 지우고 다시 만들어 주세요."
                    )
                col_type = column.type.compile(dialect=bind.dialect)
                sql = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'
                if default is not None:
                    sql += f" DEFAULT {default}"
                if not column.nullable:
                    sql += " NOT NULL"
                conn.execute(text(sql))
                added.append(f"{table.name}.{column.name}")
    for name in added:
        log.warning("DB 에 빠진 칸을 추가했어요: %s", name)
    return added


def init_db() -> None:
    # models.py 를 불러와야 테이블 정의가 등록돼요.
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    add_missing_columns(engine)


def get_session():
    """API 함수에서 Depends(get_session) 으로 쓰는 DB 세션."""
    with Session(engine) as session:
        yield session
