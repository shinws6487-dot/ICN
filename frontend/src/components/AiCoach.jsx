import { useEffect, useState } from 'react'
import { aiChat, aiStatus } from '../api.js'
import { ErrorBox } from './Common.jsx'

// AI 코치 도우미 대화창 (수업 13~16강 RAG 챗봇).
// - analysisId 를 주면 그 기록을 근거로 답해요 (내 기록 / 팀에 공유된 기록).
// - '정답 폼' 대신 살펴볼 방향과, 같은 패턴이 반복될 때 부담이 갈 수 있는 부위를 알려 줘요.
// - 대화는 서버에 저장하지 않아요. 화면을 나가면 사라져요.
const SUGGEST_RECORD = [
  '이 기록에서 살펴볼 점은 뭐예요?',
  '이 변화가 계속되면 어디에 부담이 갈 수 있어요?',
  '코치와 어떤 이야기를 해 보면 좋을까요?',
]
const SUGGEST_GENERAL = [
  '상·하체 분리가 계속 줄면 어디에 부담이 가요?',
  '피로할 때 영상에서 어떤 변화가 보여요?',
  '투구 수는 어떻게 관리하면 좋아요?',
]

export default function AiCoach({ analysisId = null, startOpen = false }) {
  const [open, setOpen] = useState(startOpen)
  const [status, setStatus] = useState(null) // { ready, message }
  const [messages, setMessages] = useState([]) // { role: 'user' | 'assistant', content, sources?, safety? }
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // AI(Ollama)가 준비됐는지 물어봐요. 답이 오기 전(null)에는 아무 안내도 안 띄워요.
  function checkStatus() {
    aiStatus()
      .then(setStatus)
      .catch((e) => setStatus({ ready: false, message: e.message }))
  }

  // 처음부터 열린 화면(AI 페이지)은 화면이 뜰 때 한 번 확인해요
  useEffect(() => {
    if (startOpen) checkStatus()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps -- 처음 한 번만 확인하면 돼요

  function openPanel() {
    setOpen(true)
    if (status === null) checkStatus()
  }

  async function ask(text) {
    const q = text.trim()
    if (!q || busy) return
    setError('')
    setBusy(true)
    setQuestion('')
    // 지난 대화(질문·답)만 같이 보내요. 서버는 최근 3쌍만 써요 (멀티턴).
    const history = messages.map(({ role, content }) => ({ role, content }))
    setMessages((list) => [...list, { role: 'user', content: q }])
    try {
      const r = await aiChat({ question: q, analysisId, history })
      setMessages((list) => [
        ...list,
        { role: 'assistant', content: r.answer, sources: r.sources, safety: r.safety, notes: r.notes },
      ])
    } catch (e) {
      setError(e.message)
      setMessages((list) => list.slice(0, -1)) // 실패한 질문은 목록에서 빼고
      setQuestion(q) // 입력칸에 되돌려 놓아요
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button type="button" className="card row-card ai-open" onClick={openPanel}>
        <span className="ai-badge" aria-hidden="true">AI</span>
        <span className="row-text">
          <strong>AI 코치 도우미에게 물어보기</strong>
          <span className="muted small">
            {analysisId ? '이 기록에서 살펴볼 방향과 반복될 때 부담이 갈 수 있는 부위' : '지표 뜻, 피로·투구 수, 부담이 가는 부위'}
          </span>
        </span>
      </button>
    )
  }

  const suggestions = analysisId ? SUGGEST_RECORD : SUGGEST_GENERAL
  return (
    <section className="card ai-card" aria-label="AI 코치 도우미">
      <div className="row-between">
        <strong>
          <span className="ai-badge" aria-hidden="true">AI</span> 코치 도우미
        </strong>
        {!startOpen && (
          <button type="button" className="text-button muted" onClick={() => setOpen(false)}>
            접기
          </button>
        )}
      </div>

      {status && !status.ready && (
        <p className="ai-safety" role="status">
          지금은 AI 를 쓸 수 없어요. {status.message}
        </p>
      )}

      {messages.length === 0 && (
        <p className="muted small">
          정답 폼을 알려 주지는 않아요. 무엇이 달라졌는지, 같은 패턴이 계속되면 어느 부위에 부담이 갈 수 있는지 방향을 알려 줘요.
        </p>
      )}

      <div className="ai-thread" aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`ai-msg ${m.role === 'user' ? 'ai-msg-user' : 'ai-msg-ai'}`}>
            {m.safety && <p className="ai-safety">{m.safety}</p>}
            {m.notes?.length > 0 && (
              <div className="ai-notes">
                <strong className="small">먼저 볼 점</strong>
                <ul>
                  {m.notes.map((n, j) => (
                    <li key={j}>{n}</li>
                  ))}
                </ul>
              </div>
            )}
            <p className="ai-text">
              <BoldText text={m.content} />
            </p>
            {m.sources?.length > 0 && (
              <details className="ai-sources">
                <summary>근거로 쓴 앱 자료 {m.sources.length}개</summary>
                <ul>
                  {m.sources.map((s, j) => (
                    <li key={j}>
                      {s.doc} › {s.section}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        ))}
        {busy && (
          <p className="ai-msg ai-msg-ai muted small" role="status">
            생각 중이에요… PC 의 AI 라 10~40초쯤 걸릴 수 있어요.
          </p>
        )}
      </div>

      {messages.length === 0 && (
        <div className="chips" role="group" aria-label="질문 예시">
          {suggestions.map((s) => (
            <button key={s} type="button" className="chip" disabled={busy} onClick={() => ask(s)}>
              {s}
            </button>
          ))}
        </div>
      )}

      <form
        className="record-search"
        onSubmit={(e) => {
          e.preventDefault()
          ask(question)
        }}
      >
        <input
          value={question}
          maxLength={500}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="궁금한 점을 적어 주세요"
          aria-label="AI 에게 물어볼 질문"
        />
        <button type="submit" className="primary-button small-button" disabled={busy || !question.trim()}>
          묻기
        </button>
      </form>
      <ErrorBox message={error} />
      <p className="tiny muted">
        AI 답은 참고용이에요. 부상·통증은 진단할 수 없어요. 대화는 저장하지 않아요.
      </p>
    </section>
  )
}

// AI 답에 섞여 오는 **굵게** 표시를 진짜 굵은 글씨로 보여 줘요. (HTML 을 그대로 넣지 않아서 안전해요)
function BoldText({ text }) {
  return text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 === 1 ? <strong key={i}>{part}</strong> : part))
}
