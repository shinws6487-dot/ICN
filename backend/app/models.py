"""DB 테이블 정의.

- User / AuthSession : 회원과 로그인 상태
- Analysis           : 분석 1건 = 영상 1개 (주인: user_id)
- Group / Membership : 커뮤니티 팀(아카데미·동호회)과 팀원
- Post / Comment / PostLike : 팀 안의 게시글, 댓글, 좋아요
- Assignment         : 코치가 팀원에게 내준 과제 (팀원 한 명당 한 줄)

계산 결과(지표, 핵심 순간, 피드백)는 JSON 문자열로 저장해요.

DB 규칙 (수업 05강 '제약조건' — 표 입구의 경비원)
- PRIMARY KEY / UNIQUE / FOREIGN KEY: 고유번호, 중복 금지, 다른 표에 실제로 있는 값만
  (참조키 검사는 app/db.py 에서 켜요)
- CHECK: 정해진 값만 들어가게 (예: kind 는 pitch·bat 둘 중 하나)
  · CHECK 는 표를 '처음 만들 때'만 붙어요. 이미 있는 DB 에는 자동으로 안 붙으니,
    API 의 입력 검사가 1차 경비원이고 CHECK 는 새 DB 의 2차 경비원이에요.
"""
import json
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import CheckConstraint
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
    # 새 댓글 알림을 마지막으로 확인한 시각 (이보다 늦게 달린 댓글이 '새 댓글'이에요)
    notifications_seen_at: Optional[datetime] = None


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
    __table_args__ = (
        CheckConstraint("kind IN ('pitch', 'bat')", name="ck_analysis_kind"),
        CheckConstraint("hand IN ('R', 'L')", name="ck_analysis_hand"),
        CheckConstraint("status IN ('queued', 'processing', 'done', 'failed')", name="ck_analysis_status"),
        CheckConstraint("progress BETWEEN 0 AND 100", name="ck_analysis_progress"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=now_utc, index=True)

    # 업로드할 때 사용자가 입력한 정보
    video_file: Optional[str] = None      # data/videos 안의 파일 이름
    kind: str = "pitch"                   # "pitch" 투구, "bat" 타격
    hand: str = "R"                       # 투구: "R" 우투, "L" 좌투 / 타격: "R" 우타, "L" 좌타
    pitch_type: str = "직구"              # 투구만 (타격은 빈 칸)
    # 업로드할 때 고른 투구폼: auto 자동 판별, over 오버핸드, three_quarter 쓰리쿼터,
    # side 사이드암, under 언더핸드. (분석 결과의 투구폼은 quality_json 의 arm_style)
    chosen_arm_style: str = "auto"
    # 컨디션 (업로드할 때 선택). 지표가 달라진 게 폼 때문인지 피로 때문인지 같이 보려고 적어요.
    pitch_count: Optional[int] = None     # 이 영상이 오늘 몇 번째 공인지
    fatigue: Optional[str] = None         # good 좋음 / normal 보통 / tired 피곤
    pain: bool = False                    # 통증이 있었는지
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
    __table_args__ = (CheckConstraint("kind IN ('academy', 'club')", name="ck_group_kind"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    kind: str = "club"                    # "academy" 아카데미, "club" 동호회
    description: str = ""
    invite_code: str = Field(index=True, unique=True)
    owner_id: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=now_utc)


class Membership(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("group_id", "user_id"),   # 한 팀에 같은 사람은 한 번만
        CheckConstraint("role IN ('owner', 'coach', 'member')", name="ck_membership_role"),
    )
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


class Assignment(SQLModel, table=True):
    """코치(팀장·코치)가 팀원에게 내준 과제. 여러 명에게 한 번에 내면 batch 가 같은 줄이 여러 개 생겨요.
    무엇을 연습할지는 코치가 정해요 (앱은 '정답 폼'을 추천하지 않아요)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    batch: str = Field(index=True)                  # 한 번에 낸 과제끼리 묶는 이름
    author_id: int = Field(foreign_key="user.id")   # 과제를 낸 사람
    assignee_id: int = Field(foreign_key="user.id", index=True)   # 과제를 받은 사람
    title: str
    body: str = ""
    due_date: Optional[date] = None                 # 마감일 (없어도 돼요)
    created_at: datetime = Field(default_factory=now_utc)
    done_at: Optional[datetime] = None              # 선수가 '했어요'를 누른 시각
    done_note: str = ""                             # 선수가 남긴 한마디
