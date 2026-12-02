"""회원가입 · 로그인 · 로그아웃 · 내 정보.

무작위 대입을 막는 횟수 제한 (서버 메모리에 세요. 서버를 다시 켜면 처음부터 세요)
- 로그인: 같은 아이디로 15분에 10번, 같은 IP 로 15분에 30번 틀리면 잠시 막아요. 맞으면 안 세요.
- 회원가입: 같은 IP 에서 1시간에 20개까지 만들 수 있어요 (아카데미가 한자리에서 같이 가입해도 되게).
"""
import math
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import get_session
from ..models import User
from ..ratelimit import FailureLimiter, client_ip_key
from ..security import current_user, end_session, hash_password, start_session, verify_password
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[a-z0-9_]{4,20}$")

LOGIN_LIMIT_USER = FailureLimiter(max_failures=10, window_seconds=15 * 60)
LOGIN_LIMIT_IP = FailureLimiter(max_failures=30, window_seconds=15 * 60)
SIGNUP_LIMIT_IP = FailureLimiter(max_failures=20, window_seconds=60 * 60)


def _ip_key(request: Request) -> str | None:
    return client_ip_key(request.client.host if request.client else None)


def _reserve(limits: list[tuple[FailureLimiter, str]], message: str) -> list[tuple[FailureLimiter, str]]:
    """제한마다 한 번씩 '시도'를 미리 적어요. 하나라도 막혀 있으면 앞에서 적은 건 되돌리고 429.
    (먼저 적고 나중에 되돌리는 방식이라, 동시에 여러 번 보내도 제한을 빠져나갈 수 없어요)"""
    reserved = []
    for limiter, key in limits:
        wait = limiter.try_attempt(key)
        if wait:
            _forgive(reserved)
            raise HTTPException(429, message.format(minutes=math.ceil(wait / 60)),
                                headers={"Retry-After": str(wait)})
        reserved.append((limiter, key))
    return reserved


def _forgive(reserved: list[tuple[FailureLimiter, str]]) -> None:
    for limiter, key in reserved:
        limiter.forgive(key)


class SignupIn(BaseModel):
    username: str
    nickname: str
    password: str


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_session)):
    username = body.username.strip().lower()
    nickname = body.nickname.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(400, "아이디는 영어 소문자, 숫자, _ 로 4~20자예요.")
    if not 2 <= len(nickname) <= 12:
        raise HTTPException(400, "닉네임은 2~12자로 정해 주세요.")
    if len(body.password) < 8:
        raise HTTPException(400, "비밀번호는 8자 이상이에요.")

    # 계정을 계속 새로 만들어 제한을 피하지 못하게, 같은 IP 의 가입 수를 세요 (입력 오류는 안 세요).
    ip_key = _ip_key(request)
    reserved = _reserve([(SIGNUP_LIMIT_IP, ip_key)] if ip_key else [],
                        "이 인터넷 연결에서 계정을 너무 많이 만들었어요. {minutes}분 뒤에 다시 시도해 주세요.")
    if db.exec(select(User).where(User.username == username)).first():
        _forgive(reserved)
        raise HTTPException(409, "이미 쓰고 있는 아이디예요.")

    user = User(username=username, nickname=nickname, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    start_session(db, user, response, request)
    return user_out(user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_session)):
    username = body.username.strip().lower()
    limits = [(LOGIN_LIMIT_USER, f"name:{username}")]
    ip_key = _ip_key(request)
    if ip_key:
        limits.append((LOGIN_LIMIT_IP, ip_key))
    reserved = _reserve(limits, "로그인을 너무 여러 번 틀렸어요. {minutes}분 뒤에 다시 시도해 주세요.")

    user = db.exec(select(User).where(User.username == username)).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "아이디 또는 비밀번호가 맞지 않아요.")   # 틀린 건 그대로 세요
    _forgive(reserved)                                                   # 맞으면 이번 시도는 안 세요
    start_session(db, user, response, request)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_session)):
    end_session(db, request, response)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)
