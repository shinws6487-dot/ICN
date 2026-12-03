"""FastAPI 서버 — 야구 노트 (투구·타격).

실행: backend 폴더에서  uvicorn app.main:app --reload
API 문서: http://localhost:8000/docs

기능별 API 는 app/routers 폴더에 나눠 두었어요.
- auth.py       회원가입 · 로그인
- analyses.py   내 투구·타격 분석 (업로드 · 결과 · 비교)
- community.py  팀 · 게시글 · 댓글
- media.py      영상 · 장면 이미지 (권한 확인 후 전달)
- notifications.py  새 댓글·새 과제 알림
- assignments.py    코치 과제
- ai.py             AI 코치 도우미 (Ollama + RAG)
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, DEPLOY, FRONTEND_ORIGINS, api_doc_urls
from .db import init_db
from .routers import ai, analyses, assignments, auth, community, media, notifications


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


# 배포 스위치(PITCH_NOTE_DEPLOY=1)를 켜면 /docs 같은 API 설명서를 숨겨요.
app = FastAPI(title="야구 노트 API", version="0.3.0", lifespan=lifespan, **api_doc_urls(DEPLOY))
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
app.include_router(notifications.router)
app.include_router(assignments.router)
app.include_router(ai.router)
app.include_router(media.router)


@app.get("/api/health")
def health():
    """서버가 살아 있는지 확인하는 주소 (배포한 서버를 점검할 때 써요)."""
    return {"ok": True, "deploy": DEPLOY}


# 프론트엔드를 빌드(npm run build)해 두었다면 같은 서버에서 화면도 보여 줘요.
DIST = BASE_DIR.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
