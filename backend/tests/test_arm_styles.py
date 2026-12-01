"""투구폼(오버핸드·쓰리쿼터·사이드암·언더핸드) 테스트.

3D 마네킹(app/mannequin.py)으로 팔 높이만 바꾼 투구를 만들어서
- 핵심 순간 4개가 투구폼과 상관없이 잘 잡히는지
- 투구폼 자동 판별이 맞는지
- 팔 각도(arm_slot)가 언더핸드에서도 말이 되는 값인지
- 피드백·이전 기록 고르기가 투구폼을 고려하는지 확인해요.
"""
import numpy as np
import pytest

from app import mannequin, worker
from app.analysis import (OVERHAND_MIN, THREE_QUARTER_MIN, UNDERHAND_MAX, Sides, analyze,
                          arm_height, classify_arm_style, prepare)
from app.feedback import _ro, build_comparison, build_feedback, style_change_card
from app.mannequin import (FOREARM, UPPER_ARM, PitchSpec, ground_truth, make_bodies,
                           to_sequence)
from helpers import make_video, new_client, signup, upload

STYLES = ["over", "three_quarter", "side", "under"]
# 판별 기준선마다 위·아래 폼: 값이 이 범위 안에 있어야 해요
BANDS = {"over": (OVERHAND_MIN, 90), "three_quarter": (THREE_QUARTER_MIN, OVERHAND_MIN),
         "side": (UNDERHAND_MAX, THREE_QUARTER_MIN), "under": (-90, UNDERHAND_MAX)}
MARGIN = 5   # 기준선에서 이만큼(°)은 떨어져 있어야 해요
# 촬영 조건을 바꿔 가며: 기본(60fps), 일반 동영상(30fps), 카메라를 15° 돌림, 좌투
VARIANTS = [{}, {"fps": 30}, {"camera_yaw": 15}, {"hand": "L"}]


@pytest.fixture(scope="module")
def results():
    out = {}
    for style in STYLES:
        for i, extra in enumerate(VARIANTS):
            spec = PitchSpec(arm_style=style, **extra)
            bodies = make_bodies(spec)
            out[style, i] = (spec, bodies, analyze(to_sequence(bodies, spec), spec.hand))
    return out


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("variant", range(len(VARIANTS)))
def test_moments_found_for_every_arm_style(results, style, variant):
    spec, bodies, r = results[style, variant]
    truth = ground_truth(bodies, spec)
    found = {k: v["frame"] for k, v in r["moments"].items()}
    for key in truth:
        assert abs(found[key] - truth[key]) <= 2, (style, VARIANTS[variant], key, found, truth)


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("variant", range(len(VARIANTS)))
def test_arm_style_is_recognized(results, style, variant):
    _, _, r = results[style, variant]
    assert r["quality"]["arm_style"] == style, (VARIANTS[variant], r["quality"]["arm_height"])


def test_arm_height_has_margin_from_the_boundaries(results):
    """판별 기준선에 너무 붙어 있으면 실제 영상의 작은 흔들림에도 뒤집혀요."""
    for (style, i), (_, _, r) in results.items():
        lo, hi = BANDS[style]
        h = r["quality"]["arm_height"]
        assert lo + MARGIN <= h <= hi - MARGIN, (style, VARIANTS[i], h)


def test_arm_slot_stays_in_range_and_follows_arm_height(results):
    """예전 계산은 언더핸드에서 손목이 어깨보다 뒤에 있으면 -132° 같은 값이 나왔어요."""
    for i in range(len(VARIANTS)):
        slots = [results[s, i][2]["metrics"]["arm_slot"] for s in STYLES]
        assert all(-90 <= v <= 90 for v in slots), slots
        assert slots == sorted(slots, reverse=True), (VARIANTS[i], slots)


def test_overhand_arm_slot_is_unchanged_from_before(results):
    """오버핸드(손목이 어깨보다 앞)는 계산을 바꾸기 전과 같은 값이어야 예전 기록과 비교돼요."""
    _, _, r = results["over", 0]
    assert r["metrics"]["arm_slot"] == pytest.approx(46.4, abs=0.1)


def test_lower_arm_gives_lower_arm_height(monkeypatch):
    """팔을 조금씩 내리면 팔 높이 각도도 계속 내려가야 해요 (중간에 뒤집히면 판별이 흔들려요)."""
    heights = []
    for drop in (0, 15, 30, 45, 60, 90, 120):
        monkeypatch.setitem(mannequin.ARM_STYLES, "test", {"arm_drop": float(drop), "lean": 0.0})
        spec = PitchSpec(arm_style="test")
        seq = to_sequence(make_bodies(spec), spec)
        r = analyze(seq, "R")
        heights.append(r["quality"]["arm_height"])
    assert heights == sorted(heights, reverse=True), heights


def test_arm_height_uses_only_the_throwing_phase():
    spec = PitchSpec(arm_style="side")
    seq = to_sequence(make_bodies(spec), spec)
    r = analyze(seq, "R")
    img = prepare(seq)[0]
    moments = {k: v["frame"] for k, v in r["moments"].items()}
    h = arm_height(img, Sides.for_hand("R"), moments, r["quality"]["body_height_px"])
    assert h == pytest.approx(r["quality"]["arm_height"], abs=0.05)
    assert classify_arm_style(OVERHAND_MIN) == "over"
    assert classify_arm_style((OVERHAND_MIN + THREE_QUARTER_MIN) / 2) == "three_quarter"
    assert classify_arm_style(THREE_QUARTER_MIN) == "three_quarter"
    assert classify_arm_style((THREE_QUARTER_MIN + UNDERHAND_MAX) / 2) == "side"
    assert classify_arm_style(UNDERHAND_MAX) == "under"


@pytest.mark.parametrize("style", ["three_quarter", "side", "under"])
def test_mannequin_arm_keeps_its_length_and_stays_above_ground(style):
    spec = PitchSpec(arm_style=style)
    bodies = make_bodies(spec)
    for a, b, length in [("r_sh", "r_el", UPPER_ARM), ("r_el", "r_wr", FOREARM)]:
        d = [np.linalg.norm(body.j[a] - body.j[b]) for body in bodies]
        assert np.allclose(d, length, atol=1e-6)
    assert min(body.j["r_wr"][1] for body in bodies) > 0.3


# ---------------------------------------------------------------------------
# 피드백
# ---------------------------------------------------------------------------
METRICS = {"stride_pct": 75.0, "hip_shoulder_sep": 30.0, "trunk_tilt": 25.0, "arm_slot": 40.0}


def test_particle_matches_the_last_letter():
    assert _ro("사이드암") == "사이드암으로"
    assert _ro("오버핸드") == "오버핸드로"
    assert _ro("언더핸드") == "언더핸드로"
    assert _ro("쓰리쿼터") == "쓰리쿼터로"


def test_style_change_becomes_first_check_card():
    cards = build_feedback({**METRICS, "arm_slot": 5.0}, METRICS,
                           {"arm_style": "side", "warnings": []}, {"arm_style": "over"})
    assert cards[0]["tag"] == "check"
    assert cards[0]["title"] == "투구폼이 달라 보여요"
    assert "오버핸드에서 이번엔 사이드암으로" in cards[0]["body"]


def test_no_style_card_when_same_or_unknown():
    assert style_change_card({"arm_style": "side"}, {"arm_style": "side"}) is None
    # 투구폼 판별 전에 만든 예전 기록은 비교하지 않아요.
    assert style_change_card({"arm_style": "side"}, {"warnings": []}) is None
    assert style_change_card(None, None) is None


def test_comparison_mentions_style_change_but_keeps_warnings_as_notes():
    c = build_comparison(METRICS, METRICS, {"arm_style": "under"},
                         {"arm_style": "over", "warnings": ["전신이 안 보여요"]})
    titles = [card["title"] for card in c["summary"]]
    assert "투구폼이 달라 보여요" in titles
    assert "촬영 확인" not in titles                 # 주의사항은 카드 대신 notes 로
    assert c["notes"] == ["전신이 안 보여요"]
    assert "언더핸드에서 이번엔 오버핸드로" in c["next_check"]


# ---------------------------------------------------------------------------
# 업로드 → 분석 → 결과 (API)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sequences():
    out = {}
    for style in ("over", "three_quarter", "side"):
        spec = PitchSpec(arm_style=style)
        out[style] = to_sequence(make_bodies(spec), spec)
    return out


def test_api_shows_arm_style_and_prefers_same_style_for_comparison(tmp_path, monkeypatch, sequences):
    video = tmp_path / "pitch.mp4"
    make_video(video)
    current = {"style": "over"}
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: sequences[current["style"]])
    c = new_client()
    signup(c)

    ids = []
    for style in ("over", "side", "three_quarter", "over"):
        current["style"] = style
        r = upload(c, video)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    over1, side, three_q, over2 = (c.get(f"/api/analyses/{i}").json() for i in ids)
    assert over1["arm_style"] == "over" and side["arm_style"] == "side"
    assert three_q["arm_style"] == "three_quarter"
    assert "사이드암에서 이번엔 쓰리쿼터로" in three_q["feedback"][0]["body"]
    # 사이드암 영상은 바로 전 오버핸드와 비교하면서 '투구폼이 달라 보여요'를 알려요.
    assert side["previous"]["id"] == ids[0]
    assert side["feedback"][0]["title"] == "투구폼이 달라 보여요"
    # 두 번째 오버핸드는 더 최근인 쓰리쿼터·사이드암 대신, 같은 폼인 첫 번째 오버핸드와 비교해요.
    assert over2["previous"]["id"] == ids[0]
    assert all(card["title"] != "투구폼이 달라 보여요" for card in over2["feedback"])

    listed = {a["id"]: a["arm_style"] for a in c.get("/api/analyses").json()}
    assert listed == {ids[0]: "over", ids[1]: "side", ids[2]: "three_quarter", ids[3]: "over"}


# ---------------------------------------------------------------------------
# 업로드할 때 투구폼 직접 고르기
# ---------------------------------------------------------------------------
def test_chosen_style_is_used_and_auto_result_is_kept(sequences):
    auto = analyze(sequences["over"], "R")["quality"]
    assert (auto["arm_style"], auto["arm_style_source"], auto["arm_style_auto"]) == ("over", "auto", "over")

    chosen = analyze(sequences["over"], "R", "side")["quality"]
    assert chosen["arm_style"] == "side"
    assert chosen["arm_style_source"] == "user"
    assert chosen["arm_style_auto"] == "over"          # 자동 판별 결과는 참고용으로 남아요
    # 모르는 값은 자동으로 처리해요.
    assert analyze(sequences["over"], "R", "auto")["quality"]["arm_style_source"] == "auto"


def test_upload_with_chosen_arm_style(tmp_path, monkeypatch, sequences):
    video = tmp_path / "pitch.mp4"
    make_video(video)
    current = {"style": "over"}
    monkeypatch.setattr(worker.pose_module, "extract_pose",
                        lambda path, on_progress=None: sequences[current["style"]])
    c = new_client()
    signup(c)

    # 영상은 오버핸드처럼 보여도, 직접 언더핸드를 고르면 언더핸드로 기록해요.
    r = upload(c, video, arm_style="under")
    assert r.status_code == 201, r.text
    assert r.json()["arm_style"] == "under"            # 분석 전에도 고른 값이 보여요
    under = c.get(f"/api/analyses/{r.json()['id']}").json()
    assert under["arm_style"] == "under" and under["chosen_arm_style"] == "under"
    assert under["quality"]["arm_style_source"] == "user"
    assert under["quality"]["arm_style_auto"] == "over"

    # 고르지 않으면(자동) 분석이 끝나기 전엔 투구폼이 비어 있다가, 결과에서 판별돼요.
    current["style"] = "side"
    r2 = upload(c, video)
    assert r2.json()["chosen_arm_style"] == "auto"
    side = c.get(f"/api/analyses/{r2.json()['id']}").json()
    assert side["arm_style"] == "side" and side["quality"]["arm_style_source"] == "auto"
    # 직접 고른 투구폼도 '투구폼이 달라 보여요' 비교에 쓰여요.
    assert side["feedback"][0]["title"] == "투구폼이 달라 보여요"
    assert "언더핸드에서 이번엔 사이드암으로" in side["feedback"][0]["body"]


def test_upload_rejects_unknown_arm_style(tmp_path):
    video = tmp_path / "pitch.mp4"
    make_video(video)
    c = new_client()
    signup(c)
    r = upload(c, video, arm_style="submarine")
    assert r.status_code == 400
    assert "투구폼" in r.json()["detail"]
