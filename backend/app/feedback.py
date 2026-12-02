"""지표 변화 → 사람이 읽는 피드백 문장.

v0은 규칙 기반이에요. "정답 폼"을 정해 주지 않고, 지난 기록과 비교해
'무엇이 달라졌는지'만 알려 줘요. 판단은 선수와 코치가 해요.

피드백 tag
- change 달라졌어요 (변화가 있음)
- keep   유지돼요   (비슷하게 유지됨)
- check  살펴볼 점  (다음 영상에서 확인해 볼 것, 촬영 문제 등)
"""
from __future__ import annotations

from .analysis import ARM_STYLES

# estimated=True: 옆에서 찍은 영상으로는 직접 안 보이는 '깊이'를 추정해서 오차가 큰 지표예요.
#   변화가 있어도 '달라졌어요(change)' 대신 '살펴볼 점(check)'으로 조심스럽게 알려요.
#   화면(format.js)에도 '추정' 표시를 붙여요.
METRIC_INFO = {
    "stride_pct": {"label": "보폭", "unit": "%", "threshold": 3.0, "estimated": False},
    "hip_shoulder_sep": {"label": "상·하체 분리 각도", "unit": "°", "threshold": 5.0, "estimated": True},
    "trunk_tilt": {"label": "몸통 앞 기울기", "unit": "°", "threshold": 4.0, "estimated": False},
    "arm_angle": {"label": "팔 각도(지면 기준)", "unit": "°", "threshold": 5.0, "estimated": True},
}
# 타격 지표 (batting.py). 손 속도 기준값 0.3 = 1초에 키의 30%만큼 차이
SWING_METRIC_INFO = {
    "stride_pct": {"label": "보폭", "unit": "%", "threshold": 3.0, "estimated": False},
    "head_move_pct": {"label": "머리 이동", "unit": "%", "threshold": 3.0, "estimated": False},
    "hand_speed": {"label": "손 속도", "unit": "키/초", "threshold": 0.3, "estimated": False},
    "hip_shoulder_sep": {"label": "상·하체 분리 각도", "unit": "°", "threshold": 5.0, "estimated": True},
}
ESTIMATE_NOTE = "옆 영상으로 추정한 값이라 오차가 커요. 다음 영상에서도 같은 방향으로 바뀌는지 함께 봐 주세요."


def metric_info(kind: str = "pitch") -> dict:
    """kind: pitch 투구 / bat 타격"""
    return SWING_METRIC_INFO if kind == "bat" else METRIC_INFO


def _fmt(v: float | None, unit: str) -> str:
    if v is None:
        return "-"
    if unit == "키/초":                 # 손 속도는 소수 한 자리까지 (예: 3.4키/초)
        return f"{v:.1f}{unit}"
    return f"{round(v)}{unit}"


def compute_deltas(cur: dict, prev: dict | None, kind: str = "pitch") -> dict:
    """지표별 이전값·이번값·변화량."""
    out = {}
    for key, info in metric_info(kind).items():
        after = cur.get(key) if cur else None
        before = prev.get(key) if prev else None
        delta = None
        if after is not None and before is not None:
            delta = round(after - before, 1)
        out[key] = {
            "before": before,
            "after": after,
            "delta": delta,
            "changed": delta is not None and abs(delta) >= info["threshold"],
        }
    return out


def _card(tag: str, title: str, body: str, metric: str | None = None) -> dict:
    return {"tag": tag, "title": title, "body": body, "metric": metric}


def _ro(word: str) -> str:
    """'사이드암으로', '오버핸드로'처럼 받침에 맞는 조사를 붙여요."""
    code = ord(word[-1]) - 0xAC00
    final = code % 28 if 0 <= code < 11172 else 0
    return word + ("으로" if final not in (0, 8) else "로")   # 받침 없음·ㄹ 받침 → 로


def arm_style_of(quality: dict | None) -> str | None:
    """저장된 분석 결과에서 투구폼을 꺼내요. (투구폼 판별 전에 만든 기록은 None)"""
    style = (quality or {}).get("arm_style")
    return style if style in ARM_STYLES else None


def style_change_card(cur_quality: dict | None, prev_quality: dict | None) -> dict | None:
    """두 영상의 투구폼(오버핸드·사이드암·언더핸드)이 다르면 알려 주는 카드."""
    cur, prev = arm_style_of(cur_quality), arm_style_of(prev_quality)
    if cur is None or prev is None or cur == prev:
        return None
    p, c = ARM_STYLES[prev], ARM_STYLES[cur]
    return _card("check", "투구폼이 달라 보여요",
        f"자동으로 본 투구폼이 지난번 {p}에서 이번엔 {_ro(c)} 나왔어요. 팔 높이가 다르면 "
        "다른 지표도 함께 달라지니, 같은 투구폼끼리 비교해야 변화를 정확히 볼 수 있어요. "
        "일부러 바꾼 게 아니라면 촬영 각도가 지난번과 같은지도 확인해 주세요.", "arm_angle")


FATIGUE = {"good": "좋음", "normal": "보통", "tired": "피곤"}


def reliability_of(quality: dict | None) -> str | None:
    """저장된 분석 결과의 신뢰도 등급 (high/medium/low). 신뢰도 기능 전 기록은 None."""
    return ((quality or {}).get("reliability") or {}).get("grade")


def reliability_cards(quality: dict | None) -> list[dict]:
    """신뢰도가 낮으면 맨 앞에 알려요. 아래 변화가 촬영 탓일 수 있으니까요."""
    rel = (quality or {}).get("reliability") or {}
    if rel.get("grade") != "low":
        return []
    why = " / ".join(rel.get("reasons", [])[:3])
    return [_card("check", "이번 영상은 분석 신뢰도가 낮아요",
        f"{why}. 아래 숫자와 변화는 참고만 하고, 촬영 안내대로 다시 찍어 비교해 보세요.")]


def condition_of(a) -> dict:
    """Analysis 행 → 컨디션 dict (API 응답과 피드백에서 같이 써요)."""
    return {"pitch_count": a.pitch_count, "fatigue": a.fatigue, "pain": bool(a.pain)}


def _condition_text(c: dict) -> str:
    parts = []
    if c.get("pitch_count"):
        parts.append(f"{c['pitch_count']}구째")
    if c.get("fatigue") in FATIGUE:
        parts.append(FATIGUE[c["fatigue"]])
    return "·".join(parts)


def condition_cards(cur: dict | None, prev: dict | None) -> list[dict]:
    """컨디션 카드. 폼을 판단하지 않고, 지표를 볼 때 같이 고려할 사실만 알려 줘요."""
    cards = []
    if cur and cur.get("pain"):
        cards.append(_card("check", "통증이 있다고 기록했어요",
            "아플 때는 평소와 다르게 던지게 돼서 지표도 달라질 수 있어요. 무리해서 던지지 말고 "
            "코치나 전문가와 먼저 상의해 주세요."))
    if cur and prev:
        a, b = _condition_text(prev), _condition_text(cur)
        count_gap = (cur.get("pitch_count") and prev.get("pitch_count")
                     and abs(cur["pitch_count"] - prev["pitch_count"]) >= 30)
        fatigue_diff = (cur.get("fatigue") in FATIGUE and prev.get("fatigue") in FATIGUE
                        and cur["fatigue"] != prev["fatigue"])
        if a and b and (count_gap or fatigue_diff):
            cards.append(_card("check", "컨디션이 지난번과 달라요",
                f"지난번 {a} → 이번 {b}. 투구 수나 피로에 따라 지표가 달라질 수 있어서, "
                "아래 변화에는 컨디션 차이도 섞여 있을 수 있어요."))
    return cards


def build_feedback(cur: dict, prev: dict | None, quality: dict | None = None,
                   prev_quality: dict | None = None, include_warnings: bool = True,
                   condition: dict | None = None, prev_condition: dict | None = None,
                   kind: str = "pitch") -> list[dict]:
    """kind: pitch 투구 / bat 타격.
    quality / prev_quality: 이번·이전 영상의 분석 정보 (투구폼, 촬영 주의사항).
    condition / prev_condition: 업로드할 때 적은 컨디션 (투구 수, 피로, 통증).
    include_warnings=False 면 촬영 주의사항 카드는 빼요 (비교 화면은 따로 보여 줘요)."""
    cards: list[dict] = reliability_cards(quality) + condition_cards(condition, prev_condition if prev is not None else None)

    if prev is None:
        cards.append(_card(
            "keep",
            "첫 기록이 저장됐어요",
            "이 영상이 기준 기록이 돼요. 다음에 같은 위치, 같은 각도에서 찍어 올리면 "
            "무엇이 달라졌는지 비교해 드릴게요.",
        ))
    elif kind == "bat":
        cards += _swing_cards(cur, prev)
    else:
        style_card = style_change_card(quality, prev_quality)
        if style_card:
            cards.append(style_card)

        d = compute_deltas(cur, prev)
        unchanged = []

        s = d["stride_pct"]
        if s["changed"]:
            p, c = _fmt(s["before"], "%"), _fmt(s["after"], "%")
            if s["delta"] > 0:
                cards.append(_card("change", "보폭이 넓어졌어요",
                    f"앞발을 지난번보다 멀리 내디뎠어요 ({p} → {c}). 하체를 쓰는 거리가 길어졌어요.",
                    "stride_pct"))
            else:
                cards.append(_card("check", "보폭이 좁아졌어요",
                    f"앞발을 지난번보다 가깝게 내디뎠어요 ({p} → {c}). 피곤할 때도 보폭이 줄 수 있으니 "
                    "투구 수와 컨디션을 메모해 두면 비교에 도움이 돼요.", "stride_pct"))
        elif s["delta"] is not None:
            unchanged.append("stride_pct")

        h = d["hip_shoulder_sep"]
        if h["changed"]:
            p, c = _fmt(h["before"], "°"), _fmt(h["after"], "°")
            if h["delta"] > 0:
                cards.append(_card("check", "상·하체 분리가 커진 것 같아요",
                    f"발 착지 순간 골반이 어깨보다 먼저 돌면서 몸의 꼬임이 커졌어요 ({p} → {c}). "
                    + ESTIMATE_NOTE, "hip_shoulder_sep"))
            else:
                cards.append(_card("check", "상·하체 분리가 줄어든 것 같아요",
                    f"발 착지 순간 골반과 어깨가 더 같이 돌았어요 ({p} → {c}). 이 값은 카메라 각도에 "
                    "민감하니 같은 자리에서 찍은 영상인지도 확인해 주세요. " + ESTIMATE_NOTE, "hip_shoulder_sep"))
        elif h["delta"] is not None:
            unchanged.append("hip_shoulder_sep")

        t = d["trunk_tilt"]
        if t["changed"]:
            p, c = _fmt(t["before"], "°"), _fmt(t["after"], "°")
            word = "커졌어요" if t["delta"] > 0 else "작아졌어요"
            cards.append(_card("change", "몸통 기울기가 달라졌어요",
                f"릴리스 순간 몸통이 앞으로 기운 정도가 {word} ({p} → {c}).", "trunk_tilt"))
        elif t["delta"] is not None:
            unchanged.append("trunk_tilt")

        a = d["arm_angle"]
        if a["changed"]:
            p, c = _fmt(a["before"], "°"), _fmt(a["after"], "°")
            cards.append(_card("check", "팔 각도가 달라졌어요",
                f"릴리스 때 지면 기준 팔 각도가 바뀌었어요 ({p} → {c}). 일부러 바꾼 게 아니라면 "
                "다음 영상에서도 팔 높이가 흔들리는지 확인해 보세요. " + ESTIMATE_NOTE, "arm_angle"))
        elif a["delta"] is not None:
            cards.append(_card("keep", "팔 각도가 일정해요",
                f"릴리스 때 지면 기준 팔 각도가 지난번과 비슷해요 ({_fmt(a['before'], '°')} → "
                f"{_fmt(a['after'], '°')}). 팔 동작을 일정하게 유지하고 있어요.", "arm_angle"))

        if unchanged:
            names = ", ".join(METRIC_INFO[k]["label"] for k in unchanged)
            cards.append(_card("keep", "비슷하게 유지된 지표", f"지난번과 큰 차이가 없어요: {names}."))

    if include_warnings:
        for w in (quality or {}).get("warnings", []):
            cards.append(_card("check", "촬영 확인", w))

    return cards


def build_comparison(before: dict, after: dict, before_quality=None, after_quality=None,
                     same_hand: bool = True, before_condition=None, after_condition=None,
                     kind: str = "pitch") -> dict:
    """비교 화면용: 지표 변화표 + 요약 + 다음에 확인할 것."""
    deltas = compute_deltas(after, before, kind)
    cards = build_feedback(after, before, after_quality, before_quality, include_warnings=False,
                           condition=after_condition, prev_condition=before_condition, kind=kind)
    notes = []
    if not same_hand:
        notes.append("우타와 좌타 영상을 비교하고 있어요. 같은 타석에서 친 영상끼리 비교해 주세요." if kind == "bat"
                     else "우투와 좌투 영상을 비교하고 있어요. 같은 손으로 던진 영상끼리 비교해 주세요.")
    for q in (before_quality, after_quality):
        for w in (q or {}).get("warnings", []):
            if w not in notes:
                notes.append(w)

    check = next((c for c in cards if c["tag"] == "check"), None)
    next_check = (
        check["body"] if check
        else "같은 위치, 같은 각도에서 계속 찍어 올리면 변화가 쌓이는 흐름을 볼 수 있어요."
    )
    return {"deltas": deltas, "summary": cards, "next_check": next_check, "notes": notes}


# ---------------------------------------------------------------------------
# 타격 카드. 투구와 같은 원칙: 무엇이 '달라졌는지'만 알려요. 좋다·나쁘다는 판단은 선수와 코치가 해요.
# ---------------------------------------------------------------------------
def _swing_cards(cur: dict, prev: dict) -> list[dict]:
    cards = []
    d = compute_deltas(cur, prev, "bat")
    unchanged = []

    s = d["stride_pct"]
    if s["changed"]:
        p, c = _fmt(s["before"], "%"), _fmt(s["after"], "%")
        word = "넓어졌어요" if s["delta"] > 0 else "좁아졌어요"
        cards.append(_card("change", f"보폭이 {word}",
            f"앞발 착지 때 두 발 사이가 지난번과 달라졌어요 ({p} → {c}). 보폭이 바뀌면 타이밍도 함께 "
            "달라질 수 있어요.", "stride_pct"))
    elif s["delta"] is not None:
        unchanged.append("stride_pct")

    h = d["head_move_pct"]
    if h["changed"]:
        p, c = _fmt(h["before"], "%"), _fmt(h["after"], "%")
        word = "더 많이" if h["delta"] > 0 else "덜"
        cards.append(_card("change", f"머리가 투수 쪽으로 {word} 나갔어요",
            f"준비 자세에서 컨택까지 머리가 움직인 거리가 달라졌어요 ({p} → {c}, 키 대비).", "head_move_pct"))
    elif h["delta"] is not None:
        unchanged.append("head_move_pct")

    v = d["hand_speed"]
    if v["changed"]:
        p, c = _fmt(v["before"], "키/초"), _fmt(v["after"], "키/초")
        if v["delta"] > 0:
            cards.append(_card("change", "손 속도가 빨라졌어요",
                f"컨택 무렵 두 손이 움직이는 빠르기가 달라졌어요 ({p} → {c}).", "hand_speed"))
        else:
            cards.append(_card("check", "손 속도가 느려졌어요",
                f"컨택 무렵 두 손이 움직이는 빠르기가 달라졌어요 ({p} → {c}). 피곤할 때도 느려질 수 있으니 "
                "컨디션을 함께 적어 두면 비교에 도움이 돼요. 슬로모션 영상이면 더 정확해요.", "hand_speed"))
    elif v["delta"] is not None:
        unchanged.append("hand_speed")

    x = d["hip_shoulder_sep"]
    if x["changed"]:
        p, c = _fmt(x["before"], "°"), _fmt(x["after"], "°")
        word = "커진" if x["delta"] > 0 else "줄어든"
        cards.append(_card("check", f"상·하체 분리가 {word} 것 같아요",
            f"앞발 착지 순간 골반과 어깨가 비틀린 정도가 달라졌어요 ({p} → {c}). " + ESTIMATE_NOTE,
            "hip_shoulder_sep"))
    elif x["delta"] is not None:
        unchanged.append("hip_shoulder_sep")

    if unchanged:
        names = ", ".join(SWING_METRIC_INFO[k]["label"] for k in unchanged)
        cards.append(_card("keep", "비슷하게 유지된 지표", f"지난번과 큰 차이가 없어요: {names}."))
    return cards
