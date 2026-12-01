"""영상 → 프레임별 관절 좌표 (MediaPipe Pose Landmarker).

MediaPipe는 사람 몸에서 33개 지점(코, 어깨, 팔꿈치, 손목, 골반, 무릎, 발목 …)을 찾아 줘요.
여기서는 프레임마다 그 좌표를 배열에 모아 PoseSequence 로 돌려줍니다.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np

from .config import MODEL_PATH

N_LANDMARKS = 33


@dataclass
class PoseSequence:
    fps: float
    width: int
    height: int
    img: np.ndarray    # (프레임 수, 33, 2) 화면 좌표(px). 못 찾은 프레임은 NaN
    vis: np.ndarray    # (프레임 수, 33) 관절이 보이는 정도 0~1
    world: np.ndarray  # (프레임 수, 33, 3) 몸 중심 기준 3D 좌표(m, 추정치)

    @property
    def n_frames(self) -> int:
        return self.img.shape[0]

    @property
    def detected(self) -> np.ndarray:
        """프레임마다 사람을 찾았는지 (True/False)."""
        return ~np.isnan(self.img[:, 0, 0])


class PoseError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 오류 메시지."""


def read_video_info(path: Path) -> tuple[float, int, int, int]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise PoseError("영상을 열 수 없어요. MP4나 MOV 파일인지 확인해 주세요.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return float(fps), n, w, h


def extract_pose(
    path: Path,
    on_progress: Optional[Callable[[float], None]] = None,
    model_path: Path = MODEL_PATH,
) -> PoseSequence:
    """영상 전체를 읽으며 프레임마다 관절 좌표를 뽑아요."""
    if not model_path.exists():
        raise PoseError(
            "포즈 모델 파일이 없어요. backend 폴더에서 "
            "`python scripts/download_model.py` 를 먼저 실행해 주세요."
        )

    # mediapipe 는 무거워서 실제로 쓸 때만 불러와요 (테스트 속도 때문).
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    from mediapipe.tasks.python.core.base_options import BaseOptions

    fps, total, width, height = read_video_info(path)
    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    img_rows, vis_rows, world_rows = [], [], []
    cap = cv2.VideoCapture(str(path))
    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            timestamp_ms = int(i * 1000 / fps)
            result = landmarker.detect_for_video(mp_image, timestamp_ms)

            if result.pose_landmarks:
                lms = result.pose_landmarks[0]
                img_rows.append([[p.x * width, p.y * height] for p in lms])
                vis_rows.append([p.visibility or 0.0 for p in lms])
                wl = result.pose_world_landmarks[0]
                world_rows.append([[p.x, p.y, p.z] for p in wl])
            else:
                img_rows.append(np.full((N_LANDMARKS, 2), np.nan))
                vis_rows.append(np.zeros(N_LANDMARKS))
                world_rows.append(np.full((N_LANDMARKS, 3), np.nan))

            i += 1
            if on_progress and total:
                on_progress(min(i / total, 1.0))
    cap.release()

    if not img_rows:
        raise PoseError("영상에서 프레임을 읽지 못했어요. 다른 파일로 시도해 주세요.")

    return PoseSequence(
        fps=fps,
        width=width,
        height=height,
        img=np.asarray(img_rows, dtype=float),
        vis=np.asarray(vis_rows, dtype=float),
        world=np.asarray(world_rows, dtype=float),
    )
