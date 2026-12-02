from app.feedback import build_comparison, build_feedback, compute_deltas

PREV = {"stride_pct": 72.0, "hip_shoulder_sep": 30.0, "trunk_tilt": 26.0, "arm_angle": 52.0}
CUR = {"stride_pct": 78.0, "hip_shoulder_sep": 38.0, "trunk_tilt": 24.0, "arm_angle": 52.5}


def test_first_record_message():
    cards = build_feedback(CUR, None)
    assert cards[0]["title"] == "첫 기록이 저장됐어요"


def test_deltas_and_thresholds():
    d = compute_deltas(CUR, PREV)
    assert d["stride_pct"]["delta"] == 6.0 and d["stride_pct"]["changed"]
    assert d["trunk_tilt"]["delta"] == -2.0 and not d["trunk_tilt"]["changed"]


def test_feedback_cards():
    titles = {c["title"]: c["tag"] for c in build_feedback(CUR, PREV)}
    assert titles["보폭이 넓어졌어요"] == "change"
    assert titles["상·하체 분리가 커진 것 같아요"] == "check"   # 추정 지표는 조심스럽게
    assert titles["팔 각도가 일정해요"] == "keep"
    assert "비슷하게 유지된 지표" in titles


def test_shorter_stride_is_check():
    cards = build_feedback({**CUR, "stride_pct": 60.0}, PREV)
    assert any(c["title"] == "보폭이 좁아졌어요" and c["tag"] == "check" for c in cards)


def test_quality_warnings_become_cards():
    cards = build_feedback(CUR, PREV, {"warnings": ["전신이 안 보여요"]})
    assert cards[-1] == {"tag": "check", "title": "촬영 확인", "body": "전신이 안 보여요", "metric": None}


def test_comparison_notes_hand_mismatch():
    c = build_comparison(PREV, CUR, same_hand=False)
    assert c["notes"] and "우투와 좌투" in c["notes"][0]
    assert c["next_check"]


def test_estimated_metrics_are_never_plain_change():
    """옆 영상으로 추정한 지표(상·하체 분리, 지면 기준 팔 각도)는 오차가 커서
    '달라졌어요'로 단정하지 않고 '살펴볼 점'으로 알려 줘요."""
    from app.feedback import ESTIMATE_NOTE, METRIC_INFO
    estimated = {k for k, v in METRIC_INFO.items() if v["estimated"]}
    assert estimated == {"hip_shoulder_sep", "arm_angle"}
    cur = {**CUR, "hip_shoulder_sep": 50.0, "arm_angle": 30.0}
    for card in build_feedback(cur, PREV):
        if card["metric"] in estimated and card["tag"] != "keep":
            assert card["tag"] == "check" and ESTIMATE_NOTE in card["body"]


def test_old_records_without_arm_angle_are_not_compared():
    """arm_angle 이 생기기 전 기록(arm_slot 만 있음)과는 팔 각도를 비교하지 않아요."""
    old = {"stride_pct": 72.0, "hip_shoulder_sep": 30.0, "trunk_tilt": 26.0, "arm_slot": 46.4}
    d = compute_deltas(CUR, old)
    assert d["arm_angle"]["delta"] is None and not d["arm_angle"]["changed"]
    assert all(c["metric"] != "arm_angle" for c in build_feedback(CUR, old))
