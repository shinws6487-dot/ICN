import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { createGroup, joinGroup, listGroups } from '../api.js'
import { ErrorBox, Loading, RoleBadge, TabBar } from '../components/Common.jsx'
import { ChevronRight, TeamIcon } from '../components/Icons.jsx'
import { KINDS } from '../format.js'

// 내 팀 목록 + 팀 만들기 + 초대 코드로 참여
export default function Community() {
  const navigate = useNavigate()
  const [groups, setGroups] = useState(null)
  const [panel, setPanel] = useState(null) // 'create' | 'join' | null
  const [error, setError] = useState('')

  useEffect(() => {
    listGroups().then(setGroups).catch((e) => setError(e.message))
  }, [])

  return (
    <main className="page page-with-tabs">
      <header className="home-header row-between">
        <div className="stack-xs">
          <span className="muted small">아카데미·동호회 비공개 공간</span>
          <h1>팀</h1>
        </div>
        <span className="stack-xs right">
          <Link to="/notifications" className="text-button">
            알림 보기
          </Link>
          <Link to="/assignments" className="text-button">
            내 과제
          </Link>
        </span>
      </header>

      <div className="grid-2">
        <button
          type="button"
          className={`toggle ${panel === 'join' ? 'toggle-on' : ''}`}
          aria-expanded={panel === 'join'}
          onClick={() => setPanel(panel === 'join' ? null : 'join')}
        >
          초대 코드로 참여
        </button>
        <button
          type="button"
          className={`toggle ${panel === 'create' ? 'toggle-on' : ''}`}
          aria-expanded={panel === 'create'}
          onClick={() => setPanel(panel === 'create' ? null : 'create')}
        >
          팀 만들기
        </button>
      </div>

      {panel === 'join' && <JoinForm onDone={(g) => navigate(`/community/${g.id}`)} />}
      {panel === 'create' && <CreateForm onDone={(g) => navigate(`/community/${g.id}/members?created=1`)} />}

      <ErrorBox message={error} />
      {!groups && !error && <Loading />}

      {groups && groups.length === 0 && !panel && (
        <section className="card empty-state">
          <TeamIcon size={36} />
          <h2>아직 들어간 팀이 없어요</h2>
          <p className="muted small">
            아카데미 코치나 동호회 팀장에게 초대 코드를 받아 참여하거나, 직접 팀을 만들어 팀원을 초대해 보세요.
            팀 안의 글과 영상은 팀원만 볼 수 있어요.
          </p>
        </section>
      )}

      {groups && groups.length > 0 && (
        <section className="section">
          <h2>내 팀</h2>
          <div className="card-list two-col">
            {groups.map((g) => (
              <Link key={g.id} to={`/community/${g.id}`} className="card group-card">
                <span className="group-mark" aria-hidden="true">
                  {g.name.slice(0, 1)}
                </span>
                <span className="row-text">
                  <strong>{g.name}</strong>
                  <span className="muted small">
                    {KINDS[g.kind]} · 팀원 {g.member_count}명 · 글 {g.post_count}개
                  </span>
                </span>
                <RoleBadge role={g.my_role} />
                <ChevronRight />
              </Link>
            ))}
          </div>
        </section>
      )}

      <TabBar />
    </main>
  )
}

function JoinForm({ onDone }) {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onDone(await joinGroup(code))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="code">초대 코드</label>
        <input
          id="code"
          className="code-input"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
          maxLength={6}
          autoCapitalize="characters"
          autoComplete="off"
          placeholder="예: K7M2QX"
          required
        />
      </div>
      <ErrorBox message={error} />
      <button type="submit" className="primary-button" disabled={busy || code.length < 6}>
        참여하기
      </button>
    </form>
  )
}

function CreateForm({ onDone }) {
  const [name, setName] = useState('')
  const [kind, setKind] = useState('club')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onDone(await createGroup(name, kind, description))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="gname">팀 이름</label>
        <input id="gname" value={name} onChange={(e) => setName(e.target.value)} maxLength={30} placeholder="예: 오산 주말야구단" required />
      </div>
      <fieldset className="field">
        <legend>팀 종류</legend>
        <div className="grid-2">
          {Object.entries(KINDS).map(([v, label]) => (
            <button key={v} type="button" className={`toggle ${kind === v ? 'toggle-on' : ''}`} aria-pressed={kind === v} onClick={() => setKind(v)}>
              {label}
            </button>
          ))}
        </div>
      </fieldset>
      <div className="field">
        <label htmlFor="gdesc">팀 소개 (선택)</label>
        <input id="gdesc" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={200} placeholder="예: 매주 토요일 오전 연습" />
      </div>
      <ErrorBox message={error} />
      <button type="submit" className="primary-button" disabled={busy || name.trim().length < 2}>
        팀 만들기
      </button>
      <p className="muted tiny center">만든 사람이 팀장이 되고, 초대 코드로 팀원을 부를 수 있어요.</p>
    </form>
  )
}
