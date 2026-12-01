# 투구 노트 (Pitch Note) — Claude Code 작업 안내

## 소통 방식
- 모든 답변은 **한국어**로 해 주세요.
- 나는 개발자를 목표로 공부 중인 **완전 초보**예요. 코드를 바꾸면 무엇을, 왜 바꿨는지 쉬운 말로 짧게 설명해 주세요.
- 코드 주석도 한국어로, 초보자가 읽고 이해할 수 있게 써 주세요 (지금 코드의 주석 스타일 유지).
- 오류가 나면 원인 → 해결 방법 → 다시 안 나게 하려면, 순서로 알려 주세요.

## 프로젝트 한 줄 요약
아마추어·사회인 야구 투수가 **측면 투구 영상**을 올리면 관절을 인식해 핵심 순간 4개·지표 4개를 계산하고,
**지난 기록과 비교한 변화(비포·애프터)** 를 알려 주는 **휴대폰·태블릿 전용** 웹앱.
아카데미·동호회용 **비공개 팀 커뮤니티**(영상 공유, 장면별 댓글)가 있어요.

## 지금까지 정한 방향 (바꾸기 전에 꼭 물어봐 주세요)
- 대상: 프로 선수가 아니라 **아마추어·사회인 야구인, 아카데미 회원**.
- **"정답 폼"을 추천하지 않아요.** 지난 기록과 비교해 무엇이 *달라졌는지*만 알려 줘요. 판단은 선수·코치가 해요.
  - 피드백 태그: `change`(달라졌어요) / `keep`(유지돼요) / `check`(살펴볼 점). "좋아졌어요" 같은 평가는 쓰지 않아요.
  - 결과·비교 화면에 "참고용, 폼 교정은 코치와 상의" 문구를 유지해요.
- 센서 대신 **스마트폰 영상 + MediaPipe** 로 시작 (나중에 손목 IMU 센서 1개 연동 계획).
- 커뮤니티는 **초대 코드로만 들어가는 비공개 팀**. 투구 영상은 신체 정보라 전체 공개 기능은 만들지 않아요.
- **휴대폰·태블릿 전용**: PC 브라우저는 QR 안내 화면(`DeviceGate.jsx`). 개발 모드에서만 "이 PC에서 계속 보기" 버튼.

## 기술 스택
- 백엔드: FastAPI, SQLModel(SQLite), MediaPipe Pose Landmarker(Tasks API, 1.2.3), OpenCV, NumPy
- 프론트엔드: React 19 + Vite 8 + react-router-dom(HashRouter), 일반 CSS (`src/styles.css`), PWA(manifest + sw.js)
- 로그인: scrypt 비밀번호 해시 + DB 세션 토큰을 **HttpOnly 쿠키**로 (JWT 아님)

## 폴더 구조 (핵심만)
```
backend/app/
  main.py                 라우터 연결
  routers/auth.py         회원가입·로그인
  routers/analyses.py     내 분석 (업로드·결과·비교·삭제)
  routers/community.py    팀·게시글·댓글·좋아요
  routers/media.py        영상·장면 이미지 (권한 확인 후 전달)
  security.py access.py   로그인 세션 / 볼 수 있는 권한 규칙
  models.py serializers.py
  worker.py               업로드 후 백그라운드 분석
  pose.py analysis.py     MediaPipe → 핵심 순간·지표
  feedback.py render.py demo_motion.py
backend/scripts/          download_model.py, seed_demo.py
backend/tests/            pytest (가짜 투구 동작으로 모델 없이 돌아감)
frontend/src/
  pages/                  Home, Upload, Analyzing, Result, Compare, AuthPage,
                          Community, GroupFeed, GroupMembers, NewPost, PostDetail
  components/             DeviceGate, AnalysisViewer, PostCard, Common, Icons
  auth.jsx api.js format.js styles.css
```

## 내 PC 실행 환경 (Windows)
- 프로젝트 위치: `C:\SWS\pitch-note`
- 파이썬 가상환경: `C:\SWS\penv` (Python 3.14) → 활성화: `C:\SWS\penv\Scripts\activate`
- 터미널 2개를 같이 켜요.
  - 백엔드: `cd C:\SWS\pitch-note\backend` → `uvicorn app.main:app --reload` (8000번)
  - 프론트: `cd C:\SWS\pitch-note\frontend` → `npm run dev` (5173번, `host: true` 라 같은 와이파이 휴대폰에서 Network 주소로 접속)
- **uvicorn 은 반드시 backend 폴더 안에서** 실행 (밖에서 하면 `No module named 'app'`).
- 처음 한 번: `pip install -r requirements.txt`, `python scripts/download_model.py`, 프론트는 `npm install`.
- 데모 데이터: `python scripts/seed_demo.py` → 계정 `ace01` / `coach01` (비밀번호 `pitch1234`), 팀 초대 코드 `DEMO24`.

## 작업 규칙
- 백엔드를 고치면 `cd backend && pytest` 로 테스트를 돌리고, 새 기능에는 테스트도 추가해 주세요.
- 프론트를 고치면 `cd frontend && npm run build` 가 성공하는지 확인해 주세요.
- 새 npm/pip 패키지를 추가하면 나에게 `npm install` / `pip install -r requirements.txt` 를 다시 하라고 알려 주세요.
- **DB 표 모양(models.py)을 바꿀 때**
  - **칸 추가**: 서버가 켜질 때 `app/db.py` 의 `add_missing_columns` 가 빠진 칸을 자동으로 넣어요 (`backend\data` 를 지우지 않아도 돼요).
    새 칸에는 **꼭 기본값**을 정해 주세요 (기존 기록에 들어갈 값). 기본값 없는 필수 칸은 자동으로 못 넣어요.
  - **칸 이름 변경·삭제·종류 변경**은 자동으로 안 돼서 `backend\data` 폴더를 지워야 해요. 이럴 땐 꼭 알려 주세요.
  - 어느 쪽이든 models.py 를 바꿨다는 건 알려 주세요. (다음 단계로 Alembic 도입 예정)
- 권한 규칙을 지켜 주세요: 내 분석 기록은 나만, 팀에 공유한 기록은 그 팀원만 볼 수 있어요.
  새 API 를 만들면 `access.py` 의 규칙을 쓰고, 다른 사람이 못 보는지 테스트를 넣어 주세요.
- 업로드 영상·DB(`backend/data/`)와 모델 파일은 git 에 올리지 않아요 (`.gitignore`).
- 커밋·푸시는 내가 요청할 때만 해 주세요.

## 알려진 상태와 한계
- 실제 투구 영상으로 관절 인식(MediaPipe)을 아직 충분히 검증하지 못했어요. 핵심 순간을 잘못 잡으면
  `analysis.py` 의 `find_moments` 를 먼저 봐 주세요.
- 홈 화면 앱 설치(PWA)·서비스 워커·클립보드는 https 에서만 완전히 동작해요 (같은 와이파이 http 에서는 제한).
- "변화" 기준값: 보폭 3%, 상·하체 분리 5°, 몸통 기울기 4°, 팔 각도 4° (`feedback.py`, `format.js` 두 곳에 있음).
- 투구폼 4가지: 오버핸드 / 쓰리쿼터 / 사이드암 / 언더핸드 (이름은 `analysis.py`, `format.js` 두 곳의 `ARM_STYLES`).
  - 업로드할 때 직접 고르거나(`Analysis.chosen_arm_style`), '자동'이면 팔 높이 각도로 판별해요.
  - 자동 판별 기준 28° / 10° / -12° 는 **3D 마네킹(`mannequin.py`)으로만** 맞춘 값이라 실제 영상으로 다듬어야 해요.
  - 이전 기록과 폼이 다르면 피드백 첫 카드로 "투구폼이 달라 보여요"(check)를 보여 주고, 비교 기준은 같은 폼 기록을 먼저 골라요.

## 다음에 하고 싶은 일 (우선순위 순)
1. 실제 투구 영상으로 분석 정확도 확인·보정
2. Alembic 으로 DB 마이그레이션 (지금은 '칸 추가'만 자동: `app/db.py`)
3. 신고·차단, 개인정보 처리방침, 만 14세 미만 보호자 동의 (실서비스 전 필수)
4. 지표 변화 그래프, 새 댓글 알림
5. https 배포 (PWA 설치 가능하게)
