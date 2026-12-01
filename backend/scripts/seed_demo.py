"""영상이 없어도 앱을 둘러볼 수 있게 데모 데이터를 만들어요.

만드는 것
- 계정 2개 (비밀번호는 둘 다 pitch1234)
    ace01   닉네임 '에이스'  선수
    coach01 닉네임 '김코치'  코치 (데모 팀의 팀장)
- 에이스의 투구 분석 기록 2개 (비포·애프터 차이가 보이게 보폭과 상·하체 분리를 다르게)
- 데모 팀 '투구노트 아카데미 (데모)' 초대 코드 DEMO24 + 게시글·댓글

3D 마네킹(app/mannequin.py)이 공을 던지는 영상을 만들고, 실제와 같은 분석 과정을 돌려요.
(관절 좌표는 마네킹을 만들 때 쓴 정확한 값을 넘겨서, 포즈 모델 파일 없이도 돌아가요.)

실행: backend 폴더에서  python scripts/seed_demo.py
지우기: backend/data 폴더를 통째로 지우면 처음 상태로 돌아가요.
"""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlmodel import Session, select  # noqa: E402

from app.config import VIDEO_DIR  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.mannequin import PitchSpec, make_bodies, to_sequence, write_video  # noqa: E402
from app.models import (Analysis, Comment, Group, Membership, Post, PostLike, User,  # noqa: E402
                        now_utc)
from app.security import hash_password  # noqa: E402
from app.worker import run_analysis  # noqa: E402

PASSWORD = "pitch1234"
DEMOS = [
    # (며칠 전, 보폭(키 대비), 상·하체 분리 각도, 메모)
    (19, 0.70, 28, "사회인 리그 경기"),
    (2, 0.77, 36, "불펜 투구"),
]


def make_user(s: Session, username: str, nickname: str) -> User:
    u = User(username=username, nickname=nickname, password_hash=hash_password(PASSWORD))
    s.add(u)
    s.commit()
    s.refresh(u)
    return u


def main() -> None:
    init_db()
    with Session(engine) as s:
        if s.exec(select(User).where(User.username == "ace01")).first():
            print("데모 데이터가 이미 있어요. 다시 만들려면 backend/data 폴더를 지우고 실행하세요.")
            return
        ace = make_user(s, "ace01", "에이스")
        coach = make_user(s, "coach01", "김코치")
        ace_id, coach_id = ace.id, coach.id

    # 에이스의 분석 기록 2개
    analysis_ids = []
    for days_ago, stride, separation, memo in DEMOS:
        spec = PitchSpec(hand="R", stride=stride, separation=separation)
        bodies = make_bodies(spec)
        seq = to_sequence(bodies, spec)
        with Session(engine) as s:
            a = Analysis(user_id=ace_id, hand="R", pitch_type="직구", memo=memo,
                         created_at=now_utc() - timedelta(days=days_ago))
            s.add(a)
            s.commit()
            s.refresh(a)
            a.video_file = f"demo_{a.id}.webm"
            s.add(a)
            s.commit()
            a_id = a.id
        print(f"데모 영상 {len(analysis_ids) + 1}/{len(DEMOS)} 그리는 중… (20초쯤 걸려요)")
        write_video(bodies, spec, VIDEO_DIR / f"demo_{a_id}.webm")
        run_analysis(a_id, extract_fn=lambda path, on_progress=None, seq=seq: seq)
        analysis_ids.append(a_id)

    # 데모 팀과 게시글
    with Session(engine) as s:
        g = Group(name="투구노트 아카데미 (데모)", kind="academy",
                  description="데모용 팀이에요. 매주 토요일 오전 불펜 피칭",
                  invite_code="DEMO24", owner_id=coach_id,
                  created_at=now_utc() - timedelta(days=30))
        s.add(g)
        s.commit()
        s.refresh(g)
        s.add(Membership(group_id=g.id, user_id=coach_id, role="owner"))
        s.add(Membership(group_id=g.id, user_id=ace_id, role="member"))

        notice = Post(group_id=g.id, author_id=coach_id, created_at=now_utc() - timedelta(days=3),
                      body="이번 주 토요일 9시 불펜 피칭 있어요.\n측면 촬영할 분은 휴대폰 삼각대 챙겨 오세요!")
        share = Post(group_id=g.id, author_id=ace_id, analysis_id=analysis_ids[1],
                     created_at=now_utc() - timedelta(hours=20),
                     body="보폭을 넓혀 봤는데 괜찮은지 봐 주세요! 공은 전보다 덜 날리는 느낌이에요.")
        s.add(notice)
        s.add(share)
        s.commit()
        s.refresh(share)

        s.add(Comment(post_id=share.id, author_id=coach_id, moment="foot_plant",
                      created_at=now_utc() - timedelta(hours=18),
                      body="앞발 착지가 지난번보다 안정적이에요. 이 느낌 그대로 유지해 봐요."))
        s.add(Comment(post_id=share.id, author_id=coach_id, moment="release",
                      created_at=now_utc() - timedelta(hours=18),
                      body="릴리스 때 머리 위치만 토요일에 한 번 더 같이 봐요."))
        s.add(Comment(post_id=share.id, author_id=ace_id,
                      created_at=now_utc() - timedelta(hours=16),
                      body="네 감사합니다! 토요일에 다시 찍어서 올릴게요."))
        s.add(PostLike(post_id=share.id, user_id=coach_id))
        s.commit()

    print("데모 데이터를 만들었어요.")
    print("  선수 계정: ace01 / pitch1234")
    print("  코치 계정: coach01 / pitch1234")
    print("  데모 팀 초대 코드: DEMO24")


if __name__ == "__main__":
    main()
