"""데모·테스트용 가짜 투구 동작 만들기.

실제 영상 없이도 분석 로직을 확인할 수 있도록, 측면에서 본 우투수 투구를
관절 좌표로 흉내 내요. (키 600px, 오른쪽(+x)으로 던짐)
정답: 다리 들기 ≈ 35, 발 착지 ≈ 55, 팔 최대 젖힘 ≈ 62, 릴리스 ≈ 65, 보폭 ≈ 80%
"""
import math

import numpy as np

from app.pose import N_LANDMARKS, PoseSequence

FPS = 60.0
N = 90
GROUND = 900.0


def lerp(a, b, t):
    t = min(max(t, 0.0), 1.0)
    return a + (b - a) * t


def _frame(f: int, stride_px: float = 480):
    p = {}
    plant_x = 480 + stride_px
    # 앞다리 (우투 → 왼쪽 다리)
    if f < 20:
        lead_ankle, lead_knee = (520, GROUND), (520, 750)
    elif f < 35:
        t = (f - 20) / 15
        lead_ankle, lead_knee = (520, lerp(GROUND, 700, t)), (lerp(520, 550, t), lerp(750, 600, t))
    elif f < 55:
        t = (f - 35) / 20
        lead_ankle = (lerp(520, plant_x, t), lerp(700, GROUND, t))
        lead_knee = (lerp(550, plant_x - 60, t), lerp(600, 780, t))
    else:
        lead_ankle, lead_knee = (plant_x, GROUND), (plant_x - 60, 780)

    hip_cx = 500 if f < 35 else lerp(500, 700, (f - 35) / 20) if f < 55 else lerp(700, 760, (f - 55) / 15)
    sh_cx = hip_cx if f < 55 else hip_cx + lerp(0, 150, (f - 55) / 15)
    sh_y = 420 if f < 55 else lerp(420, 470, (f - 55) / 15)

    # 던지는 팔 (오른팔)
    if f < 45:
        wrist, elbow = (hip_cx - 50, 600), (hip_cx - 20, 520)
    elif f < 62:
        t = (f - 45) / 17
        wrist = (lerp(hip_cx - 50, sh_cx - 150, t), lerp(600, 330, t))
        elbow = (lerp(hip_cx - 20, sh_cx - 60, t), lerp(520, 400, t))
    elif f < 64:
        t = (f - 62) / 2
        wrist = (lerp(sh_cx - 150, sh_cx - 20, t), lerp(330, 300, t))
        elbow = (lerp(sh_cx - 60, sh_cx, t), 400)
    elif f < 66:
        t = (f - 64) / 2
        wrist = (lerp(sh_cx - 20, sh_cx + 200, t), lerp(300, 380, t))
        elbow = (lerp(sh_cx, sh_cx + 80, t), 400)
    else:
        t = (f - 66) / 14
        wrist = (lerp(sh_cx + 200, sh_cx + 150, t), lerp(380, 650, t))
        elbow = (sh_cx + 80, lerp(400, 520, t))

    p[0] = (sh_cx + 20, sh_y - 80)                       # 코
    p[11], p[12] = (sh_cx - 5, sh_y), (sh_cx + 5, sh_y)  # 어깨 L, R
    p[13], p[15] = (sh_cx - 30, sh_y + 90), (sh_cx - 20, sh_y + 170)  # 왼팔
    p[14], p[16] = elbow, wrist                          # 오른팔
    p[23], p[24] = (hip_cx - 5, 650), (hip_cx + 5, 650)  # 골반
    p[25], p[27] = lead_knee, lead_ankle                 # 왼다리 (앞다리)
    p[26], p[28] = (490, 750), (480, GROUND)             # 오른다리 (뒷다리)
    return p


def make_sequence(hand: str = "R", detect_ratio: float = 1.0, seed: int = 0,
                  stride_px: float = 480, hip_deg: float = 40) -> PoseSequence:
    rng = np.random.default_rng(seed)
    img = np.full((N, N_LANDMARKS, 2), np.nan)
    vis = np.zeros((N, N_LANDMARKS))
    world = np.full((N, N_LANDMARKS, 3), np.nan)

    th_h, th_s = math.radians(hip_deg), math.radians(5)   # 기본: 골반 40°, 어깨 5° → 분리 35°
    for f in range(N):
        if rng.random() > detect_ratio:
            continue
        pts = _frame(f, stride_px)
        for j, (x, y) in pts.items():
            img[f, j] = (x, y)
            vis[f, j] = 0.95
        for j in range(N_LANDMARKS):
            if j not in pts:
                img[f, j] = img[f, 0]
                vis[f, j] = 0.9
        world[f, :] = 0.0
        world[f, 23] = (-0.15 * math.cos(th_h), 0, -0.15 * math.sin(th_h))
        world[f, 24] = (0.15 * math.cos(th_h), 0, 0.15 * math.sin(th_h))
        world[f, 11] = (-0.2 * math.cos(th_s), -0.5, -0.2 * math.sin(th_s))
        world[f, 12] = (0.2 * math.cos(th_s), -0.5, 0.2 * math.sin(th_s))

    if hand == "L":
        # 좌투: 좌우를 뒤집고 왼쪽/오른쪽 관절 번호를 맞바꿔요.
        img[..., 0] = 1500 - img[..., 0]
        swap = [(11, 12), (13, 14), (15, 16), (23, 24), (25, 26), (27, 28)]
        for a, b in swap:
            img[:, [a, b]] = img[:, [b, a]]
            vis[:, [a, b]] = vis[:, [b, a]]
            world[:, [a, b]] = world[:, [b, a]]

    return PoseSequence(fps=FPS, width=1500, height=1000, img=img, vis=vis, world=world)
