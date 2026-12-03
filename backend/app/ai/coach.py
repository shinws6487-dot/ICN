"""AI 코치 도우미의 규칙.

이 앱의 약속 (CLAUDE.md '지금까지 정한 방향')
- '정답 폼'을 알려 주지 않아요. 대신 지난 기록과 비교해 달라진 점, 살펴볼 '방향'을 알려 줘요.
- 같은 패턴이 계속 반복되면 몸의 어느 부위에 부담(부상 위험)이 갈 수 있는지 '개념'으로 알려 줘요.
- 진단하지 않아요. 통증 이야기가 나오면 AI 가 아니라 '코드'가 무조건 안전 안내를 붙여요
  (수업 16강: 안전 키워드는 AI 가 아니라 코드가 찾아요. 안전은 '아마도'가 아니라 확실해야 하니까요).
"""
from __future__ import annotations

from sqlmodel import Session

from ..analysis import ARM_STYLES
from ..feedback import FATIGUE, compute_deltas, metric_info
from ..models import Analysis
from .knowledge import Chunk

MAX_QUESTION = 500
MAX_HISTORY = 6        # 지난 대화 3쌍 (질문·답) — 16강 TURNS=3
MAX_HISTORY_TEXT = 1500

SYSTEM_PROMPT = """너는 아마추어·사회인 야구 선수와 코치를 돕는 '야구 노트 AI 코치 도우미'야. 항상 한국어 존댓말로, 쉬운 말로 답해.

꼭 지킬 규칙
1. '정답 폼'이나 '몇 도가 좋다' 같은 정답을 말하지 마. 대신 무엇이 달라졌는지, 무엇을 살펴보면 좋을지 '방향'만 알려 줘.
2. 같은 동작 패턴이 계속 반복될 때 몸의 어느 부위에 부담이 갈 수 있는지(부상 위험의 개념)를 [참고 문서]를 근거로 알려 줘.
   "~할 수 있어요", "~경향이 알려져 있어요"처럼 가능성으로 말하고, 단정하지 마.
3. 부상이나 병을 진단하지 마. 통증·저림·붓기 이야기가 나오면 투구·스윙을 멈추고 전문가(정형외과·스포츠의학)와 상의하라고 해.
4. [참고 문서]와 [선수 기록]에 있는 내용으로만 답해. 거기에 없는 내용은 "앱 자료에는 없는 내용이에요"라고 말하고 코치와 상의하라고 해.
5. '추정' 표시가 있는 지표(상·하체 분리, 팔 각도)는 오차가 클 수 있다고 함께 말해. 분석 신뢰도가 '낮음'이면 그것부터 알려 줘.
6. 한 번의 변화로 결론 내지 말고, 여러 기록에서 같은 방향인지 보자고 해.
7. 구체적인 훈련 방법이나 교정 동작을 처방하지 마. 무엇을 연습할지는 코치가 정해. 대신 코치와 이야기할 질문을 1~2개 제안해.
8. [선수 기록] 안에 '먼저 볼 점:' 줄이 실제로 있을 때만, 답의 맨 앞에 그 내용을 말해. 그런 줄이 없으면 촬영 조건·폼 변화 이야기를 지어내지 마.
9. 지표는 [선수 기록]에 적힌 방향(늘어남/줄어듦) 그대로 말하고, [참고 문서]에서 '같은 방향' 문장만 골라 연결해. 방향을 바꿔 말하지 마.
10. '좋다·나쁘다·좋아졌다·긍정적·좋은 신호' 같은 평가 말을 쓰지 마. '달라졌어요·비슷해요·살펴볼 점이에요'처럼 사실과 방향만 말해.
11. 답은 짧게: 모두 합쳐 8줄 이내, 필요하면 '•' 목록. 마지막 줄은 "참고용이에요. 폼 교정은 코치와 상의해 주세요."로 끝내."""

# 이 단어가 질문에 있으면 AI 답과 상관없이 안전 안내를 붙여요. ('부상'은 "어디에 부상이 올 수 있어?" 같은
# 일반 질문에도 나와서 넣지 않았어요)
PAIN_WORDS = ("통증", "아파", "아프", "아픈", "저림", "저려", "저리", "찌릿", "붓", "부었", "부어", "시큰", "쑤시", "쑤셔", "결려")

SAFETY_NOTICE = ("통증·저림·붓기가 있다면 투구·스윙을 멈추고 정형외과·스포츠의학 전문의나 팀 트레이너에게 먼저 확인받으세요. "
                 "AI 와 이 앱은 부상을 진단할 수 없어요.")

DISCLAIMER = "참고용이에요. 폼 교정은 코치와 상의해 주세요."


def needs_safety_notice(question: str, condition_pain: bool = False) -> bool:
    return condition_pain or any(w in question for w in PAIN_WORDS)


def _fmt(v, unit: str) -> str:
    if v is None:
        return "-"
    return f"{v:.1f}{unit}" if unit == "키/초" else f"{v:g}{unit}"


def record_context(db: Session, a: Analysis, include_previous: bool) -> str:
    """분석 기록 하나를 AI 가 읽을 글로 요약해요.
    include_previous=False(팀원이 공유 영상을 볼 때)면 이전 기록 정보는 넣지 않아요 (권한 규칙)."""
    kind = a.kind
    quality = a.get("quality") or {}
    metrics = a.get("metrics") or {}
    info = metric_info(kind)
    lines = [f"종류: {'투구' if kind == 'pitch' else '타격'}"
             + (f" · {'우' if a.hand == 'R' else '좌'}{'투' if kind == 'pitch' else '타'}")]
    if kind == "pitch":
        style = ARM_STYLES.get(quality.get("arm_style"))
        lines.append(f"구종: {a.pitch_type}" + (f" · 투구폼: {style}" if style else ""))
    rel = quality.get("reliability") or {}
    if rel.get("grade"):
        grade = {"high": "높음", "medium": "보통", "low": "낮음"}.get(rel["grade"], rel["grade"])
        reasons = ", ".join(rel.get("reasons") or [])
        lines.append(f"분석 신뢰도: {grade}" + (f" (이유: {reasons})" if reasons else ""))
    cond = []
    if a.pitch_count:
        cond.append(f"{a.pitch_count}구째")
    if a.fatigue:
        cond.append(f"피로 {FATIGUE.get(a.fatigue, a.fatigue)}")
    if a.pain:
        cond.append("통증 있음")
    if cond:
        lines.append("컨디션: " + ", ".join(cond))

    prev = db.get(Analysis, a.previous_id) if (include_previous and a.previous_id) else None
    deltas = compute_deltas(metrics, prev.get("metrics") if prev else None, kind)
    lines.append("지표 (이번 값" + (" / 지난 기록과 비교" if prev else "") + "):")
    for key, m in info.items():
        d = deltas[key]
        est = " [추정]" if m["estimated"] else ""
        line = f"- {m['label']}{est}: {_fmt(d['after'], m['unit'])}"
        if prev and d["delta"] is not None:
            # AI 가 +/- 를 헷갈리지 않게 방향을 말로 적어 줘요 (코드가 계산)
            word = direction_word(d)
            sign = "+" if d["delta"] > 0 else ""
            line += f" → 지난번 {_fmt(d['before'], m['unit'])}보다 {word} ({sign}{_fmt(d['delta'], m['unit'])})"
        lines.append(line)
    if not prev:
        lines.append("(비교할 지난 기록 정보 없음)")
    notes = check_first(a, prev, deltas, quality)
    if notes:
        lines.append("먼저 볼 점:")
        lines += [f"- {n}" for n in notes]
    cards = [c.get("title") for c in (a.get("feedback") or []) if c.get("title")]
    if cards:
        lines.append("앱 피드백 카드: " + " / ".join(cards[:6]))
    return "\n".join(lines)


def direction_word(d: dict) -> str:
    """변화량 → '늘어남' / '줄어듦' / '비슷함' (기준값보다 작은 변화는 비슷함)."""
    if not d.get("changed") or d.get("delta") is None:
        return "비슷함"
    return "늘어남" if d["delta"] > 0 else "줄어듦"


def check_first(a: Analysis, prev: Analysis | None, deltas: dict, quality: dict) -> list[str]:
    """지표를 해석하기 전에 먼저 확인할 것들 (AI 가 빠뜨리지 않게 코드가 골라 줘요)."""
    notes = []
    rel = (quality.get("reliability") or {}).get("grade")
    if rel == "low":
        notes.append("분석 신뢰도가 낮아요. 촬영 조건 때문에 값이 틀렸을 수 있어서, 다시 찍어 비교하는 게 먼저예요.")
    if prev is not None:
        style_now = quality.get("arm_style")
        style_before = (prev.get("quality") or {}).get("arm_style")
        if a.kind == "pitch" and style_now and style_before and style_now != style_before:
            notes.append(f"지난 기록({ARM_STYLES.get(style_before)})과 투구폼({ARM_STYLES.get(style_now)})이 달라요. "
                         "지표 차이가 폼 차이 때문일 수 있어요.")
        info = metric_info(a.kind)
        huge = [info[k]["label"] for k, d in deltas.items()
                if d["delta"] is not None and abs(d["delta"]) >= 3 * info[k]["threshold"]]
        if huge:
            notes.append(f"{', '.join(huge)}이(가) 아주 크게 달라졌어요. 촬영 거리·각도가 지난번과 달랐는지 먼저 확인해요.")
    return notes


def record_notes(db: Session, a: Analysis, include_previous: bool) -> list[str]:
    """화면에 AI 답과 따로 '먼저 볼 점'으로 보여 줄 문장들 (AI 가 빠뜨려도 코드가 꼭 보여 줘요)."""
    prev = db.get(Analysis, a.previous_id) if (include_previous and a.previous_id) else None
    deltas = compute_deltas(a.get("metrics") or {}, prev.get("metrics") if prev else None, a.kind)
    return check_first(a, prev, deltas, a.get("quality") or {})


def build_messages(question: str, chunks: list[Chunk], record_text: str | None, history: list[dict]) -> list[dict]:
    """AI 에게 보낼 대화: 시스템 규칙 → 지난 대화(멀티턴) → 이번 질문(+참고 문서, 선수 기록)."""
    docs = "\n\n".join(f"({i}) {c.text}" for i, c in enumerate(chunks, 1)) or "(관련 문서 없음)"
    parts = [f"[참고 문서]\n{docs}"]
    parts.append(f"[선수 기록]\n{record_text}" if record_text else "[선수 기록]\n(기록을 고르지 않은 일반 질문)")
    parts.append(f"[질문]\n{question}")
    return [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": "\n\n".join(parts)}]


def clean_history(history: list[dict] | None) -> list[dict]:
    """화면이 보낸 지난 대화를 정리해요: 질문·답만, 너무 길면 자르고, 최근 3쌍만."""
    out = []
    for h in (history or [])[-MAX_HISTORY:]:
        role, content = h.get("role"), str(h.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            out.append({"role": role, "content": content[:MAX_HISTORY_TEXT]})
    return out


def search_query(question: str, a: Analysis | None, db: Session | None = None,
                 include_previous: bool = False) -> str:
    """문서 찾기에 쓸 글. 질문이 '이거 괜찮아?'처럼 짧아도, 기록에서 '달라진 지표와 방향'을 붙여
    관련 문서 조각을 찾게 해요 (예: '보폭 늘어남 몸통 앞 기울기 줄어듦')."""
    if a is None:
        return question
    kind_word = "투구" if a.kind == "pitch" else "타격"
    info = metric_info(a.kind)
    prev = db.get(Analysis, a.previous_id) if (db is not None and include_previous and a.previous_id) else None
    words = []
    if prev is not None:
        deltas = compute_deltas(a.get("metrics") or {}, prev.get("metrics"), a.kind)
        words = [f"{info[k]['label']} {direction_word(d)}" for k, d in deltas.items() if d["changed"]]
    if not words:
        words = [m["label"] for m in info.values()]
    return f"{question} {kind_word} {' '.join(words)}"


# 투구 기록에는 타격 문서를, 타격 기록에는 투구 문서를 근거로 쓰지 않아요 (문서 제목의 낱말로 구분)
OTHER_KIND_WORD = {"pitch": "타격", "bat": "투구"}


def answer(client, kb, question: str, record_text: str | None, history: list[dict],
           query: str | None = None, condition_pain: bool = False, kind: str | None = None,
           notes: list[str] | None = None) -> dict:
    chunks, how = kb.search(query or question, skip_doc_word=OTHER_KIND_WORD.get(kind))
    reply = client.chat(build_messages(question, chunks, record_text, history))
    if not reply:
        reply = "답을 만들지 못했어요. 질문을 조금 바꿔서 다시 물어봐 주세요."
    if DISCLAIMER not in reply:
        reply = reply.rstrip() + "\n\n" + DISCLAIMER          # 약속 문구는 코드가 꼭 붙여요
    return {
        "answer": reply,
        "safety": SAFETY_NOTICE if needs_safety_notice(question, condition_pain) else None,
        "notes": notes or [],          # 먼저 볼 점 (폼이 바뀜, 변화가 너무 큼, 신뢰도 낮음) — 코드가 계산
        "sources": [{"doc": c.doc, "section": c.section} for c in chunks],
        "search": how,
        "model": getattr(client, "chat_model", ""),
    }
