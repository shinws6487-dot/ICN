import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { deleteAnalysis, getAnalysis } from '../api.js'
import { AnalysisViewer, MetricGrid } from '../components/AnalysisViewer.jsx'
import AiCoach from '../components/AiCoach.jsx'
import { Disclaimer, ErrorBox, FeedbackCard, Loading, MissingFilesNote, PageHeader, ReliabilityNote } from '../components/Common.jsx'
import { ShareIcon } from '../components/Icons.jsx'
import { armStyleLabel, conditionLabel, formatDate, handLabel, pitchLabel } from '../format.js'

export default function Result() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [a, setA] = useState(null)
  const [moment, setMoment] = useState('foot_plant')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getAnalysis(id)
      .then((data) => {
        if (data.status !== 'done') navigate(`/analyzing/${id}`, { replace: true })
        else setA(data)
      })
      .catch((e) => setError(e.message))
  }, [id, navigate])

  async function remove() {
    try {
      await deleteAnalysis(id)
      navigate('/', { replace: true })
    } catch (e) {
      setError(e.message)
    }
  }

  if (!a) {
    return (
      <main className="page">
        <PageHeader title="분석 결과" />
        <ErrorBox message={error} />
        {!error && <Loading />}
      </main>
    )
  }

  const prev = a.previous
  const armStyle = armStyleLabel(a.arm_style)

  return (
    <main className="page">
      <PageHeader
        title="분석 결과"
        subtitle={[formatDate(a.created_at), pitchLabel(a), handLabel(a.hand, a.kind), conditionLabel(a.condition)]
          .filter(Boolean)
          .join(' · ')}
        right={
          <Link to={`/community/new?analysis=${a.id}`} className="icon-button" aria-label="팀에 공유하기">
            <ShareIcon size={20} />
          </Link>
        }
      />

      {a.files_missing && <MissingFilesNote />}
      <ReliabilityNote reliability={a.quality?.reliability} />

      <div className="split">
        <div className="split-main">
          <AnalysisViewer analysis={a} moment={moment} onMomentChange={setMoment} />
        </div>
        <div className="split-side">
          <section className="section">
            <h2>핵심 지표</h2>
            <MetricGrid metrics={a.metrics} previous={prev ? prev.metrics : null} onPick={setMoment} kind={a.kind} />
            {armStyle && <ArmStyleNote label={armStyle} quality={a.quality} armAngle={a.metrics?.arm_angle} />}
          </section>
        </div>
      </div>

      <section className="section">
        <h2>피드백</h2>
        <div className="card-list">
          {a.feedback.map((card, i) => (
            <FeedbackCard key={i} card={card} />
          ))}
        </div>
      </section>

      <AiCoach analysisId={a.id} />

      <Disclaimer />

      <div className="stack">
        <div className="button-row">
          {prev ? (
            <Link to={`/compare?before=${prev.id}&after=${a.id}`} className="primary-button">
              이전 영상과 비교하기
            </Link>
          ) : null}
          <Link to={`/community/new?analysis=${a.id}`} className="secondary-button">
            <ShareIcon />팀에 공유하고 의견 받기
          </Link>
        </div>
        {!prev && <p className="muted small center">같은 손으로 던진 기록이 하나 더 쌓이면 비교할 수 있어요.</p>}

        {confirmDelete ? (
          <div className="confirm-row">
            <span className="small">영상과 분석 결과를 모두 지울까요? 팀에 공유한 글에서도 영상이 사라져요.</span>
            <button type="button" className="danger-button" onClick={remove}>
              삭제
            </button>
            <button type="button" className="text-button" onClick={() => setConfirmDelete(false)}>
              취소
            </button>
          </div>
        ) : (
          <button type="button" className="text-button muted center" onClick={() => setConfirmDelete(true)}>
            이 기록 삭제하기
          </button>
        )}
        <ErrorBox message={error} />
      </div>
    </main>
  )
}

// 투구폼을 어떻게 정했는지 알려 줘요. ('오버핸드는 / 사이드암은'처럼 조사가 달라지지 않게 '투구폼: ○○' 꼴로 써요.)
function ArmStyleNote({ label, quality, armAngle }) {
  // 지면 기준 팔 각도(추정). 투구폼 기능 전에 분석한 기록은 값이 없어요.
  const angle = armAngle !== null && armAngle !== undefined ? `지면 기준 팔 각도 약 ${Math.round(armAngle)}°` : null
  if (quality.arm_style_source === 'user') {
    const auto = quality.arm_style_auto !== quality.arm_style ? armStyleLabel(quality.arm_style_auto) : null
    return (
      <p className="muted small">
        직접 고른 투구폼: <strong>{label}</strong>.
        {auto && ` 영상으로 추정한 ${angle ?? '팔 각도'}로 보면 ${auto}에 가까워요. 촬영 각도에 따라 다르게 나올 수 있어요.`}
      </p>
    )
  }
  return (
    <p className="muted small">
      자동으로 본 투구폼: <strong>{label}</strong>
      {angle && ` (${angle})`}. 45° 이상 오버핸드, 20~45° 쓰리쿼터, 0~20° 사이드암, 0° 미만 언더핸드로 나눠요. 옆
      영상으로 추정한 값이라 촬영 각도에 따라 다르게 나올 수 있어요.
    </p>
  )
}
