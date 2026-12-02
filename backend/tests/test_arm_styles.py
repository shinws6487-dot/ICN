"""투구폼(오버핸드·쓰리쿼터·사이드암·언더핸드) 테스트.

투구폼은 '지면 기준 팔 각도'(포수 쪽에서 본 어깨→공 선과 지면의 각도)로 나눠요.
  오버핸드 45° 이상 / 쓰리쿼터 20~45° / 사이드암 0~20° / 언더핸드 0° 미만
3D 마네킹(app/mannequin.py)은 정답 3D 좌표를 알아서 '진짜 지면 기준 각도'를 계산할 수 있어요.
그걸로
- 핵심 순간 4개가 투구폼과 상관없이 잘 잡히는지
- 옆 영상으로 추정한 팔 각도(arm_angle)가 진짜 각도와 가까운지, 투구폼 판별이 맞는지
- 환산표(ARM_ANGLE_TABLE)가 마네킹과 아직 맞는지
- 피드백·이전 기록 고르기가 투구폼을 고려하는지 확인해요.
"""
import numpy as np
import pytest

from app import mannequin, worker
from app.analysis import (ARM_ANGLE_TABLE, OVERHAND_MIN, SIDEARM_MIN, THREE_QUARTER_MIN, Sides,
                          analyze, arm_height, classify_arm_style, estimate_arm_angle, prepare)
from app.feedback import _ro, build_comparison, build_feedback, style_change_card
from app.mannequin import (FOREARM, UPPER_ARM, PitchSpec, ground_truth, lean_for_drop, make_bodies,
                           to_sequence, true_arm_angle)
from helpers import make_video, new_client, signup, upload

STYLES = ["over", "three_quarter", "side", "under"]
# 투구폼마다 지면 기준 팔 각도 구간
BANDS = {"over": (OVERHAND_MIN, 90), "three_quarter": (THREE_QUARTER_MIN, OVERHAND_MIN),
         "side": (SIDEARM_MIN, THREE_QUARTER_MIN), "under": (-90, SIDEARM_MIN)}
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
    assert r["quality"]["arm_style"] == style, (VARIANTS[variant], r["metrics"]["arm_angle"])


def test_mannequin_styles_sit_inside_the_user_definitions():
    """마네킹 4가지 폼의 '진짜' 지면 기준 각도가 정의한 구간 안, 경계에서 8° 이상 떨어져 있어야 해요."""
    for style in STYLES:
        lo, hi = BANDS[style]
        true = true_arm_angle(PitchSpec(arm_style=style))
        assert lo + 8 <= true <= hi - 8, (style, true)


def test_estimated_arm_angle_is_close_to_truth(results):
    """정확히 옆·60fps 는 1° 안, 카메라 15°·좌투는 6° 안.
    30fps 는 12° 안: 팔이 높을수록 환산표가 가팔라서(팔 높이 1° → 지면 각도 3~6°) 작은 오차가 커져요.
    그래서 30fps 영상에는 '슬로모션으로 찍어 주세요' 안내를 붙여요."""
    limits = {0: 1.0, 1: 12.0, 2: 6.0, 3: 6.0}
    for (style, i), (spec, _, r) in results.items():
        err = abs(r["metrics"]["arm_angle"] - true_arm_angle(spec))
        assert err <= limits[i], (style, VARIANTS[i], r["metrics"]["arm_angle"])


def test_conversion_table_still_matches_the_mannequin(monkeypatch):
    """환산표는 마네킹으로 만들었어요. 마네킹 동작을 바꾸면 이 테스트가 알려 줘요 (표를 다시 만들어야 해요).
    표를 만들 때처럼 팔을 내려 가며 다시 재서, 표로 바꾼 값이 진짜 각도와 2° 안인지 봐요."""
    for drop in (-15, 0, 20, 40, 60, 80, 100):
        monkeypatch.setitem(mannequin.ARM_STYLES, "test", {"arm_drop": float(drop), "lean": lean_for_drop(drop)})
        spec = PitchSpec(arm_style="test")
        r = analyze(to_sequence(make_bodies(spec), spec), "R")
        assert abs(r["metrics"]["arm_angle"] - true_arm_angle(spec)) <= 2.0, (drop, r["metrics"]["arm_angle"])


def test_conversion_table_goes_up_and_stays_in_range():
    xs = [x for x, _ in ARM_ANGLE_TABLE]
    ys = [y for _, y in ARM_ANGLE_TABLE]
    assert xs == sorted(xs) and ys == sorted(ys)          # 팔이 높을수록 각도도 커요
    assert estimate_arm_angle(-200) == -90 and estimate_arm_angle(200) == 90
    assert estimate_arm_angle(-30) < ys[0]                # 표 밖도 끝 기울기로 이어져요


def test_classify_uses_the_user_boundaries():
    assert classify_arm_style(45) == "over" and classify_arm_style(44.9) == "three_quarter"
    assert classify_arm_style(20) == "three_quarter" and classify_arm_style(19.9) == "side"
    assert classify_arm_style(0) == "side" and classify_arm_style(-0.1) == "under"


def test_arm_height_uses_only_the_throwing_phase():
    spec = PitchSpec(arm_style="side")
    seq = to_sequence(make_bodies(spec), spec)
    r = analyze(seq, "R")
    img = prepare(seq)[0]
    moments = {k: v["frame"] for k, v in r["moments"].items()}
    h = arm_height(img, Sides.for_hand("R"), moments, r["quality"]["body_height_px"])
    assert h == pytest.approx(r["quality"]["arm_height"], abs=0.05)
    assert estimate_arm_angle(h) == pytest.approx(r["metrics"]["arm_angle"], abs=0.05)


def test_low_fps_gets_a_filming_tip(results):
    assert any("슬로모션" in w for w in results["over", 1][2]["quality"]["warnings"])
    assert not any("슬로모션" in w for w in results["over", 0][2]["quality"]["warnings"])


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
METRICS = {"stride_pct": 75.0, "hip_shoulder_sep": 30.0, "trunk_tilt": 25.0, "arm_angle": 40.0}


def test_particle_matches_the_last_letter():
    assert _ro("사이드암") == "사이드암으로"
    assert _ro("오버핸드") == "오버핸드로"
    assert _ro("언더핸드") == "언더핸드로"
    assert _ro("쓰리쿼터") == "쓰리쿼터로"


def test_style_change_becomes_first_check_card():
    cards = build_feedback({**METRICS, "arm_angle": 5.0}, METRICS,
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
