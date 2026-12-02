"""3D 마네킹 투구 영상 + 정답 파일(labels.json) 만들기.

만든 영상은 '정답'을 정확히 알기 때문에, 분석 정확도를 숫자로 잴 수 있어요.

실행 (backend 폴더에서)
  python scripts/make_test_videos.py               ← data/test_videos 에 8개 만들기 (2~3분)
  python scripts/check_accuracy.py data/test_videos ← 정확도 리포트

만드는 영상 (조건을 하나씩 바꿔서 어떤 상황에 약한지 볼 수 있게)
  r_side_60      우투, 정확히 옆, 60fps (기본)
  r_short_60     우투, 보폭 짧고 상·하체 분리 작게
  r_angle15_60   우투, 카메라를 포수 쪽으로 15° 돌려 찍음
  r_side_30      우투, 30fps (일반 동영상)
  l_side_60      좌투
  r_3quarter_60  우투 쓰리쿼터 (팔을 비스듬히 내려 던져요)
  r_sidearm_60   우투 사이드암 (팔을 어깨 높이로 휘둘러요)
  r_under_60     우투 언더핸드 (팔을 어깨 아래로 내려 던지고, 허리를 많이 숙여요)
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.analysis import Sides, compute_metrics  # noqa: E402
from app.config import DATA_DIR  # noqa: E402
from app.mannequin import (HEIGHT, Camera, PitchSpec, ground_truth, make_bodies,  # noqa: E402
                           to_sequence, true_arm_angle, write_video)

OUT = DATA_DIR / "test_videos"

VIDEOS = {
    "r_side_60.mp4": PitchSpec(),
    "r_short_60.mp4": PitchSpec(stride=0.68, separation=25),
    "r_angle15_60.mp4": PitchSpec(camera_yaw=15),
    "r_side_30.mp4": PitchSpec(fps=30),
    "l_side_60.mp4": PitchSpec(hand="L"),
    "r_3quarter_60.mp4": PitchSpec(arm_style="three_quarter"),
    "r_sidearm_60.mp4": PitchSpec(arm_style="side"),
    "r_under_60.mp4": PitchSpec(arm_style="under"),
}


def truth_metrics(bodies, spec: PitchSpec, moments: dict) -> dict:
    """정답 지표: 잡음 없는 관절 좌표 + 정답 순간 + 실제 키(1.80m)로 계산해요."""
    clean = to_sequence(bodies, spec)
    body_h = HEIGHT * Camera(spec.width, spec.height, spec.camera_yaw).scale
    direction = 1 if spec.hand == "R" else -1
    metrics = compute_metrics(clean.img, clean.world, Sides.for_hand(spec.hand), moments, direction, body_h)
    # 팔 각도(지면 기준)는 옆 영상으로는 '추정'이라, 정답은 3D 좌표로 직접 계산한 값을 써요.
    metrics["arm_angle"] = round(true_arm_angle(spec), 1)
    return metrics


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    labels = {}
    for name, spec in VIDEOS.items():
        t0 = time.monotonic()
        bodies = make_bodies(spec)
        moments = ground_truth(bodies, spec)
        write_video(bodies, spec, OUT / name)
        labels[name] = {"hand": spec.hand, "arm_style": spec.arm_style, **moments,
                        "metrics": truth_metrics(bodies, spec, moments)}
        print(f"{name}: {len(bodies)}프레임, 정답 {moments} ({time.monotonic() - t0:.0f}초)")
    (OUT / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {OUT.resolve()}\n다음: python scripts/check_accuracy.py {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}")


if __name__ == "__main__":
    main()
