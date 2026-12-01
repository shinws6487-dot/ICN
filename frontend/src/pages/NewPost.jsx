import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { createPost, listAnalyses, listGroups } from '../api.js'
import { ErrorBox, Loading, PageHeader } from '../components/Common.jsx'
import { formatDate, pitchLabel } from '../format.js'

// 글쓰기: 어느 팀에, 어떤 투구 기록을, 무슨 말과 함께 올릴지 골라요.
export default function NewPost() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [groups, setGroups] = useState(null)
  const [analyses, setAnalyses] = useState(null)
  const [groupId, setGroupId] = useState(params.get('group') ?? '')
  const [analysisId, setAnalysisId] = useState(params.get('analysis') ?? '')
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([listGroups(), listAnalyses('done')])
      .then(([g, a]) => {
        setGroups(g)
        setAnalyses(a)
        if (!params.get('group') && g.length === 1) setGroupId(String(g[0].id))
      })
      .catch((e) => setError(e.message))
  }, [params])

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const post = await createPost(groupId, body, analysisId ? Number(analysisId) : null)
      navigate(`/community/post/${post.id}`, { replace: true })
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  const backTo = params.get('group') ? `/community/${params.get('group')}` : params.get('analysis') ? `/result/${params.get('analysis')}` : '/community'

  if (!groups || !analyses) {
    return (
      <main className="page">
        <PageHeader title="팀에 공유하기" backTo={backTo} />
        <ErrorBox message={error} />
        {!error && <Loading />}
      </main>
    )
  }

  if (groups.length === 0) {
    return (
      <main className="page">
        <PageHeader title="팀에 공유하기" backTo={backTo} />
        <p className="card empty">아직 들어간 팀이 없어요. 팀에 참여하거나 팀을 만든 뒤에 공유할 수 있어요.</p>
        <Link to="/community" className="primary-button">
          팀 찾으러 가기
        </Link>
      </main>
    )
  }

  const canSubmit = groupId && (body.trim() || analysisId) && !busy

  return (
    <main className="page">
      <PageHeader title="팀에 공유하기" backTo={backTo} />
      <form className="stack" onSubmit={submit}>
        <fieldset className="field">
          <legend>어느 팀에 올릴까요?</legend>
          <div className="chips">
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                className={`chip chip-lg ${String(g.id) === groupId ? 'chip-on' : ''}`}
                aria-pressed={String(g.id) === groupId}
                onClick={() => setGroupId(String(g.id))}
              >
                {g.name}
              </button>
            ))}
          </div>
        </fieldset>

        <fieldset className="field">
          <legend>공유할 투구 기록</legend>
          <div className="pick-list">
            <button
              type="button"
              className={`pick-item pick-none ${analysisId === '' ? 'pick-on' : ''}`}
              aria-pressed={analysisId === ''}
              onClick={() => setAnalysisId('')}
            >
              영상 없이 글만
            </button>
            {analyses.map((a) => (
              <button
                key={a.id}
                type="button"
                className={`pick-item ${String(a.id) === analysisId ? 'pick-on' : ''}`}
                aria-pressed={String(a.id) === analysisId}
                onClick={() => setAnalysisId(String(a.id))}
              >
                {a.thumbnail_url ? <img src={a.thumbnail_url} alt="" /> : <span className="thumb thumb-empty" />}
                <span className="tiny">
                  {formatDate(a.created_at)}
                  <br />
                  {pitchLabel(a)}
                </span>
              </button>
            ))}
          </div>
          {analyses.length === 0 && <p className="muted small">분석이 끝난 기록이 아직 없어요.</p>}
        </fieldset>

        <div className="field">
          <label htmlFor="body">하고 싶은 말</label>
          <textarea
            id="body"
            rows={5}
            maxLength={1000}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="예: 요즘 공이 자꾸 높게 날려요. 릴리스 때 몸이 일찍 열리는 것 같은데 봐 주실 수 있나요?"
          />
          <span className="tiny muted right">{body.length}/1000</span>
        </div>

        <p className="muted tiny">공유한 영상과 분석 결과는 이 팀의 팀원만 볼 수 있어요.</p>
        <ErrorBox message={error} />
        <button type="submit" className="primary-button" disabled={!canSubmit}>
          {busy ? '올리는 중…' : '올리기'}
        </button>
      </form>
    </main>
  )
}
