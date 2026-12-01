"""SQLite 데이터베이스 연결."""
from sqlmodel import Session, SQLModel, create_engine

from .config import DB_PATH

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    # FastAPI는 여러 스레드에서 DB를 쓰므로 이 옵션이 필요해요.
    connect_args={"check_same_thread": False},
)


def init_db() -> None:
    # models.py 를 불러와야 테이블 정의가 등록돼요.
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session():
    """API 함수에서 Depends(get_session) 으로 쓰는 DB 세션."""
    with Session(engine) as session:
        yield session
