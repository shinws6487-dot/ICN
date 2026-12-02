"""3D 마네킹이 배트를 휘두르는 가짜 타격 영상 만들기.

투구 마네킹(mannequin.py)과 같은 몸·같은 그리기 방법을 쓰고, 동작만 '타격'으로 바꿨어요.
동작을 우리가 직접 만들었으니 정답(핵심 순간·지표)을 알아서, 타격 분석의 정확도를 숫자로 잴 수 있어요.

촬영 방향 (타자 앞쪽 측면)
- 카메라는 타자의 배가 보이는 쪽(+z)에서 바라봐요. 홈플레이트가 타자와 카메라 사이에 있어요.
- 우타자는 왼쪽(투수 쪽)이 +x 예요. 앞발(왼발)을 +x 로 내딛고, 스윙하면 몸이 +x 쪽으로 돌아가요.
- 동작 시간은 60fps 기준 프레임 번호(f60)로 적었어요.

정답 순간
- load       로드:      손이 가장 뒤(포수 쪽)로 간 순간
- foot_plant 앞발 착지: 내디딘 앞발이 땅에 닿은 순간
- contact    컨택:      화면에서 손이 가장 빠른 순간 (배트·공은 관절 인식이 안 돼서 손 속도로 찾아요.
                        실제 스윙도 손 속도는 공을 맞히기 조금 전에 가장 빨라서 '컨택 무렵'이에요)
- follow     팔로스루:  컨택 뒤 손이 앞쪽 어깨보다 높이 올라간 첫 순간 (안 올라가면 가장 높이 간 순간)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .mannequin import (ANKLE_H, FOREARM, HEIGHT, HIP_HALF, SHANK, SHOULDER_HALF, THIGH, TRUNK, UPPER_ARM,
                        Body, Camera, _sample, _tracks, _unit, _yaw_dirs, two_bone_ik)

N_SWING = 100          # 동작 길이 (60fps 기준 100프레임 ≈ 1.7초)
PLANT_F60 = 48         # 앞발 착지 (정답)
CONTACT_F60 = 60       # 배트가 공 쪽을 향하는 시각 (동작을 만들 때 쓰는 값. 정답 '컨택'은 손 속도로 정해요)
STANCE_HALF = 0.30     # 준비 자세에서 두 발 사이 거리의 절반 (m)


@dataclass
class SwingSpec:
    hand: str = "R"             # R 우타, L 좌타
    stride: float = 0.12        # 앞발을 내딛는 거리 (키 대비). 준비 자세 폭은 따로 0.6m
    separation: float = 25.0    # 앞발 착지 때 골반보다 어깨가 덜 돈 각도(°)
    head_shift: float = 0.08    # 준비 → 컨택 동안 몸(골반)이 투수 쪽으로 나가는 거리 (m)
    swing_frames: float = 12.0  # 앞발 착지 → 컨택까지 걸리는 시간 (60fps 프레임). 작을수록 빠른 스윙
    fps: float = 60.0
    camera_yaw: float = 0.0
    width: int = 1280
    height: int = 720


def _keys(spec: SwingSpec) -> dict[str, list]:
    lead_x = STANCE_HALF + spec.stride * HEIGHT     # 앞발 착지 위치
    # 스윙 속도: 앞발 착지 뒤 컨택까지의 시간을 바꾸면 손이 움직이는 빠르기가 바뀌어요.
    c = PLANT_F60 + spec.swing_frames               # 컨택 시각 (f60)
    mid = PLANT_F60 + spec.swing_frames / 2
    hs = spec.head_shift
    return {
        "pelvis": [(0, (0, 0.88, 0)), (24, (0, 0.88, 0)), (36, (-0.04, 0.89, 0)), (PLANT_F60, (hs * 0.5, 0.86, 0)),
                   (c, (hs, 0.86, 0)), (N_SWING, (hs + 0.02, 0.87, 0))],
        # 골반·어깨가 돌아간 각도: 0 = 카메라(홈플레이트)를 봄, 90 = 투수를 봄
        "pelvis_yaw": [(0, 0), (24, 0), (36, -12), (PLANT_F60, -5), (mid, 30), (c, 65), (c + 12, 85), (N_SWING, 90)],
        "trunk_yaw": [(0, 0), (24, 0), (36, -25), (PLANT_F60, -5 - spec.separation), (mid, 10), (c, 55),
                      (c + 10, 100), (N_SWING, 110)],
        # 몸통 기울기 (+ 투수 쪽): 로드 때 살짝 뒤로, 컨택 때 거의 바로
        "lean": [(0, 0), (36, -6), (PLANT_F60, -3), (c, -2), (N_SWING, 2)],
        # 앞발(우타 → 왼발): 살짝 들었다가 투수 쪽으로 내딛어요
        "lead_ankle": [(0, (STANCE_HALF, ANKLE_H, 0)), (24, (STANCE_HALF, ANKLE_H, 0)),
                       (34, (STANCE_HALF - 0.03, ANKLE_H + 0.07, 0)),
                       (42, (STANCE_HALF + (lead_x - STANCE_HALF) * 0.65, ANKLE_H + 0.06, 0)),
                       (PLANT_F60, (lead_x, ANKLE_H, 0)), (N_SWING, (lead_x, ANKLE_H, 0))],
        "back_ankle": [(0, (-STANCE_HALF, ANKLE_H, 0)), (N_SWING, (-STANCE_HALF, ANKLE_H, 0))],
        # 손(두 손 사이) 위치 — 몸통 기준 (오른쪽, 위, 앞) m, 어깨 중심에서 잰 값. 우타는 오른쪽이 포수 쪽
        "hands": [(0, (0.20, 0.02, 0.18)), (24, (0.20, 0.02, 0.18)), (36, (0.32, 0.06, 0.06)),
                  (PLANT_F60, (0.30, 0.04, 0.10)), (mid, (0.12, -0.12, 0.36)), (c, (-0.10, -0.22, 0.48)),
                  (c + 5, (-0.28, -0.12, 0.38)), (c + 14, (-0.40, 0.08, 0.14)), (N_SWING, (-0.38, 0.16, 0.0))],
        # 배트 방향 (실제 좌표). 그림에만 써요
        "bat_dir": [(0, (-0.35, 0.9, -0.15)), (36, (-0.55, 0.75, -0.25)), (PLANT_F60, (-0.5, 0.8, -0.2)),
                    (mid, (-0.6, 0.2, 0.5)), (c, (0.25, -0.1, 0.95)), (c + 5, (0.8, 0.2, 0.4)),
                    (c + 14, (0.3, 0.6, -0.6)), (N_SWING, (-0.3, 0.7, -0.6))],
        "lead_elbow_hint": [(0, (-0.3, -1, 0.3)), (N_SWING, (-0.3, -1, 0.3))],
        "back_elbow_hint": [(0, (0.4, -1, 0)), (c, (0.3, -1, -0.2)), (N_SWING, (0.2, -1, 0))],
        "lead_knee_hint": [(0, (0.2, 0, 1)), (N_SWING, (0.4, 0, 1))],
        "back_knee_hint": [(0, (0, 0, 1)), (PLANT_F60, (0, 0, 1)), (c, (0.5, 0, 0.8)), (N_SWING, (0.6, 0, 0.8))],
        "lead_foot": [(0, (0.2, 0, 1)), (PLANT_F60, (0.5, 0, 1)), (N_SWING, (0.5, 0, 1))],
        "back_foot": [(0, (0, 0, 1)), (PLANT_F60, (0, 0, 1)), (c, (0.6, 0, 0.8)), (N_SWING, (0.7, 0, 0.7))],
    }


def _pose_at(t, tr, f60: float) -> Body:
    g = lambda name: _sample(t, tr[name], f60)  # noqa: E731
    pelvis = g("pelvis")
    fwd_p, right_p = _yaw_dirs(g("pelvis_yaw")[0])
    la, ba = g("lead_ankle"), g("back_ankle")
    reach = 0.95 * (THIGH + SHANK)
    # 다리가 발목에 닿도록 골반 높이를 필요한 만큼 낮춰요 (투구 마네킹과 같은 방법)
    for ankle, side in ((la, -1), (ba, +1)):
        hip = pelvis + side * HIP_HALF * right_p
        d = np.linalg.norm(hip - ankle)
        if d > reach:
            dxz = math.hypot(hip[0] - ankle[0], hip[2] - ankle[2])
            if dxz < reach:
                pelvis[1] = min(pelvis[1], ankle[1] + math.sqrt(reach * reach - dxz * dxz))
    l_hip, r_hip = pelvis - HIP_HALF * right_p, pelvis + HIP_HALF * right_p

    lean = math.radians(g("lean")[0])
    up = np.array([math.sin(lean), math.cos(lean), 0.0])
    f0, _ = _yaw_dirs(g("trunk_yaw")[0])
    fwd = _unit(f0 - np.dot(f0, up) * up)
    right = np.cross(fwd, up)
    sh_c = pelvis + TRUNK * up
    l_sh, r_sh = sh_c - SHOULDER_HALF * right, sh_c + SHOULDER_HALF * right

    def local(v):
        return sh_c + v[0] * right + v[1] * up + v[2] * fwd

    def local_dir(v):
        return v[0] * right + v[1] * up + v[2] * fwd

    hands = local(g("hands"))
    bat_dir = _unit(g("bat_dir"))
    # 두 손은 배트를 위아래로 겹쳐 잡아요: 앞손(왼손)이 손잡이 쪽, 뒷손(오른손)이 배트 쪽
    l_el, l_wr = two_bone_ik(l_sh, hands - 0.04 * bat_dir, UPPER_ARM, FOREARM, local_dir(g("lead_elbow_hint")))
    r_el, r_wr = two_bone_ik(r_sh, hands + 0.04 * bat_dir, UPPER_ARM, FOREARM, local_dir(g("back_elbow_hint")))
    l_kn, l_an = two_bone_ik(l_hip, la, THIGH, SHANK, _unit(g("lead_knee_hint")))
    r_kn, r_an = two_bone_ik(r_hip, ba, THIGH, SHANK, _unit(g("back_knee_hint")))

    # 머리는 계속 투수(+x) 쪽을 봐요 (공을 끝까지 봐요)
    fh = np.array([fwd[0], 0, fwd[2]])
    head_dir = _unit(0.8 * np.array([1.0, 0, 0]) + 0.2 * _unit(fh))
    head = sh_c + 0.25 * up + 0.02 * fwd

    j = {"l_hip": l_hip, "r_hip": r_hip, "l_sh": l_sh, "r_sh": r_sh, "neck": sh_c + 0.05 * up, "head": head,
         "l_el": l_el, "r_el": r_el, "l_wr": l_wr, "r_wr": r_wr,
         "l_kn": l_kn, "r_kn": r_kn, "l_an": l_an, "r_an": r_an}
    for side, foot in (("l", g("lead_foot")), ("r", g("back_foot"))):
        d = _unit(foot)
        an = j[f"{side}_an"]
        j[f"{side}_toe"] = an + 0.17 * d + np.array([0, -0.04, 0])
        j[f"{side}_heel"] = an - 0.05 * d + np.array([0, -0.04, 0])
    for side in ("l", "r"):
        j[f"{side}_hand"] = j[f"{side}_wr"] + 0.07 * _unit(j[f"{side}_wr"] - j[f"{side}_el"])
    bat = (hands - 0.08 * bat_dir, hands + 0.84 * bat_dir)
    return Body(j, up, fwd, right, head_dir, has_ball=False, glove=False, bat=bat)


def make_swing_bodies(spec: SwingSpec) -> list[Body]:
    t, tr = _tracks(_keys(spec))
    n = int(N_SWING * spec.fps / 60)
    return [_pose_at(t, tr, i * 60 / spec.fps) for i in range(n)]


def _hands_px(bodies: list[Body], spec: SwingSpec) -> np.ndarray:
    """두 손목 가운데의 화면 좌표 (프레임, 2)."""
    cam = Camera(spec.width, spec.height, spec.camera_yaw)
    return np.array([cam.project(np.array([(b.j["l_wr"] + b.j["r_wr"]) / 2]))[0, :2] for b in bodies])


def _lead_shoulder_px(bodies: list[Body], spec: SwingSpec) -> np.ndarray:
    cam = Camera(spec.width, spec.height, spec.camera_yaw)
    return np.array([cam.project(np.array([b.j["l_sh"]]))[0, :2] for b in bodies])


def swing_ground_truth(bodies: list[Body], spec: SwingSpec) -> dict:
    """만든 스윙에서 '정답' 핵심 순간을 뽑아요 (분석 batting.py 의 정의와 같게)."""
    f60 = np.arange(len(bodies)) * 60 / spec.fps
    # 앞발 착지: 발을 든 뒤 발목이 바닥 높이(+5mm)로 돌아온 첫 프레임
    ankle_y = np.array([b.j["l_an"][1] for b in bodies])
    lifted = int(np.argmax(np.where(f60 < PLANT_F60, ankle_y, -np.inf)))
    foot_plant = next(f for f in range(lifted, len(bodies)) if ankle_y[f] <= ANKLE_H + 0.005)
    # 로드: 착지 전, 손이 가장 뒤(포수 쪽, -x)로 간 프레임. 화면 x 로 재요 (카메라를 돌려 찍어도 분석과 같게)
    hands = _hands_px(bodies, spec)
    load = int(np.argmin(hands[: foot_plant + 1, 0]))
    # 컨택: 앞발 착지 뒤 0.4초 안에서 화면 속 손이 가장 빠른 프레임
    speed = np.linalg.norm(np.gradient(hands, axis=0), axis=1)
    end = min(len(bodies), foot_plant + int(0.4 * spec.fps) + 1)
    contact = foot_plant + int(np.argmax(speed[foot_plant:end]))
    # 팔로스루: 컨택 뒤 0.6초 안에서 손이 앞어깨보다 높이(화면 y 가 작게) 올라간 첫 프레임
    sh = _lead_shoulder_px(bodies, spec)
    end = min(len(bodies), contact + int(0.6 * spec.fps) + 1)
    follow = next((f for f in range(contact + 1, end) if hands[f, 1] < sh[f, 1]),
                  contact + 1 + int(np.argmin(hands[contact + 1:end, 1])))
    return {"load": load, "foot_plant": foot_plant, "contact": contact, "follow": follow}
