// 화면에 쓰는 이름표와 숫자 형식을 한곳에 모았어요.
// 영상 종류(kind): pitch 투구 / bat 타격. 종류마다 핵심 순간·지표가 달라서 ...For(kind) 함수로 골라 써요.

export const VIDEO_KINDS = { pitch: '투구', bat: '타격' }

// 투구 핵심 순간 (backend/app/analysis.py 의 MOMENT_KEYS 와 같은 순서)
export const MOMENTS = [
  { key: 'leg_lift', label: '다리 들기' },
  { key: 'foot_plant', label: '발 착지' },
  { key: 'max_er', label: '팔 최대 젖힘' },
  { key: 'release', label: '릴리스' },
]

// 타격 핵심 순간 (backend/app/batting.py 의 SWING_MOMENT_KEYS 와 같은 순서)
export const SWING_MOMENTS = [
  { key: 'load', label: '로드' },
  { key: 'foot_plant', label: '앞발 착지' },
  { key: 'contact', label: '컨택' },
  { key: 'follow', label: '팔로스루' },
]

export const momentsFor = (kind) => (kind === 'bat' ? SWING_MOMENTS : MOMENTS)

// kind 를 모르면 투구 → 타격 순서로 찾아요 ('발 착지'처럼 둘 다 있는 건 투구 이름)
export const momentLabel = (key, kind) =>
  momentsFor(kind).find((m) => m.key === key)?.label ??
  [...MOMENTS, ...SWING_MOMENTS].find((m) => m.key === key)?.label ??
  key

// estimated: 옆 영상으로는 안 보이는 깊이를 추정한 지표 → 화면에 '추정' 표시 (backend/app/feedback.py 와 같게)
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
    estimated: true,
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
    key: 'arm_angle',
    label: '팔 각도 (지면 기준)',
    short: '팔 각도',
    unit: '°',
    moment: 'release',
    threshold: 5,
    estimated: true,
    help:
      '포수 쪽에서 봤을 때 릴리스 순간 어깨→공 선이 지면과 이루는 각도를 옆 영상으로 추정한 값이에요. ' +
      '45° 이상 오버핸드, 20~45° 쓰리쿼터, 0~20° 사이드암, 0° 미만 언더핸드.',
  },
]

// 타격 지표 (backend/app/batting.py, feedback.py 의 SWING_METRIC_INFO 와 같게)
export const SWING_METRICS = [
  {
    key: 'stride_pct',
    label: '보폭 (키 대비)',
    short: '보폭',
    unit: '%',
    moment: 'foot_plant',
    threshold: 3,
    help: '앞발 착지 순간 두 발 사이 거리를 키로 나눈 값이에요.',
  },
  {
    key: 'head_move_pct',
    label: '머리 이동 (키 대비)',
    short: '머리 이동',
    unit: '%',
    moment: 'contact',
    threshold: 3,
    help: '준비 자세에서 컨택까지 머리가 투수 쪽으로 나간 거리를 키로 나눈 값이에요. 뒤로 가면 음수예요.',
  },
  {
    key: 'hand_speed',
    label: '손 속도',
    short: '손 속도',
    unit: '키/초',
    moment: 'contact',
    threshold: 0.3,
    help: '컨택 무렵 두 손의 빠르기예요. 1.0은 1초에 내 키만큼 움직이는 빠르기예요. 배트 속도는 재지 못해요.',
  },
  {
    key: 'hip_shoulder_sep',
    label: '상·하체 분리 각도',
    short: '상·하체 분리',
    unit: '°',
    moment: 'foot_plant',
    threshold: 5,
    estimated: true,
    help: '앞발 착지 순간 골반과 어깨가 비틀린 각도예요. 3D 추정치라 카메라 각도에 민감해요.',
  },
]

export const metricsFor = (kind) => (kind === 'bat' ? SWING_METRICS : METRICS)

export const TAGS = {
  change: { label: '달라졌어요', className: 'tag tag-change' },
  keep: { label: '유지돼요', className: 'tag tag-keep' },
  check: { label: '살펴볼 점', className: 'tag tag-check' },
}

// 투구는 우투·좌투, 타격은 우타·좌타
export const handLabel = (hand, kind) =>
  kind === 'bat' ? (hand === 'L' ? '좌타' : '우타') : hand === 'L' ? '좌투' : '우투'

// 투구폼: 분석할 때 팔 높이로 자동 판별해요 (backend/app/analysis.py 의 ARM_STYLES 와 같은 이름).
// 투구폼 판별 전에 만든 예전 기록은 값이 없어요.
export const ARM_STYLES = { over: '오버핸드', three_quarter: '쓰리쿼터', side: '사이드암', under: '언더핸드' }
export const armStyleLabel = (key) => ARM_STYLES[key] ?? null

// 분석 신뢰도: 이 영상으로 잰 값을 얼마나 믿어도 되는지 (backend/app/reliability.py)
export const RELIABILITY = { high: '높음', medium: '보통', low: '낮음' }

// 컨디션: 업로드할 때 고른 피로도 (backend/app/feedback.py 의 FATIGUE 와 같게)
export const FATIGUE = { good: '좋음', normal: '보통', tired: '피곤' }

// "40구째 · 피곤 · 통증 있음"처럼 컨디션을 한 줄로. 적은 게 없으면 빈 문자열.
export function conditionLabel(c) {
  if (!c) return ''
  return [c.pitch_count ? `${c.pitch_count}구째` : null, FATIGUE[c.fatigue] ?? null, c.pain ? '통증 있음' : null]
    .filter(Boolean)
    .join(' · ')
}

// 목록에 쓰는 한 줄 이름: 투구는 "직구 · 사이드암"(구종 + 투구폼), 타격은 "타격"
export const pitchLabel = (a) =>
  a.kind === 'bat' ? '타격' : [a.pitch_type, armStyleLabel(a.arm_style)].filter(Boolean).join(' · ')

export function formatDate(iso) {
  const d = new Date(iso)
  return `${d.getMonth() + 1}월 ${d.getDate()}일`
}

export function shortDate(iso) {
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}.${pad(d.getDate())}`
}

// 손 속도(키/초)처럼 작은 값은 소수 한 자리까지, 나머지는 정수로 보여 줘요.
const decimals = (unit) => (unit === '키/초' ? 1 : 0)

export function formatValue(value, unit) {
  if (value === null || value === undefined) return '-'
  return `${value.toFixed(decimals(unit))}${unit}`
}

export function formatDelta(delta, unit) {
  if (delta === null || delta === undefined) return '-'
  const r = Number(delta.toFixed(decimals(unit)))
  if (r === 0) return '0'
  return `${r > 0 ? '+' : '−'}${Math.abs(r).toFixed(decimals(unit))}${unit}`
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

// 과제 마감: "D-3", "오늘 마감", "마감 지남" (마감일이 없으면 빈 문자열)
export function dueLabel(dueDate) {
  if (!dueDate) return ''
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const due = new Date(`${dueDate}T00:00:00`)
  const days = Math.round((due - today) / 86400000)
  if (days < 0) return '마감 지남'
  if (days === 0) return '오늘 마감'
  return `D-${days}`
}

// "방금 전", "5분 전", "3시간 전", "2일 전", 그보다 오래되면 날짜
export function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return '방금 전'
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)}일 전`
  return formatDate(iso)
}
