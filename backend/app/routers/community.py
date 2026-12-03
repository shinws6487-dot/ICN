"""커뮤니티: 팀(아카데미·동호회) · 초대 코드 · 게시글 · 댓글 · 좋아요.

팀은 비공개예요. 초대 코드를 아는 사람만 들어올 수 있고,
게시글과 공유한 투구 영상은 그 팀원만 볼 수 있어요.

역할
- owner  팀장: 팀을 만든 사람. 초대 코드 바꾸기, 역할 지정, 내보내기, 글·댓글 삭제
- coach  코치: 댓글·게시글에 '코치' 표시가 붙어요
- member 팀원
"""
from __future__ import annotations

import math
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, func, select

from ..access import membership, require_member, require_owner
from ..analysis import MOMENT_KEYS
from ..batting import SWING_MOMENT_KEYS
from ..db import get_session
from ..models import Analysis, Assignment, Comment, Group, Membership, Post, PostLike, User
from ..ratelimit import FailureLimiter, client_ip_key
from ..security import current_user
from ..serializers import analysis_detail, frame_url, iso, user_out

router = APIRouter(prefix="/api", tags=["community"])

KINDS = ("academy", "club")
ROLE_ORDER = {"owner": 0, "coach": 1, "member": 2}
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 헷갈리는 0/O, 1/I 는 뺐어요

# 초대 코드는 32글자 × 6자리 = 약 10억 가지예요. 15분에 10번(한 사람) / 30번(한 IP)만
# 틀릴 수 있게 하면, 한 IP 에서 1년 내내 찔러도 약 100만 번이라 특정 팀 코드를 맞힐 확률은 0.1% 정도예요.
# IP 쪽을 넉넉히 둔 건, 같은 와이파이(학교·구장)에서 여러 명이 접속할 수 있어서예요.
JOIN_LIMIT_USER = FailureLimiter(max_failures=10, window_seconds=15 * 60)
JOIN_LIMIT_IP = FailureLimiter(max_failures=30, window_seconds=15 * 60)


# ---------------------------------------------------------------------------
# 입력 모양
# ---------------------------------------------------------------------------
class GroupIn(BaseModel):
    name: str
    kind: str = "club"
    description: str = ""


class JoinIn(BaseModel):
    invite_code: str


class RoleIn(BaseModel):
    role: str


class PostIn(BaseModel):
    body: str = ""
    analysis_id: Optional[int] = None


class CommentIn(BaseModel):
    body: str
    moment: Optional[str] = None


# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------
def new_invite_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(CODE_CHARS) for _ in range(6))
        if not db.exec(select(Group).where(Group.invite_code == code)).first():
            return code


def roles_in(db: Session, group_id: int) -> dict[int, str]:
    rows = db.exec(select(Membership).where(Membership.group_id == group_id)).all()
    return {m.user_id: m.role for m in rows}


def group_out(db: Session, g: Group, my_role: str) -> dict:
    count = db.exec(select(func.count()).select_from(Membership).where(Membership.group_id == g.id)).one()
    posts = db.exec(select(func.count()).select_from(Post).where(Post.group_id == g.id)).one()
    return {
        "id": g.id,
        "name": g.name,
        "kind": g.kind,
        "description": g.description,
        "invite_code": g.invite_code,
        "member_count": count,
        "post_count": posts,
        "my_role": my_role,
        "created_at": iso(g.created_at),
    }


def _delete_post(db: Session, post: Post) -> None:
    for c in db.exec(select(Comment).where(Comment.post_id == post.id)).all():
        db.delete(c)
    for like in db.exec(select(PostLike).where(PostLike.post_id == post.id)).all():
        db.delete(like)
    # 참조키 검사가 켜져 있어서, 글을 가리키는 댓글·좋아요를 '먼저' DB 에서 지워야 해요.
    # flush = 지금까지 모아 둔 변경을 DB 에 바로 보내기 (확정(commit)은 아직 안 해요).
    db.flush()
    db.delete(post)


def post_out(db: Session, p: Post, me: User, roles: dict[int, str], detail: bool = False) -> dict:
    author = db.get(User, p.author_id)
    my_role = roles.get(me.id)
    like_count = db.exec(select(func.count()).select_from(PostLike).where(PostLike.post_id == p.id)).one()
    liked = db.exec(select(PostLike).where(PostLike.post_id == p.id, PostLike.user_id == me.id)).first()
    comment_count = db.exec(select(func.count()).select_from(Comment).where(Comment.post_id == p.id)).one()

    analysis = None
    a = db.get(Analysis, p.analysis_id) if p.analysis_id else None
    if a is not None and a.status == "done":
        if detail:
            analysis = analysis_detail(a, db, include_previous=False)
        else:
            moments = a.get("moments") or {}
            analysis = {
                "id": a.id,
                "created_at": iso(a.created_at),
                "kind": a.kind,
                "pitch_type": a.pitch_type,
                "arm_style": (a.get("quality") or {}).get("arm_style"),
                "hand": a.hand,
                "thumbnail_url": frame_url((moments.get("foot_plant") or {}).get("image")),
                "metrics": a.get("metrics"),
            }

    return {
        "id": p.id,
        "group_id": p.group_id,
        "author": {**user_out(author), "role": roles.get(author.id)},
        "body": p.body,
        "created_at": iso(p.created_at),
        "analysis": analysis,
        "like_count": like_count,
        "liked_by_me": liked is not None,
        "comment_count": comment_count,
        "can_delete": p.author_id == me.id or my_role == "owner",
    }


def comment_out(db: Session, c: Comment, me: User, roles: dict[int, str]) -> dict:
    author = db.get(User, c.author_id)
    return {
        "id": c.id,
        "author": {**user_out(author), "role": roles.get(author.id)},
        "body": c.body,
        "moment": c.moment,
        "created_at": iso(c.created_at),
        "can_delete": c.author_id == me.id or roles.get(me.id) == "owner",
    }


def _require_post(db: Session, post_id: int, user: User) -> tuple[Post, Membership]:
    post = db.get(Post, post_id)
    if post is None or membership(db, post.group_id, user.id) is None:
        raise HTTPException(404, "게시글을 찾을 수 없어요.")
    return post, membership(db, post.group_id, user.id)


# ---------------------------------------------------------------------------
# 팀
# ---------------------------------------------------------------------------
@router.get("/groups")
def my_groups(user: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.exec(
        select(Group, Membership)
        .join(Membership, Membership.group_id == Group.id)
        .where(Membership.user_id == user.id)
        .order_by(Membership.joined_at.desc())
    ).all()
    return [group_out(db, g, m.role) for g, m in rows]


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    name = body.name.strip()
    if not 2 <= len(name) <= 30:
        raise HTTPException(400, "팀 이름은 2~30자로 정해 주세요.")
    if body.kind not in KINDS:
        raise HTTPException(400, "팀 종류는 아카데미(academy) 또는 동호회(club)예요.")
    if len(body.description) > 200:
        raise HTTPException(400, "팀 소개는 200자 이내로 써 주세요.")
    g = Group(name=name, kind=body.kind, description=body.description.strip(),
              invite_code=new_invite_code(db), owner_id=user.id)
    db.add(g)
    db.commit()
    db.refresh(g)
    db.add(Membership(group_id=g.id, user_id=user.id, role="owner"))
    db.commit()
    return group_out(db, g, "owner")


@router.post("/groups/join")
def join_group(body: JoinIn, request: Request, user: User = Depends(current_user),
               db: Session = Depends(get_session)):
    # 초대 코드 무작위 대입을 막아요: 사람별로도, 접속 주소(IP)별로도 틀린 횟수를 세요.
    # (계정을 여러 개 만들어 피해 가는 것도 IP 제한으로 막아요)
    # 확인하기 전에 '실패 1번'을 미리 적어 두고, 맞으면 지워요 → 동시에 여러 번 보내도 못 피해요.
    limits = [(JOIN_LIMIT_USER, f"user:{user.id}")]
    ip_key = client_ip_key(request.client.host if request.client else None)
    if ip_key:
        limits.append((JOIN_LIMIT_IP, ip_key))
    reserved = []
    for limiter, key in limits:
        wait = limiter.try_attempt(key)
        if wait:
            for lim, k in reserved:       # 앞에서 미리 적은 건 되돌려요
                lim.forgive(k)
            raise HTTPException(429, f"초대 코드를 너무 여러 번 틀렸어요. {math.ceil(wait / 60)}분 뒤에 다시 시도해 주세요.",
                                headers={"Retry-After": str(wait)})
        reserved.append((limiter, key))

    code = body.invite_code.strip().upper()
    g = db.exec(select(Group).where(Group.invite_code == code)).first()
    if g is None:
        raise HTTPException(404, "초대 코드가 맞지 않아요. 팀장에게 다시 확인해 주세요.")
    for limiter, key in reserved:          # 맞았으니 미리 적은 실패를 지워요
        limiter.forgive(key)
    m = membership(db, g.id, user.id)
    if m is None:
        m = Membership(group_id=g.id, user_id=user.id, role="member")
        db.add(m)
        db.commit()
    return group_out(db, g, m.role)


@router.get("/groups/{group_id}")
def get_group(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    g, m = require_member(db, group_id, user)
    members = db.exec(
        select(Membership, User).join(User, User.id == Membership.user_id)
        .where(Membership.group_id == group_id)
    ).all()
    members = sorted(members, key=lambda r: (ROLE_ORDER.get(r[0].role, 9), r[1].nickname))
    return {
        **group_out(db, g, m.role),
        "members": [
            {**user_out(u), "role": mm.role, "joined_at": iso(mm.joined_at), "is_me": u.id == user.id}
            for mm, u in members
        ],
    }


@router.post("/groups/{group_id}/invite-code")
def reset_invite_code(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    """초대 코드가 밖으로 새었을 때 팀장이 새 코드로 바꿔요. 예전 코드는 더 못 써요."""
    g, _ = require_owner(db, group_id, user)
    g.invite_code = new_invite_code(db)
    db.add(g)
    db.commit()
    return {"invite_code": g.invite_code}


@router.patch("/groups/{group_id}/members/{user_id}")
def set_role(group_id: int, user_id: int, body: RoleIn, user: User = Depends(current_user),
             db: Session = Depends(get_session)):
    require_owner(db, group_id, user)
    if body.role not in ("coach", "member"):
        raise HTTPException(400, "역할은 코치(coach) 또는 팀원(member)으로 정할 수 있어요.")
    target = membership(db, group_id, user_id)
    if target is None:
        raise HTTPException(404, "팀원을 찾을 수 없어요.")
    if target.role == "owner":
        raise HTTPException(400, "팀장의 역할은 바꿀 수 없어요.")
    target.role = body.role
    db.add(target)
    db.commit()
    return {"user_id": user_id, "role": target.role}


@router.delete("/groups/{group_id}/members/{user_id}", status_code=204)
def remove_member(group_id: int, user_id: int, user: User = Depends(current_user),
                  db: Session = Depends(get_session)):
    """내가 나가기(user_id = 나) 또는 팀장이 내보내기. 그 사람이 이 팀에 올린 글도 함께 지워져요."""
    g, me = require_member(db, group_id, user)
    target = membership(db, group_id, user_id)
    if target is None:
        raise HTTPException(404, "팀원을 찾을 수 없어요.")
    if user_id == user.id:
        if me.role == "owner":
            raise HTTPException(400, "팀장은 팀을 나갈 수 없어요. 팀을 없애려면 '팀 삭제'를 써 주세요.")
    elif me.role != "owner":
        raise HTTPException(403, "팀장만 다른 팀원을 내보낼 수 있어요.")
    for post in db.exec(select(Post).where(Post.group_id == group_id, Post.author_id == user_id)).all():
        _delete_post(db, post)
    # 팀을 나가면 그 팀에서 받은 과제도 지워요
    for a in db.exec(select(Assignment).where(Assignment.group_id == group_id, Assignment.assignee_id == user_id)).all():
        db.delete(a)
    db.delete(target)
    db.commit()


@router.delete("/groups/{group_id}", status_code=204)
def delete_group(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    g, _ = require_owner(db, group_id, user)
    for post in db.exec(select(Post).where(Post.group_id == group_id)).all():
        _delete_post(db, post)
    for a in db.exec(select(Assignment).where(Assignment.group_id == group_id)).all():
        db.delete(a)
    for m in db.exec(select(Membership).where(Membership.group_id == group_id)).all():
        db.delete(m)
    db.flush()   # 팀을 가리키는 글·과제·팀원을 먼저 지운 다음에 팀을 지워요 (참조키 검사)
    db.delete(g)
    db.commit()


# ---------------------------------------------------------------------------
# 게시글
# ---------------------------------------------------------------------------
@router.get("/groups/{group_id}/posts")
def list_posts(group_id: int, before_id: Optional[int] = None, limit: int = 20,
               user: User = Depends(current_user), db: Session = Depends(get_session)):
    require_member(db, group_id, user)
    q = select(Post).where(Post.group_id == group_id).order_by(Post.id.desc()).limit(min(limit, 50))
    if before_id:
        q = q.where(Post.id < before_id)
    roles = roles_in(db, group_id)
    return [post_out(db, p, user, roles) for p in db.exec(q).all()]


@router.post("/groups/{group_id}/posts", status_code=201)
def create_post(group_id: int, body: PostIn, user: User = Depends(current_user),
                db: Session = Depends(get_session)):
    require_member(db, group_id, user)
    text = body.body.strip()
    if len(text) > 1000:
        raise HTTPException(400, "글은 1000자 이내로 써 주세요.")
    if not text and body.analysis_id is None:
        raise HTTPException(400, "내용을 쓰거나 투구 영상을 골라 주세요.")
    if body.analysis_id is not None:
        a = db.get(Analysis, body.analysis_id)
        if a is None or a.user_id != user.id:
            raise HTTPException(404, "공유할 분석 기록을 찾을 수 없어요.")
        if a.status != "done":
            raise HTTPException(400, "분석이 끝난 기록만 공유할 수 있어요.")
    p = Post(group_id=group_id, author_id=user.id, analysis_id=body.analysis_id, body=text)
    db.add(p)
    db.commit()
    db.refresh(p)
    return post_out(db, p, user, roles_in(db, group_id), detail=True)


@router.get("/posts/{post_id}")
def get_post(post_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    post, _ = _require_post(db, post_id, user)
    roles = roles_in(db, post.group_id)
    comments = db.exec(select(Comment).where(Comment.post_id == post_id).order_by(Comment.id)).all()
    group = db.get(Group, post.group_id)
    return {
        **post_out(db, post, user, roles, detail=True),
        "group": {"id": group.id, "name": group.name},
        "comments": [comment_out(db, c, user, roles) for c in comments],
    }


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    post, m = _require_post(db, post_id, user)
    if post.author_id != user.id and m.role != "owner":
        raise HTTPException(403, "글쓴이나 팀장만 지울 수 있어요.")
    _delete_post(db, post)
    db.commit()


@router.post("/posts/{post_id}/like")
def toggle_like(post_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    post, _ = _require_post(db, post_id, user)
    like = db.exec(select(PostLike).where(PostLike.post_id == post_id, PostLike.user_id == user.id)).first()
    if like:
        db.delete(like)
    else:
        db.add(PostLike(post_id=post_id, user_id=user.id))
    db.commit()
    count = db.exec(select(func.count()).select_from(PostLike).where(PostLike.post_id == post_id)).one()
    return {"liked": like is None, "like_count": count}


# ---------------------------------------------------------------------------
# 댓글
# ---------------------------------------------------------------------------
@router.post("/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, body: CommentIn, user: User = Depends(current_user),
                db: Session = Depends(get_session)):
    post, _ = _require_post(db, post_id, user)
    text = body.body.strip()
    if not 1 <= len(text) <= 500:
        raise HTTPException(400, "댓글은 1~500자로 써 주세요.")
    if body.moment is not None:
        a = db.get(Analysis, post.analysis_id) if post.analysis_id else None
        if a is None:
            raise HTTPException(400, "영상이 있는 글에만 장면을 골라 댓글을 달 수 있어요.")
        # 장면 이름은 그 영상의 종류(투구·타격)에 맞는 것만 받아요
        if body.moment not in (SWING_MOMENT_KEYS if a.kind == "bat" else MOMENT_KEYS):
            raise HTTPException(400, "타격 장면은 로드, 앞발 착지, 컨택, 팔로스루 중 하나예요." if a.kind == "bat"
                                else "장면은 다리 들기, 발 착지, 팔 최대 젖힘, 릴리스 중 하나예요.")
    c = Comment(post_id=post_id, author_id=user.id, body=text, moment=body.moment)
    db.add(c)
    db.commit()
    db.refresh(c)
    return comment_out(db, c, user, roles_in(db, post.group_id))


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, user: User = Depends(current_user), db: Session = Depends(get_session)):
    c = db.get(Comment, comment_id)
    post = db.get(Post, c.post_id) if c else None
    m = membership(db, post.group_id, user.id) if post else None
    if c is None or m is None:
        raise HTTPException(404, "댓글을 찾을 수 없어요.")
    if c.author_id != user.id and m.role != "owner":
        raise HTTPException(403, "쓴 사람이나 팀장만 지울 수 있어요.")
    db.delete(c)
    db.commit()
