"""회원가입 · 로그인 · 로그아웃 · 내 정보."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import get_session
from ..models import User
from ..security import current_user, end_session, hash_password, start_session, verify_password
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[a-z0-9_]{4,20}$")


class SignupIn(BaseModel):
    username: str
    nickname: str
    password: str


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/signup", status_code=201)
def signup(body: SignupIn, response: Response, db: Session = Depends(get_session)):
    username = body.username.strip().lower()
    nickname = body.nickname.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(400, "아이디는 영어 소문자, 숫자, _ 로 4~20자예요.")
    if not 2 <= len(nickname) <= 12:
        raise HTTPException(400, "닉네임은 2~12자로 정해 주세요.")
    if len(body.password) < 8:
        raise HTTPException(400, "비밀번호는 8자 이상이에요.")
    if db.exec(select(User).where(User.username == username)).first():
        raise HTTPException(409, "이미 쓰고 있는 아이디예요.")

    user = User(username=username, nickname=nickname, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    start_session(db, user, response)
    return user_out(user)


@router.post("/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_session)):
    user = db.exec(select(User).where(User.username == body.username.strip().lower())).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "아이디 또는 비밀번호가 맞지 않아요.")
    start_session(db, user, response)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_session)):
    end_session(db, request, response)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)
