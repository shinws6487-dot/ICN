"""코치 과제: 팀장·코치가 팀원에게 연습 과제를 내고, 선수가 '했어요'로 표시해요.

누가 무엇을 볼 수 있나요? (access.py 규칙)
- 과제 내기·삭제, 팀 전체 과제 현황: 그 팀의 팀장·코치만
- 내가 받은 과제: 나만 보고, 나만 '했어요'를 누를 수 있어요
- 팀에서 나가면 그 팀의 과제는 더 이상 안 보여요

무엇을 연습할지는 코치가 정해요. 앱이 '정답 폼'이나 훈련을 추천하지는 않아요.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..access import is_staff, membership, my_group_ids, require_member, require_staff
from ..db import get_session
from ..models import Assignment, Group, Membership, User, now_utc
from ..security import current_user
from ..serializers import iso, user_out

router = APIRouter(prefix="/api", tags=["assignments"])


class AssignmentIn(BaseModel):
    title: str
    body: str = ""
    due_date: Optional[date] = None
    assignee_ids: list[int] = []     # 비우면 팀장·코치를 뺀 팀원 모두에게


class DoneIn(BaseModel):
    note: str = ""


def _item(db: Session, a: Assignment) -> dict:
    """선수 한 명 몫의 과제."""
    return {
        "id": a.id,
        "user": user_out(db.get(User, a.assignee_id)),
        "done_at": iso(a.done_at) if a.done_at else None,
        "done_note": a.done_note,
    }


def _batches(db: Session, rows: list[Assignment]) -> list[dict]:
    """같은 batch(한 번에 낸 과제)끼리 묶어서, 최근에 낸 것부터."""
    out: dict[str, dict] = {}
    for a in sorted(rows, key=lambda r: (r.created_at, r.id), reverse=True):
        b = out.get(a.batch)
        if b is None:
            group = db.get(Group, a.group_id)
            b = out[a.batch] = {
                "batch": a.batch,
                "group_id": a.group_id,
                "group_name": group.name if group else "",
                "title": a.title,
                "body": a.body,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "created_at": iso(a.created_at),
                "author": user_out(db.get(User, a.author_id)),
                "assignees": [],
            }
        b["assignees"].append(_item(db, a))
    for b in out.values():
        b["assignees"].sort(key=lambda x: x["user"]["nickname"])
        b["done_count"] = sum(1 for x in b["assignees"] if x["done_at"])
    return list(out.values())


@router.post("/groups/{group_id}/assignments", status_code=201)
def create_assignment(group_id: int, body: AssignmentIn, user: User = Depends(current_user),
                      db: Session = Depends(get_session)):
    require_staff(db, group_id, user)
    title, text = body.title.strip(), body.body.strip()
    if not 1 <= len(title) <= 60:
        raise HTTPException(400, "과제 제목은 1~60자로 써 주세요.")
    if len(text) > 500:
        raise HTTPException(400, "과제 설명은 500자 이내로 써 주세요.")
    if body.due_date and body.due_date < date.today():
        raise HTTPException(400, "마감일은 오늘이나 그 뒤로 골라 주세요.")

    members = db.exec(select(Membership).where(Membership.group_id == group_id)).all()
    if body.assignee_ids:
        ids = set(body.assignee_ids)
        valid = {m.user_id for m in members}
        if not ids <= valid:
            raise HTTPException(400, "팀원에게만 과제를 낼 수 있어요.")
    else:
        ids = {m.user_id for m in members if m.role == "member"}
    if not ids:
        raise HTTPException(400, "과제를 받을 팀원이 없어요. 먼저 팀원을 초대해 주세요.")

    batch = uuid.uuid4().hex[:12]
    rows = [Assignment(group_id=group_id, batch=batch, author_id=user.id, assignee_id=uid, title=title,
                       body=text, due_date=body.due_date) for uid in sorted(ids)]
    for r in rows:
        db.add(r)
    db.commit()
    return _batches(db, rows)[0]


@router.get("/groups/{group_id}/assignments")
def group_assignments(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    """팀장·코치: 팀 전체 과제와 누가 했는지 / 팀원: 내가 받은 이 팀 과제만."""
    _, m = require_member(db, group_id, user)
    q = select(Assignment).where(Assignment.group_id == group_id)
    if not is_staff(m):
        q = q.where(Assignment.assignee_id == user.id)
    return {"is_staff": is_staff(m), "batches": _batches(db, list(db.exec(q).all()))}


@router.get("/assignments/mine")
def my_assignments(user: User = Depends(current_user), db: Session = Depends(get_session)):
    """내가 받은 과제 (지금 팀원으로 있는 팀만). 안 한 과제 먼저, 마감이 가까운 순서로."""
    groups = my_group_ids(db, user)
    if not groups:
        return []
    rows = db.exec(select(Assignment).where(Assignment.assignee_id == user.id,
                                            Assignment.group_id.in_(groups))).all()
    items = []
    for a in rows:
        group = db.get(Group, a.group_id)
        items.append({
            "id": a.id,
            "group_id": a.group_id,
            "group_name": group.name if group else "",
            "title": a.title,
            "body": a.body,
            "due_date": a.due_date.isoformat() if a.due_date else None,
            "created_at": iso(a.created_at),
            "author": user_out(db.get(User, a.author_id)),
            "done_at": iso(a.done_at) if a.done_at else None,
            "done_note": a.done_note,
        })
    far = "9999-12-31"
    items.sort(key=lambda x: (x["done_at"] is not None, x["due_date"] or far, x["created_at"]))
    return items


def _my_assignment(db: Session, assignment_id: int, user: User) -> Assignment:
    a = db.get(Assignment, assignment_id)
    # 내 과제가 아니거나, 그 팀을 나갔으면 '없음'으로 (다른 사람 과제가 있는지도 알려 주지 않아요)
    if a is None or a.assignee_id != user.id or membership(db, a.group_id, user.id) is None:
        raise HTTPException(404, "과제를 찾을 수 없어요.")
    return a


@router.post("/assignments/{assignment_id}/done")
def mark_done(assignment_id: int, body: DoneIn, user: User = Depends(current_user),
              db: Session = Depends(get_session)):
    a = _my_assignment(db, assignment_id, user)
    if len(body.note) > 200:
        raise HTTPException(400, "한마디는 200자 이내로 써 주세요.")
    a.done_at = now_utc()
    a.done_note = body.note.strip()
    db.add(a)
    db.commit()
    return {"id": a.id, "done_at": iso(a.done_at), "done_note": a.done_note}


@router.post("/assignments/{assignment_id}/undo")
def undo_done(assignment_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    a = _my_assignment(db, assignment_id, user)
    a.done_at = None
    a.done_note = ""
    db.add(a)
    db.commit()
    return {"id": a.id, "done_at": None, "done_note": ""}


@router.delete("/groups/{group_id}/assignments/{batch}", status_code=204)
def delete_batch(group_id: int, batch: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    """한 번에 낸 과제를 통째로 지워요 (팀장·코치만)."""
    require_staff(db, group_id, user)
    rows = db.exec(select(Assignment).where(Assignment.group_id == group_id, Assignment.batch == batch)).all()
    if not rows:
        raise HTTPException(404, "과제를 찾을 수 없어요.")
    for r in rows:
        db.delete(r)
    db.commit()
