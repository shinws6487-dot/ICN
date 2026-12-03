"""경로와 설정값을 한곳에 모아 둔 파일.

바꿀 수 있는 설정은 backend/.env 파일에 적어요 (수업 14강 '.env 금고', 10강 '배포 스위치').
- 예시: backend/.env.example 을 복사해서 .env 로 이름을 바꾸고 값을 고쳐요.
- .env 는 .gitignore 에 들어 있어서 GitHub 에 올라가지 않아요 (비밀값을 넣어도 안전).
- 이미 켜져 있는 환경 변수가 .env 보다 먼저예요 (서버 회사 설정 화면에서 넣은 값이 이겨요).
"""
import os
from pathlib import Path

# backend/ 폴더
BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE 줄로 된 .env 파일을 읽어 환경 변수에 넣어요. 넣은 값들을 돌려줘요.

    - 빈 줄과 # 으로 시작하는 줄(주석)은 건너뛰어요.
    - 값 양쪽의 따옴표("값", '값')는 떼어 내요.
    - 이미 있는 환경 변수는 덮어쓰지 않아요.
    (python-dotenv 패키지가 하는 일을 몇 줄로 직접 만들었어요. 새 패키지를 깔 필요가 없어요)
    """
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


# 테스트는 PITCH_NOTE_ENV_FILE 을 빈 값으로 두어 내 PC 의 .env 를 읽지 않게 해요.
_ENV_FILE = os.environ.get("PITCH_NOTE_ENV_FILE", str(BASE_DIR / ".env"))
if _ENV_FILE:
    load_env_file(Path(_ENV_FILE))

# 배포 스위치 (수업 10강의 DEPLOY·DEBUG 와 같은 역할).
# 1 이면: API 설명서(/docs) 숨기기, 로그인 쿠키는 https 에서만 보내기.
DEPLOY = os.environ.get("PITCH_NOTE_DEPLOY") == "1"

# 데이터 폴더 (테스트할 때는 환경 변수로 임시 폴더를 지정해요)
DATA_DIR = Path(os.environ.get("PITCH_NOTE_DATA_DIR", BASE_DIR / "data"))
VIDEO_DIR = DATA_DIR / "videos"     # 업로드된 원본 영상
FRAME_DIR = DATA_DIR / "frames"     # 핵심 순간 이미지(뼈대 그림 포함)
DB_PATH = DATA_DIR / "pitch_note.db"

# MediaPipe 포즈 모델 파일 (scripts/download_model.py 로 내려받음)
MODEL_PATH = BASE_DIR / "models" / "pose_landmarker_full.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_full/float16/latest/pose_landmarker_full.task"
)

# 업로드 제한
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".avi", ".webm"}
MAX_UPLOAD_MB = 200
MAX_DURATION_SEC = 20

# 로그인 세션
SESSION_COOKIE = "pn_session"
SESSION_DAYS = 30
# https 로 배포할 때는 PITCH_NOTE_SECURE_COOKIE=1 로 켜 주세요 (배포 스위치를 켜면 자동으로 켜져요).
COOKIE_SECURE = DEPLOY or os.environ.get("PITCH_NOTE_SECURE_COOKIE") == "1"

# 프론트엔드 주소 (CORS 허용). 개발 서버 주소 + .env 의 PITCH_NOTE_FRONTEND_ORIGINS (쉼표로 여러 개)
FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"] + [
    o.strip() for o in os.environ.get("PITCH_NOTE_FRONTEND_ORIGINS", "").split(",") if o.strip()
]


# ---------------------------------------------------------------------------
# AI 코치 도우미 (수업 13~16강: RAG 챗봇). 지금은 내 PC 의 Ollama 만 써요 (영상·기록이 PC 밖으로 안 나가요).
# 외부 AI(OpenAI 등)를 붙일 때는 AI_PROVIDER 를 바꾸고 app/ai/llm.py 에 새 연결을 추가해요.
# ---------------------------------------------------------------------------
AI_PROVIDER = os.environ.get("PITCH_NOTE_AI_PROVIDER", "ollama")       # 지금은 ollama 만
OLLAMA_BASE = os.environ.get("PITCH_NOTE_OLLAMA_BASE", "http://localhost:11434")
# 답을 쓰는 모델. 같은 질문으로 비교해 보니 한국어 모델 exaone3.5 가 규칙(방향 지키기·처방 안 하기)을 더 잘 지켰어요.
# (exaone 은 비상업 연구용 라이선스라, 유료 서비스로 열 때는 qwen2.5:7b-instruct-q4_K_M 등으로 바꾸거나 라이선스를 확인해요)
OLLAMA_CHAT_MODEL = os.environ.get("PITCH_NOTE_OLLAMA_CHAT_MODEL", "exaone3.5:7.8b")
OLLAMA_EMBED_MODEL = os.environ.get("PITCH_NOTE_OLLAMA_EMBED_MODEL", "bge-m3")                     # 문장 → 숫자
AI_TIMEOUT_SEC = int(os.environ.get("PITCH_NOTE_AI_TIMEOUT", "180"))   # PC 의 AI 는 답이 느릴 수 있어요
KNOWLEDGE_DIR = BASE_DIR / "knowledge"        # AI 가 근거로 쓰는 문서 (.md)
AI_CACHE_DIR = DATA_DIR / "ai"                # 문서 임베딩 캐시 (.npy) — 문서가 바뀌면 그 조각만 다시 만들어요


def api_doc_urls(deploy: bool) -> dict:
    """FastAPI 의 API 설명서 주소. 배포할 때는 꺼요 (누구나 API 목록을 훑어보지 못하게).
    수업 10강에서 배포할 때 DEBUG 를 꺼서 에러 상세 화면을 숨긴 것과 같은 이유예요."""
    if deploy:
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}

for d in (VIDEO_DIR, FRAME_DIR):
    d.mkdir(parents=True, exist_ok=True)
