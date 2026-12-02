import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toggleLike } from '../api.js'
import { Avatar, RoleBadge } from './Common.jsx'
import { CommentIcon, HeartIcon } from './Icons.jsx'
import { formatDate, formatValue, handLabel, metricsFor, pitchLabel, timeAgo } from '../format.js'

export function PostAuthor({ post }) {
  return (
    <div className="post-author">
      <Avatar name={post.author.nickname} />
      <div className="row-text">
        <strong className="author-line">
          {post.author.nickname} <RoleBadge role={post.author.role} />
        </strong>
        <span className="muted tiny">{timeAgo(post.created_at)}</span>
      </div>
    </div>
  )
}

export function LikeButton({ post, onChange }) {
  const [busy, setBusy] = useState(false)
  async function click() {
    if (busy) return
    setBusy(true)
    try {
      const r = await toggleLike(post.id)
      onChange({ ...post, liked_by_me: r.liked, like_count: r.like_count })
    } finally {
      setBusy(false)
    }
  }
  return (
    <button
      type="button"
      className={`action ${post.liked_by_me ? 'action-on' : ''}`}
      aria-pressed={post.liked_by_me}
      aria-label={`좋아요 ${post.like_count}개`}
      onClick={click}
    >
      <HeartIcon filled={post.liked_by_me} />
      {post.like_count}
    </button>
  )
}

// 피드에 보이는 게시글 한 장
export default function PostCard({ post, onChange }) {
  const a = post.analysis
  return (
    <article className="card post-card">
      <PostAuthor post={post} />
      <Link to={`/community/post/${post.id}`} className="post-link">
        {post.body && <p className="post-body clamp">{post.body}</p>}
        {a && (
          <div className="post-analysis">
            {a.thumbnail_url && <img src={a.thumbnail_url} alt={`공유한 ${a.kind === 'bat' ? '타격' : '투구'}의 발 착지 장면`} />}
            <div className="post-analysis-info">
              <span className="small strong">
                {formatDate(a.created_at)} · {pitchLabel(a)} · {handLabel(a.hand, a.kind)}
              </span>
              <div className="mini-metrics">
                {metricsFor(a.kind).map((m) => (
                  <span key={m.key} className="tiny">
                    <span className="muted">{m.short}</span> <strong>{formatValue(a.metrics?.[m.key], m.unit)}</strong>
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </Link>
      <div className="post-actions">
        <LikeButton post={post} onChange={onChange} />
        <Link to={`/community/post/${post.id}`} className="action" aria-label={`댓글 ${post.comment_count}개`}>
          <CommentIcon />
          {post.comment_count}
        </Link>
      </div>
    </article>
  )
}
