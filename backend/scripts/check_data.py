"""데이터 점검·백업 도구.

실행 (backend 폴더에서)
  python scripts/check_data.py                  ← 점검만 (아무것도 안 바꿔요)
  python scripts/check_data.py --backup         ← backend/backups/날짜_시각/ 에 DB·영상·사진 복사
  python scripts/check_data.py --remove-orphans ← 어떤 기록도 안 쓰는 영상·사진 파일 지우기

점검하는 것
- 파일이 없어진 기록: 기록은 있는데 영상·사진 파일이 없어요 (결과·비교 화면에 사진이 안 나와요).
  → 같은 영상을 다시 올리거나, 데모 기록이면 python scripts/seed_demo.py --redraw
- 주인 없는 파일: 어떤 기록도 쓰지 않는 영상·사진이에요. --remove-orphans 로 지울 수 있어요.

백업은 서버가 켜져 있어도 돼요. 복원하려면 서버를 끄고, 백업 폴더의 pitch_note.db·videos·frames 를
backend/data 안에 그대로 덮어 넣으면 돼요.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlmodel import Session  # noqa: E402

from app.config import BASE_DIR  # noqa: E402
from app.datacheck import backup, check_data, remove_orphans  # noqa: E402
from app.db import engine, init_db  # noqa: E402

BACKUP_DIR = BASE_DIR / "backups"


def main() -> None:
    init_db()
    if "--backup" in sys.argv:
        dest = backup(BACKUP_DIR)
        print(f"백업했어요: {dest}")

    with Session(engine) as s:
        report = check_data(s)

    if report.missing:
        print(f"⚠ 파일이 없어진 기록 {len(report.missing)}개 (지표·피드백은 남아 있어요)")
        for a_id, names in report.missing.items():
            print(f"  기록 {a_id}: {', '.join(names)}")
    orphans = report.orphan_videos + report.orphan_frames
    if orphans:
        size_mb = sum(p.stat().st_size for p in orphans) / 1024 / 1024
        print(f"주인 없는 파일 {len(orphans)}개 ({size_mb:.1f}MB): 영상 {len(report.orphan_videos)}, "
              f"사진 {len(report.orphan_frames)}")
        if "--remove-orphans" in sys.argv:
            print(f"  → {remove_orphans(report)}개 지웠어요.")
        else:
            print("  → 지우려면 --remove-orphans 를 붙여 다시 실행하세요.")
    if report.ok:
        print("문제 없어요. 모든 기록의 영상·사진 파일이 제자리에 있어요.")


if __name__ == "__main__":
    main()
