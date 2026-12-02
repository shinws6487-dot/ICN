"""DB 기록과 영상·사진 파일이 서로 맞는지 점검하고, 데이터를 백업해요.

왜 필요할까요?
- 서버가 켜진 채로 backend/data 를 지우면 DB(기록)는 남고 영상·사진만 지워질 수 있어요.
  그러면 결과·비교 화면에 사진이 안 나와요.
- 반대로 기록을 지웠는데 파일이 남아 있으면 자리만 차지해요.

scripts/check_data.py 가 이 파일의 함수들을 써요.
"""
from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, select

from .config import DB_PATH, FRAME_DIR, VIDEO_DIR
from .models import Analysis


@dataclass
class DataReport:
    missing: dict[int, list[str]] = field(default_factory=dict)   # 기록 id → 없어진 파일 이름들
    orphan_videos: list[Path] = field(default_factory=list)       # 어떤 기록도 안 쓰는 영상
    orphan_frames: list[Path] = field(default_factory=list)       # 어떤 기록도 안 쓰는 사진

    @property
    def ok(self) -> bool:
        return not (self.missing or self.orphan_videos or self.orphan_frames)


def check_data(db: Session, video_dir: Path = VIDEO_DIR, frame_dir: Path = FRAME_DIR) -> DataReport:
    report = DataReport()
    used_videos: set[str] = set()
    used_frames: set[str] = set()
    for a in db.exec(select(Analysis)).all():
        names = []
        if a.video_file:
            used_videos.add(a.video_file)
            names.append(("video", a.video_file))
        for m in (a.get("moments") or {}).values():
            if m.get("image"):
                used_frames.add(m["image"])
                names.append(("frame", m["image"]))
        gone = [n for kind, n in names
                if not ((video_dir if kind == "video" else frame_dir) / n).exists()]
        # 분석 중(queued·processing)인 기록은 아직 사진이 없을 수 있어서 '완료'만 봐요.
        if gone and a.status == "done":
            report.missing[a.id] = gone
    report.orphan_videos = sorted(p for p in video_dir.glob("*") if p.is_file() and p.name not in used_videos)
    report.orphan_frames = sorted(p for p in frame_dir.glob("*") if p.is_file() and p.name not in used_frames)
    return report


def remove_orphans(report: DataReport) -> int:
    """어떤 기록도 쓰지 않는 파일만 지워요. 지운 개수를 돌려줘요."""
    count = 0
    for p in report.orphan_videos + report.orphan_frames:
        p.unlink(missing_ok=True)
        count += 1
    return count


def backup(dest_root: Path, db_path: Path = DB_PATH, video_dir: Path = VIDEO_DIR,
           frame_dir: Path = FRAME_DIR) -> Path:
    """backups/날짜_시각/ 폴더에 DB·영상·사진을 복사해요.

    DB 는 파일 복사 대신 SQLite 의 백업 기능을 써요. 서버가 켜져서 DB 를 쓰는 중이어도
    깨지지 않은 복사본을 만들 수 있어요.
    """
    dest = dest_root / datetime.now().strftime("%Y%m%d_%H%M%S")
    dest.mkdir(parents=True, exist_ok=False)
    if db_path.exists():
        src = sqlite3.connect(db_path)
        out = sqlite3.connect(dest / db_path.name)
        with out:
            src.backup(out)
        src.close()
        out.close()
    for folder in (video_dir, frame_dir):
        if folder.exists():
            shutil.copytree(folder, dest / folder.name)
    return dest
