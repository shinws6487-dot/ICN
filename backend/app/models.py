"""DB 테이블 정의.

- User / AuthSession : 회원과 로그인 상태
- Analysis           : 분석 1건 = 영상 1개 (주인: user_id)
- Group / Membership : 커뮤니티 팀(아카데미·동호회)과 팀원
- Post / Comment / PostLike : 팀 안의 게시글, 댓글, 좋아요

계산 결과(지표, 핵심 순간, 피드백)는 JSON 문자열로 저장해요.
"""
import json
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 회원
# ---------------------------------------------------------------------------
class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)   # 로그인 아이디
    nickname: str                                    # 커뮤니티에 보이는 이름
    password_hash: str
    created_at: datetime = Field(default_factory=now_utc)


class AuthSession(SQLModel, table=True):
    """로그인하면 생기는 세션. token 은 브라우저 쿠키에 저장돼요."""
    token: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    expires_at: datetime


# ---------------------------------------------------------------------------
# 분석
# ---------------------------------------------------------------------------
class Analysis(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=now_utc, index=True)

    # 업로드할 때 사용자가 입력한 정보
    video_file: Optional[str] = None      # data/videos 안의 파일 이름
    hand: str = "R"                       # "R" 우투, "L" 좌투
    pitch_type: str = "직구"
    # 업로드할 때 고른 투구폼: auto 자동 판별, over 오버핸드, three_quarter 쓰리쿼터,
    # side 사이드암, under 언더핸드. (분석 결과의 투구폼은 quality_json 의 arm_style)
    chosen_arm_style: str = "auto"
    memo: str = ""

    # 진행 상태
    status: str = "queued"                # queued → processing → done / failed
    step: int = 0                         # 0 영상 확인, 1 관절 인식, 2 핵심 순간, 3 지표·피드백
    progress: int = 0                     # 0~100
    error: Optional[str] = None

    # 결과 (JSON 문자열)
    metrics_json: Optional[str] = None
    moments_json: Optional[str] = None
    quality_json: Optional[str] = None
    feedback_json: Optional[str] = None
    previous_id: Optional[int] = None     # 비교 기준이 된 이전 분석

    def get(self, name: str):
        raw = getattr(self, f"{name}_json")
        return json.loads(raw) if raw else None

    def put(self, name: str, value) -> None:
        setattr(self, f"{name}_json", json.dumps(value, ensure_ascii=False))


# ---------------------------------------------------------------------------
# 커뮤니티
# ---------------------------------------------------------------------------
class Group(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    kind: str = "club"                    # "academy" 아카데미, "club" 동호회
    description: str = ""
    invite_code: str = Field(index=True, unique=True)
    owner_id: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=now_utc)


class Membership(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("group_id", "user_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    role: str = "member"                  # owner 팀장, coach 코치, member 팀원
    joined_at: datetime = Field(default_factory=now_utc)


class Post(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    author_id: int = Field(foreign_key="user.id")
    analysis_id: Optional[int] = Field(default=None, foreign_key="analysis.id")
    body: str = ""
    created_at: datetime = Field(default_factory=now_utc, index=True)


class Comment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True)
    author_id: int = Field(foreign_key="user.id")
    body: str
    moment: Optional[str] = None          # 특정 장면에 단 댓글이면 leg_lift / foot_plant / max_er / release
    created_at: datetime = Field(default_factory=now_utc)


class PostLike(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("post_id", "user_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True)
    user_id: int = Field(foreign_key="user.id")
