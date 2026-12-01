import os
import sys
import tempfile
from pathlib import Path

# 테스트는 임시 폴더에 DB와 파일을 만들어요 (실제 data 폴더를 건드리지 않게).
os.environ.setdefault("PITCH_NOTE_DATA_DIR", tempfile.mkdtemp(prefix="pitch_note_test_"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.db import init_db  # noqa: E402

init_db()
