"""관절 좌표 → 핵심 순간 4개 + 지표 4개.

측면에서 찍은 영상 한 개를 기준으로 계산해요. 전부 2D 영상에서 얻은 '추정치'라서
연구실 모션캡처만큼 정확하지는 않지만, 같은 조건으로 찍은 영상끼리 비교하는 데는 충분해요.

핵심 순간 (moments)
- leg_lift   다리 들기:      앞다리 무릎이 가장 높이 올라간 순간
- foot_plant 발 착지:        앞발이 땅에 닿고 멈춘 순간
- max_er     팔 최대 젖힘:   손목이 팔꿈치보다 가장 뒤에 있는 순간 (측면 영상 기준 근사)
- release    릴리스:         던지는 손목이 가장 빠르게 움직이는 순간

지표 (metrics)
- stride_pct       보폭(키 대비 %)         발 착지 순간 두 발목 사이 거리 ÷ 키
- hip_shoulder_sep 상·하체 분리 각도(°)    발 착지 순간 골반 선과 어깨 선이 비틀린 각도 (3D 추정)
- trunk_tilt       몸통 앞 기울기(°)       릴리스 순간 골반→어깨 선이 수직에서 앞으로 기운 각도
- arm_angle        팔 각도(지면 기준, °)    포수 쪽에서 봤을 때 릴리스 순간 어깨→공 선이 지면과 이루는 각도의 추정치
                                          (MLB Statcast 'arm angle' 과 같은 정의. 0° 수평, 90° 머리 위, 음수는 어깨 아래)
  ※ 예전 지표 arm_slot(옆에서 본 어깨→손목 각도)은 릴리스 프레임 하나에 크게 흔들려서 arm_angle 로 바꿨어요.
    예전 기록에는 arm_angle 이 없어서, 새 기록과 팔 각도를 비교하지 않아요.

투구폼 (arm_style) — 지면 기준 팔 각도로 나눠요
- over 오버핸드           45° 이상
- three_quarter 쓰리쿼터  20°~45°
- side 사이드암           0°~20°
- under 언더핸드          0° 미만
- 업로드할 때 직접 고르면 그 값을 쓰고, 자동 판별 결과(arm_style_auto)는 참고용으로 남겨요.

옆에서 찍은 영상으로는 '어깨에서 옆으로 뻗은 거리'(깊이)가 안 보여서 지면 기준 각도를 바로 잴 수 없어요.
그래서 ① 옆 영상에서 믿을 수 있는 값(팔 높이, arm_height)을 재고 ② 3D 마네킹으로 만든
환산표(ARM_ANGLE_TABLE)로 지면 기준 각도를 추정해요. 실제 영상으로 환산표를 다듬어야 해요.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .pose import PoseSequence
from .reliability import assess, out_of_frame

# MediaPipe 관절 번호
NOSE = 0
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28

MOMENT_KEYS = ["leg_lift", "foot_plant", "max_er", "release"]
METRIC_KEYS = ["stride_pct", "hip_shoulder_sep", "trunk_tilt", "arm_angle"]

# 투구폼 이름 (화면에도 같은 이름을 써요: frontend/src/format.js)
ARM_STYLES = {"over": "오버핸드", "three_quarter": "쓰리쿼터", "side": "사이드암", "under": "언더핸드"}
# 지면 기준 팔 각도(°) 기준선. 사용자가 정한 정의 + MLB Statcast 예시와 맞춰요
# (Statcast: 0° 수평 = 사이드암, 음수 = 잠수함 / 예: 55° 오버핸드, 27°·35° 낮은 쓰리쿼터, 12° 사이드암)
OVERHAND_MIN = 45.0
THREE_QUARTER_MIN = 20.0
SIDEARM_MIN = 0.0         # 이보다 낮으면 언더핸드
ARM_LENGTH_RATIO = 0.32   # 어깨~손목 길이 ≈ 키의 32%

# 환산표: 팔 높이(arm_height, 옆 영상에서 잰 값) → 지면 기준 팔 각도.
# 3D 마네킹(60fps, 정확히 옆)으로 팔을 5°씩 내려 가며 잰 값이에요. 마네킹은 정답 3D 좌표를
# 알아서 '진짜 지면 기준 각도'를 계산할 수 있어요. (tests/test_arm_styles.py 가 다시 재서 확인해요)
ARM_ANGLE_TABLE = [
    (-20.5, -52.8), (-18.6, -49.6), (-16.5, -46.2), (-14.3, -42.8), (-12.0, -39.3), (-9.6, -35.6),
    (-7.1, -31.8), (-4.5, -27.9), (-1.8, -23.7), (0.9, -19.3), (3.6, -14.6), (6.4, -9.6),
    (9.8, -5.8), (13.1, -1.8), (16.4, 2.3), (19.6, 6.5), (22.8, 11.0), (26.1, 15.6),
    (29.4, 20.6), (32.6, 26.0), (35.6, 31.7), (38.4, 38.1), (41.0, 45.0), (43.3, 52.8),
    (45.4, 61.4), (47.2, 70.9), (48.8, 81.3), (50.0, 87.6),
]


class AnalysisError(Exception):
    """사용자에게 보여 줄 수 있는 분석 실패 이유."""


@dataclass(frozen=True)
class Sides:
    """던지는 쪽 / 앞다리 쪽 관절 번호. 우투는 오른팔로 던지고 왼발을 내디뎌요."""
    throw_shoulder: int
    throw_elbow: int
    throw_wrist: int
    lead_knee: int
    lead_ankle: int
    back_ankle: int

    @staticmethod
    def for_hand(hand: str) -> "Sides":
        if hand == "L":
            return Sides(L_SHOULDER, L_ELBOW, L_WRIST, R_KNEE, R_ANKLE, L_ANKLE)
        return Sides(R_SHOULDER, R_ELBOW, R_WRIST, L_KNEE, L_ANKLE, R_ANKLE)


# ---------------------------------------------------------------------------
# 전처리: 빈 프레임 채우기 + 흔들림 줄이기
# ---------------------------------------------------------------------------
def fill_gaps(arr: np.ndarray) -> np.ndarray:
    """NaN(못 찾은 프레임)을 앞뒤 값으로 선형 보간해요."""
    out = arr.reshape(arr.shape[0], -1).copy()
    t = np.arange(out.shape[0])
    for c in range(out.shape[1]):
        col = out[:, c]
        ok = ~np.isnan(col)
        if ok.sum() == 0:
            continue
        out[:, c] = np.interp(t, t[ok], col[ok])
    return out.reshape(arr.shape)


def smooth(arr: np.ndarray, window: int = 3) -> np.ndarray:
    """이동 평균으로 좌표 떨림을 줄여요."""
    if window <= 1 or arr.shape[0] < window:
        return arr.copy()
    flat = arr.reshape(arr.shape[0], -1)
    pad = window // 2
    padded = np.pad(flat, ((pad, pad), (0, 0)), mode="edge")
    kernel = np.ones(window) / window
    out = np.stack(
        [np.convolve(padded[:, c], kernel, mode="valid") for c in range(flat.shape[1])],
        axis=1,
    )
    return out.reshape(arr.shape)


def speed(track: np.ndarray, fps: float) -> np.ndarray:
    """(프레임 수, 2) 좌표 → 프레임별 속력 (px/초)."""
    return np.linalg.norm(np.gradient(track, axis=0), axis=1) * fps


# ---------------------------------------------------------------------------
# 전처리: 왼쪽·오른쪽 뒤바뀜 바로잡기
# ---------------------------------------------------------------------------
# 옆에서 찍으면 MediaPipe 가 몇 프레임 동안 왼팔·오른팔(또는 왼다리·오른다리)을
# 서로 바꿔 부르는 일이 잦아요. 그러면 손목이 한 프레임 만에 반대편으로 '순간이동'해서
# 가짜 손목 속도 정점이 생기고, 릴리스·발 착지가 엉뚱한 곳에서 잡혀요.
# 그래서 부위마다 "이 프레임은 좌우를 바꿔야 하나?"를 정해서 되돌려 놓아요.
# 어깨·골반은 옆에서 보면 두 점이 거의 겹쳐서 그것만으로는 좌우를 가릴 수 없어요.
# 그래서 이어진 팔·다리와 한 묶음으로 정해요. (팔다리는 멀리 벌어져서 구분이 쉬워요)
SWAP_GROUPS = {
    "팔": [(L_SHOULDER, R_SHOULDER), (L_ELBOW, R_ELBOW), (L_WRIST, R_WRIST),
          (17, 18), (19, 20), (21, 22)],                                   # 17~22: 손가락
    "다리": [(L_HIP, R_HIP), (L_KNEE, R_KNEE), (L_ANKLE, R_ANKLE),
           (29, 30), (31, 32)],                                            # 29~32: 발뒤꿈치·발끝
}


def _swap_path(img: np.ndarray, pairs: list[tuple[int, int]]) -> np.ndarray:
    """한 부위에 대해 프레임마다 좌우를 바꿀지(True) 말지(False) 정해요.

    원리: 사람 몸은 한 프레임(1/30~1/60초) 사이에 멀리 못 움직여요. 그래서
    '이전 프레임 → 지금 프레임'으로 관절이 움직인 거리의 합이 가장 작아지도록
    바꿈/안 바꿈을 고르면 돼요. 프레임마다 따로 고르면 실수가 이어지니까,
    영상 전체를 한 번에 보고 가장 짧은 길을 고르는 방법(비터비 알고리즘)을 써요.
    """
    n = img.shape[0]
    a = img[:, [p[0] for p in pairs]]   # (프레임, 관절 수, 2) 왼쪽 관절들
    b = img[:, [p[1] for p in pairs]]   # 오른쪽 관절들

    def dist(x, y):
        return float(np.nansum(np.linalg.norm(x - y, axis=-1)))

    # 이웃한 두 프레임이 '같은 상태'일 때와 '다른 상태'일 때 움직인 거리
    same = np.array([dist(a[i - 1], a[i]) + dist(b[i - 1], b[i]) for i in range(1, n)])
    cross = np.array([dist(a[i - 1], b[i]) + dist(b[i - 1], a[i]) for i in range(1, n)])

    # cost[s] = 지금 프레임이 상태 s 일 때까지의 가장 짧은 거리 합
    # 맨 처음엔 '안 바꿈'을 아주 조금 더 좋아하게 해서, 비슷하면 MediaPipe 를 믿어요.
    eps = 1e-3
    cost = np.array([0.0, eps])
    back = np.zeros((n, 2), dtype=int)
    for i in range(1, n):
        new = np.empty(2)
        for t in (0, 1):
            from_same = cost[t] + same[i - 1]          # 이전 프레임도 상태 t
            from_other = cost[1 - t] + cross[i - 1]    # 이전 프레임은 반대 상태
            back[i, t] = t if from_same <= from_other else 1 - t
            new[t] = min(from_same, from_other) + (eps if t == 1 else 0.0)
        cost = new

    # 끝에서부터 거꾸로 따라가며 프레임별 상태를 읽어요.
    path = np.zeros(n, dtype=bool)
    state = int(np.argmin(cost))
    for i in range(n - 1, -1, -1):
        path[i] = bool(state)
        state = back[i, state]

    # 영상 전체를 통째로 바꾸는 쪽이 되면(= MediaPipe 와 대부분 반대) 원래대로 뒤집어요.
    # 좌우를 '이어지게' 맞추는 게 목적이고, 어느 쪽이 왼쪽인지는 MediaPipe 다수결을 따라요.
    if path.mean() > 0.5:
        path = ~path
    return path


def find_swap_frames(img: np.ndarray) -> dict[str, np.ndarray]:
    """부위별로 좌우를 바꿔야 하는 프레임 표시(True/False 배열)를 돌려줘요."""
    return {name: _swap_path(img, pairs) for name, pairs in SWAP_GROUPS.items()}


def apply_swaps(arr: np.ndarray, swaps: dict[str, np.ndarray]) -> np.ndarray:
    """find_swap_frames 결과대로 왼쪽·오른쪽 관절 값을 맞바꾼 복사본을 만들어요.
    이미지 좌표·3D 좌표·보이는 정도(vis) 어디에나 똑같이 쓸 수 있어요."""
    out = arr.copy()
    for name, frames in swaps.items():
        if not frames.any():
            continue
        for l, r in SWAP_GROUPS[name]:
            out[frames, l], out[frames, r] = arr[frames, r], arr[frames, l]
    return out


# ---------------------------------------------------------------------------
# 키, 던지는 방향
# ---------------------------------------------------------------------------
def estimate_body_height(img: np.ndarray, until: int) -> float:
    """준비 자세(다리 들기 전)에서 코~발목 길이로 키를 px 단위로 추정해요."""
    end = max(until, 5)
    nose_y = img[:end, NOSE, 1]
    foot_y = np.maximum(img[:end, L_ANKLE, 1], img[:end, R_ANKLE, 1])
    h = np.nanmedian(foot_y - nose_y) * 1.08  # 코에서 정수리까지 약 8%
    if not np.isfinite(h) or h <= 0:
        raise AnalysisError("몸 전체를 찾지 못했어요. 머리부터 발끝까지 화면에 나오게 찍어 주세요.")
    return float(h)


# ---------------------------------------------------------------------------
# 핵심 순간 찾기
# ---------------------------------------------------------------------------
def find_moments(img: np.ndarray, sides: Sides, fps: float) -> tuple[dict, int, float, list[str]]:
    """핵심 순간 4개의 프레임 번호, 던지는 방향(+1 오른쪽, -1 왼쪽), 키(px), 주의사항을 돌려줘요."""
    n = img.shape[0]
    warnings: list[str] = []

    # 1) 릴리스: 던지는 손목이 가장 빠른 순간
    wrist_speed = speed(img[:, sides.throw_wrist], fps)
    release = int(np.argmax(wrist_speed))
    if release < 3:
        raise AnalysisError("투구 동작을 찾지 못했어요. 준비 자세부터 공을 던진 뒤까지 찍어 주세요.")

    # 2) 다리 들기: 릴리스 전, 앞무릎이 가장 높은(y가 가장 작은) 순간
    leg_lift = int(np.argmin(img[:release, sides.lead_knee, 1]))

    body_h = estimate_body_height(img, leg_lift)

    # 3) 발 착지: 다리 들기 이후 앞발목이 바닥 높이에 내려와 거의 멈춘 첫 순간
    ankle = img[:, sides.lead_ankle]
    ankle_speed = speed(ankle, fps)
    segment = range(leg_lift, release + 1)
    ground_y = max(ankle[f, 1] for f in segment)
    foot_plant = None
    for f in segment:
        near_ground = ankle[f, 1] >= ground_y - 0.03 * body_h
        stopped = ankle_speed[f] < 0.6 * body_h  # 초당 키의 60% 미만
        if near_ground and stopped:
            foot_plant = f
            break
    if foot_plant is None:
        foot_plant = int(leg_lift + np.argmax(ankle[leg_lift : release + 1, 1]))
        warnings.append("발 착지 순간이 또렷하지 않아 가장 가까운 장면으로 골랐어요.")

    # 던지는 방향: 다리 들기 → 발 착지 사이 앞발이 움직인 방향
    dx = ankle[foot_plant, 0] - ankle[leg_lift, 0]
    if abs(dx) < 0.05 * body_h:
        dx = img[release, sides.throw_wrist, 0] - img[foot_plant, sides.throw_wrist, 0]
    direction = 1 if dx >= 0 else -1

    # 릴리스 다듬기: 손목 속도 정점은 공을 놓기 직전이에요. 정점 뒤 짧은 구간에서
    # 손목이 어깨보다 앞으로 나온 첫 순간을 릴리스로 잡아요.
    window_end = min(n - 1, release + max(2, int(0.08 * fps)))
    for f in range(release, window_end + 1):
        ahead = direction * (img[f, sides.throw_wrist, 0] - img[f, sides.throw_shoulder, 0])
        if ahead >= 0.1 * body_h:
            release = f
            break

    # 4) 팔 최대 젖힘: 발 착지~릴리스 사이, 손목이 팔꿈치보다 가장 뒤에 있는 순간
    if foot_plant < release:
        rng = np.arange(foot_plant, release + 1)
        behind = direction * (img[rng, sides.throw_wrist, 0] - img[rng, sides.throw_elbow, 0])
        max_er = int(rng[np.argmin(behind)])
    else:
        max_er = release
        warnings.append("발 착지와 릴리스 간격이 너무 짧아요. 프레임 수가 많은(슬로모션) 영상이면 더 정확해요.")

    if (release - leg_lift) < 0.15 * fps:
        warnings.append("동작이 아주 짧게 잡혔어요. 투구 한 번이 다 나오는 영상인지 확인해 주세요.")

    moments = {
        "leg_lift": leg_lift,
        "foot_plant": int(foot_plant),
        "max_er": max_er,
        "release": release,
    }
    return moments, direction, body_h, warnings


# ---------------------------------------------------------------------------
# 지표 계산
# ---------------------------------------------------------------------------
def _round(x: float | None) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return round(float(x), 1)


def hip_shoulder_separation(world_frame: np.ndarray) -> float | None:
    """위에서 내려다봤을 때(x-z 평면) 골반 선과 어깨 선 사이 각도."""
    s = world_frame[R_SHOULDER] - world_frame[L_SHOULDER]
    h = world_frame[R_HIP] - world_frame[L_HIP]
    if np.isnan(s).any() or np.isnan(h).any():
        return None
    ang = math.degrees(math.atan2(s[2], s[0]) - math.atan2(h[2], h[0]))
    ang = (ang + 180) % 360 - 180   # -180~180 으로 맞추기
    ang = abs(ang)
    if ang > 90:                    # 선의 방향(좌→우)을 뒤집은 경우
        ang = 180 - ang
    return ang


def compute_metrics(
    img: np.ndarray, world: np.ndarray, sides: Sides, moments: dict, direction: int, body_h: float
) -> dict:
    fp, rel = moments["foot_plant"], moments["release"]

    stride = abs(img[fp, sides.lead_ankle, 0] - img[fp, sides.back_ankle, 0]) / body_h * 100

    sep = hip_shoulder_separation(world[fp])

    mid_hip = (img[rel, L_HIP] + img[rel, R_HIP]) / 2
    mid_sh = (img[rel, L_SHOULDER] + img[rel, R_SHOULDER]) / 2
    tilt = math.degrees(math.atan2(direction * (mid_sh[0] - mid_hip[0]), mid_hip[1] - mid_sh[1]))

    arm = estimate_arm_angle(arm_height(img, sides, moments, body_h))

    return {
        "stride_pct": _round(stride),
        "hip_shoulder_sep": _round(sep),
        "trunk_tilt": _round(tilt),
        "arm_angle": _round(arm),
    }


# ---------------------------------------------------------------------------
# 투구폼 (오버핸드 / 쓰리쿼터 / 사이드암 / 언더핸드)
# ---------------------------------------------------------------------------
def arm_height(img: np.ndarray, sides: Sides, moments: dict, body_h: float) -> float:
    """팔 최대 젖힘 → 릴리스 동안 손목이 던지는 어깨보다 가장 높이 올라간 정도(°).

    손목 높이 차이 ÷ 팔 길이 = sin(팔 높이 각도). 화면의 '세로' 좌표만 써요.
    옆에서 찍으면 사이드암은 팔을 카메라 쪽으로 뻗어서 앞뒤 거리는 믿기 어렵지만,
    높낮이는 그대로 보여요.
    평균 대신 '가장 높은 값'을 쓰는 이유: 30fps 영상은 릴리스가 한 프레임 늦게 잡히면
    손목이 뚝 떨어지는 장면이 평균에 섞여 최대 10° 낮게 나왔어요. 최고점은 2~3° 차이만 나요.
    """
    frames = np.arange(moments["max_er"], moments["release"] + 1)
    rise = img[frames, sides.throw_shoulder, 1] - img[frames, sides.throw_wrist, 1]   # 위로 갈수록 +
    ratio = np.clip(rise / (ARM_LENGTH_RATIO * body_h), -1, 1)
    return float(np.degrees(np.arcsin(ratio)).max())


def estimate_arm_angle(height: float) -> float:
    """팔 높이(arm_height) → 지면 기준 팔 각도 추정 (환산표 사이는 직선으로 이어요)."""
    xs = [x for x, _ in ARM_ANGLE_TABLE]
    ys = [y for _, y in ARM_ANGLE_TABLE]
    if height < xs[0]:      # 표보다 낮으면 끝부분 기울기 그대로 늘려요
        y = ys[0] + (height - xs[0]) * (ys[1] - ys[0]) / (xs[1] - xs[0])
    elif height > xs[-1]:
        y = ys[-1] + (height - xs[-1]) * (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
    else:
        y = float(np.interp(height, xs, ys))
    return float(np.clip(y, -90.0, 90.0))


def classify_arm_style(arm_angle: float) -> str:
    """지면 기준 팔 각도 → 투구폼."""
    if arm_angle >= OVERHAND_MIN:
        return "over"
    if arm_angle >= THREE_QUARTER_MIN:
        return "three_quarter"
    if arm_angle >= SIDEARM_MIN:
        return "side"
    return "under"


# ---------------------------------------------------------------------------
# 촬영 점검: 다음 영상을 더 잘 찍기 위한 구체적인 안내
# ---------------------------------------------------------------------------
MIN_GOOD_FPS = 50          # 이보다 적으면 릴리스·팔 각도 오차가 커져요 (마네킹 30fps 에서 확인)
MIN_BODY_RATIO = 0.35      # 키가 화면 높이의 35%보다 작으면 관절 인식이 흔들려요


def filming_warnings(seq: PoseSequence, img: np.ndarray, moments: dict, body_h: float,
                     fast_part: str = "릴리스 순간과 팔 각도") -> list[str]:
    """fast_part: 프레임이 적으면 부정확해지는 것 (투구: 릴리스·팔 각도, 타격: 컨택·손 속도)"""
    tips = []
    if seq.fps < MIN_GOOD_FPS:
        tips.append(f"초당 {seq.fps:.0f}프레임 영상이에요. 휴대폰 슬로모션(60프레임 이상)으로 찍으면 "
                    f"{fast_part}{'가' if fast_part.endswith('도') else '이'} 더 정확해져요.")
    if seq.height and body_h < MIN_BODY_RATIO * seq.height:
        tips.append("사람이 화면에서 작게 나왔어요. 머리부터 발끝까지 들어오는 선에서 조금 더 가까이 찍어 주세요.")
    if out_of_frame(img, list(moments.values()), KEY_JOINTS, seq.width, seq.height):
        tips.append("핵심 순간에 몸 일부(손·발 등)가 화면 밖으로 나갔어요. 앞으로 내딛는 발과 "
                    "손끝까지 들어오게 조금 뒤로 물러나 찍어 주세요.")
    return tips


def reliability_of(seq: PoseSequence, img: np.ndarray, moments: dict, body_h: float, detected_rate: float,
                   mean_vis: float, unclear_moments: int, swap_frames: int, depth_missing: bool) -> dict:
    """투구·타격 분석이 같이 쓰는 신뢰도 계산 (reliability.py)."""
    return assess(
        fps=seq.fps, detected_rate=detected_rate, key_visibility=mean_vis,
        body_ratio=(body_h / seq.height) if seq.height else None,
        clipped=out_of_frame(img, list(moments.values()), KEY_JOINTS, seq.width, seq.height),
        unclear_moments=unclear_moments, swap_ratio=swap_frames / max(seq.n_frames, 1),
        depth_missing=depth_missing,
    )


# ---------------------------------------------------------------------------
# 전체 실행
# ---------------------------------------------------------------------------
KEY_JOINTS = [NOSE, L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST,
              L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE]


def prepare(seq: PoseSequence) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """분석 전처리: 빈 프레임 채우기 → 좌우 뒤바뀜 바로잡기 → 흔들림 줄이기.
    정확도 그래프(accuracy.py)도 이 함수를 써서 분석과 똑같은 좌표를 보게 해요.

    좌우 뒤바뀜은 '부드럽게 하기' 전에 바로잡아야 해요. 먼저 부드럽게 하면
    뒤바뀐 프레임이 앞뒤와 섞여서 어느 쪽이 맞는지 알 수 없게 돼요.
    """
    img_raw = fill_gaps(seq.img)
    swaps = find_swap_frames(img_raw)
    img = smooth(apply_swaps(img_raw, swaps))
    world = smooth(apply_swaps(fill_gaps(seq.world), swaps))
    vis = apply_swaps(seq.vis, swaps)
    return img, world, vis, swaps


def analyze(seq: PoseSequence, hand: str, arm_style: str = "auto") -> dict:
    """arm_style: 업로드할 때 고른 투구폼. 'auto'(또는 모르는 값)면 영상에서 판별한 값을 써요."""
    n = seq.n_frames
    detected_rate = float(seq.detected.mean()) if n else 0.0
    if n < max(10, int(seq.fps * 0.7)):
        raise AnalysisError("영상이 너무 짧아요. 투구 한 번이 다 나오도록 1초 이상 찍어 주세요.")
    if detected_rate < 0.5:
        raise AnalysisError("영상에서 사람을 충분히 찾지 못했어요. 밝은 곳에서 전신이 나오게 찍어 주세요.")

    sides = Sides.for_hand(hand)
    img, world, vis, swaps = prepare(seq)

    moments, direction, body_h, warnings = find_moments(img, sides, seq.fps)
    unclear = len(warnings)           # 여기까지의 주의사항은 모두 '순간이 또렷하지 않음'이에요
    metrics = compute_metrics(img, world, sides, moments, direction, body_h)
    height = arm_height(img, sides, moments, body_h)
    auto_style = classify_arm_style(estimate_arm_angle(height))
    chosen = arm_style in ARM_STYLES
    warnings += filming_warnings(seq, img, moments, body_h)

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
            # 분석 신뢰도 (높음·보통·낮음 + 이유)
            "reliability": reliability_of(seq, img, moments, body_h, detected_rate, mean_vis, unclear,
                                          swap_frames, metrics["hip_shoulder_sep"] is None),
            # 투구폼: 직접 고른 값이 있으면 그 값, 없으면 자동 판별 결과
            "arm_style": arm_style if chosen else auto_style,
            "arm_style_source": "user" if chosen else "auto",
            "arm_style_auto": auto_style,          # 자동 판별 결과 (직접 골라도 참고용으로 남겨요)
            "arm_height": _round(height),          # 지면 기준 팔 각도를 추정한 근거 (옆에서 잰 팔 높이)
            # 좌우 뒤바뀜을 바로잡은 프레임 수 (화면에는 안 보이고, 정확도 점검용이에요)
            "swap_fixed_frames": swap_frames,
            "warnings": warnings,
        },
        # 키프레임 그림을 그릴 때 쓰는 좌표 (DB에는 저장하지 않아요)
        "_frames_landmarks": {k: img[f].tolist() for k, f in moments.items()},
    }
