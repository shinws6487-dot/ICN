import { Link, NavLink } from 'react-router-dom'
import { BackIcon, CompareIcon, HomeIcon, PlusIcon, TeamIcon } from './Icons.jsx'
import { MOMENTS, ROLES, TAGS } from '../format.js'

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
export function MomentChips({ value, onChange }) {
  return (
    <div className="chips" role="group" aria-label="핵심 순간 선택">
      {MOMENTS.map((m) => (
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

export function TabBar() {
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
      <NavLink to="/community" className={cls}>
        <TeamIcon />팀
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
