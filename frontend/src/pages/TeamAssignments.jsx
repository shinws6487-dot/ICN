import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { createAssignment, deleteAssignmentBatch, getGroup, listGroupAssignments } from '../api.js'
import AssignmentItem from '../components/AssignmentItem.jsx'
import { ErrorBox, Loading, PageHeader, TabBar } from '../components/Common.jsx'
import { dueLabel, formatDate } from '../format.js'

// 팀 과제: 팀장·코치는 과제를 내고 누가 했는지 봐요. 팀원은 이 팀에서 받은 과제만 봐요.
// 무엇을 연습할지는 코치가 정해요 (앱이 훈련을 추천하지는 않아요).
export default function TeamAssignments() {
  const { id } = useParams()
  const [group, setGroup] = useState(null)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  function load() {
    listGroupAssignments(id).then(setData).catch((e) => setError(e.message))
  }
  useEffect(() => {
    getGroup(id).then(setGroup).catch((e) => setError(e.message))
    load()
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const members = (group?.members ?? []).filter((m) => m.role === 'member')

  return (
    <main className="page page-with-tabs">
      <PageHeader title="과제" subtitle={group?.name ?? ''} backTo={`/community/${id}`} />
      <ErrorBox message={error} />
      {!data && !error && <Loading />}

      {data?.is_staff && <NewAssignment groupId={id} members={members} onCreated={load} />}

      {data && data.batches.length === 0 && (
        <p className="card empty">{data.is_staff ? '아직 낸 과제가 없어요.' : '이 팀에서 받은 과제가 없어요.'}</p>
      )}

      {data && data.batches.length > 0 && (
        <section className="section">
          <h2>{data.is_staff ? '낸 과제' : '받은 과제'}</h2>
          {data.batches.map((b) =>
            data.is_staff ? (
              <BatchStatus key={b.batch} groupId={id} batch={b} onDeleted={load} />
            ) : (
              <AssignmentItem
                key={b.batch}
                item={{ ...b, ...b.assignees[0], id: b.assignees[0].id }}
                onChange={load}
              />
            ),
          )}
        </section>
      )}
      <TabBar />
    </main>
  )
}

// 과제 내기 (팀장·코치)
function NewAssignment({ groupId, members, onCreated }) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [picked, setPicked] = useState(null) // null = 팀원 모두
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const chosen = picked ?? members.map((m) => m.id)

  function toggle(uid) {
    setPicked(chosen.includes(uid) ? chosen.filter((x) => x !== uid) : [...chosen, uid])
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await createAssignment(groupId, { title, body, dueDate, assigneeIds: chosen })
      setTitle('')
      setBody('')
      setDueDate('')
      setPicked(null)
      setOpen(false)
      onCreated()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button type="button" className="primary-button" onClick={() => setOpen(true)}>
        새 과제 내기
      </button>
    )
  }
  return (
    <form className="card stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="task-title">과제</label>
        <input id="task-title" value={title} maxLength={60} required onChange={(e) => setTitle(e.target.value)}
          placeholder="예: 앞발 착지 측면 영상 2개 올리기" />
      </div>
      <div className="field">
        <label htmlFor="task-body">설명 (선택)</label>
        <textarea id="task-body" rows={3} maxLength={500} value={body} onChange={(e) => setBody(e.target.value)}
          placeholder="예: 토요일 레슨 전까지, 같은 자리에서 찍어 주세요" />
      </div>
      <div className="field">
        <label htmlFor="task-due">마감일 (선택)</label>
        <input id="task-due" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
      </div>
      <fieldset className="field">
        <legend>받을 팀원 ({chosen.length}명)</legend>
        {members.length === 0 ? (
          <p className="muted small">아직 팀원이 없어요. 초대 코드로 팀원을 먼저 초대해 주세요.</p>
        ) : (
          <div className="chips">
            {members.map((m) => (
              <button key={m.id} type="button" className={`chip ${chosen.includes(m.id) ? 'chip-on' : ''}`}
                aria-pressed={chosen.includes(m.id)} onClick={() => toggle(m.id)}>
                {m.nickname}
              </button>
            ))}
          </div>
        )}
      </fieldset>
      <ErrorBox message={error} />
      <div className="grid-2">
        <button type="button" className="outline-button" onClick={() => setOpen(false)}>
          취소
        </button>
        <button type="submit" className="primary-button small-button" disabled={busy || chosen.length === 0}>
          과제 내기
        </button>
      </div>
    </form>
  )
}

// 낸 과제 하나의 현황: 몇 명이 했는지 + 팀원별 표시와 한마디 (팀장·코치)
function BatchStatus({ groupId, batch, onDeleted }) {
  const [confirm, setConfirm] = useState(false)
  const due = dueLabel(batch.due_date)
  const total = batch.assignees.length

  return (
    <article className="card task">
      <div className="row-between">
        <strong className="task-title">{batch.title}</strong>
        <span className={`badge ${batch.done_count === total ? 'badge-done' : 'badge-progress'}`}>
          {batch.done_count}/{total} 했어요
        </span>
      </div>
      {batch.body && <p className="small task-body">{batch.body}</p>}
      <span className="tiny muted">
        {[`${formatDate(batch.created_at)} 냄`, batch.due_date ? `마감 ${formatDate(batch.due_date)} (${due})` : null]
          .filter(Boolean)
          .join(' · ')}
      </span>
      <div className="progress" role="img" aria-label={`${total}명 중 ${batch.done_count}명 했어요`}>
        <span style={{ width: `${(batch.done_count / total) * 100}%` }} />
      </div>
      <ul className="task-people">
        {batch.assignees.map((x) => (
          <li key={x.id}>
            <span className={x.done_at ? 'strong' : 'muted'}>
              {x.done_at ? '✓ ' : '· '}
              {x.user.nickname}
            </span>
            {x.done_note && <span className="small"> — {x.done_note}</span>}
          </li>
        ))}
      </ul>
      {confirm ? (
        <div className="confirm-row">
          <span className="small">이 과제를 팀원 모두에게서 지울까요?</span>
          <button type="button" className="danger-button"
            onClick={() => deleteAssignmentBatch(groupId, batch.batch).then(onDeleted)}>
            지우기
          </button>
          <button type="button" className="text-button" onClick={() => setConfirm(false)}>
            취소
          </button>
        </div>
      ) : (
        <button type="button" className="text-button muted" onClick={() => setConfirm(true)}>
          과제 지우기
        </button>
      )}
    </article>
  )
}
