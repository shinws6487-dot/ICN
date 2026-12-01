import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getAnalysis, listAnalyses } from '../api.js'
import { useAuth } from '../auth.jsx'
import { ErrorBox, Loading, TabBar } from '../components/Common.jsx'
import { ArrowRight, CameraIcon, ChevronRight } from '../components/Icons.jsx'
import { METRICS, formatDate, formatDelta, pitchLabel, shortDate } from '../format.js'

const STATUS = {
  done: { label: '분석 완료', className: 'badge badge-done' },
  failed: { label: '분석 실패', className: 'badge badge-failed' },
}

export default function Home() {
  const { user, logout } = useAuth()
  const [items, setItems] = useState(null)
  const [latest, setLatest] = useState(null) // 가장 최근 완료 기록 (이전 기록 정보 포함)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    listAnalyses()
      .then(async (list) => {
        if (!alive) return
        setItems(list)
        const lastDone = list.find((a) => a.status === 'done')
        if (lastDone) {
          const detail = await getAnalysis(lastDone.id)
          if (alive) setLatest(detail)
        }
      })
      .catch((e) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [])

  return (
    <main className="page page-with-tabs">
      <header className="home-header row-between">
        <div className="stack-xs">
          <span className="muted small">{user.nickname}님, 오늘도 한 구씩</span>
          <h1>내 투구 노트</h1>
        </div>
        <button type="button" className="text-button muted" onClick={logout}>
          로그아웃
        </button>
      </header>

      <Link to="/upload" className="cta-card">
        <span className="cta-icon">
          <CameraIcon />
        </span>
        <span className="cta-text">
          <strong>새 투구 영상 분석하기</strong>
          <span>측면에서 찍은 영상 1개면 충분해요</span>
        </span>
        <ChevronRight />
      </Link>

      <ErrorBox message={error} />
      {!items && !error && <Loading />}

      {latest && <ChangeSummary latest={latest} />}

      {items && (
        <section className="section">
          <h2>최근 분석</h2>
          {items.length === 0 && (
            <p className="card empty">아직 기록이 없어요. 첫 투구 영상을 올려 보세요.</p>
          )}
          <div className="card-list two-col">
            {items.map((a) => (
              <AnalysisRow key={a.id} a={a} />
            ))}
          </div>
        </section>
      )}

      <TabBar />
    </main>
  )
}

function ChangeSummary({ latest }) {
  const prev = latest.previous
  if (!prev) {
    return (
      <section className="section">
        <h2>지난 분석 대비 변화</h2>
        <p className="card empty">기록이 2개 이상 쌓이면 무엇이 달라졌는지 여기서 보여 드려요.</p>
      </section>
    )
  }
  const shown = METRICS.slice(0, 3)
  return (
    <section className="section">
      <h2>지난 분석 대비 변화</h2>
      <Link to={`/compare?before=${prev.id}&after=${latest.id}`} className="card change-card">
        <div className="date-pair">
          <span className="pill pill-before">{shortDate(prev.created_at)}</span>
          <ArrowRight />
          <span className="pill pill-after">{shortDate(latest.created_at)}</span>
        </div>
        <div className="grid-3">
          {shown.map((m) => {
            const a = latest.metrics?.[m.key]
            const b = prev.metrics?.[m.key]
            const d = a != null && b != null ? a - b : null
            const changed = d != null && Math.abs(d) >= m.threshold
            return (
              <div key={m.key} className="mini-metric">
                <span className="muted small">{m.short}</span>
                <span className={`num ${changed ? 'num-after' : ''}`}>{formatDelta(d, m.unit)}</span>
              </div>
            )
          })}
        </div>
        <span className="link-text">비포·애프터 자세히 보기</span>
      </Link>
    </section>
  )
}

function AnalysisRow({ a }) {
  const to = a.status === 'done' ? `/result/${a.id}` : `/analyzing/${a.id}`
  const status = STATUS[a.status] ?? { label: `분석 중 ${a.progress}%`, className: 'badge badge-progress' }
  return (
    <Link to={to} className="card row-card">
      {a.thumbnail_url ? (
        <img className="thumb" src={a.thumbnail_url} alt="" />
      ) : (
        <span className="thumb thumb-empty" aria-hidden="true" />
      )}
      <span className="row-text">
        <strong>
          {pitchLabel(a)}
          {a.memo ? ` · ${a.memo}` : ''}
        </strong>
        <span className="muted small">
          {formatDate(a.created_at)}
          {a.status === 'done' ? ` · 피드백 ${a.feedback_count}개` : ''}
        </span>
      </span>
      <span className={status.className}>{status.label}</span>
    </Link>
  )
}
