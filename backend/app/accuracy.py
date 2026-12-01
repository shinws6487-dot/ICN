"""분석 정확도 확인용 도구 모음 (앱 화면에서는 쓰지 않고, scripts/check_accuracy.py 가 써요).

하는 일
1. 그래프용 신호 만들기: 앞무릎 높이, 앞발목 높이, 던지는 손목 속도
   → 핵심 순간이 '왜' 그 프레임으로 잡혔는지 눈으로 볼 수 있어요.
2. 좌우 뒤바뀜 찾기: MediaPipe 가 측면 영상에서 왼쪽·오른쪽 관절을 순간적으로
   바꿔 잡는 경우가 있어요. 분석(analysis.prepare)이 이걸 바로잡지만, MediaPipe 원본에서
   얼마나 자주 생겼는지 알면 영상 품질을 가늠할 수 있어서 따로 보여 줘요.
3. 정답과 비교하기: 사람이 직접 고른 '정답 프레임'과 자동으로 찾은 프레임의 차이(ms)를 계산해요.
"""
from __future__ import annotations

import numpy as np

from .analysis import (
    L_ANKLE, L_KNEE, L_WRIST, MOMENT_KEYS, R_ANKLE, R_KNEE, R_WRIST,
    Sides, prepare, speed,
)
from .pose import PoseSequence

# 정답과 이만큼(ms) 안에 들어오면 '맞음'으로 봐요.
# 30fps 영상에서 1프레임 = 33ms 라서, 50ms 면 '1프레임 정도 차이'까지 허용하는 셈이에요.
DEFAULT_TOLERANCE_MS = 50

# 좌우 뒤바뀜을 살펴볼 관절 쌍 (이름, 왼쪽 번호, 오른쪽 번호)
SWAP_PAIRS = [("손목", L_WRIST, R_WRIST), ("무릎", L_KNEE, R_KNEE), ("발목", L_ANKLE, R_ANKLE)]


def signal_traces(seq: PoseSequence, hand: str, body_h: float) -> dict[str, list[float]]:
    """그래프에 그릴 신호 3개. 모두 키(body_h) 기준으로 바꿔서 영상 크기와 상관없이 비교할 수 있게 해요.

    - knee_h:  앞무릎 높이 (영상에서 가장 낮았던 위치 기준, 키 대비 %)
    - ankle_h: 앞발목 높이 (같은 방식)
    - wrist_v: 던지는 손목 속도 (초당 키의 몇 배인지)
    """
    sides = Sides.for_hand(hand)
    img = prepare(seq)[0]   # analyze() 와 똑같은 전처리(좌우 바로잡기 포함)를 해야 그래프가 맞아요
    knee_y = img[:, sides.lead_knee, 1]
    ankle_y = img[:, sides.lead_ankle, 1]
    # 화면 좌표는 아래로 갈수록 y 가 커져요. 그래서 '가장 큰 y - 지금 y' 가 높이예요.
    knee_h = (np.nanmax(knee_y) - knee_y) / body_h * 100
    ankle_h = (np.nanmax(ankle_y) - ankle_y) / body_h * 100
    wrist_v = speed(img[:, sides.throw_wrist], seq.fps) / body_h
    return {
        "knee_h": np.nan_to_num(knee_h).round(2).tolist(),
        "ankle_h": np.nan_to_num(ankle_h).round(2).tolist(),
        "wrist_v": np.nan_to_num(wrist_v).round(3).tolist(),
    }


def find_side_swaps(seq: PoseSequence, body_h: float) -> dict[str, list[int]]:
    """왼쪽·오른쪽 관절이 서로 바뀐 것으로 보이는 프레임 번호를 관절별로 돌려줘요.

    판단 방법: 프레임 t 에서
      '그대로' 이어졌다고 볼 때 이동 거리 = |왼(t)-왼(t-1)| + |오(t)-오(t-1)|
      '서로 바뀌었다'고 볼 때 이동 거리  = |왼(t)-오(t-1)| + |오(t)-왼(t-1)|
    바뀌었다고 보는 쪽이 훨씬 짧고(절반 미만), 실제로 크게 튀었으면(키의 10% 이상) 뒤바뀜으로 봐요.
    두 관절이 원래 가까이 붙어 있으면(키의 5% 미만) 헷갈려도 결과에 영향이 작아서 넘어가요.
    """
    img = seq.img   # 부드럽게 만들기 전 원래 좌표를 써야 '튐'이 보여요
    out: dict[str, list[int]] = {}
    for name, li, ri in SWAP_PAIRS:
        frames = []
        for t in range(1, img.shape[0]):
            lp, rp, lc, rc = img[t - 1, li], img[t - 1, ri], img[t, li], img[t, ri]
            if np.isnan([lp, rp, lc, rc]).any():
                continue
            same = np.linalg.norm(lc - lp) + np.linalg.norm(rc - rp)
            cross = np.linalg.norm(lc - rp) + np.linalg.norm(rc - lp)
            apart = np.linalg.norm(lp - rp)
            if same > 0.10 * body_h and cross < 0.5 * same and apart > 0.05 * body_h:
                frames.append(t)
        out[name] = frames
    return out


def compare_to_labels(found: dict[str, int], labels: dict, fps: float,
                      tolerance_ms: float = DEFAULT_TOLERANCE_MS) -> dict[str, dict]:
    """자동으로 찾은 프레임과 정답 프레임의 차이.

    결과 예: {"release": {"found": 73, "label": 71, "diff_frames": 2, "diff_ms": 33.3, "ok": True}}
    정답이 비어 있는(None) 순간은 건너뛰어요.
    """
    out = {}
    for key in MOMENT_KEYS:
        label = labels.get(key)
        if label is None or key not in found:
            continue
        diff = int(found[key]) - int(label)
        diff_ms = diff / fps * 1000
        out[key] = {
            "found": int(found[key]),
            "label": int(label),
            "diff_frames": diff,
            "diff_ms": round(diff_ms, 1),
            "ok": abs(diff_ms) <= tolerance_ms,
        }
    return out


def summarize(comparisons: list[dict[str, dict]]) -> dict[str, dict]:
    """여러 영상의 비교 결과를 순간별로 모아요: 평균 오차(ms), 맞은 개수 / 전체 개수."""
    out = {}
    for key in MOMENT_KEYS:
        rows = [c[key] for c in comparisons if key in c]
        if not rows:
            continue
        errs = [abs(r["diff_ms"]) for r in rows]
        out[key] = {
            "count": len(rows),
            "ok": sum(r["ok"] for r in rows),
            "mean_abs_ms": round(float(np.mean(errs)), 1),
            "max_abs_ms": round(float(np.max(errs)), 1),
            # 양수면 '정답보다 늦게', 음수면 '일찍' 잡는 버릇이 있다는 뜻이에요.
            "mean_signed_ms": round(float(np.mean([r["diff_ms"] for r in rows])), 1),
        }
    return out
