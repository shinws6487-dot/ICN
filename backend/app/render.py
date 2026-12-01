"""핵심 순간 장면에 뼈대(관절 점 + 선)를 그려 JPG로 저장해요."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

# 그릴 뼈대 선 (MediaPipe 관절 번호 쌍)
BONES = [
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),   # 어깨, 팔
    (11, 23), (12, 24), (23, 24),                       # 몸통
    (23, 25), (25, 27), (24, 26), (26, 28),             # 다리
]
JOINTS = [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]

WHITE = (255, 255, 255)
BLUE = (255, 155, 91)    # OpenCV 는 BGR 순서예요 (#5B9BFF)
MAX_SIDE = 960           # 저장할 이미지의 긴 변 길이


def draw_skeleton(frame: np.ndarray, landmarks: list[list[float]]) -> np.ndarray:
    out = frame.copy()
    h, w = out.shape[:2]
    thick = max(2, int(min(h, w) / 160))
    pts = np.asarray(landmarks, dtype=float)
    for a, b in BONES:
        pa, pb = pts[a], pts[b]
        if np.isnan(pa).any() or np.isnan(pb).any():
            continue
        cv2.line(out, tuple(int(v) for v in pa), tuple(int(v) for v in pb), WHITE, thick, cv2.LINE_AA)
    for j in JOINTS:
        p = pts[j]
        if np.isnan(p).any():
            continue
        cv2.circle(out, tuple(int(v) for v in p), thick + 3, BLUE, -1, cv2.LINE_AA)
    return out


def _resize(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def read_frame(video_path: Path, index: int) -> np.ndarray | None:
    cap = cv2.VideoCapture(str(video_path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def save_keyframes(video_path: Path, moments: dict, landmarks: dict, out_dir: Path, prefix: str) -> dict:
    """핵심 순간마다 이미지를 저장하고 {순간 이름: 파일 이름} 을 돌려줘요."""
    files = {}
    for key, info in moments.items():
        frame = read_frame(video_path, info["frame"])
        if frame is None:
            continue
        img = _resize(draw_skeleton(frame, landmarks[key]))
        name = f"{prefix}_{key}.jpg"
        cv2.imwrite(str(out_dir / name), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        files[key] = name
    return files
