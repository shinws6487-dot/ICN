import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { addComment, deleteComment, deletePost, getPost } from '../api.js'
import AiCoach from '../components/AiCoach.jsx'
import { AnalysisViewer, MetricGrid } from '../components/AnalysisViewer.jsx'
import { Avatar, ErrorBox, Loading, PageHeader, RoleBadge } from '../components/Common.jsx'
import { CommentIcon } from '../components/Icons.jsx'
import { LikeButton, PostAuthor } from '../components/PostCard.jsx'
import { formatDate, handLabel, momentLabel, momentsFor, pitchLabel, timeAgo } from '../format.js'

// 게시글 하나: 공유한 투구·타격 영상(장면·지표) + 댓글. 댓글은 특정 장면을 골라서 달 수 있어요.
export default function PostDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [post, setPost] = useState(null)
  const [moment, setMoment] = useState('foot_plant')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getPost(id).then(setPost).catch((e) => setError(e.message))
  }, [id])

  if (!post) {
    return (
      <main className="page">
        <PageHeader title="게시글" backTo="/community" />
        <ErrorBox message={error} />
        {!error && <Loading />}
      </main>
    )
  }

  const a = post.analysis
  const feedUrl = `/community/${post.group.id}`

  async function removePost() {
    try {
      await deletePost(post.id)
      navigate(feedUrl, { replace: true })
    } catch (e) {
      setError(e.message)
    }
  }

  function jumpTo(m) {
    setMoment(m)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <main className="page">
      <PageHeader title={post.group.name} subtitle="게시글" backTo={feedUrl} />

      <article className="stack">
        <PostAuthor post={post} />
        {post.body && <p className="post-body">{post.body}</p>}

        {a ? (
          <div className="split">
            <div className="split-main">
              <p className="small strong">
                {formatDate(a.created_at)} · {pitchLabel(a)} · {handLabel(a.hand, a.kind)}
              </p>
              <AnalysisViewer analysis={a} moment={moment} onMomentChange={setMoment} />
            </div>
            <div className="split-side">
              <MetricGrid metrics={a.metrics} onPick={setMoment} kind={a.kind} />
            </div>
          </div>
        ) : null}
        {a?.status === 'done' && <AiCoach analysisId={a.id} />}

        <div className="post-actions">
          <LikeButton post={post} onChange={(p) => setPost({ ...post, ...p })} />
          <span className="action" aria-hidden="true">
            <CommentIcon />
            {post.comments.length}
          </span>
          {post.can_delete && !confirmDelete && (
            <button type="button" className="text-button muted push-right" onClick={() => setConfirmDelete(true)}>
              글 삭제
            </button>
          )}
        </div>
        {confirmDelete && (
          <div className="confirm-row">
            <span className="small">이 글과 댓글을 모두 지울까요?</span>
            <button type="button" className="danger-button" onClick={removePost}>
              삭제
            </button>
            <button type="button" className="text-button" onClick={() => setConfirmDelete(false)}>
              취소
            </button>
          </div>
        )}
      </article>

      <section className="section">
        <h2>댓글 {post.comments.length}</h2>
        {post.comments.length === 0 && <p className="muted small">첫 의견을 남겨 보세요.</p>}
        <ul className="comment-list">
          {post.comments.map((c) => (
            <CommentItem
              key={c.id}
              c={c}
              kind={a?.kind}
              onJump={jumpTo}
              onDeleted={() => setPost({ ...post, comments: post.comments.filter((x) => x.id !== c.id) })}
            />
          ))}
        </ul>
        <CommentForm
          postId={post.id}
          hasAnalysis={!!a}
          kind={a?.kind}
          currentMoment={moment}
          onAdded={(c) => setPost({ ...post, comments: [...post.comments, c] })}
        />
      </section>

      <ErrorBox message={error} />
    </main>
  )
}

function CommentItem({ c, kind, onJump, onDeleted }) {
  const [error, setError] = useState('')
  async function remove() {
    try {
      await deleteComment(c.id)
      onDeleted()
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <li className={`comment ${c.author.role === 'coach' || c.author.role === 'owner' ? 'comment-staff' : ''}`}>
      <Avatar name={c.author.nickname} size={32} />
      <div className="comment-body">
        <div className="comment-head">
          <strong className="small">{c.author.nickname}</strong>
          <RoleBadge role={c.author.role} />
          <span className="muted tiny">{timeAgo(c.created_at)}</span>
        </div>
        {c.moment && (
          <button type="button" className="moment-tag" onClick={() => onJump(c.moment)}>
            {momentLabel(c.moment, kind)} 장면 보기
          </button>
        )}
        <p className="small">{c.body}</p>
        {c.can_delete && (
          <button type="button" className="tiny-button" onClick={remove}>
            삭제
          </button>
        )}
        <ErrorBox message={error} />
      </div>
    </li>
  )
}

function CommentForm({ postId, hasAnalysis, kind, currentMoment, onAdded }) {
  const [body, setBody] = useState('')
  const [withMoment, setWithMoment] = useState(false)
  const [moment, setMoment] = useState(currentMoment)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // 위에서 보던 장면(currentMoment)이 바뀌면 댓글을 달 장면도 그 장면으로 맞춰요.
  // useEffect 로 하면 화면을 한 번 더 그려서, 그리는 도중에 '지난번 값'과 비교해 바로 맞춰요.
  const [lastCurrent, setLastCurrent] = useState(currentMoment)
  if (currentMoment !== lastCurrent) {
    setLastCurrent(currentMoment)
    setMoment(currentMoment)
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onAdded(await addComment(postId, body, hasAnalysis && withMoment ? moment : null))
      setBody('')
      setWithMoment(false)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card comment-form" onSubmit={submit}>
      {hasAnalysis && (
        <div className="stack-sm">
          <label className="check">
            <input type="checkbox" checked={withMoment} onChange={(e) => setWithMoment(e.target.checked)} />
            특정 장면에 대한 의견이에요
          </label>
          {withMoment && (
            <select value={moment} onChange={(e) => setMoment(e.target.value)} aria-label="장면 선택">
              {momentsFor(kind).map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                </option>
              ))}
            </select>
          )}
        </div>
      )}
      <label htmlFor="comment" className="visually-hidden">
        댓글
      </label>
      <textarea
        id="comment"
        rows={3}
        maxLength={500}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        placeholder="의견을 남겨 주세요. 서로 존중하는 말로 써 주세요."
      />
      <ErrorBox message={error} />
      <button type="submit" className="primary-button small-button" disabled={busy || !body.trim()}>
        댓글 달기
      </button>
    </form>
  )
}
