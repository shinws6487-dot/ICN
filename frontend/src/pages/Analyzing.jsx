import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { getAnalysis } from '../api.js'
import { ErrorBox } from '../components/Common.jsx'
import { CheckIcon, CloseIcon } from '../components/Icons.jsx'

const STEPS = ['영상 확인', '관절 위치 인식', '핵심 순간 찾기 (발 착지 · 릴리스)', '지표 계산 · 피드백 만들기']
const RING = 2 * Math.PI * 92 // 진행률 원의 둘레

export default function Analyzing() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [a, setA] = useState(null)
  const [error, setError] = useState('')

  // 1초마다 서버에 진행 상황을 물어봐요.
  useEffect(() => {
    let alive = true
    let timer
    async function poll() {
      try {
        const data = await getAnalysis(id)
        if (!alive) return
        setA(data)
        if (data.status === 'done') {
          navigate(`/result/${id}`, { replace: true })
          return
        }
        if (data.status !== 'failed') timer = setTimeout(poll, 1000)
      } catch (e) {
        if (alive) setError(e.message)
      }
    }
    poll()
    return () => {
      alive = false
      clearTimeout(timer)
    }
  }, [id, navigate])

  const progress = a?.progress ?? 0
  const failed = a?.status === 'failed'

  return (
    <main className="page page-dark">
      <div className="close-row">
        <Link to="/" className="icon-button" aria-label="닫기">
          <CloseIcon />
        </Link>
      </div>

      <div className="ring-wrap">
        <svg width="200" height="200" viewBox="0 0 200 200" aria-hidden="true">
          <circle cx="100" cy="100" r="92" stroke="#2C3648" strokeWidth="8" fill="none" />
          <circle
            cx="100"
            cy="100"
            r="92"
            stroke={failed ? '#F0A35E' : '#5B9BFF'}
            strokeWidth="8"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={RING}
            strokeDashoffset={RING * (1 - progress / 100)}
            transform="rotate(-90 100 100)"
            style={{ transition: 'stroke-dashoffset .6s ease' }}
          />
        </svg>
        <span className="ring-num">{failed ? '!' : `${progress}%`}</span>
      </div>

      <div className="center-text" aria-live="polite">
        <h1>{failed ? '분석하지 못했어요' : a?.kind === 'bat' ? '스윙 동작을 분석하고 있어요' : '투구 동작을 분석하고 있어요'}</h1>
        {!failed && <span className="muted-dark small">보통 30초~1분 정도 걸려요</span>}
      </div>

      {failed ? (
        <div className="stack">
          <p className="error-box dark">{a.error}</p>
          <Link to="/upload" className="primary-button">
            다른 영상 올리기
          </Link>
          <Link to="/" className="ghost-button">
            홈으로
          </Link>
        </div>
      ) : (
        <ol className="steps">
          {STEPS.map((label, i) => {
            const step = a?.step ?? 0
            const state = i < step ? 'done' : i === step ? 'now' : 'todo'
            return (
              <li key={label} className={`step step-${state}`}>
                <span className="step-dot">{state === 'done' && <CheckIcon />}</span>
                {label}
              </li>
            )
          })}
        </ol>
      )}

      <ErrorBox message={error} />
    </main>
  )
}
