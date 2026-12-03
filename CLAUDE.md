# 야구 노트 (Pitch Note) — Claude Code 작업 안내

## 소통 방식
- 모든 답변은 **한국어**로 해 주세요. 작업 중간중간 보여 주는 진행 안내("다음은 ○○를 확인할게요" 같은 짧은 문장)도
  예외 없이 한국어로 써 주세요. (코드 이름·명령어·파일 경로만 원래대로)
- 나는 개발자를 목표로 공부 중인 **완전 초보**예요. 코드를 바꾸면 무엇을, 왜 바꿨는지 쉬운 말로 짧게 설명해 주세요.
- 코드 주석도 한국어로, 초보자가 읽고 이해할 수 있게 써 주세요 (지금 코드의 주석 스타일 유지).
- 오류가 나면 원인 → 해결 방법 → 다시 안 나게 하려면, 순서로 알려 주세요.

## 프로젝트 한 줄 요약
아마추어·사회인 야구인이 **투구 영상(투수 옆) 또는 타격 영상(타자의 배가 보이는 쪽)** 을 올리면 관절을 인식해
핵심 순간 4개·지표 4개를 계산하고, **지난 기록과 비교한 변화(비포·애프터)** 를 알려 주는 **휴대폰·태블릿 전용** 웹앱.
앱 이름은 **야구 노트** (예전 이름 투구 노트. 저장소·폴더 이름 pitch-note 는 그대로).
아카데미·동호회용 **비공개 팀 커뮤니티**(영상 공유, 장면별 댓글)가 있어요.

## 지금까지 정한 방향 (바꾸기 전에 꼭 물어봐 주세요)
- 대상: 프로 선수가 아니라 **아마추어·사회인 야구인, 아카데미 회원**.
- **"정답 폼"을 추천하지 않아요.** 지난 기록과 비교해 무엇이 *달라졌는지*만 알려 줘요. 판단은 선수·코치가 해요.
  - 피드백 태그: `change`(달라졌어요) / `keep`(유지돼요) / `check`(살펴볼 점). "좋아졌어요" 같은 평가는 쓰지 않아요.
  - 결과·비교 화면에 "참고용, 폼 교정은 코치와 상의" 문구를 유지해요.
- **AI 코치 도우미**(2026-12 사용자 결정): 정답 대신 '방향'을 알려 주고, 같은 패턴이 계속 반복되면
  어느 부위에 부담(부상 위험)이 갈 수 있는지 '개념'으로 알려 줘요. 진단·운동 처방·평가 말(좋다/나쁘다)은 하지 않아요.
  - 지금은 내 PC 의 **Ollama** 만 (기록이 PC 밖으로 안 나가요). 외부 AI 키는 사용자가 다시 말해 줄 때 붙여요
    (그때는 기록이 외부로 나간다는 점을 화면·개인정보 안내에 꼭 알려야 해요).
  - 통증 단어·통증 기록이 있으면 AI 답과 상관없이 **코드가** 안전 안내를 붙여요 (`app/ai/coach.py` 의 `PAIN_WORDS`).
  - "먼저 볼 점"(폼이 바뀜·변화가 너무 큼·신뢰도 낮음)도 코드가 계산해서 화면에 따로 보여 줘요.
  - AI 근거 문서는 `backend/knowledge/*.md`. 부상 관련 문장은 "~할 수 있어요/알려져 있어요"처럼 가능성으로만 써요.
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
  routers/assignments.py  코치 과제 / routers/notifications.py 새 댓글·새 과제 알림
  reliability.py          분석 신뢰도 (높음·보통·낮음)
  config.py               설정 (backend/.env 읽기, 배포 스위치 PITCH_NOTE_DEPLOY, AI 모델) — 예시는 backend/.env.example
  ai/llm.py knowledge.py coach.py   AI 코치 도우미: Ollama 연결 / 문서 조각·임베딩 캐시·검색(RAG) / 규칙·기록 요약
  routers/ai.py           /api/ai/status, /api/ai/chat
backend/knowledge/        AI 가 근거로 쓰는 문서 (.md, '## 절' 단위로 잘라요. 고치면 바뀐 조각만 다시 임베딩)
  routers/media.py        영상·장면 이미지 (권한 확인 후 전달)
  security.py access.py   로그인 세션 / 볼 수 있는 권한 규칙
  models.py serializers.py
  worker.py               업로드 후 백그라운드 분석
  pose.py analysis.py     MediaPipe → 투구 핵심 순간·지표
  batting.py              타격 핵심 순간·지표 (analysis.py 의 전처리를 같이 써요)
  mannequin.py swing_mannequin.py   3D 마네킹 투구·스윙 (정답을 아는 테스트 영상)
  feedback.py render.py demo_motion.py
backend/scripts/          download_model.py, seed_demo.py, check_data.py(점검·백업), reanalyze.py(다시 분석),
                          make_test_videos.py · check_accuracy.py (마네킹 영상으로 정확도 확인)
backend/tests/            pytest (가짜 투구 동작으로 모델 없이 돌아감)
docs/ERD.md               DB 표 관계 그림 (models.py 를 바꾸면 같이 고쳐 주세요)
frontend/src/
  pages/                  Home, Upload, Analyzing, Result, Compare, Trends(지표 흐름), AuthPage,
                          Community, GroupFeed, GroupMembers, NewPost, PostDetail, Notifications(새 댓글), AiPage(/ai)
  components/AiCoach.jsx  AI 대화창 (결과 화면·팀 게시글·AI 페이지에서 같이 써요)
  components/             DeviceGate, AnalysisViewer, PostCard, CameraGuide(촬영 도우미), Common, Icons
  auth.jsx authContext.js(useAuth) api.js format.js styles.css
frontend/eslint.config.js  ESLint 설정 (npm run lint)
```

## 내 PC 실행 환경 (Windows)
- 프로젝트 위치: `C:\SWS\pitch-note`
- 파이썬 가상환경: `C:\SWS\penv` (Python 3.14) → 활성화: `C:\SWS\penv\Scripts\activate`
- **맨 위 폴더에서 `npm run dev:api`** 한 줄이면 백엔드·프론트가 같이 켜지고 `Ctrl+C` 한 번에 둘 다 꺼져요
  (`package.json` → `tools/dev.mjs`, 새 패키지 없음).
- **VS Code 에서 `Ctrl+Shift+B`** 한 번이면 백엔드·프론트가 같이 켜져요 (`.vscode/tasks.json`, 디버그는 `launch.json` 의 F5).
  `.vscode` 설정은 가상환경을 `${workspaceFolder}/../penv` (= `C:\SWS\penv`) 로 찾아요.
- 직접 켤 때는 터미널 2개를 같이 켜요.
  - 백엔드: `cd C:\SWS\pitch-note\backend` → `uvicorn app.main:app --reload` (8000번)
  - 프론트: `cd C:\SWS\pitch-note\frontend` → `npm run dev` (5173번, `host: true` 라 같은 와이파이 휴대폰에서 Network 주소로 접속)
- **uvicorn 은 반드시 backend 폴더 안에서** 실행 (밖에서 하면 `No module named 'app'`).
- 처음 한 번: `pip install -r requirements.txt`, `python scripts/download_model.py`, 프론트는 `npm install`.
- 데모 데이터: `python scripts/seed_demo.py` → 계정 `ace01` / `coach01` (비밀번호 `pitch1234`), 팀 초대 코드 `DEMO24`.

## 작업 규칙
- 백엔드를 고치면 `cd backend && pytest` 로 테스트를 돌리고, 새 기능에는 테스트도 추가해 주세요.
- 프론트를 고치면 `cd frontend && npm run lint` 와 `npm run build` 가 성공하는지 확인해 주세요.
  - ESLint 경고를 끄는 주석(`eslint-disable`)은 이유를 알 때만, 주석에 이유를 같이 적어요.
  - 한 .jsx 파일은 화면 부품(컴포넌트)만 내보내요. 일반 함수·상수는 .js 파일로 (예: `authContext.js`, `cameraSupport.js`).
- 새 npm/pip 패키지를 추가하면 나에게 `npm install` / `pip install -r requirements.txt` 를 다시 하라고 알려 주세요.
- GitHub Actions(`.github/workflows/ci.yml`)가 PR 마다 위 확인(pytest, lint, build)을 리눅스에서 다시 돌려요.
  그래서 테스트·코드에 Windows 에서만 되는 것(경로 `C:\`, 콘솔 인코딩 cp949 등)을 넣지 말아 주세요.
- **DB 표 모양(models.py)을 바꿀 때**
  - **칸 추가**: 서버가 켜질 때 `app/db.py` 의 `add_missing_columns` 가 빠진 칸을 자동으로 넣어요 (`backend\data` 를 지우지 않아도 돼요).
    새 칸에는 **꼭 기본값**을 정해 주세요 (기존 기록에 들어갈 값). 기본값 없는 필수 칸은 자동으로 못 넣어요.
  - **칸 이름 변경·삭제·종류 변경**은 자동으로 안 돼서 `backend\data` 폴더를 지워야 해요. 이럴 땐 꼭 알려 주세요.
  - 어느 쪽이든 models.py 를 바꿨다는 건 알려 주세요. (다음 단계로 Alembic 도입 예정)
  - DB 규칙: 참조키 검사가 켜져 있어요 (`db.py` 의 `PRAGMA foreign_keys=ON`). 여러 표를 지울 때는
    가리키는 쪽(댓글·과제 등)을 먼저 지우고 `db.flush()` 한 다음 부모(글·팀)를 지워요.
    CHECK 규칙(`models.py` 의 `CheckConstraint`)은 표를 새로 만들 때만 붙어요.
  - 표 관계가 바뀌면 `docs/ERD.md` 도 고쳐 주세요.
- 권한 규칙을 지켜 주세요: 내 분석 기록은 나만, 팀에 공유한 기록은 그 팀원만 볼 수 있어요.
  새 API 를 만들면 `access.py` 의 규칙을 쓰고, 다른 사람이 못 보는지 테스트를 넣어 주세요.
- 업로드 영상·DB(`backend/data/`)와 모델 파일은 git 에 올리지 않아요 (`.gitignore`).
- 커밋·푸시는 내가 요청할 때만 해 주세요.

## 알려진 상태와 한계
- 실제 투구 영상으로 관절 인식(MediaPipe)을 아직 충분히 검증하지 못했어요. 핵심 순간을 잘못 잡으면
  `analysis.py` 의 `find_moments` 를 먼저 봐 주세요.
- 홈 화면 앱 설치(PWA)·서비스 워커·클립보드는 https 에서만 완전히 동작해요 (같은 와이파이 http 에서는 제한).
- "변화" 기준값: 보폭 3%, 상·하체 분리 5°, 몸통 기울기 4°, 팔 각도(지면 기준) 5° (`feedback.py`, `format.js` 두 곳에 있음).
- '추정' 지표(상·하체 분리, 팔 각도)는 옆 영상으로 깊이를 추정해서 오차가 커요. 변화가 있어도 `change` 대신 `check` 로 알리고
  화면에 '추정' 표시를 붙여요 (`feedback.py` 의 `estimated`, `format.js` 의 `estimated`).
- 투구폼 4가지는 **지면 기준 팔 각도**(포수 쪽에서 본 어깨→공 선, MLB Statcast arm angle 과 같은 정의)로 나눠요.
  - 45° 이상 오버핸드 / 20~45° 쓰리쿼터 / 0~20° 사이드암 / 0° 미만 언더핸드 (사용자가 정한 기준)
  - 이름은 `analysis.py`, `format.js` 두 곳의 `ARM_STYLES`. 업로드할 때 직접 고르거나(`Analysis.chosen_arm_style`), '자동'이면 추정해요.
  - 옆 영상은 깊이가 안 보여서, 팔 높이(`arm_height`)를 재고 `ARM_ANGLE_TABLE`(3D 마네킹으로 만든 환산표)로 지면 기준 각도를 추정해요.
    **실제 영상으로 환산표를 다듬어야 해요.** 마네킹 동작을 바꾸면 `test_conversion_table_still_matches_the_mannequin` 이 알려 줘요.
  - 30fps 영상은 높은 팔 각도에서 오차가 커져요(최대 약 10°). 그래서 슬로모션 촬영을 안내해요.
  - 예전 지표 `arm_slot` 은 `arm_angle` 로 바뀌었어요. 예전 기록과는 팔 각도를 비교하지 않아요 (`scripts/reanalyze.py` 로 다시 분석 가능).
  - 이전 기록과 폼이 다르면 피드백 첫 카드로 "투구폼이 달라 보여요"(check)를 보여 주고, 비교 기준은 같은 폼 기록을 먼저 골라요.
- 타격(`Analysis.kind == "bat"`): 핵심 순간 로드·앞발 착지·컨택(추정)·팔로스루, 지표 보폭·머리 이동·손 속도(키/초)·상·하체 분리.
  - 배트·공은 관절 인식이 안 돼서 컨택 = '두 손이 가장 빠른 순간'. 손 속도는 배트 속도가 아니에요.
  - 투구·타격은 서로 비교하지 않아요 (이전 기록 고르기·비교 API·지표 흐름 모두 종류별). 장면 댓글도 영상 종류에 맞는 장면만.
  - 화면의 순간·지표 이름은 `format.js` 의 `momentsFor(kind)`·`metricsFor(kind)` 로 골라요.
- 분석 신뢰도(`app/reliability.py`): 100점에서 촬영 조건별로 깎아 높음(80↑)·보통(55↑)·낮음. '폼 평가'가 아니라 '이 값을 믿어도 되는지'.
  낮음이면 피드백 첫 카드로 알리고, 지표 흐름에서 기본으로 빼요. 업로드 화면 촬영 안내는 '높음' 기록이 3개 이상이면 접어 둬요.
- 코치 과제(`routers/assignments.py`, `Assignment`): 팀장·코치만 내고 지우기, 선수는 자기 과제만 보고 '했어요'.
  팀을 나가거나 팀을 지우면 과제도 지워요. 새 과제는 알림에도 나와요. 무엇을 연습할지는 코치가 정해요 (앱이 훈련을 추천하지 않음).
- 컨디션(투구 수·피로·통증)은 지표 해석을 돕는 사실만 알려요. 통증이면 "코치·전문가와 먼저 상의" 카드가 맨 앞에 나와요.
- 로그인(같은 아이디+같은 IP 15분 10번, 아이디 전체 1시간 100번, IP별 15분 30번)·회원가입(IP별 1시간 20개)·초대 코드는 횟수 제한이 있어요 (서버 메모리, 재시작하면 초기화).
- https 로 들어오면 로그인 쿠키에 Secure 가 자동으로 붙어요 (cloudflared 터널 포함).
- 설정은 `backend/.env` (예시 `.env.example`, git 에 안 올라감). `PITCH_NOTE_DEPLOY=1` 이면 /docs 숨김 + Secure 쿠키.
  테스트는 `PITCH_NOTE_ENV_FILE=""` 로 내 PC 의 .env 를 읽지 않아요 (`tests/conftest.py`).
- 내 기록 검색(`GET /api/analyses?q=&kind=`)과 CSV 내려받기(`/api/analyses/export.csv`)는 내 기록만 (`user_id` 조건).

## 다음에 하고 싶은 일 (우선순위 순)
1. 실제 투구 영상으로 분석 정확도 확인·보정
2. Alembic 으로 DB 마이그레이션 (지금은 '칸 추가'만 자동: `app/db.py`)
3. 신고·차단, 개인정보 처리방침, 만 14세 미만 보호자 동의 (실서비스 전 필수)
4. 알림을 앱 밖(휴대폰 푸시)으로도 보내기 — 지금은 앱 안 배지·목록만 (지표 흐름 그래프·새 댓글 알림은 완료)
5. https 배포 (PWA 설치 가능하게) — 잠깐 확인은 cloudflared 임시 터널 (README 5번)
6. AI 코치 도우미: 외부 AI 키(OpenAI 등) 연결 — 사용자가 다시 말해 줄 때 (`app/ai/llm.py` 에 같은 모양의 클래스 추가), 실제 선수·코치 피드백으로 knowledge 문서 다듬기
