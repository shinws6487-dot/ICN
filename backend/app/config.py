"""경로와 설정값을 한곳에 모아 둔 파일."""
import os
from pathlib import Path

# backend/ 폴더
BASE_DIR = Path(__file__).resolve().parent.parent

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
# https 로 배포할 때는 환경 변수 PITCH_NOTE_SECURE_COOKIE=1 로 켜 주세요.
COOKIE_SECURE = os.environ.get("PITCH_NOTE_SECURE_COOKIE") == "1"

# 프론트엔드 개발 서버 주소 (CORS 허용)
FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

for d in (VIDEO_DIR, FRAME_DIR):
    d.mkdir(parents=True, exist_ok=True)
