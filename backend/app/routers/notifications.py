"""새 댓글·새 과제 알림.

알려 주는 과제: 내가 팀원으로 있는 팀에서 코치가 나에게 낸 과제
알려 주는 댓글: 내가 팀원으로 있는 팀에서
- 내가 쓴 게시글에 다른 사람이 단 댓글
- 내가 댓글을 단 게시글에 다른 사람이 단 댓글 (대화가 이어질 때)
내 댓글은 알리지 않아요. 팀에서 나가면 그 팀의 알림도 사라져요 (access.my_group_ids).

'읽음' 표시는 사람마다 '마지막으로 알림을 확인한 시각' 하나로 해요.
그보다 늦게 달린 댓글이 '새 댓글'이에요.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..access import my_group_ids
from ..db import get_session
from ..models import Assignment, Comment, Group, Post, User, now_utc
from ..security import current_user
from ..serializers import iso

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

MAX_ITEMS = 30


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)   # SQLite 는 시간대를 안 저장해요


def _related_comments(db: Session, user: User) -> list[tuple[Comment, Post, str]]:
    groups = my_group_ids(db, user)
    if not groups:
        return []
    my_posts = set(db.exec(select(Post.id).where(Post.author_id == user.id,
                                                 Post.group_id.in_(groups))).all())
    talked_in = set(db.exec(select(Comment.post_id).where(Comment.author_id == user.id)).all())
    post_ids = my_posts | talked_in
    if not post_ids:
        return []
    rows = db.exec(
        select(Comment, Post)
        .join(Post, Comment.post_id == Post.id)
        .where(Comment.post_id.in_(post_ids), Comment.author_id != user.id,
               Post.group_id.in_(groups))          # 내가 지금 팀원인 팀의 글만
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .limit(MAX_ITEMS)
    ).all()
    return [(c, p, "my_post" if p.id in my_posts else "commented") for c, p in rows]


@router.get("")
def list_notifications(user: User = Depends(current_user), db: Session = Depends(get_session)):
    seen = _aware(user.notifications_seen_at)
    items = []
    unread = 0
    for c, p, why in _related_comments(db, user):
        is_new = seen is None or _aware(c.created_at) > seen
        unread += is_new
        author = db.get(User, c.author_id)
        group = db.get(Group, p.group_id)
        items.append({
            "type": "comment",
            "id": c.id,
            "post_id": p.id,
            "group_name": group.name if group else "",
            "author": author.nickname if author else "알 수 없음",
            "body": c.body if len(c.body) <= 80 else c.body[:80] + "…",
            "moment": c.moment,
            "created_at": iso(c.created_at),
            "why": why,             # my_post 내 글에 달림 / commented 내가 댓글 단 글에 달림
            "unread": is_new,
        })

    # 나에게 온 과제 (지금 팀원인 팀만)
    groups = my_group_ids(db, user)
    if groups:
        tasks = db.exec(select(Assignment).where(Assignment.assignee_id == user.id,
                                                 Assignment.group_id.in_(groups))
                        .order_by(Assignment.created_at.desc()).limit(MAX_ITEMS)).all()
        for a in tasks:
            is_new = seen is None or _aware(a.created_at) > seen
            unread += is_new
            author = db.get(User, a.author_id)
            group = db.get(Group, a.group_id)
            items.append({
                "type": "assignment",
                "id": a.id,
                "group_id": a.group_id,
                "group_name": group.name if group else "",
                "author": author.nickname if author else "알 수 없음",
                "body": a.title,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "done": a.done_at is not None,
                "created_at": iso(a.created_at),
                "unread": is_new,
            })

    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"unread": unread, "items": items[:MAX_ITEMS]}


@router.post("/read", status_code=204)
def mark_read(user: User = Depends(current_user), db: Session = Depends(get_session)):
    user.notifications_seen_at = now_utc()
    db.add(user)
    db.commit()
