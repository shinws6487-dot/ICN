"""관절 좌표 → 타격(스윙) 핵심 순간 4개 + 지표 4개.

타자 앞쪽 측면(타자의 배가 보이는 쪽, 홈플레이트 너머)에서 찍은 영상 한 개를 기준으로 계산해요.
MediaPipe 는 배트와 공을 찾지 못해요. 그래서 '컨택'은 손이 가장 빠른 순간으로 추정해요.
(실제 스윙도 손 속도는 공을 맞히기 조금 전에 가장 빨라서, '컨택 무렵'이라고 보면 돼요)

핵심 순간 (moments)
- load       로드:       앞발 착지 전, 두 손이 가장 뒤(포수 쪽)로 간 순간
- foot_plant 앞발 착지:  내디딘 앞발이 땅에 닿고 멈춘 순간
- contact    컨택(추정): 앞발 착지 뒤 두 손이 가장 빠른 순간
- follow     팔로스루:   컨택 뒤 손이 앞어깨보다 높이 올라간 첫 순간 (안 올라가면 가장 높이 간 순간)

지표 (metrics)
- stride_pct       보폭(키 대비 %)       앞발 착지 순간 두 발목 사이 거리 ÷ 키
- head_move_pct    머리 이동(키 대비 %)  준비 자세 → 컨택 동안 머리(코)가 투수 쪽으로 나간 거리 ÷ 키 (뒤로 가면 음수)
- hand_speed       손 속도(키/초)        컨택 무렵 두 손의 빠르기. 1.0 = 1초에 내 키만큼 움직이는 빠르기
- hip_shoulder_sep 상·하체 분리 각도(°)  앞발 착지 순간 골반 선과 어깨 선이 비틀린 각도 (3D 추정)

투구 분석(analysis.py)의 전처리(빈 프레임 채우기·좌우 뒤바뀜 바로잡기·떨림 줄이기)를 그대로 써요.
"""
from __future__ import annotations

import numpy as np

from .analysis import (KEY_JOINTS, L_SHOULDER, L_WRIST, NOSE, R_SHOULDER, R_WRIST, AnalysisError, Sides,
                       _round, estimate_body_height, filming_warnings, hip_shoulder_separation, prepare,
                       reliability_of, speed)
from .pose import PoseSequence

SWING_MOMENT_KEYS = ["load", "foot_plant", "contact", "follow"]
SWING_METRIC_KEYS = ["stride_pct", "head_move_pct", "hand_speed", "hip_shoulder_sep"]


def find_swing_moments(img: np.ndarray, hand: str, fps: float) -> tuple[dict, int, float, list[str]]:
    """스윙 핵심 순간 4개, 투수 방향(+1 화면 오른쪽, -1 왼쪽), 키(px), 주의사항."""
    n = img.shape[0]
    sides = Sides.for_hand(hand)          # 우타: 앞발 = 왼발 (우투의 앞발과 같아요)
    lead_shoulder = L_SHOULDER if hand == "R" else R_SHOULDER
    warnings: list[str] = []

    hands = (img[:, L_WRIST] + img[:, R_WRIST]) / 2          # 두 손은 배트를 같이 잡아서 가운데를 봐요
    hand_speed = speed(hands, fps)
    lead, back = img[:, sides.lead_ankle], img[:, sides.back_ankle]

    # 준비 자세(영상 앞부분)에서 키와 투수 방향을 정해요. 앞발이 있는 쪽이 투수 쪽이에요.
    head = max(5, n // 6)
    body_h = estimate_body_height(img, head)
    direction = 1 if np.median(lead[:head, 0] - back[:head, 0]) >= 0 else -1

    # 1) 대략적인 컨택: 영상 전체에서 손이 가장 빠른 순간 (스윙은 영상에서 가장 빠른 동작이에요)
    rough = int(np.argmax(hand_speed))
    if rough < 3 or hand_speed[rough] < 1.0 * body_h:
        raise AnalysisError("스윙을 찾지 못했어요. 준비 자세부터 스윙이 끝날 때까지 찍어 주세요.")

    # 2) 앞발 착지: 대략적인 컨택 전, 앞발이 가장 빠르게 움직인 뒤(내딛기) 땅 높이에서 거의 멈춘 첫 순간
    ankle_speed = speed(lead, fps)
    ground_y = float(np.max(lead[:, 1]))
    step = int(np.argmax(ankle_speed[:rough + 1]))
    foot_plant = None
    for f in range(step, rough + 1):
        # 타자는 앞발을 조금(몇 cm)만 들어서, 투구보다 '땅에 닿았다'의 기준을 좁게 잡아요 (키의 1%)
        if lead[f, 1] >= ground_y - 0.01 * body_h and ankle_speed[f] < 0.5 * body_h:
            foot_plant = f
            break
    if foot_plant is None:
        foot_plant = max(0, rough - int(0.15 * fps))
        warnings.append("앞발 착지 순간이 또렷하지 않아 컨택 조금 전 장면으로 골랐어요.")

    # 3) 컨택: 앞발 착지 뒤 0.4초 안에서 손이 가장 빠른 순간
    end = min(n, foot_plant + int(0.4 * fps) + 1)
    contact = foot_plant + int(np.argmax(hand_speed[foot_plant:end]))

    # 4) 로드: 앞발 착지 전, 손이 가장 뒤(투수 반대쪽)로 간 순간
    load = int(np.argmin(direction * hands[: foot_plant + 1, 0]))

    # 5) 팔로스루: 컨택 뒤 0.6초 안에서 손이 앞어깨보다 높이 올라간 첫 순간
    end = min(n, contact + int(0.6 * fps) + 1)
    follow = None
    for f in range(contact + 1, end):
        if hands[f, 1] < img[f, lead_shoulder, 1]:      # 화면 y 는 위로 갈수록 작아요
            follow = f
            break
    if follow is None:
        follow = contact + 1 + int(np.argmin(hands[contact + 1:end, 1])) if end > contact + 1 else contact
        if end - contact < 0.3 * fps:
            warnings.append("스윙 뒤 동작이 짧게 찍혔어요. 팔로스루가 끝날 때까지 찍어 주세요.")

    moments = {"load": load, "foot_plant": int(foot_plant), "contact": int(contact), "follow": int(follow)}
    return moments, direction, body_h, warnings


def compute_swing_metrics(img: np.ndarray, world: np.ndarray, moments: dict, direction: int,
                          body_h: float, fps: float) -> dict:
    # 보폭·머리 이동·손 속도는 우타·좌타 상관없이 같은 식이에요 (보폭은 두 발목 사이 거리라 좌우가 상관없어요)
    fp, ct = moments["foot_plant"], moments["contact"]
    l_ank, r_ank = img[fp, 27], img[fp, 28]       # 27 왼발목, 28 오른발목
    stride = abs(l_ank[0] - r_ank[0]) / body_h * 100

    stance_end = max(1, moments["load"])                        # 로드 전까지가 준비 자세
    nose0 = float(np.median(img[:stance_end, NOSE, 0]))
    head_move = direction * (img[ct, NOSE, 0] - nose0) / body_h * 100

    hands = (img[:, L_WRIST] + img[:, R_WRIST]) / 2
    hand_speed = speed(hands, fps)[ct] / body_h                 # 키/초

    sep = hip_shoulder_separation(world[fp])
    return {
        "stride_pct": _round(stride),
        "head_move_pct": _round(head_move),
        "hand_speed": _round(hand_speed),
        "hip_shoulder_sep": _round(sep),
    }


def analyze_swing(seq: PoseSequence, hand: str) -> dict:
    """타격 영상 분석. 결과 모양은 투구 analyze() 와 같아요 (저장·화면 코드를 같이 쓰려고)."""
    n = seq.n_frames
    detected_rate = float(seq.detected.mean()) if n else 0.0
    if n < max(10, int(seq.fps * 0.7)):
        raise AnalysisError("영상이 너무 짧아요. 스윙 한 번이 다 나오도록 1초 이상 찍어 주세요.")
    if detected_rate < 0.5:
        raise AnalysisError("영상에서 사람을 충분히 찾지 못했어요. 밝은 곳에서 전신이 나오게 찍어 주세요.")

    img, world, vis, swaps = prepare(seq)
    moments, direction, body_h, warnings = find_swing_moments(img, hand, seq.fps)
    unclear = len(warnings)           # 여기까지의 주의사항은 모두 '순간이 또렷하지 않음'이에요
    metrics = compute_swing_metrics(img, world, moments, direction, body_h, seq.fps)
    warnings += filming_warnings(seq, img, moments, body_h, fast_part="컨택 순간과 손 속도")

    key_vis = vis[list(moments.values())][:, KEY_JOINTS]
    mean_vis = float(np.mean(key_vis))
    if mean_vis < 0.6:
        warnings.append("핵심 순간에 몸 일부가 잘 보이지 않았어요. 전신이 화면 안에 들어오게 찍으면 더 정확해요.")
    if metrics["hip_shoulder_sep"] is None:
        warnings.append("상·하체 분리 각도는 이번 영상에서 계산하지 못했어요.")
    swap_frames = int(np.any(list(swaps.values()), axis=0).sum())

    return {
        "moments": {k: {"frame": f, "time": round(f / seq.fps, 2)} for k, f in moments.items()},
        "metrics": metrics,
        "quality": {
            "fps": round(seq.fps, 1),
            "frames": n,
            "detected_rate": round(detected_rate, 2),
            "key_visibility": round(mean_vis, 2),
            "direction": direction,
            "body_height_px": round(body_h, 1),
            "reliability": reliability_of(seq, img, moments, body_h, detected_rate, mean_vis, unclear,
                                          swap_frames, metrics["hip_shoulder_sep"] is None),
            "swap_fixed_frames": swap_frames,
            "warnings": warnings,
        },
        "_frames_landmarks": {k: img[f].tolist() for k, f in moments.items()},
    }
