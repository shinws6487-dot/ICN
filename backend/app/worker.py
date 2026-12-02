"""업로드 후 백그라운드에서 도는 분석 작업.

진행 단계(step)는 화면의 '분석 중' 목록과 같아요.
0 영상 확인 → 1 관절 위치 인식 → 2 핵심 순간 찾기 → 3 지표 계산·피드백
"""
from __future__ import annotations

import logging
import secrets
import time

from sqlmodel import Session, select

from . import pose as pose_module
from .analysis import AnalysisError, analyze
from .batting import analyze_swing
from .config import FRAME_DIR, MAX_DURATION_SEC, VIDEO_DIR
from .db import engine
from .feedback import arm_style_of, build_feedback, condition_of
from .models import Analysis
from .render import save_keyframes

log = logging.getLogger(__name__)


def _update(session: Session, a: Analysis, **fields) -> None:
    for k, v in fields.items():
        setattr(a, k, v)
    session.add(a)
    session.commit()
    session.refresh(a)


def find_previous(session: Session, a: Analysis, arm_style: str | None = None) -> Analysis | None:
    """비교 기준: 같은 사람이 같은 손으로 던진(친) 가장 최근 완료 기록. 투구는 투구끼리, 타격은 타격끼리.

    그중에서도 같은 투구폼(오버핸드·사이드암·언더핸드), 같은 구종을 차례로 우선해요.
    폼이 다른 영상끼리 비교하면 지표가 폼 차이 때문에 달라 보여서요.
    """
    rows = session.exec(
        select(Analysis)
        .where(Analysis.status == "done", Analysis.user_id == a.user_id,
               Analysis.hand == a.hand, Analysis.kind == a.kind, Analysis.id != a.id,
               Analysis.created_at <= a.created_at)
        .order_by(Analysis.created_at.desc())
    ).all()
    same_style = [r for r in rows if arm_style and arm_style_of(r.get("quality")) == arm_style]
    rows = same_style or rows
    same_type = [r for r in rows if r.pitch_type == a.pitch_type]
    return (same_type or rows or [None])[0]


def run_analysis(analysis_id: int, extract_fn=None) -> None:
    extract_fn = extract_fn or pose_module.extract_pose
    with Session(engine) as session:
        a = session.get(Analysis, analysis_id)
        if a is None:
            return
        try:
            # 0) 영상 확인
            _update(session, a, status="processing", step=0, progress=5)
            path = VIDEO_DIR / a.video_file
            fps, n_frames, _, _ = pose_module.read_video_info(path)
            if n_frames and n_frames / fps > MAX_DURATION_SEC:
                raise AnalysisError(
                    f"영상이 {MAX_DURATION_SEC}초보다 길어요. 투구 한 번만 나오게 잘라서 올려 주세요."
                )

            # 1) 관절 위치 인식 (진행률 10% → 80%)
            _update(session, a, step=1, progress=10)
            last = [time.monotonic()]

            def on_progress(ratio: float) -> None:
                if time.monotonic() - last[0] > 0.5:   # DB에 너무 자주 쓰지 않게
                    last[0] = time.monotonic()
                    _update(session, a, progress=10 + int(ratio * 70))

            seq = extract_fn(path, on_progress=on_progress)

            # 2) 핵심 순간 찾기
            _update(session, a, step=2, progress=82)
            if a.kind == "bat":
                result = analyze_swing(seq, a.hand)
            else:
                result = analyze(seq, a.hand, a.chosen_arm_style)

            # 3) 지표 계산 · 피드백
            _update(session, a, step=3, progress=90)
            images = save_keyframes(path, result["moments"], result["_frames_landmarks"],
                                    FRAME_DIR, prefix=f"a{a.id}_{secrets.token_hex(4)}")
            moments = {k: {**v, "image": images.get(k)} for k, v in result["moments"].items()}

            prev = find_previous(session, a, result["quality"].get("arm_style"))
            feedback = build_feedback(result["metrics"], prev.get("metrics") if prev else None,
                                      result["quality"], prev.get("quality") if prev else None,
                                      condition=condition_of(a),
                                      prev_condition=condition_of(prev) if prev else None,
                                      kind=a.kind)
            a.put("metrics", result["metrics"])
            a.put("moments", moments)
            a.put("quality", result["quality"])
            a.put("feedback", feedback)
            _update(session, a, previous_id=prev.id if prev else None,
                    status="done", step=4, progress=100, error=None)

        except (AnalysisError, pose_module.PoseError) as e:
            _update(session, a, status="failed", error=str(e))
        except Exception:  # 예상 못 한 오류도 화면에 '실패'로 보여 줘요
            log.exception("analysis %s failed", analysis_id)
            _update(session, a, status="failed",
                    error="분석 중 알 수 없는 오류가 났어요. 다른 영상으로 다시 시도해 주세요.")
