"""FastAPI 서버 — 투구 노트.

실행: backend 폴더에서  uvicorn app.main:app --reload
API 문서: http://localhost:8000/docs

기능별 API 는 app/routers 폴더에 나눠 두었어요.
- auth.py       회원가입 · 로그인
- analyses.py   내 투구 분석 (업로드 · 결과 · 비교)
- community.py  팀 · 게시글 · 댓글
- media.py      영상 · 장면 이미지 (권한 확인 후 전달)
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, FRONTEND_ORIGINS
from .db import init_db
from .routers import analyses, auth, community, media


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="투구 노트 API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,          # 로그인 쿠키를 주고받기 위해 필요해요
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(analyses.router)
app.include_router(community.router)
app.include_router(media.router)


@app.get("/api/health")
def health():
    return {"ok": True}


# 프론트엔드를 빌드(npm run build)해 두었다면 같은 서버에서 화면도 보여 줘요.
DIST = BASE_DIR.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
