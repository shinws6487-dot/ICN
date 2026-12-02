"""누가 무엇을 볼 수 있는지 정하는 규칙.

- 내 분석 기록은 나만 봐요.
- 팀 게시글에 공유한 기록은 그 팀원도 볼 수 있어요 (영상·장면 이미지 포함).
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import Session, select

from .models import Analysis, Group, Membership, Post, User


def membership(db: Session, group_id: int, user_id: int) -> Membership | None:
    return db.exec(
        select(Membership).where(Membership.group_id == group_id, Membership.user_id == user_id)
    ).first()


def require_member(db: Session, group_id: int, user: User) -> tuple[Group, Membership]:
    group = db.get(Group, group_id)
    m = membership(db, group_id, user.id) if group else None
    if group is None or m is None:
        # 팀이 없거나 팀원이 아니면 똑같이 '찾을 수 없음' (팀이 있는지조차 알려 주지 않아요)
        raise HTTPException(404, "팀을 찾을 수 없어요.")
    return group, m


def require_staff(db: Session, group_id: int, user: User) -> tuple[Group, Membership]:
    """팀장 또는 코치만 (과제 내기·과제 현황 보기)."""
    group, m = require_member(db, group_id, user)
    if m.role not in ("owner", "coach"):
        raise HTTPException(403, "팀장이나 코치만 할 수 있어요.")
    return group, m


def is_staff(m: Membership | None) -> bool:
    return m is not None and m.role in ("owner", "coach")


def require_owner(db: Session, group_id: int, user: User) -> tuple[Group, Membership]:
    group, m = require_member(db, group_id, user)
    if m.role != "owner":
        raise HTTPException(403, "팀장만 할 수 있어요.")
    return group, m


def my_group_ids(db: Session, user: User) -> set[int]:
    """지금 내가 팀원으로 있는 팀들. 알림 등 '여러 팀을 한 번에 보는' 기능은 이 범위 안만 보여 줘요.
    (팀에서 나가면 그 팀의 글·댓글은 더 이상 안 보여요)"""
    return set(db.exec(select(Membership.group_id).where(Membership.user_id == user.id)).all())


def can_view_analysis(db: Session, a: Analysis, user: User) -> bool:
    if a.user_id == user.id:
        return True
    shared_in = db.exec(
        select(Post.group_id).where(Post.analysis_id == a.id)
    ).all()
    for group_id in set(shared_in):
        if membership(db, group_id, user.id):
            return True
    return False


def require_own_analysis(db: Session, analysis_id: int, user: User) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "분석 기록을 찾을 수 없어요.")
    return a
