import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { myAssignments } from '../api.js'
import AssignmentItem from '../components/AssignmentItem.jsx'
import { ErrorBox, Loading, PageHeader, TabBar } from '../components/Common.jsx'

// 내 과제: 내가 들어가 있는 모든 팀에서 코치가 낸 과제. 안 한 것 먼저, 마감이 가까운 순서로.
export default function MyAssignments() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    myAssignments().then(setItems).catch((e) => setError(e.message))
  }, [])

  const update = (next) => setItems((list) => list.map((x) => (x.id === next.id ? next : x)))
  const open = (items ?? []).filter((x) => !x.done_at)
  const done = (items ?? []).filter((x) => x.done_at)

  return (
    <main className="page page-with-tabs">
      <PageHeader title="내 과제" subtitle="코치가 낸 연습 과제" />
      <ErrorBox message={error} />
      {!items && !error && <Loading />}

      {items && items.length === 0 && (
        <div className="stack">
          <p className="card empty">아직 받은 과제가 없어요. 팀에 들어가 있으면 코치가 낸 과제가 여기 모여요.</p>
          <Link to="/community" className="secondary-button">
            팀 보러 가기
          </Link>
        </div>
      )}

      {open.length > 0 && (
        <section className="section">
          <h2>해야 할 과제 {open.length}</h2>
          {open.map((x) => (
            <AssignmentItem key={x.id} item={x} showGroup onChange={update} />
          ))}
        </section>
      )}
      {done.length > 0 && (
        <section className="section">
          <h2>한 과제 {done.length}</h2>
          {done.map((x) => (
            <AssignmentItem key={x.id} item={x} showGroup onChange={update} />
          ))}
        </section>
      )}
      <TabBar />
    </main>
  )
}
