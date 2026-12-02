"""분석 신뢰도: 이번 영상의 분석 결과를 얼마나 믿을 수 있는지 한눈에 보여 줘요.

100점에서 시작해서, 분석을 흔들리게 하는 촬영 조건마다 점수를 빼요.
  80점 이상 high(높음) / 55점 이상 medium(보통) / 그 아래 low(낮음)

'폼이 좋다·나쁘다'가 아니라 '이 영상으로 잰 값을 믿어도 되는지'예요.
신뢰도가 낮은 기록은 지표 흐름에서 기본으로 빼고, 결과 화면 맨 위에 이유와 함께 알려 줘요.
"""
from __future__ import annotations

import numpy as np

GRADES = {"high": "높음", "medium": "보통", "low": "낮음"}
HIGH_MIN = 80
MEDIUM_MIN = 55
MIN_GOOD_FPS = 50          # analysis.py 의 촬영 안내와 같은 기준
MIN_BODY_RATIO = 0.35


def out_of_frame(img: np.ndarray, frames: list[int], joints: list[int], width: int, height: int) -> bool:
    """핵심 순간에 관절이 화면 가장자리 1% 밖으로 나갔는지."""
    if not width or not height:
        return False
    pts = img[frames][:, joints]
    m = 0.01
    out = ((pts[..., 0] < m * width) | (pts[..., 0] > (1 - m) * width)
           | (pts[..., 1] < m * height) | (pts[..., 1] > (1 - m) * height))
    return bool(out.any())


def assess(*, fps: float, detected_rate: float, key_visibility: float, body_ratio: float | None,
           clipped: bool, unclear_moments: int, swap_ratio: float, depth_missing: bool) -> dict:
    """신뢰도 점수·등급·이유(점수를 깎은 까닭)를 돌려줘요."""
    lost: list[tuple[int, str]] = []
    if detected_rate < 0.95:
        lost.append((round((0.95 - detected_rate) * 100), "사람을 못 찾은 프레임이 있어요"))
    if key_visibility < 0.85:
        lost.append((round((0.85 - key_visibility) * 100), "핵심 순간에 몸 일부가 잘 안 보여요"))
    if fps < MIN_GOOD_FPS:
        lost.append((25, f"초당 {fps:.0f}프레임이라 빠른 순간을 놓칠 수 있어요"))   # 30fps 만으로 '보통'이 돼요
    if body_ratio is not None and body_ratio < MIN_BODY_RATIO:
        lost.append((15, "사람이 화면에서 작게 나왔어요"))
    if clipped:
        lost.append((20, "핵심 순간에 몸 일부가 화면 밖으로 나갔어요"))
    if unclear_moments:
        lost.append((15 * unclear_moments, "핵심 순간이 또렷하지 않은 곳이 있어요"))
    if swap_ratio > 0.1:
        lost.append((10, "왼쪽·오른쪽 관절을 헷갈린 프레임이 많았어요"))
    if depth_missing:
        lost.append((5, "상·하체 분리 각도를 계산하지 못했어요"))

    score = max(0, 100 - sum(p for p, _ in lost))
    grade = "high" if score >= HIGH_MIN else "medium" if score >= MEDIUM_MIN else "low"
    reasons = [r for p, r in sorted(lost, key=lambda x: -x[0]) if p > 0]
    return {"grade": grade, "score": score, "reasons": reasons}
