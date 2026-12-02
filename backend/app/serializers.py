"""DB 행 → API 응답(JSON) 모양으로 바꾸는 함수들."""
from __future__ import annotations

from datetime import timezone
from typing import Optional

from sqlmodel import Session

from .config import FRAME_DIR, VIDEO_DIR
from .models import Analysis, User


def iso(dt) -> str:
    if dt.tzinfo is None:            # SQLite 는 시간대를 저장하지 않아요 → UTC 로 간주
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def frame_url(name: Optional[str]) -> Optional[str]:
    """장면 이미지 주소. 파일이 실제로 없으면(지워졌으면) None 이라서 화면에 깨진 그림 대신 안내가 나와요."""
    return f"/media/frames/{name}" if name and (FRAME_DIR / name).exists() else None


def video_url(name: Optional[str]) -> Optional[str]:
    return f"/media/videos/{name}" if name and (VIDEO_DIR / name).exists() else None


def files_missing(a: Analysis) -> bool:
    """분석은 끝났는데 원본 영상이나 장면 이미지 파일이 서버에서 사라졌는지.
    (예: 서버가 켜진 채로 backend/data 를 지우면 DB 만 남고 파일은 지워져요)"""
    if a.status != "done":
        return False
    images = [v.get("image") for v in (a.get("moments") or {}).values()]
    # 처음부터 못 만든 이미지(None)는 '지워진 것'이 아니라서 빼고 봐요.
    video_gone = bool(a.video_file) and video_url(a.video_file) is None
    return video_gone or any(n and frame_url(n) is None for n in images)


def user_out(u: User) -> dict:
    return {"id": u.id, "nickname": u.nickname}


def analysis_summary(a: Analysis) -> dict:
    moments = a.get("moments") or {}
    feedback = a.get("feedback") or []
    return {
        "id": a.id,
        "created_at": iso(a.created_at),
        "kind": a.kind,                          # pitch 투구 / bat 타격
        "hand": a.hand,
        "pitch_type": a.pitch_type,
        # 투구폼 over / three_quarter / side / under. 분석이 끝나면 결과 값(직접 고른 값 또는 자동 판별),
        # 분석 전이면 업로드할 때 고른 값, '자동'으로 올리고 아직 분석 중이면 None
        "arm_style": (a.get("quality") or {}).get("arm_style")
                     or (a.chosen_arm_style if a.chosen_arm_style != "auto" else None),
        "chosen_arm_style": a.chosen_arm_style,
        # 업로드할 때 적은 컨디션
        "condition": {"pitch_count": a.pitch_count, "fatigue": a.fatigue, "pain": bool(a.pain)},
        "memo": a.memo,
        "status": a.status,
        "progress": a.progress,
        "feedback_count": len(feedback),
        "metrics": a.get("metrics"),            # 지표 흐름 그래프용 (내 기록 목록에서만 보여요)
        "files_missing": files_missing(a),
        # 분석 신뢰도 high / medium / low (신뢰도 기능 전 기록·분석 전이면 None)
        "reliability": (((a.get("quality") or {}).get("reliability")) or {}).get("grade"),
        "thumbnail_url": frame_url((moments.get("foot_plant") or {}).get("image")),
    }


def analysis_detail(a: Analysis, db: Session, include_previous: bool = True) -> dict:
    """include_previous=False: 팀에 공유된 영상을 볼 때는 다른 기록 정보를 숨겨요."""
    moments = a.get("moments") or {}
    prev = db.get(Analysis, a.previous_id) if (include_previous and a.previous_id) else None
    return {
        **analysis_summary(a),
        "step": a.step,
        "error": a.error,
        "video_url": video_url(a.video_file),
        "metrics": a.get("metrics"),
        "moments": {
            k: {"frame": v["frame"], "time": v["time"], "image_url": frame_url(v.get("image"))}
            for k, v in moments.items()
        },
        "quality": a.get("quality"),
        "feedback": a.get("feedback") or [],
        "previous": (
            {"id": prev.id, "created_at": iso(prev.created_at), "metrics": prev.get("metrics")}
            if prev else None
        ),
    }
