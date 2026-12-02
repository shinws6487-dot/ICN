import { useState } from 'react'
import { markAssignmentDone, undoAssignment } from '../api.js'
import { dueLabel, formatDate } from '../format.js'
import { ErrorBox } from './Common.jsx'

// 선수가 받은 과제 하나: 제목·설명·마감 + '했어요' 버튼 (한마디를 남길 수 있어요)
// '내 과제' 화면과 팀 과제 화면에서 같이 써요.
export default function AssignmentItem({ item, showGroup = false, onChange }) {
  const [note, setNote] = useState('')
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const done = Boolean(item.done_at)
  const due = dueLabel(item.due_date)

  async function run(fn) {
    setBusy(true)
    setError('')
    try {
      const r = await fn()
      onChange({ ...item, done_at: r.done_at, done_note: r.done_note })
      setOpen(false)
      setNote('')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className={`card task ${done ? 'task-done' : ''}`}>
      <div className="row-between">
        <strong className="task-title">{item.title}</strong>
        {done ? (
          <span className="badge badge-done">했어요</span>
        ) : (
          due && <span className={`badge ${due === '마감 지남' || due === '오늘 마감' ? 'badge-failed' : 'badge-new'}`}>{due}</span>
        )}
      </div>
      {item.body && <p className="small task-body">{item.body}</p>}
      <span className="tiny muted">
        {[showGroup ? item.group_name : null, `${item.author.nickname} 코치`, item.due_date ? `마감 ${formatDate(item.due_date)}` : null]
          .filter(Boolean)
          .join(' · ')}
      </span>
      {done && item.done_note && <p className="small task-note">내 한마디: {item.done_note}</p>}

      {done ? (
        <button type="button" className="text-button muted" disabled={busy} onClick={() => run(() => undoAssignment(item.id))}>
          아직 안 했어요로 되돌리기
        </button>
      ) : open ? (
        <div className="stack-sm">
          <label htmlFor={`note-${item.id}`} className="small strong">
            코치에게 남길 한마디 (선택)
          </label>
          <input
            id={`note-${item.id}`}
            className="task-input"
            maxLength={200}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="예: 영상 3개 찍어서 팀에 올렸어요"
          />
          <div className="grid-2">
            <button type="button" className="outline-button" onClick={() => setOpen(false)}>
              취소
            </button>
            <button type="button" className="primary-button small-button" disabled={busy}
              onClick={() => run(() => markAssignmentDone(item.id, note))}>
              했어요
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className="secondary-button small-button" onClick={() => setOpen(true)}>
          했어요로 표시하기
        </button>
      )}
      <ErrorBox message={error} />
    </article>
  )
}
