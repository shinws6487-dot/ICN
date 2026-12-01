"""MediaPipe 포즈 모델 파일(약 9MB)을 backend/models 폴더에 내려받아요.

실행: backend 폴더에서  python scripts/download_model.py
"""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import MODEL_PATH, MODEL_URL  # noqa: E402


def main() -> None:
    if MODEL_PATH.exists():
        print(f"이미 있어요: {MODEL_PATH}")
        return
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    print("포즈 모델을 내려받는 중…")
    tmp = MODEL_PATH.with_suffix(".part")
    urllib.request.urlretrieve(MODEL_URL, tmp)
    tmp.rename(MODEL_PATH)
    print(f"완료: {MODEL_PATH} ({MODEL_PATH.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
