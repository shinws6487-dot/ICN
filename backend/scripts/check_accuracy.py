"""실제 투구 영상으로 분석이 잘 되는지 확인하는 도구.

영상을 넣으면 HTML 리포트를 만들어요. 리포트에서 볼 수 있는 것:
- 자동으로 찾은 핵심 순간 4개와 그 앞뒤 3프레임 (뼈대 그림 포함)
- 동작 구간의 모든 프레임 (프레임 번호 표시) → 여기서 '정답 프레임'을 직접 고를 수 있어요
- 앞무릎·앞발목 높이, 손목 속도 그래프 → 순간이 왜 그 프레임으로 잡혔는지 알 수 있어요
- 왼쪽·오른쪽 관절이 뒤바뀐 프레임 경고
- (정답 파일이 있으면) 자동 결과와 정답의 차이(ms)와 영상 전체 평균

사용법 (backend 폴더에서)
  python scripts/check_accuracy.py 영상.mp4 --hand R
  python scripts/check_accuracy.py 영상폴더              ← 폴더 안 영상 전부
  python scripts/check_accuracy.py 영상폴더 --labels 영상폴더/labels.json

정답 파일(labels.json) 모양 — 리포트 맨 아래에 지금 결과로 채운 틀이 있어서 복사해 고치면 돼요.
  {
    "pitch1.mp4": {"hand": "R", "arm_style": "side", "leg_lift": 41, "foot_plant": 63, "max_er": 70, "release": 73}
  }
  모르는 순간은 null 로 두면 비교에서 빠져요.
  arm_style(투구폼)은 over 오버핸드 / three_quarter 쓰리쿼터 / side 사이드암 / under 언더핸드. 적어 두면 자동 판별과 비교해요.

관절 인식은 오래 걸려서 결과를 data/accuracy/cache 에 저장해 둬요.
analysis.py 를 고친 뒤 다시 돌리면 인식은 건너뛰고 몇 초 만에 리포트가 나와요.
(영상 파일이 바뀌면 자동으로 다시 인식해요. 강제로 다시 하려면 --no-cache)
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.accuracy import (DEFAULT_TOLERANCE_MS, compare_to_labels, find_side_swaps,  # noqa: E402
                          signal_traces, summarize)
from app.analysis import ARM_STYLES, MOMENT_KEYS, AnalysisError, analyze  # noqa: E402
from app.config import ALLOWED_EXTENSIONS, DATA_DIR  # noqa: E402
from app.pose import PoseError, PoseSequence, extract_pose  # noqa: E402
from app.render import draw_skeleton  # noqa: E402

OUT_DIR = DATA_DIR / "accuracy"   # data 폴더 안이라 git 에 올라가지 않아요 (개인 영상 보호)

MOMENT_NAMES = {"leg_lift": "다리 들기", "foot_plant": "발 착지", "max_er": "팔 최대 젖힘", "release": "릴리스"}
MOMENT_COLORS = {"leg_lift": "#2a9d8f", "foot_plant": "#e9c46a", "max_er": "#f4a261", "release": "#e76f51"}
METRIC_NAMES = {"stride_pct": "보폭(키 대비 %)", "hip_shoulder_sep": "상·하체 분리(°)",
                "trunk_tilt": "몸통 기울기(°)", "arm_angle": "팔 각도 지면기준(°)"}


# ---------------------------------------------------------------------------
# 관절 인식 (캐시 사용)
# ---------------------------------------------------------------------------
def load_pose(video: Path, use_cache: bool) -> PoseSequence:
    """관절 인식 결과를 캐시에서 읽거나, 없으면 새로 인식해서 저장해요."""
    st = video.stat()
    # 파일 크기·수정 시각을 이름에 넣어서, 영상이 바뀌면 캐시를 새로 만들게 해요.
    cache = OUT_DIR / "cache" / f"{video.stem}_{st.st_size}_{int(st.st_mtime)}.npz"
    if use_cache and cache.exists():
        d = np.load(cache)
        return PoseSequence(fps=float(d["fps"]), width=int(d["width"]), height=int(d["height"]),
                            img=d["img"], vis=d["vis"], world=d["world"])

    print(f"  관절 인식 중… (영상 길이에 따라 수십 초 걸려요)")
    t0 = time.monotonic()
    seq = extract_pose(video)
    print(f"  관절 인식 끝: {seq.n_frames}프레임, {time.monotonic() - t0:.1f}초")
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, fps=seq.fps, width=seq.width, height=seq.height,
                        img=seq.img, vis=seq.vis, world=seq.world)
    return seq


# ---------------------------------------------------------------------------
# 프레임 이미지
# ---------------------------------------------------------------------------
def to_data_uri(img: np.ndarray) -> str:
    """이미지를 HTML 에 바로 넣을 수 있는 글자(base64)로 바꿔요. 그래서 리포트가 파일 하나로 끝나요."""
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode() if ok else ""


def thumbnail(frame: np.ndarray, landmarks: np.ndarray, index: int, height: int) -> str:
    img = draw_skeleton(frame, landmarks.tolist())
    scale = height / img.shape[0]
    img = cv2.resize(img, (max(1, int(img.shape[1] * scale)), height), interpolation=cv2.INTER_AREA)
    cv2.rectangle(img, (0, 0), (60, 22), (0, 0, 0), -1)
    cv2.putText(img, str(index), (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return to_data_uri(img)


def collect_thumbnails(video: Path, seq: PoseSequence, small: set[int], big: set[int]) -> tuple[dict, dict]:
    """영상을 처음부터 한 장씩 읽으며 필요한 프레임만 작은/큰 그림으로 만들어요.

    중간으로 건너뛰기(CAP_PROP_POS_FRAMES)는 영상 형식에 따라 프레임이 어긋날 수 있어서,
    관절 인식할 때와 똑같이 처음부터 순서대로 읽어요. 그래야 프레임 번호가 정확히 맞아요.
    """
    small_imgs, big_imgs = {}, {}
    last = max(small | big, default=-1)
    cap = cv2.VideoCapture(str(video))
    i = 0
    while i <= last:
        ok, frame = cap.read()
        if not ok:
            break
        if i < seq.n_frames:
            if i in small:
                small_imgs[i] = thumbnail(frame, seq.img[i], i, 170)
            if i in big:
                big_imgs[i] = thumbnail(frame, seq.img[i], i, 300)
        i += 1
    cap.release()
    return small_imgs, big_imgs


# ---------------------------------------------------------------------------
# 그래프 (SVG)
# ---------------------------------------------------------------------------
def svg_chart(values: list[float], title: str, unit: str, moments: dict, labels: dict) -> str:
    """신호 하나를 선 그래프로 그리고, 찾은 순간(실선)과 정답(점선)을 세로선으로 표시해요."""
    w, h, pad = 900, 120, 24
    n = len(values)
    if n < 2:
        return ""
    vmax = max(max(values), 1e-6)
    vmin = min(min(values), 0)

    def x(i): return pad + (w - 2 * pad) * i / (n - 1)
    def y(v): return h - pad - (h - 2 * pad) * (v - vmin) / (vmax - vmin)

    points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(values))
    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart">',
             f'<text x="{pad}" y="14" class="ct">{html.escape(title)} (최대 {vmax:.1f}{unit})</text>',
             f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" stroke="#ccc"/>']
    for key, f in moments.items():
        parts.append(f'<line x1="{x(f):.1f}" y1="18" x2="{x(f):.1f}" y2="{h - pad}" '
                     f'stroke="{MOMENT_COLORS[key]}" stroke-width="2"><title>{MOMENT_NAMES[key]} {f}</title></line>')
    for key, f in labels.items():
        if key in MOMENT_COLORS and f is not None:
            parts.append(f'<line x1="{x(f):.1f}" y1="18" x2="{x(f):.1f}" y2="{h - pad}" stroke="{MOMENT_COLORS[key]}" '
                         f'stroke-width="2" stroke-dasharray="4 3"><title>정답 {MOMENT_NAMES[key]} {f}</title></line>')
    parts.append(f'<polyline points="{points}" fill="none" stroke="#264653" stroke-width="1.5"/>')
    for i in range(0, n, max(1, n // 10)):
        parts.append(f'<text x="{x(i):.1f}" y="{h - 6}" class="tick">{i}</text>')
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 영상 한 개 확인
# ---------------------------------------------------------------------------
def check_video(video: Path, hand: str, labels: dict, use_cache: bool, tolerance: float) -> dict:
    print(f"▶ {video.name} (hand={hand})")
    seq = load_pose(video, use_cache)
    report = {"name": video.name, "hand": hand, "fps": seq.fps, "size": f"{seq.width}×{seq.height}",
              "frames": seq.n_frames, "labels": labels}

    try:
        result = analyze(seq, hand)
    except AnalysisError as e:
        report["error"] = str(e)
        print(f"  분석 실패: {e}")
        # 실패해도 어디가 문제인지 보이게, 영상 전체에서 골고루 프레임을 보여 줘요.
        step = max(1, seq.n_frames // 120)
        report["small"], _ = collect_thumbnails(video, seq, set(range(0, seq.n_frames, step)), set())
        return report

    moments = {k: v["frame"] for k, v in result["moments"].items()}
    body_h = result["quality"]["body_height_px"]
    report.update(moments=moments, metrics=result["metrics"], quality=result["quality"],
                  traces=signal_traces(seq, hand, body_h), swaps=find_side_swaps(seq, body_h))
    report["compare"] = compare_to_labels(moments, labels, seq.fps, tolerance) if labels else {}

    # 동작 구간(다리 들기 조금 전 ~ 릴리스 조금 뒤) 전체 + 정답 프레임 주변까지 보여 줘요.
    marks = list(moments.values()) + [v for k, v in labels.items() if k in MOMENT_KEYS and v is not None]
    lo = max(0, min(marks) - int(0.3 * seq.fps))
    hi = min(seq.n_frames - 1, max(marks) + int(0.25 * seq.fps))
    small = set(range(lo, hi + 1))
    big = {f + d for f in moments.values() for d in range(-3, 4) if 0 <= f + d < seq.n_frames}
    report["small"], report["big"] = collect_thumbnails(video, seq, small, big)

    for key, f in moments.items():
        c = report["compare"].get(key)
        extra = f"  정답 {c['label']} → 차이 {c['diff_frames']:+d}프레임 ({c['diff_ms']:+.0f}ms) " \
                f"{'OK' if c['ok'] else '확인 필요'}" if c else ""
        print(f"  {MOMENT_NAMES[key]:<8} {f:>4}{extra}")
    truth = labels.get("metrics") or {}
    for key, name in METRIC_NAMES.items():
        got, want = result["metrics"].get(key), truth.get(key)
        if got is not None and want is not None:
            print(f"  {name:<14} {got:>6}  정답 {want:>6}  차이 {got - want:+.1f}")
    style, want_style = result["quality"]["arm_style"], labels.get("arm_style")
    print(f"  투구폼        {ARM_STYLES[style]} (팔 높이 {result['quality']['arm_height']}°)"
          + (f"  정답 {ARM_STYLES[want_style]} {'OK' if style == want_style else '확인 필요'}" if want_style else ""))
    n_swaps = sum(len(v) for v in report["swaps"].values())
    if n_swaps:
        print(f"  ⚠ MediaPipe 원본 좌우 뒤바뀜 의심 {n_swaps}곳: {report['swaps']}")
    print(f"  좌우 바로잡은 프레임: {result['quality'].get('swap_fixed_frames', 0)}개")
    return report


# ---------------------------------------------------------------------------
# HTML 리포트
# ---------------------------------------------------------------------------
CSS = """
body{font-family:system-ui,'Malgun Gothic',sans-serif;margin:24px;color:#222;max-width:1200px}
h1{font-size:22px} h2{font-size:18px;margin-top:40px;border-top:2px solid #264653;padding-top:16px}
h3{font-size:15px;margin:18px 0 6px}
table{border-collapse:collapse;margin:8px 0} td,th{border:1px solid #ddd;padding:4px 10px;font-size:13px;text-align:center}
.ok{color:#2a9d8f;font-weight:bold} .bad{color:#e76f51;font-weight:bold}
.warn{background:#fff4e5;border-left:4px solid #f4a261;padding:6px 10px;margin:4px 0;font-size:13px}
.err{background:#fdecea;border-left:4px solid #e76f51;padding:8px 12px}
.strip{display:flex;gap:4px;overflow-x:auto;padding-bottom:4px}
.strip img{border:3px solid transparent;border-radius:4px}
.strip img.center{border-color:var(--c)}
.grid{display:flex;flex-wrap:wrap;gap:3px}
.grid img{border:2px solid transparent;border-radius:3px}
.grid img.m{border-color:var(--c)}
.chart{width:100%;max-width:900px;display:block;margin:4px 0}
.ct{font-size:12px;fill:#264653} .tick{font-size:10px;fill:#888;text-anchor:middle}
.legend span{display:inline-block;margin-right:14px;font-size:13px}
.legend i{display:inline-block;width:14px;height:4px;margin-right:4px;vertical-align:middle}
textarea{width:100%;max-width:900px;height:260px;font-family:Consolas,monospace;font-size:13px}
.note{color:#666;font-size:13px}
"""


def render_video_section(r: dict) -> str:
    e = html.escape
    out = [f'<h2 id="{e(r["name"])}">{e(r["name"])}</h2>',
           f'<p class="note">{r["hand"]}투 · {r["fps"]:.1f}fps · {r["size"]} · {r["frames"]}프레임</p>']
    if "error" in r:
        out.append(f'<div class="err">분석 실패: {e(r["error"])}</div>')
        out.append('<h3>영상 전체 (골고루 뽑은 프레임)</h3><div class="grid">')
        out += [f'<img src="{src}">' for _, src in sorted(r["small"].items())]
        out.append("</div>")
        return "\n".join(out)

    q = r["quality"]
    out.append(f'<p class="note">사람 인식률 {q["detected_rate"] * 100:.0f}% · 핵심 순간 관절 보임 정도 '
               f'{q["key_visibility"]:.2f} · 던지는 방향 {"오른쪽 →" if q["direction"] > 0 else "← 왼쪽"} · '
               f'키 {q["body_height_px"]:.0f}px</p>')
    want_style = r["labels"].get("arm_style")
    style_check = (f' · 정답 {ARM_STYLES[want_style]} '
                   f'<span class="{"ok" if want_style == q["arm_style"] else "bad"}">'
                   f'{"OK" if want_style == q["arm_style"] else "확인 필요"}</span>' if want_style else "")
    out.append(f'<p class="note">투구폼 {ARM_STYLES[q["arm_style"]]} (팔 높이 {q["arm_height"]}°){style_check}</p>')
    for w in q["warnings"]:
        out.append(f'<div class="warn">{e(w)}</div>')
    if q.get("swap_fixed_frames"):
        out.append(f'<p class="note">분석할 때 좌우 뒤바뀜을 바로잡은 프레임: {q["swap_fixed_frames"]}개</p>')
    for joint, frames in r["swaps"].items():
        if frames:
            out.append(f'<div class="warn">MediaPipe 원본에서 {joint} 좌우 뒤바뀜 의심 프레임: '
                       f'{", ".join(map(str, frames[:20]))}{" …" if len(frames) > 20 else ""}'
                       f' — 분석에서 바로잡지만, 이 근처는 한 번 더 눈으로 확인해 보세요.</div>')

    # 순간 + 정답 비교 표
    out.append("<table><tr><th>순간</th><th>찾은 프레임</th><th>정답</th><th>차이</th><th>판정</th></tr>")
    for key in MOMENT_KEYS:
        c = r["compare"].get(key)
        cells = (f"<td>{c['label']}</td><td>{c['diff_frames']:+d}프레임 ({c['diff_ms']:+.0f}ms)</td>"
                 f"<td class='{'ok' if c['ok'] else 'bad'}'>{'OK' if c['ok'] else '확인 필요'}</td>"
                 if c else "<td>-</td><td>-</td><td>-</td>")
        out.append(f"<tr><td style='color:{MOMENT_COLORS[key]}'>■ {MOMENT_NAMES[key]}</td>"
                   f"<td>{r['moments'][key]}</td>{cells}</tr>")
    out.append("</table>")

    # 지표 표. 정답 파일에 "metrics" 가 있으면(3D 마네킹 영상) 정답과 차이도 보여 줘요.
    truth = r["labels"].get("metrics") or {}
    rows = [("자동", r["metrics"])]
    if truth:
        rows.append(("정답", truth))
        rows.append(("차이", {k: (round(r["metrics"][k] - truth[k], 1)
                                if r["metrics"].get(k) is not None and truth.get(k) is not None else None)
                             for k in METRIC_NAMES}))
    out.append("<table><tr><th></th>" + "".join(f"<th>{n}</th>" for n in METRIC_NAMES.values()) + "</tr>" +
               "".join(f"<tr><th>{name}</th>" + "".join(f"<td>{vals.get(k)}</td>" for k in METRIC_NAMES) + "</tr>"
                       for name, vals in rows) + "</table>")

    # 그래프
    out.append('<h3>신호 그래프</h3><p class="legend">' +
               "".join(f'<span><i style="background:{MOMENT_COLORS[k]}"></i>{MOMENT_NAMES[k]}</span>' for k in MOMENT_KEYS) +
               '<span class="note">실선 = 자동, 점선 = 정답</span></p>')
    t = r["traces"]
    out.append(svg_chart(t["knee_h"], "앞무릎 높이 → 가장 높은 곳이 '다리 들기'", "%", r["moments"], r["labels"]))
    out.append(svg_chart(t["ankle_h"], "앞발목 높이 → 바닥으로 내려와 멈춘 곳이 '발 착지'", "%", r["moments"], r["labels"]))
    out.append(svg_chart(t["wrist_v"], "손목 속도(키/초) → 정점 바로 뒤가 '릴리스'", "", r["moments"], r["labels"]))

    # 순간별 앞뒤 3프레임
    for key in MOMENT_KEYS:
        f = r["moments"][key]
        out.append(f'<h3 style="color:{MOMENT_COLORS[key]}">{MOMENT_NAMES[key]} — 프레임 {f} (가운데) 앞뒤 3장</h3>'
                   f'<div class="strip" style="--c:{MOMENT_COLORS[key]}">')
        for i in range(f - 3, f + 4):
            if i in r["big"]:
                out.append(f'<img src="{r["big"][i]}" class="{"center" if i == f else ""}" title="프레임 {i}">')
        out.append("</div>")

    # 동작 구간 전체
    frame_color = {f: MOMENT_COLORS[k] for k, f in r["moments"].items()}
    out.append('<h3>동작 구간 전체 프레임 — 정답 프레임을 여기서 골라 주세요 (색 테두리 = 자동으로 찾은 순간)</h3>'
               '<div class="grid">')
    for i, src in sorted(r["small"].items()):
        c = frame_color.get(i)
        out.append(f'<img src="{src}" title="프레임 {i}"' + (f' class="m" style="--c:{c}"' if c else "") + ">")
    out.append("</div>")
    return "\n".join(out)


def render_report(reports: list[dict], tolerance: float) -> str:
    e = html.escape
    parts = [f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><title>분석 정확도 확인</title>"
             f"<style>{CSS}</style></head><body>",
             f"<h1>분석 정확도 확인 리포트</h1><p class='note'>{time.strftime('%Y-%m-%d %H:%M')} · "
             f"영상 {len(reports)}개 · 허용 오차 ±{tolerance:.0f}ms</p>"]

    comps = [r["compare"] for r in reports if r.get("compare")]
    if comps:
        s = summarize(comps)
        parts.append("<h3>정답과 비교 (영상 전체)</h3><table><tr><th>순간</th><th>맞음</th><th>평균 오차</th>"
                     "<th>최대 오차</th><th>버릇 (+ 늦게 / − 일찍)</th></tr>")
        for key, v in s.items():
            parts.append(f"<tr><td>{MOMENT_NAMES[key]}</td><td>{v['ok']} / {v['count']}</td>"
                         f"<td>{v['mean_abs_ms']}ms</td><td>{v['max_abs_ms']}ms</td><td>{v['mean_signed_ms']:+}ms</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p class='note'>정답 파일(labels.json)이 없어서 자동 결과만 보여 줘요. "
                     "맨 아래 틀을 복사해 정답 프레임을 적어 주세요.</p>")

    parts.append("<p>" + " · ".join(f'<a href="#{e(r["name"])}">{e(r["name"])}</a>'
                                   + (" ❌" if "error" in r else "") for r in reports) + "</p>")
    parts += [render_video_section(r) for r in reports]

    # labels.json 틀: 정답이 이미 있으면 그 값, 없으면 자동으로 찾은 값으로 채워요.
    template = {}
    for r in reports:
        base = {k: r.get("moments", {}).get(k) for k in MOMENT_KEYS}
        base.update({k: v for k, v in r["labels"].items() if k in MOMENT_KEYS})
        # 투구폼도 정답을 적어 두면(over / three_quarter / side / under) 자동 판별이 맞는지 같이 확인해요.
        style = r["labels"].get("arm_style") or r.get("quality", {}).get("arm_style")
        template[r["name"]] = {"hand": r["hand"], "arm_style": style, **base}
    parts.append("<h2>labels.json 틀</h2><p class='note'>영상 폴더에 labels.json 으로 저장하고, "
                 "위 프레임 그림을 보며 숫자를 정답으로 고쳐 주세요. 모르면 null.</p>"
                 f"<textarea readonly>{e(json.dumps(template, ensure_ascii=False, indent=2))}</textarea>")
    parts.append("</body></html>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------
def find_videos(paths: list[Path]) -> list[Path]:
    videos = []
    for p in paths:
        if p.is_dir():
            videos += sorted(f for f in p.iterdir() if f.suffix.lower() in ALLOWED_EXTENSIONS)
        elif p.exists():
            videos.append(p)
        else:
            print(f"파일을 찾지 못했어요: {p}")
    return videos


def main() -> None:
    ap = argparse.ArgumentParser(description="투구 영상 분석 정확도 확인 리포트 만들기")
    ap.add_argument("paths", nargs="+", type=Path, help="영상 파일 또는 영상이 든 폴더")
    ap.add_argument("--hand", choices=["R", "L"], default="R", help="던지는 손 (labels.json 에 있으면 그쪽 우선)")
    ap.add_argument("--labels", type=Path, help="정답 파일 (없으면 영상 폴더의 labels.json 을 찾아요)")
    ap.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE_MS, help="허용 오차 ms (기본 50)")
    ap.add_argument("--no-cache", action="store_true", help="관절 인식을 처음부터 다시 해요")
    ap.add_argument("--out", type=Path, default=OUT_DIR / "report.html", help="리포트 저장 위치")
    args = ap.parse_args()

    videos = find_videos(args.paths)
    if not videos:
        sys.exit("확인할 영상이 없어요.")

    label_files = [args.labels] if args.labels else sorted({v.parent / "labels.json" for v in videos})
    all_labels: dict = {}
    for lf in label_files:
        if lf and lf.exists():
            all_labels.update(json.loads(lf.read_text(encoding="utf-8")))
            print(f"정답 파일 읽음: {lf}")

    reports = []
    for v in videos:
        lab = all_labels.get(v.name, {})
        try:
            reports.append(check_video(v, lab.get("hand", args.hand), lab, not args.no_cache, args.tolerance))
        except PoseError as e:
            print(f"  관절 인식 실패: {e}")

    if not reports:
        sys.exit("리포트를 만들 수 있는 영상이 없어요.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_report(reports, args.tolerance), encoding="utf-8")
    print(f"\n리포트 저장: {args.out.resolve()}")


if __name__ == "__main__":
    main()
