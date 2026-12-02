import { useEffect, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { getNotifications } from '../api.js'
import { BackIcon, CompareIcon, HomeIcon, PlusIcon, TeamIcon } from './Icons.jsx'
import { RELIABILITY, ROLES, TAGS, momentsFor } from '../format.js'

// 위쪽 제목 줄: 뒤로 가기 + 제목 + 작은 설명
export function PageHeader({ title, subtitle, backTo = '/', right }) {
  return (
    <header className="page-header">
      <Link to={backTo} className="icon-button" aria-label="뒤로">
        <BackIcon />
      </Link>
      <div className="page-header-text">
        <h1>{title}</h1>
        {subtitle && <span className="muted small">{subtitle}</span>}
      </div>
      {right}
    </header>
  )
}

// 핵심 순간 선택 버튼 4개
// kind: pitch 투구 / bat 타격 — 종류마다 핵심 순간 이름이 달라요
export function MomentChips({ value, onChange, kind }) {
  return (
    <div className="chips" role="group" aria-label="핵심 순간 선택">
      {momentsFor(kind).map((m) => (
        <button
          key={m.key}
          type="button"
          className={`chip ${value === m.key ? 'chip-on' : ''}`}
          aria-pressed={value === m.key}
          onClick={() => onChange(m.key)}
        >
          {m.label}
        </button>
      ))}
    </div>
  )
}

export function FeedbackCard({ card }) {
  const tag = TAGS[card.tag] ?? TAGS.check
  return (
    <article className="card feedback-card">
      <span className={tag.className}>{tag.label}</span>
      <h3>{card.title}</h3>
      <p>{card.body}</p>
    </article>
  )
}

export function Disclaimer({ children }) {
  return (
    <p className="disclaimer">
      {children ?? '분석 결과는 참고용이에요. 통증이 있거나 폼을 크게 바꾸려면 코치나 전문가와 먼저 상의해 주세요.'}
    </p>
  )
}

// 분석 신뢰도: 높음이면 한 줄, 보통·낮음이면 무엇 때문인지 이유까지 보여 줘요.
export function ReliabilityNote({ reliability }) {
  if (!reliability) return null // 신뢰도 기능 전에 분석한 기록
  const { grade, reasons = [] } = reliability
  return (
    <div className={`reliability reliability-${grade}`} role={grade === 'low' ? 'alert' : undefined}>
      <strong className="small">분석 신뢰도 {RELIABILITY[grade]}</strong>
      {grade === 'high' ? (
        <span className="tiny">촬영 조건이 좋아서 이번 숫자를 믿고 비교해도 돼요.</span>
      ) : (
        <>
          <ul className="tiny">
            {reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          {grade === 'low' && (
            <span className="tiny">이 기록은 지표 흐름에서 기본으로 빼서 보여 줘요. 촬영 안내대로 다시 찍어 보세요.</span>
          )}
        </>
      )}
    </div>
  )
}

// 분석 결과는 남아 있는데 영상·장면 이미지 파일이 서버에서 사라진 기록 안내
export function MissingFilesNote({ label = '이 기록' }) {
  return (
    <p className="error-box">
      {label}의 원본 영상과 장면 이미지 파일이 서버에서 지워졌어요. 지표와 피드백은 남아 있지만 사진은 볼 수 없어요.
      같은 영상을 다시 올리면 다시 볼 수 있어요.
    </p>
  )
}

export function ErrorBox({ message }) {
  if (!message) return null
  return (
    <p className="error-box" role="alert">
      {message}
    </p>
  )
}

export function Loading({ text = '불러오는 중…' }) {
  return <p className="loading muted">{text}</p>
}

// 새 댓글 수. 화면을 옮길 때마다 다시 물어보고, 알림 화면에서 읽으면 바로 0 으로 바꿔요.
function useUnreadCount() {
  const [count, setCount] = useState(0)
  useEffect(() => {
    let alive = true
    getNotifications()
      .then((d) => alive && setCount(d.unread))
      .catch(() => {})
    const clear = () => setCount(0)
    window.addEventListener('notifications:read', clear)
    return () => {
      alive = false
      window.removeEventListener('notifications:read', clear)
    }
  }, [])
  return count
}

export function TabBar() {
  const unread = useUnreadCount()
  const cls = ({ isActive }) => `tab ${isActive ? 'tab-on' : ''}`
  return (
    <nav className="tabbar" aria-label="주요 메뉴">
      <NavLink to="/" end className={cls}>
        <HomeIcon />홈
      </NavLink>
      <NavLink to="/upload" className={cls}>
        <PlusIcon />새 분석
      </NavLink>
      <NavLink to="/compare" className={cls}>
        <CompareIcon />비교
      </NavLink>
      <NavLink to="/community" className={cls} aria-label={unread ? `팀, 새 댓글 ${unread}개` : '팀'}>
        <span className="tab-icon">
          <TeamIcon />
          {unread > 0 && <span className="tab-badge">{unread > 9 ? '9+' : unread}</span>}
        </span>
        팀
      </NavLink>
    </nav>
  )
}

// 팀장·코치 표시 (팀원은 표시하지 않아요)
export function RoleBadge({ role, showMember = false }) {
  if (!role || (role === 'member' && !showMember)) return null
  const r = ROLES[role]
  return <span className={r.className}>{r.label}</span>
}

// 닉네임 첫 글자로 만든 동그란 프로필
export function Avatar({ name, size = 36 }) {
  return (
    <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.42 }} aria-hidden="true">
      {(name || '?').slice(0, 1)}
    </span>
  )
}
