// 홈 상단 오른쪽에 걸쳐 보이는 야구공. 앱에서 가장 눈에 띄게 꾸민 곳은 여기 한 군데예요.
// 실밥은 곡선(베지어) 위에 일정한 간격으로 점을 찍고, 곡선에 수직인 짧은 'V' 모양을 그려서 만들어요.

const R = 112 // 공 반지름 (viewBox 0 0 230 230 의 가운데 115,115)

// 3차 베지어 곡선 위의 점과 그 점에서의 진행 방향
function bezier(p0, p1, p2, p3, t) {
  const u = 1 - t
  const pt = (i) => u * u * u * p0[i] + 3 * u * u * t * p1[i] + 3 * u * t * t * p2[i] + t * t * t * p3[i]
  const d = (i) => 3 * u * u * (p1[i] - p0[i]) + 6 * u * t * (p2[i] - p1[i]) + 3 * t * t * (p3[i] - p2[i])
  return { x: pt(0), y: pt(1), dx: d(0), dy: d(1) }
}

// 실밥 하나 = 곡선 양쪽으로 비스듬히 뻗은 짧은 선 두 개 (V 모양)
function stitches(curve, count) {
  const out = []
  for (let k = 1; k < count; k++) {
    const { x, y, dx, dy } = bezier(...curve, k / count)
    const len = Math.hypot(dx, dy) || 1
    const tx = dx / len
    const ty = dy / len // 곡선 방향
    const nx = -ty
    const ny = tx // 곡선에 수직인 방향
    for (const side of [-1, 1]) {
      out.push(
        `M${(x + side * 3 * nx).toFixed(1)},${(y + side * 3 * ny).toFixed(1)} ` +
          `L${(x + side * 9 * nx - 4 * tx).toFixed(1)},${(y + side * 9 * ny - 4 * ty).toFixed(1)}`,
      )
    }
  }
  return out.join(' ')
}

// 야구공의 두 실밥 곡선 (왼쪽·오른쪽이 서로 마주 보며 휘어요)
const LEFT = [[62, 14], [10, 70], [10, 160], [62, 216]]
const RIGHT = [[168, 14], [220, 70], [220, 160], [168, 216]]
const curvePath = ([a, b, c, d]) => `M${a} C${b} ${c} ${d}`

export default function BallSeam({ className }) {
  return (
    <svg viewBox="0 0 230 230" className={className} aria-hidden="true">
      <defs>
        {/* 가죽 공의 둥근 느낌: 왼쪽 위가 밝고 오른쪽 아래가 살짝 어두워요 */}
        <radialGradient id="ball-leather" cx="38%" cy="32%" r="75%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="70%" stopColor="#f1efe6" />
          <stop offset="100%" stopColor="#d9d6c8" />
        </radialGradient>
      </defs>
      <circle cx="115" cy="115" r={R} fill="url(#ball-leather)" />
      {[LEFT, RIGHT].map((c) => (
        <g key={c[0][0]}>
          <path d={curvePath(c)} fill="none" stroke="#c8102e" strokeOpacity="0.35" strokeWidth="1.5" />
          <path d={stitches(c, 16)} fill="none" stroke="#c8102e" strokeWidth="2.4" strokeLinecap="round" />
        </g>
      ))}
    </svg>
  )
}
