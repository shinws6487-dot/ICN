"""영상·장면 이미지 파일 보내기. 볼 권한이 있는 사람에게만 보내요.

<img>, <video> 태그는 로그인 쿠키를 자동으로 같이 보내서, 여기서 권한을 확인할 수 있어요.
"""
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlmodel import Session, select

from ..access import can_view_analysis
from ..config import FRAME_DIR, VIDEO_DIR
from ..db import get_session
from ..models import Analysis, User
from ..security import current_user

router = APIRouter(prefix="/media", tags=["media"])

SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
FRAME_NAME = re.compile(r"^a(\d+)_[A-Za-z0-9]+_[a-z_]+\.jpg$")


def _not_found():
    return HTTPException(404, "파일을 찾을 수 없어요.")


@router.get("/frames/{name}")
def frame(name: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = FRAME_NAME.match(name)
    if not m:
        raise _not_found()
    a = db.get(Analysis, int(m.group(1)))
    images = [v.get("image") for v in ((a.get("moments") if a else None) or {}).values()]
    if a is None or name not in images or not can_view_analysis(db, a, user):
        raise _not_found()
    path = FRAME_DIR / name
    if not path.exists():
        raise _not_found()
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/videos/{name}")
def video(name: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    if not SAFE_NAME.match(name):
        raise _not_found()
    a = db.exec(select(Analysis).where(Analysis.video_file == name)).first()
    if a is None or not can_view_analysis(db, a, user):
        raise _not_found()
    path = VIDEO_DIR / name
    if not path.exists():
        raise _not_found()
    # FileResponse 는 동영상 앞뒤로 넘기기(Range 요청)도 지원해요.
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})
