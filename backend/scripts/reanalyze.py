"""이미 올린 영상을 지금 분석 코드로 다시 분석해요.

분석 방식(지표 정의·투구폼 기준 등)이 바뀐 뒤, 예전 기록도 새 기준으로 보고 싶을 때 써요.
업로드할 때 고른 투구폼·구종·메모는 그대로 두고, 지표·핵심 순간·피드백·장면 사진만 새로 만들어요.

실행 (backend 폴더에서)
  python scripts/reanalyze.py 5 6     ← 기록 번호를 골라서
  python scripts/reanalyze.py --all   ← 원본 영상이 남아 있는 모든 기록

관절 인식(MediaPipe)을 다시 하니까 영상 하나에 수십 초 걸려요. 모델 파일이 필요해요
(python scripts/download_model.py). 데모 기록(demo_*.webm)은 seed_demo.py --redraw 를 쓰세요.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlmodel import Session, select  # noqa: E402

from app.config import FRAME_DIR, VIDEO_DIR  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.models import Analysis  # noqa: E402
from app.worker import run_analysis  # noqa: E402


def main() -> None:
    init_db()
    with Session(engine) as s:
        rows = s.exec(select(Analysis).order_by(Analysis.created_at)).all()
        if "--all" in sys.argv:
            ids = [a.id for a in rows]
        else:
            ids = [int(x) for x in sys.argv[1:] if x.isdigit()]
        targets = []
        for a in rows:
            if a.id not in ids:
                continue
            if not a.video_file or not (VIDEO_DIR / a.video_file).exists():
                print(f"기록 {a.id}: 원본 영상이 없어서 건너뛰어요.")
            elif a.video_file.startswith("demo_"):
                print(f"기록 {a.id}: 데모 영상이라 건너뛰어요 (python scripts/seed_demo.py --redraw).")
            else:
                targets.append(a.id)
    if not targets:
        print("다시 분석할 기록이 없어요. 예: python scripts/reanalyze.py 5 6  또는  --all")
        return

    for i, a_id in enumerate(targets, start=1):
        old_frames = list(FRAME_DIR.glob(f"a{a_id}_*.jpg"))
        print(f"[{i}/{len(targets)}] 기록 {a_id} 다시 분석 중…")
        run_analysis(a_id)
        with Session(engine) as s:
            a = s.get(Analysis, a_id)
            if a.status != "done":
                print(f"  실패: {a.error}")
                continue
            keep = {m.get("image") for m in (a.get("moments") or {}).values()}
            print(f"  완료: {a.get('metrics')}")
        for f in old_frames:              # 예전 장면 사진은 이름이 달라서 지워요
            if f.name not in keep:
                f.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
