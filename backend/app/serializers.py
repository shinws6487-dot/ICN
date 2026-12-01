"""DB 행 → API 응답(JSON) 모양으로 바꾸는 함수들."""
from __future__ import annotations

from datetime import timezone
from typing import Optional

from sqlmodel import Session

from .models import Analysis, User


def iso(dt) -> str:
    if dt.tzinfo is None:            # SQLite 는 시간대를 저장하지 않아요 → UTC 로 간주
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def frame_url(name: Optional[str]) -> Optional[str]:
    return f"/media/frames/{name}" if name else None


def user_out(u: User) -> dict:
    return {"id": u.id, "nickname": u.nickname}


def analysis_summary(a: Analysis) -> dict:
    moments = a.get("moments") or {}
    feedback = a.get("feedback") or []
    return {
        "id": a.id,
        "created_at": iso(a.created_at),
        "hand": a.hand,
        "pitch_type": a.pitch_type,
        # 투구폼 over / three_quarter / side / under. 분석이 끝나면 결과 값(직접 고른 값 또는 자동 판별),
        # 분석 전이면 업로드할 때 고른 값, '자동'으로 올리고 아직 분석 중이면 None
        "arm_style": (a.get("quality") or {}).get("arm_style")
                     or (a.chosen_arm_style if a.chosen_arm_style != "auto" else None),
        "chosen_arm_style": a.chosen_arm_style,
        "memo": a.memo,
        "status": a.status,
        "progress": a.progress,
        "feedback_count": len(feedback),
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
        "video_url": f"/media/videos/{a.video_file}" if a.video_file else None,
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
