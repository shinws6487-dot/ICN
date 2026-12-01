// 화면에 쓰는 이름표와 숫자 형식을 한곳에 모았어요.

export const MOMENTS = [
  { key: 'leg_lift', label: '다리 들기' },
  { key: 'foot_plant', label: '발 착지' },
  { key: 'max_er', label: '팔 최대 젖힘' },
  { key: 'release', label: '릴리스' },
]

export const momentLabel = (key) => MOMENTS.find((m) => m.key === key)?.label ?? key

export const METRICS = [
  {
    key: 'stride_pct',
    label: '보폭 (키 대비)',
    short: '보폭',
    unit: '%',
    moment: 'foot_plant',
    threshold: 3,
    help: '발 착지 순간 두 발 사이 거리를 키로 나눈 값이에요.',
  },
  {
    key: 'hip_shoulder_sep',
    label: '상·하체 분리 각도',
    short: '상·하체 분리',
    unit: '°',
    moment: 'foot_plant',
    threshold: 5,
    help: '발 착지 순간 골반과 어깨가 비틀린 각도예요. 3D 추정치라 카메라 각도에 민감해요.',
  },
  {
    key: 'trunk_tilt',
    label: '몸통 앞 기울기',
    short: '몸통 기울기',
    unit: '°',
    moment: 'release',
    threshold: 4,
    help: '릴리스 순간 몸통이 수직에서 앞으로 기운 각도예요.',
  },
  {
    key: 'arm_slot',
    label: '팔 각도 (암슬롯)',
    short: '팔 각도',
    unit: '°',
    moment: 'release',
    threshold: 4,
    help: '릴리스 순간 어깨→손목 선이 수평에서 올라간 각도예요. 손목이 어깨보다 낮으면 음수예요.',
  },
]

export const TAGS = {
  change: { label: '달라졌어요', className: 'tag tag-change' },
  keep: { label: '유지돼요', className: 'tag tag-keep' },
  check: { label: '살펴볼 점', className: 'tag tag-check' },
}

export const handLabel = (hand) => (hand === 'L' ? '좌투' : '우투')

// 투구폼: 분석할 때 팔 높이로 자동 판별해요 (backend/app/analysis.py 의 ARM_STYLES 와 같은 이름).
// 투구폼 판별 전에 만든 예전 기록은 값이 없어요.
export const ARM_STYLES = { over: '오버핸드', three_quarter: '쓰리쿼터', side: '사이드암', under: '언더핸드' }
export const armStyleLabel = (key) => ARM_STYLES[key] ?? null

// "직구 · 사이드암"처럼 구종 뒤에 투구폼을 붙여요.
export const pitchLabel = (a) => [a.pitch_type, armStyleLabel(a.arm_style)].filter(Boolean).join(' · ')

export function formatDate(iso) {
  const d = new Date(iso)
  return `${d.getMonth() + 1}월 ${d.getDate()}일`
}

export function shortDate(iso) {
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}.${pad(d.getDate())}`
}

export function formatValue(value, unit) {
  if (value === null || value === undefined) return '-'
  return `${Math.round(value)}${unit}`
}

export function formatDelta(delta, unit) {
  if (delta === null || delta === undefined) return '-'
  const r = Math.round(delta)
  if (r === 0) return '0'
  return `${r > 0 ? '+' : '−'}${Math.abs(r)}${unit}`
}

// 이번 값과 이전 값으로 "지난번보다 +6%" 같은 문장을 만들어요.
export function deltaText(metric, value, prevValue) {
  if (prevValue === null || prevValue === undefined) return { text: '첫 기록', changed: false }
  if (value === null || value === undefined) return { text: '계산 못 함', changed: false }
  const d = value - prevValue
  if (Math.abs(d) < metric.threshold) return { text: '지난번과 비슷해요', changed: false }
  return { text: `지난번보다 ${formatDelta(d, metric.unit)}`, changed: true }
}

// ----- 커뮤니티 -----
export const ROLES = {
  owner: { label: '팀장', className: 'role role-owner' },
  coach: { label: '코치', className: 'role role-coach' },
  member: { label: '팀원', className: 'role role-member' },
}

export const KINDS = { academy: '아카데미', club: '동호회' }

// "방금 전", "5분 전", "3시간 전", "2일 전", 그보다 오래되면 날짜
export function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return '방금 전'
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)}일 전`
  return formatDate(iso)
}
