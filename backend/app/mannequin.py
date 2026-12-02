"""3D 마네킹이 공을 던지는 가짜 영상 만들기.

왜 필요할까요?
- 막대 인형 그림은 MediaPipe 가 사람으로 알아보지 못해요.
- 3D 마네킹은 머리·몸통·팔다리에 두께와 명암이 있어서 사람처럼 인식돼요.
- 동작을 우리가 직접 만들었으니 '정답 프레임'을 정확히 알아요.
  → 실제 영상이 없어도 "관절 인식 + 핵심 순간 찾기" 전체 과정의 정확도를 숫자로 잴 수 있어요.

새 패키지 없이 NumPy + OpenCV 로 그려요.
- 팔다리 = 작은 공(구)을 촘촘히 이어 붙인 원통(캡슐)
- z-버퍼: 화면 점마다 '가장 앞에 있는 면'만 남겨서 앞뒤 가림을 처리해요
- 빛 방향에 따라 밝기를 바꿔서(램버트 명암) 입체감을 줘요

좌표 약속 (단위 m, 우투 기준)
- x: 포수 쪽(던지는 방향) / y: 위 / z: 카메라 쪽
- 카메라는 옆(+z)에서 바라봐요. 준비 자세의 우투수는 카메라를 보고 서 있다가
  공을 던질 때 몸이 +x 쪽으로 돌아가요.
- 동작 시간은 '60fps 기준 프레임 번호'(f60)로 적었어요. 30fps 영상이면 같은 시간의 프레임을 뽑아요.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .pose import N_LANDMARKS, PoseSequence

# ---------------------------------------------------------------------------
# 몸 크기 (키 1.80m 기준)
# ---------------------------------------------------------------------------
HEIGHT = 1.80
THIGH, SHANK = 0.46, 0.45           # 허벅지, 정강이
UPPER_ARM, FOREARM = 0.30, 0.27     # 위팔, 아래팔
HIP_HALF, SHOULDER_HALF = 0.10, 0.19
TRUNK = 0.50                        # 골반 중심 → 어깨 중심
ANKLE_H = 0.08                      # 서 있을 때 발목 높이
N60 = 110                           # 동작 길이 (60fps 기준 110프레임 ≈ 1.8초)
RELEASE_F60 = 73                    # 공을 놓는 순간 (정답)

# 투구폼(팔 높이)별 차이. 기본 동작(오버핸드)의 던지는 팔 궤적을, 던지는 어깨를 중심으로
# '몸통 앞-뒤 축' 둘레로 돌려서 낮춰요. (포수 쪽에서 보면 팔이 시계 방향으로 내려가요)
#   arm_drop  팔을 내리는 각도(°). 0 이 원래 궤적이고, 음수면 팔을 더 세워요.
#   lean      릴리스 무렵 몸통을 더 숙이는 각도(°). 팔을 많이 내릴수록 허리를 숙여요 (lean_for_drop)
# 각 폼은 '지면 기준 팔 각도'(true_arm_angle) 구간의 가운데쯤에 오도록 골랐어요.
#   오버핸드 약 71° (45° 이상) / 쓰리쿼터 약 32° (20~45°) / 사이드암 약 11° (0~20°) / 언더핸드 약 -36° (0° 미만)


def lean_for_drop(drop: float) -> float:
    """팔을 60° 넘게 내리면 그만큼 허리도 숙여요 (최대 15°). 환산표를 만들 때도 같은 규칙을 썼어요."""
    return float(np.clip((drop - 60.0) / 60.0 * 15.0, 0.0, 15.0))


ARM_STYLES = {
    "over": {"arm_drop": -10.0, "lean": lean_for_drop(-10.0)},
    "three_quarter": {"arm_drop": 15.0, "lean": lean_for_drop(15.0)},
    "side": {"arm_drop": 35.0, "lean": lean_for_drop(35.0)},
    "under": {"arm_drop": 90.0, "lean": lean_for_drop(90.0)},
}

# 색 (OpenCV 는 BGR 순서)
SKIN = (120, 160, 205)
JERSEY = (232, 232, 228)
NAVY = (90, 45, 25)
PANTS = (212, 212, 218)
BELT = (40, 40, 40)
SHOES = (30, 30, 30)
GLOVE = (40, 80, 140)
BALL = (250, 250, 250)
BAT = (98, 150, 196)          # 나무 배트 색 (BGR)
EYE = (40, 30, 30)


# ---------------------------------------------------------------------------
# 동작 '열쇠 장면' (f60 프레임, 값). 그 사이는 자연스럽게 이어 줘요.
# ---------------------------------------------------------------------------
def _keys(stride: float, separation: float, arm_style: str = "over") -> dict[str, list]:
    plant_x = -0.15 + stride * HEIGHT   # 앞발 착지 위치 (뒷발은 x=-0.15)
    style = ARM_STYLES[arm_style]
    drop, extra = style["arm_drop"], style["lean"]
    return {
        # 골반 중심 위치. 다리가 안 닿으면 _pose_at 에서 자동으로 낮춰요.
        "pelvis": [(0, (0, 0.95, 0)), (15, (0, 0.95, 0)), (40, (-0.04, 0.96, 0)), (50, (0.15, 0.90, 0)),
                   (62, (0.55, 0.80, 0)), (73, (0.74, 0.82, 0)), (90, (0.90, 0.80, 0)), (110, (0.95, 0.80, 0))],
        # 골반이 돌아간 각도(°). 0 = 카메라를 봄, 90 = 포수를 봄
        "pelvis_yaw": [(0, 0), (15, 0), (40, -20), (55, 0), (62, 30), (67, 75), (73, 95), (90, 110), (110, 115)],
        # 몸통(어깨)이 돌아간 각도. 착지 순간 골반과의 차이가 '상·하체 분리'
        "trunk_yaw": [(0, 0), (15, 0), (40, -25), (55, -15), (62, 30 - separation), (66, 25), (70, 60),
                      (73, 90), (85, 125), (110, 125)],
        # 몸통이 포수 쪽으로 숙여진 각도
        "lean": [(0, 0), (40, -5), (62, extra / 2), (70, 10 + extra), (73, 25 + extra), (85, 45 + extra),
                 (110, 40 + extra)],
        # 팔을 내리는 각도: 팔을 뒤로 빼기 시작할 때부터 내려서, 릴리스 뒤 팔로스루에서 다시 풀어요.
        "arm_drop": [(0, 0), (42, 0), (52, drop), (78, drop), (92, 0), (110, 0)],
        # 앞발목 (우투 → 왼발): 들었다가 앞으로 내딛어요
        "lead_ankle": [(0, (0.15, ANKLE_H, 0)), (15, (0.15, ANKLE_H, 0)), (25, (0.10, 0.25, 0.05)),
                       (40, (0.0, 0.45, 0.10)), (50, (0.45, 0.35, 0.05)), (57, (plant_x - 0.12, 0.15, 0.03)),
                       (62, (plant_x, ANKLE_H, 0.02)), (110, (plant_x, ANKLE_H, 0.02))],
        # 뒷발목: 착지 뒤 끌려 나와요
        "back_ankle": [(0, (-0.15, ANKLE_H, 0)), (62, (-0.15, ANKLE_H, 0)), (70, (-0.10, 0.10, 0)),
                       (80, (0.10, 0.16, -0.02)), (95, (0.35, 0.18, 0)), (110, (0.40, 0.12, 0))],
        # 손목 위치 — 몸통 기준 (오른쪽, 위, 앞) m. 어깨 중심에서 잰 값
        "throw_wrist": [(0, (0.02, -0.30, 0.25)), (15, (0.02, -0.30, 0.25)), (30, (0.02, -0.20, 0.25)),
                        (40, (0.02, -0.22, 0.25)), (46, (0.30, -0.55, 0.05)), (54, (0.55, -0.20, -0.25)),
                        (62, (0.50, 0.20, -0.20)), (67, (0.45, 0.35, -0.20)), (70, (0.40, 0.35, -0.30)),
                        (73, (0.25, 0.30, 0.45)), (78, (0.0, -0.20, 0.50)), (88, (-0.35, -0.55, 0.25)),
                        (110, (-0.35, -0.65, 0.15))],
        "glove_wrist": [(0, (-0.02, -0.30, 0.25)), (15, (-0.02, -0.30, 0.25)), (30, (-0.02, -0.20, 0.25)),
                        (40, (-0.02, -0.22, 0.25)), (48, (-0.40, -0.20, 0.25)), (56, (-0.65, 0.05, 0.15)),
                        (64, (-0.55, 0.0, 0.30)), (73, (-0.25, -0.15, 0.30)), (85, (-0.20, -0.30, 0.25)),
                        (110, (-0.22, -0.32, 0.22))],
        # 팔꿈치·무릎이 굽는 방향 힌트
        "throw_elbow_hint": [(0, (0.6, -0.6, 0)), (46, (0.5, -0.8, -0.2)), (56, (0.8, -0.2, -0.3)),
                             (62, (1, 0, -0.2)), (73, (1, 0, 0)), (85, (0.5, -0.3, 0.5)), (110, (0.3, -0.5, 0.5))],
        "glove_elbow_hint": [(0, (-0.6, -0.6, 0)), (56, (-0.3, -0.8, 0)), (73, (-0.6, -0.6, -0.2)),
                             (110, (-0.6, -0.6, 0))],
        "lead_knee_hint": [(0, (0.2, 0, 1)), (30, (0.1, 0.3, 1)), (40, (0, 0.5, 1)), (55, (0.8, 0, 0.6)),
                           (62, (1, 0, 0.3)), (110, (1, 0, 0.3))],
        "back_knee_hint": [(0, (-0.2, 0, 1)), (55, (0.3, 0, 1)), (70, (0.8, -0.2, 0.6)), (110, (1, -0.2, 0.3))],
        # 발끝 방향
        "lead_foot": [(0, (0.2, 0, 1)), (40, (0.2, 0, 1)), (58, (1, 0, 0.5)), (110, (1, 0, 0.5))],
        "back_foot": [(0, (0, 0, 1)), (62, (0.1, 0, 1)), (80, (0.8, 0, 0.6)), (110, (1, 0, 0.3))],
    }


def _tracks(keys: dict, step: float = 0.25, sigma: float = 1.5) -> tuple[np.ndarray, dict]:
    """열쇠 장면 사이를 직선으로 잇고, 가우시안으로 부드럽게 다듬어요.

    0.25프레임 간격의 촘촘한 시간축에 미리 계산해 두고, 나중에 원하는 시각에서 뽑아 써요.
    """
    t = np.arange(0, N60 + step, step)
    half = int(4 * sigma / step)
    kernel = np.exp(-0.5 * (np.arange(-half, half + 1) * step / sigma) ** 2)
    kernel /= kernel.sum()
    out = {}
    for name, ks in keys.items():
        frames = np.array([k[0] for k in ks], dtype=float)
        vals = np.array([np.atleast_1d(k[1]) for k in ks], dtype=float)
        cols = []
        for c in range(vals.shape[1]):
            lin = np.interp(t, frames, vals[:, c])
            padded = np.pad(lin, half, mode="edge")
            cols.append(np.convolve(padded, kernel, mode="valid"))
        out[name] = np.stack(cols, axis=1)
    return t, out


def _sample(t: np.ndarray, track: np.ndarray, f60: float) -> np.ndarray:
    return np.array([np.interp(f60, t, track[:, c]) for c in range(track.shape[1])])


# ---------------------------------------------------------------------------
# 3D 계산 도우미
# ---------------------------------------------------------------------------
def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def _yaw_dirs(deg: float) -> tuple[np.ndarray, np.ndarray]:
    """몸이 돌아간 각도 → (앞 방향, 오른쪽 방향)."""
    a = math.radians(deg)
    return np.array([math.sin(a), 0, math.cos(a)]), np.array([-math.cos(a), 0, math.sin(a)])


def two_bone_ik(root, target, l1, l2, hint):
    """2-관절 역기구학: 뿌리(어깨·골반)와 끝(손목·발목)을 정하면 가운데 관절(팔꿈치·무릎)을 구해요.

    코사인 법칙으로 첫 뼈가 꺾이는 각도를 구하고, hint 쪽으로 굽혀요.
    끝이 너무 멀면 팔다리를 쭉 편 만큼만 가요(돌려주는 끝 위치가 바뀌어요).
    """
    v = target - root
    d = float(np.clip(np.linalg.norm(v), 1e-6, (l1 + l2) * 0.999))
    axis = _unit(v)
    end = root + axis * d
    cos_a = np.clip((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)
    bend = _unit(hint - np.dot(hint, axis) * axis)
    mid = root + l1 * (cos_a * axis + math.sqrt(1 - cos_a * cos_a) * bend)
    return mid, end


@dataclass
class Body:
    """한 프레임의 3D 관절 위치 (이름 → (x, y, z))."""
    j: dict
    up: np.ndarray       # 몸통 위쪽 방향
    fwd: np.ndarray      # 몸통 앞쪽 방향
    right: np.ndarray    # 몸통 오른쪽 방향
    head_dir: np.ndarray # 얼굴이 보는 방향
    has_ball: bool
    glove: bool = True   # 투수는 왼손에 글러브, 타자는 맨손(배팅 장갑)
    bat: tuple | None = None   # 타자: (손잡이 끝, 배트 끝) 3D 좌표. 그림에만 쓰고 관절 좌표에는 안 들어가요


def _pose_at(t, tr, f60: float) -> Body:
    g = lambda name: _sample(t, tr[name], f60)  # noqa: E731
    pelvis = g("pelvis")
    fwd_p, right_p = _yaw_dirs(g("pelvis_yaw")[0])
    la, ba = g("lead_ankle"), g("back_ankle")
    reach = 0.95 * (THIGH + SHANK)

    # 다리가 발목에 닿도록 골반 높이를 필요한 만큼 낮춰요.
    for ankle, side in ((la, -1), (ba, +1)):   # 앞다리 = 왼쪽(-), 뒷다리 = 오른쪽(+)
        hip = pelvis + side * HIP_HALF * right_p
        dxz = math.hypot(hip[0] - ankle[0], hip[2] - ankle[2])
        if dxz < reach:
            pelvis[1] = min(pelvis[1], ankle[1] + math.sqrt(reach * reach - dxz * dxz))
    l_hip, r_hip = pelvis - HIP_HALF * right_p, pelvis + HIP_HALF * right_p

    # 몸통 방향: 포수 쪽(+x)으로 lean 만큼 숙이고, trunk_yaw 만큼 돌아가요.
    lean = math.radians(g("lean")[0])
    up = np.array([math.sin(lean), math.cos(lean), 0.0])
    f0, _ = _yaw_dirs(g("trunk_yaw")[0])
    fwd = _unit(f0 - np.dot(f0, up) * up)
    right = np.cross(fwd, up)
    sh_c = pelvis + TRUNK * up
    l_sh, r_sh = sh_c - SHOULDER_HALF * right, sh_c + SHOULDER_HALF * right

    def local(v):   # 몸통 기준 (오른쪽, 위, 앞) → 실제 좌표
        return sh_c + v[0] * right + v[1] * up + v[2] * fwd

    def local_dir(v):
        return v[0] * right + v[1] * up + v[2] * fwd

    # 투구폼별로 던지는 팔을 낮춰요: 어깨 기준 (오른쪽, 위) 성분을 앞-뒤 축 둘레로 돌려요.
    drop = math.radians(g("arm_drop")[0])
    c, s = math.cos(drop), math.sin(drop)

    def lower(v, about_shoulder=True):
        off = SHOULDER_HALF if about_shoulder else 0.0
        r, u = v[0] - off, v[1]
        return np.array([off + r * c + u * s, -r * s + u * c, v[2]])

    r_el, r_wr = two_bone_ik(r_sh, local(lower(g("throw_wrist"))), UPPER_ARM, FOREARM,
                             local_dir(lower(g("throw_elbow_hint"), about_shoulder=False)))
    l_el, l_wr = two_bone_ik(l_sh, local(g("glove_wrist")), UPPER_ARM, FOREARM, local_dir(g("glove_elbow_hint")))
    l_kn, l_an = two_bone_ik(l_hip, la, THIGH, SHANK, _unit(g("lead_knee_hint")))
    r_kn, r_an = two_bone_ik(r_hip, ba, THIGH, SHANK, _unit(g("back_knee_hint")))

    # 머리는 대부분 포수 쪽을 봐요 (몸이 돌아가도 시선은 목표에).
    fh = np.array([fwd[0], 0, fwd[2]])
    head_dir = _unit(0.75 * np.array([1.0, 0, 0]) + 0.25 * _unit(fh))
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
        j[f"{side}_hand"] = j[f"{side}_wr"] + 0.08 * _unit(j[f"{side}_wr"] - j[f"{side}_el"])
    return Body(j, up, fwd, right, head_dir, has_ball=f60 <= RELEASE_F60)


# ---------------------------------------------------------------------------
# MediaPipe 와 같은 33개 관절 번호로 바꾸기
# ---------------------------------------------------------------------------
def _landmarks_3d(b: Body) -> np.ndarray:
    j = b.j
    side = np.cross(b.head_dir, np.array([0, 1.0, 0]))   # 얼굴 기준 오른쪽
    up = np.array([0, 1.0, 0])
    h = j["head"]
    eye = h + 0.09 * b.head_dir + 0.03 * up
    p = np.zeros((N_LANDMARKS, 3))
    p[0] = h + 0.11 * b.head_dir                                   # 코
    p[1], p[2], p[3] = eye - 0.02 * side, eye - 0.035 * side, eye - 0.05 * side   # 왼눈
    p[4], p[5], p[6] = eye + 0.02 * side, eye + 0.035 * side, eye + 0.05 * side   # 오른눈
    p[7], p[8] = h - 0.10 * side, h + 0.10 * side                  # 귀
    mouth = h + 0.09 * b.head_dir - 0.05 * up
    p[9], p[10] = mouth - 0.025 * side, mouth + 0.025 * side
    p[11], p[12] = j["l_sh"], j["r_sh"]
    p[13], p[14] = j["l_el"], j["r_el"]
    p[15], p[16] = j["l_wr"], j["r_wr"]
    p[17] = p[19] = p[21] = j["l_hand"]
    p[18] = p[20] = p[22] = j["r_hand"]
    p[23], p[24] = j["l_hip"], j["r_hip"]
    p[25], p[26] = j["l_kn"], j["r_kn"]
    p[27], p[28] = j["l_an"], j["r_an"]
    p[29], p[30] = j["l_heel"], j["r_heel"]
    p[31], p[32] = j["l_toe"], j["r_toe"]
    return p


# 좌투로 바꿀 때 맞바꿀 왼쪽·오른쪽 관절 번호
MIRROR_PAIRS = [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 18),
                (19, 20), (21, 22), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32)]


# ---------------------------------------------------------------------------
# 카메라
# ---------------------------------------------------------------------------
@dataclass
class Camera:
    width: int = 1280
    height: int = 720
    yaw_deg: float = 0.0   # 0 = 정확히 옆, 15 = 포수 쪽으로 15° 돌려 찍은 영상

    @property
    def scale(self) -> float:          # 1m 가 몇 px 인지 (키가 화면 높이의 70%)
        return 0.70 * self.height / HEIGHT

    @property
    def ground_v(self) -> float:
        return 0.92 * self.height

    def project(self, pts: np.ndarray) -> np.ndarray:
        """3D (n,3) → 화면 (n,3) = (가로 px, 세로 px, 깊이 px). 깊이는 작을수록 카메라에 가까워요."""
        a = math.radians(self.yaw_deg)
        x = pts[:, 0] * math.cos(a) + pts[:, 2] * math.sin(a)
        z = -pts[:, 0] * math.sin(a) + pts[:, 2] * math.cos(a)
        s = self.scale
        cx = self.width / 2 - 0.55 * s
        return np.stack([cx + s * x, self.ground_v - s * pts[:, 1], -s * z], axis=1)


# ---------------------------------------------------------------------------
# 그리기 (z-버퍼 + 공 이어 붙이기)
# ---------------------------------------------------------------------------
LIGHT = np.array([-0.45, -0.65, -0.6]) / np.linalg.norm([-0.45, -0.65, -0.6])  # 왼쪽 위 앞에서 오는 빛


def _draw_sphere(canvas, zbuf, cx, cy, cz, r, color):
    h, w = zbuf.shape
    x0, x1 = max(int(cx - r), 0), min(int(cx + r) + 2, w)
    y0, y1 = max(int(cy - r), 0), min(int(cy + r) + 2, h)
    if x0 >= x1 or y0 >= y1 or r <= 0.5:
        return
    xs = np.arange(x0, x1)[None, :] + 0.5 - cx
    ys = np.arange(y0, y1)[:, None] + 0.5 - cy
    d2 = xs * xs + ys * ys
    inside = d2 < r * r
    nz = np.sqrt(np.maximum(r * r - d2, 0))
    z = cz - nz                                  # 공의 앞쪽 표면 깊이
    zsub = zbuf[y0:y1, x0:x1]
    m = inside & (z < zsub)
    if not m.any():
        return
    lam = (xs * LIGHT[0] + ys * LIGHT[1] - nz * LIGHT[2]) / r   # 표면 방향 · 빛 방향
    shade = 0.38 + 0.62 * np.clip(lam, 0, 1)
    zsub[m] = z[m]
    csub = canvas[y0:y1, x0:x1]
    csub[m] = np.clip(shade[m, None] * np.asarray(color, dtype=np.float32), 0, 255).astype(np.uint8)


def _draw_capsule(canvas, zbuf, a, b, ra, rb, color):
    """화면 좌표 a→b 를 반지름 ra→rb 로 바뀌는 공들로 촘촘히 채워요."""
    length = math.hypot(b[0] - a[0], b[1] - a[1]) + abs(b[2] - a[2]) * 0.3
    n = max(2, int(math.ceil(length / max(0.3 * min(ra, rb), 0.8))) + 1)
    for t in np.linspace(0, 1, n):
        p = a + (b - a) * t
        _draw_sphere(canvas, zbuf, p[0], p[1], p[2], ra + (rb - ra) * t, color)


def _primitives(b: Body) -> list[tuple]:
    """몸을 (3D 시작점, 3D 끝점, 시작 반지름, 끝 반지름, 색) 목록으로 나눠요."""
    j = b.j
    up = b.up
    prims = []

    def cap(a, c, ra, rb, col):
        prims.append((a, c, ra, rb, col))

    def ball(p, r, col):
        prims.append((p, p, r, r, col))

    # 몸통: 골반~어깨 사이 넓은 판을 공으로 채워요 (아래쪽은 바지, 허리는 벨트, 위는 저지)
    for v in np.linspace(0, 1, 28):   # 줄 수가 적으면 몸통에 줄무늬가 생겨요
        left = j["l_hip"] + (j["l_sh"] - j["l_hip"]) * v
        right = j["r_hip"] + (j["r_sh"] - j["r_hip"]) * v
        r = 0.11 if v < 0.3 else 0.10 + 0.03 * (v - 0.3)
        col = PANTS if v < 0.15 else BELT if v < 0.25 else JERSEY
        cap(left, right, r, r, col)
    cap(j["l_hip"], j["r_hip"], 0.11, 0.11, PANTS)
    ball(j["l_sh"], 0.07, JERSEY)
    ball(j["r_sh"], 0.07, JERSEY)
    # 목·머리·모자
    h = j["head"]
    cap(j["neck"], h - 0.06 * up, 0.055, 0.05, SKIN)
    ball(h, 0.105, SKIN)
    ball(h + 0.045 * up - 0.01 * b.head_dir, 0.10, NAVY)                          # 모자
    for k in np.linspace(0.06, 0.15, 4):                                          # 모자 챙
        ball(h + 0.06 * up + k * b.head_dir, 0.03, NAVY)
    side = np.cross(b.head_dir, np.array([0, 1.0, 0]))
    eye = h + 0.085 * b.head_dir + 0.025 * up
    ball(eye - 0.035 * side, 0.014, EYE)
    ball(eye + 0.035 * side, 0.014, EYE)
    ball(h + 0.11 * b.head_dir - 0.01 * up, 0.02, SKIN)                           # 코
    ball(h - 0.10 * side, 0.025, SKIN)
    ball(h + 0.10 * side, 0.025, SKIN)                                            # 귀
    # 팔
    for s in ("l", "r"):
        cap(j[f"{s}_sh"], j[f"{s}_el"], 0.055, 0.045, JERSEY)
        cap(j[f"{s}_el"], j[f"{s}_wr"], 0.042, 0.032, NAVY)
    cap(j["r_wr"], j["r_hand"], 0.035, 0.035, SKIN)
    if b.has_ball:
        ball(j["r_hand"] + 0.02 * up, 0.037, BALL)
    if b.glove:
        ball((j["l_wr"] + j["l_hand"]) / 2, 0.07, GLOVE)
        cap(j["l_wr"], j["l_hand"] + 0.05 * _unit(j["l_hand"] - j["l_wr"]), 0.05, 0.06, GLOVE)
    else:
        cap(j["l_wr"], j["l_hand"], 0.035, 0.035, SKIN)
    if b.bat is not None:      # 손잡이는 가늘고 끝으로 갈수록 굵어지는 배트
        cap(b.bat[0], b.bat[1], 0.018, 0.034, BAT)
    # 다리
    for s in ("l", "r"):
        cap(j[f"{s}_hip"], j[f"{s}_kn"], 0.085, 0.06, PANTS)
        mid = (j[f"{s}_kn"] + j[f"{s}_an"]) / 2
        cap(j[f"{s}_kn"], mid, 0.058, 0.05, PANTS)
        cap(mid, j[f"{s}_an"], 0.05, 0.038, NAVY)
        cap(j[f"{s}_heel"], j[f"{s}_toe"], 0.042, 0.038, SHOES)
    return prims


def _background(cam: Camera, ss: int, seed: int = 0) -> np.ndarray:
    """하늘 · 외야 펜스 · 잔디 · 마운드 흙. 잔잔한 잡음을 넣어 실제 사진처럼 보이게 해요."""
    w, h = cam.width * ss, cam.height * ss
    gv = int(cam.ground_v * ss)
    bg = np.zeros((h, w, 3), np.float32)
    rows = np.arange(h)[:, None]
    horizon = int(gv - 0.55 * cam.scale * ss)
    sky = np.array([235, 205, 165], np.float32) + (rows / max(horizon, 1)) * np.array([10, 20, 35], np.float32)
    bg[:] = sky[:, None, :]                                                    # 위→아래 하늘색 변화
    bg[horizon - int(0.25 * cam.scale * ss):horizon] = (55, 85, 40)          # 외야 펜스
    bg[horizon:gv] = (70, 140, 80)                                             # 잔디
    bg[gv - int(8 * ss):] = (95, 135, 175)                                     # 마운드 흙
    rng = np.random.default_rng(seed)
    bg += rng.normal(0, 4, bg.shape).astype(np.float32)
    return np.clip(bg, 0, 255).astype(np.uint8)


def render_frame(b: Body, cam: Camera, bg: np.ndarray, ss: int = 2) -> np.ndarray:
    """한 프레임 그리기. ss 배로 크게 그린 뒤 줄여서 테두리를 매끄럽게 해요(안티에일리어싱)."""
    canvas = bg.copy()
    # 발밑 그림자
    feet = cam.project(np.array([b.j["l_an"], b.j["r_an"]]))[:, 0] * ss
    gv = int(cam.ground_v * ss)
    shadow = canvas.copy()
    cv2.ellipse(shadow, (int(feet.mean()), gv), (int(abs(feet[0] - feet[1]) / 2 + 60 * ss), int(10 * ss)),
                0, 0, 360, (40, 60, 80), -1)
    canvas = cv2.addWeighted(shadow, 0.45, canvas, 0.55, 0)

    zbuf = np.full(canvas.shape[:2], np.inf, np.float32)
    s = cam.scale * ss
    for a, c, ra, rb, col in _primitives(b):
        pa, pc = cam.project(np.array([a, c]))
        _draw_capsule(canvas, zbuf, pa * ss, pc * ss, ra * s, rb * s, col)
    return cv2.resize(canvas, (cam.width, cam.height), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------------------
# 전체: 동작 만들기 → (영상, 관절 좌표, 정답)
# ---------------------------------------------------------------------------
@dataclass
class PitchSpec:
    hand: str = "R"
    stride: float = 0.75        # 보폭 (키 대비)
    separation: float = 35.0    # 발 착지 때 골반과 어깨가 비틀린 각도(°)
    arm_style: str = "over"     # 투구폼: over 오버핸드, three_quarter 쓰리쿼터, side 사이드암, under 언더핸드
    fps: float = 60.0
    camera_yaw: float = 0.0     # 카메라를 포수 쪽으로 돌린 각도(°)
    width: int = 1280
    height: int = 720


def make_bodies(spec: PitchSpec) -> list[Body]:
    t, tr = _tracks(_keys(spec.stride, spec.separation, spec.arm_style))
    n = int(N60 * spec.fps / 60)
    return [_pose_at(t, tr, i * 60 / spec.fps) for i in range(n)]


def to_sequence(bodies: list[Body], spec: PitchSpec) -> PoseSequence:
    """3D 마네킹 관절 → MediaPipe 가 돌려주는 것과 같은 모양의 PoseSequence (잡음 없는 '정답' 좌표)."""
    cam = Camera(spec.width, spec.height, spec.camera_yaw)
    n = len(bodies)
    img = np.zeros((n, N_LANDMARKS, 2))
    world = np.zeros((n, N_LANDMARKS, 3))
    for f, b in enumerate(bodies):
        pr = cam.project(_landmarks_3d(b))
        img[f] = pr[:, :2]
        # MediaPipe world 좌표 흉내: 골반 중심이 원점, x 오른쪽, y 아래, z 카메라에서 멀어지는 쪽 (m)
        wpt = np.stack([pr[:, 0], pr[:, 1], pr[:, 2]], axis=1) / cam.scale
        world[f] = wpt - (wpt[23] + wpt[24]) / 2
    if spec.hand == "L":
        img[..., 0] = spec.width - 1 - img[..., 0]
        world[..., 0] *= -1
        for a, c in MIRROR_PAIRS:
            img[:, [a, c]] = img[:, [c, a]]
            world[:, [a, c]] = world[:, [c, a]]
    return PoseSequence(fps=spec.fps, width=spec.width, height=spec.height, img=img,
                        vis=np.full((n, N_LANDMARKS), 0.95), world=world)


def ground_truth(bodies: list[Body], spec: PitchSpec) -> dict:
    """만든 동작에서 '정답' 핵심 순간을 뽑아요 (analysis.py 의 정의와 같게).

    - 다리 들기: 앞무릎이 가장 높은 프레임 (3D)
    - 발 착지:   그 뒤 앞발목이 바닥 높이(+5mm)까지 내려온 첫 프레임
    - 팔 최대 젖힘: 착지~릴리스 사이 손목이 팔꿈치보다 가장 뒤(투구 반대쪽)에 있는 프레임 (화면 기준)
    - 릴리스:    공이 손을 떠난 시각에 가장 가까운 프레임
    """
    f60 = np.arange(len(bodies)) * 60 / spec.fps
    release = int(math.floor(RELEASE_F60 * spec.fps / 60 + 0.5))
    knee_y = np.array([b.j["l_kn"][1] for b in bodies])
    leg_lift = int(np.argmax(np.where(f60 < RELEASE_F60, knee_y, -np.inf)))
    ankle_y = np.array([b.j["l_an"][1] for b in bodies])
    foot_plant = next(f for f in range(leg_lift, release + 1) if ankle_y[f] <= ANKLE_H + 0.005)
    cam = Camera(spec.width, spec.height, spec.camera_yaw)
    behind = [cam.project(np.array([b.j["r_wr"], b.j["r_el"]])) for b in bodies[foot_plant:release + 1]]
    max_er = foot_plant + int(np.argmin([we[0, 0] - we[1, 0] for we in behind]))   # 손목 x - 팔꿈치 x
    return {"leg_lift": leg_lift, "foot_plant": foot_plant, "max_er": max_er, "release": release}


def true_arm_angle(spec: PitchSpec) -> float:
    """정답 '지면 기준 팔 각도': 공을 놓는 순간 던지는 어깨→손목 선을 포수 쪽에서 본 각도 (3D 좌표로 계산).
    0° 수평, 90° 머리 위, 음수는 어깨 아래. 좌투는 좌우만 바뀌어서 값이 같아요.
    30fps 영상은 '가장 가까운 프레임'이 공을 놓은 뒤일 수 있어서, 프레임이 아니라 정확한 시각으로 계산해요."""
    t, tr = _tracks(_keys(spec.stride, spec.separation, spec.arm_style))
    j = _pose_at(t, tr, RELEASE_F60).j
    v = j["r_wr"] - j["r_sh"]
    return math.degrees(math.atan2(v[1], abs(v[2])))   # 위쪽 성분 ÷ 옆(카메라 쪽) 성분


def write_video(bodies: list[Body], spec: PitchSpec, path, ss: int = 2) -> None:
    cam = Camera(spec.width, spec.height, spec.camera_yaw)
    bg = _background(cam, ss)
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*("VP80" if str(path).endswith(".webm") else "mp4v")),
                          spec.fps, (spec.width, spec.height))
    for b in bodies:
        frame = render_frame(b, cam, bg, ss)
        out.write(cv2.flip(frame, 1) if spec.hand == "L" else frame)
    out.release()
