"""내 투구·타격 분석: 업로드 · 목록(검색) · 결과 · 비교 · 삭제 · CSV 내려받기. (로그인한 사람의 기록만)"""
import csv
import io
import uuid
from datetime import timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlmodel import Session, or_, select

from .. import worker
from ..access import require_own_analysis
from ..analysis import ARM_STYLES
from ..config import ALLOWED_EXTENSIONS, FRAME_DIR, MAX_UPLOAD_MB, VIDEO_DIR
from ..db import get_session
from ..feedback import FATIGUE, build_comparison, condition_of, metric_info, reliability_of
from ..models import Analysis, Post, User
from ..security import current_user
from ..serializers import analysis_detail, analysis_summary

router = APIRouter(prefix="/api", tags=["analyses"])

PITCH_TYPES = ["직구", "커브", "슬라이더", "체인지업", "기타"]


@router.post("/analyses", status_code=201)
async def create_analysis(
    background: BackgroundTasks,
    video: UploadFile = File(..., description="투구 영상(측면) 또는 타격 영상(타자 앞쪽 측면)"),
    kind: str = Form("pitch", description="pitch 투구 / bat 타격"),
    hand: str = Form("R"),
    pitch_type: str = Form("직구"),
    arm_style: str = Form("auto", description="투구폼: auto / over / three_quarter / side / under"),
    pitch_count: str = Form("", description="몇 번째 공인지 (선택, 1~300)"),
    fatigue: str = Form("", description="피로도 (선택): good / normal / tired"),
    pain: str = Form("0", description="통증이 있었으면 1"),
    memo: str = Form(""),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
):
    ext = Path(video.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "MP4, MOV 같은 영상 파일만 올릴 수 있어요.")
    if kind not in ("pitch", "bat"):
        raise HTTPException(400, "영상 종류는 pitch(투구) 또는 bat(타격)이에요.")
    if hand not in ("R", "L"):
        raise HTTPException(400, "손은 R(우투·우타) 또는 L(좌투·좌타)이에요.")
    if kind == "bat":
        # 타격에는 구종·투구폼·투구 수가 없어요
        pitch_type, arm_style, pitch_count = "", "auto", ""
    if kind == "pitch" and pitch_type not in PITCH_TYPES:
        raise HTTPException(400, f"구종은 {', '.join(PITCH_TYPES)} 중 하나예요.")
    if arm_style != "auto" and arm_style not in ARM_STYLES:
        raise HTTPException(400, f"투구폼은 자동, {', '.join(ARM_STYLES.values())} 중 하나예요.")
    count = None
    if pitch_count.strip():
        if not pitch_count.strip().isdigit() or not 1 <= int(pitch_count) <= 300:
            raise HTTPException(400, "투구 수는 1~300 사이 숫자로 적어 주세요.")
        count = int(pitch_count)
    if fatigue and fatigue not in FATIGUE:
        raise HTTPException(400, f"피로도는 {', '.join(FATIGUE.values())} 중 하나예요.")
    if len(memo) > 200:
        raise HTTPException(400, "메모는 200자 이내로 써 주세요.")

    # 파일 이름은 사용자가 보낸 이름 대신 무작위 이름으로 저장해요 (보안).
    stored = f"{uuid.uuid4().hex}{ext}"
    dest = VIDEO_DIR / stored
    limit = MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    with dest.open("wb") as f:
        while chunk := await video.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"영상은 {MAX_UPLOAD_MB}MB 이하만 올릴 수 있어요.")
            f.write(chunk)

    a = Analysis(user_id=user.id, video_file=stored, kind=kind, hand=hand, pitch_type=pitch_type,
                 chosen_arm_style=arm_style, pitch_count=count, fatigue=fatigue or None,
                 pain=pain == "1", memo=memo.strip())
    db.add(a)
    db.commit()
    db.refresh(a)

    background.add_task(worker.run_analysis, a.id)
    return analysis_detail(a, db)


def _my_analyses(user: User, status: Optional[str] = None, kind: Optional[str] = None,
                 q: Optional[str] = None):
    """내 기록을 고르는 SELECT 문 (수업 04강 WHERE·LIKE, 21강 검색 API).
    q 는 메모·구종에 들어 있는 글자로 찾아요. 예: q=커브 → 메모나 구종에 '커브'가 있는 기록"""
    if kind is not None and kind not in ("pitch", "bat"):
        raise HTTPException(400, "kind 는 pitch(투구) 또는 bat(타격)이에요.")
    stmt = (select(Analysis).where(Analysis.user_id == user.id)       # 내 기록만 (권한 규칙)
            .order_by(Analysis.created_at.desc(), Analysis.id.desc()))
    if status:
        stmt = stmt.where(Analysis.status == status)
    if kind:
        stmt = stmt.where(Analysis.kind == kind)
    words = (q or "").strip()[:50]
    if words:
        # contains = SQL 의 LIKE '%글자%'. autoescape 는 사용자가 넣은 % 나 _ 를 '글자 그대로' 찾게 해요.
        stmt = stmt.where(or_(Analysis.memo.contains(words, autoescape=True),
                              Analysis.pitch_type.contains(words, autoescape=True)))
    return stmt


@router.get("/analyses")
def list_analyses(status: Optional[str] = None, kind: Optional[str] = None, q: Optional[str] = None,
                  user: User = Depends(current_user), db: Session = Depends(get_session)):
    """내 기록 목록. 걸러 보기: status(done 등), kind(pitch·bat), q(메모·구종 검색어)"""
    return [analysis_summary(a) for a in db.exec(_my_analyses(user, status, kind, q)).all()]


KST = timezone(timedelta(hours=9))   # 한국 시간 (DB 에는 세계 표준시 UTC 로 저장돼 있어요)
HAND_LABEL = {"pitch": {"R": "우투", "L": "좌투"}, "bat": {"R": "우타", "L": "좌타"}}
RELIABILITY_LABEL = {"high": "높음", "medium": "보통", "low": "낮음"}


def records_csv(rows: list[Analysis], kind: str) -> str:
    """분석 기록 → CSV 글자 (엑셀·구글 시트·Pandas 로 열 수 있는 표). 수업 08강 '표 다루기'.

    한 줄 = 기록 하나, 칸 = 날짜·구종·지표 … 로 펼쳐요. 지표 칸 이름에는 단위를 붙여요 (예: 보폭(%)).
    """
    info = metric_info(kind)
    buf = io.StringIO()
    w = csv.writer(buf)
    head = ["기록번호", "날짜", "종류", "손"]
    if kind == "pitch":
        head += ["구종", "투구폼", "투구 수"]
    head += ["피로", "통증", "신뢰도"] + [f"{m['label']}({m['unit']})" for m in info.values()] + ["메모"]
    w.writerow(head)
    for a in rows:
        metrics = a.get("metrics") or {}
        quality = a.get("quality") or {}
        row = [a.id, a.created_at.replace(tzinfo=a.created_at.tzinfo or timezone.utc)
               .astimezone(KST).strftime("%Y-%m-%d %H:%M"),
               "투구" if kind == "pitch" else "타격", HAND_LABEL[kind].get(a.hand, a.hand)]
        if kind == "pitch":
            row += [a.pitch_type, ARM_STYLES.get(quality.get("arm_style"), ""), a.pitch_count or ""]
        row += [FATIGUE.get(a.fatigue, ""), "있음" if a.pain else "",
                RELIABILITY_LABEL.get(reliability_of(quality), "")]
        row += ["" if metrics.get(k) is None else metrics[k] for k in info]
        row.append(a.memo)
        w.writerow(row)
    return buf.getvalue()


# 주의: '/analyses/{analysis_id}' 보다 먼저 적어야 해요. 아니면 export.csv 를 기록 번호로 읽으려다 오류가 나요.
@router.get("/analyses/export.csv")
def export_csv(kind: str = "pitch", user: User = Depends(current_user), db: Session = Depends(get_session)):
    """내 분석 완료 기록을 CSV 파일로 내려받기 (투구·타격은 지표가 달라서 따로)."""
    rows = list(db.exec(_my_analyses(user, status="done", kind=kind)).all())
    rows.reverse()   # 표는 오래된 기록부터 (그래프 그리기 좋게)
    # 맨 앞의 BOM은 엑셀에게 'UTF-8 한글이에요'라고 알려 줘요. 없으면 엑셀에서 한글이 깨져요.
    body = "\ufeff" + records_csv(rows, kind)
    filename = f"baseball-note-{'pitch' if kind == 'pitch' else 'bat'}.csv"
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int, user: User = Depends(current_user),
                 db: Session = Depends(get_session)):
    return analysis_detail(require_own_analysis(db, analysis_id, user), db)


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: int, user: User = Depends(current_user),
                    db: Session = Depends(get_session)):
    a = require_own_analysis(db, analysis_id, user)
    if a.video_file:
        (VIDEO_DIR / a.video_file).unlink(missing_ok=True)
    for m in (a.get("moments") or {}).values():
        if m.get("image"):
            (FRAME_DIR / m["image"]).unlink(missing_ok=True)
    # 이 기록을 비교 기준으로 쓰던 기록, 공유한 게시글과의 연결을 끊어요.
    for other in db.exec(select(Analysis).where(Analysis.previous_id == a.id)).all():
        other.previous_id = None
        db.add(other)
    for post in db.exec(select(Post).where(Post.analysis_id == a.id)).all():
        post.analysis_id = None
        db.add(post)
    db.flush()   # 연결을 먼저 끊고 나서 기록을 지워요 (참조키 검사)
    db.delete(a)
    db.commit()


@router.get("/compare")
def compare(before: int, after: int, user: User = Depends(current_user),
            db: Session = Depends(get_session)):
    a_before = require_own_analysis(db, before, user)
    a_after = require_own_analysis(db, after, user)
    if a_before.status != "done" or a_after.status != "done":
        raise HTTPException(400, "분석이 끝난 기록끼리만 비교할 수 있어요.")
    if a_before.kind != a_after.kind:
        raise HTTPException(400, "투구 기록과 타격 기록은 서로 비교할 수 없어요. 같은 종류끼리 골라 주세요.")
    comparison = build_comparison(
        a_before.get("metrics"), a_after.get("metrics"),
        a_before.get("quality"), a_after.get("quality"),
        same_hand=a_before.hand == a_after.hand,
        before_condition=condition_of(a_before), after_condition=condition_of(a_after),
        kind=a_after.kind,
    )
    return {
        "before": analysis_detail(a_before, db),
        "after": analysis_detail(a_after, db),
        "comparison": comparison,
    }
