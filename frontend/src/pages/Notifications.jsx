import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getNotifications, markNotificationsRead } from '../api.js'
import { ErrorBox, Loading, PageHeader, TabBar } from '../components/Common.jsx'
import { dueLabel, momentLabel, timeAgo } from '../format.js'

// 알림: 내 글에 달린 댓글, 내가 댓글 단 글에 이어진 댓글, 코치가 낸 새 과제 (내가 팀원인 팀만)
export default function Notifications() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    getNotifications()
      .then((d) => {
        setData(d)
        // 목록을 연 순간 '읽음'으로 해요. 이번 화면에서는 새 댓글 표시를 그대로 보여 줘요.
        if (d.unread) markNotificationsRead().then(() => window.dispatchEvent(new Event('notifications:read')))
      })
      .catch((e) => setError(e.message))
  }, [])

  return (
    <main className="page page-with-tabs">
      <PageHeader title="알림" subtitle="새 댓글과 코치가 낸 과제" backTo="/community" />
      <ErrorBox message={error} />
      {!data && !error && <Loading />}
      {data && data.items.length === 0 && (
        <p className="card empty">아직 알림이 없어요. 팀에 영상을 공유하면 코치·팀원의 댓글이 여기 모여요.</p>
      )}
      {data && data.items.length > 0 && (
        <div className="card-list">
          {data.items.map((n) =>
            n.type === 'assignment' ? (
              <Link key={`a-${n.id}`} to="/assignments" className={`card notice-row ${n.unread ? 'is-new' : ''}`}>
                <span className="row-between">
                  <strong className="small">
                    {n.author}
                    <span className="muted"> · 새 과제</span>
                  </strong>
                  {n.done ? (
                    <span className="badge badge-done">했어요</span>
                  ) : (
                    n.unread && <span className="badge badge-new">새 과제</span>
                  )}
                </span>
                <span className="small">{n.body}</span>
                <span className="tiny muted">
                  {[n.group_name, dueLabel(n.due_date), timeAgo(n.created_at)].filter(Boolean).join(' · ')}
                </span>
              </Link>
            ) : (
            <Link key={`c-${n.id}`} to={`/community/post/${n.post_id}`} className={`card notice-row ${n.unread ? 'is-new' : ''}`}>
              <span className="row-between">
                <strong className="small">
                  {n.author}
                  <span className="muted"> · {n.why === 'my_post' ? '내 글에 댓글' : '대화에 새 댓글'}</span>
                </strong>
                {n.unread && <span className="badge badge-new">새 댓글</span>}
              </span>
              <span className="small">
                {n.moment && <span className="chip-mini">{momentLabel(n.moment)}</span>}
                {n.body}
              </span>
              <span className="tiny muted">
                {n.group_name} · {timeAgo(n.created_at)}
              </span>
            </Link>
            ),
          )}
        </div>
      )}
      <TabBar />
    </main>
  )
}
