"""비밀번호 저장, 로그인 세션, '지금 로그인한 사람' 확인.

- 비밀번호는 그대로 저장하지 않고 scrypt 로 바꾼 값(해시)만 저장해요.
- 로그인하면 무작위 토큰을 만들어 DB(AuthSession)와 브라우저 쿠키에 같이 둬요.
  쿠키는 HttpOnly 라서 자바스크립트가 읽을 수 없어요 (토큰 도난 방지).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlmodel import Session

from .config import COOKIE_SECURE, SESSION_COOKIE, SESSION_DAYS
from .db import get_session
from .models import AuthSession, User, now_utc

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def start_session(db: Session, user: User, response: Response, request: Request | None = None) -> None:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token=token, user_id=user.id,
                       expires_at=now_utc() + timedelta(days=SESSION_DAYS)))
    db.commit()
    # https 로 들어온 요청이면 쿠키도 https 에서만 보내게 해요 (Secure).
    # cloudflared 터널처럼 같은 PC 의 프록시는 'https 로 왔어요'(X-Forwarded-Proto)를 알려 줘서 자동으로 켜져요.
    # 환경 변수 PITCH_NOTE_SECURE_COOKIE=1 이면 항상 켜요.
    secure = COOKIE_SECURE or (request is not None and request.url.scheme == "https")
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True, samesite="lax", secure=secure, path="/",
    )


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        s = db.get(AuthSession, token)
        if s:
            db.delete(s)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


def optional_user(request: Request, db: Session = Depends(get_session)) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    s = db.get(AuthSession, token)
    if s is None or _aware(s.expires_at) < now_utc():
        return None
    return db.get(User, s.user_id)


def current_user(user: User | None = Depends(optional_user)) -> User:
    """로그인이 꼭 필요한 API 에서 Depends(current_user) 로 써요."""
    if user is None:
        raise HTTPException(401, "로그인이 필요해요.")
    return user
