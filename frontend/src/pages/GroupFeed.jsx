import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getGroup, listPosts } from '../api.js'
import { ErrorBox, Loading, PageHeader, TabBar } from '../components/Common.jsx'
import { ChevronRight, TeamIcon, VideoIcon } from '../components/Icons.jsx'
import PostCard from '../components/PostCard.jsx'
import { KINDS } from '../format.js'

const PAGE = 20

// 팀 피드: 팀원들이 공유한 투구·타격 영상과 글
export default function GroupFeed() {
  const { id } = useParams()
  const [group, setGroup] = useState(null)
  const [posts, setPosts] = useState(null)
  const [hasMore, setHasMore] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getGroup(id).then(setGroup).catch((e) => setError(e.message))
    listPosts(id)
      .then((list) => {
        setPosts(list)
        setHasMore(list.length === PAGE)
      })
      .catch((e) => setError(e.message))
  }, [id])

  async function loadMore() {
    const more = await listPosts(id, posts[posts.length - 1].id)
    setPosts([...posts, ...more])
    setHasMore(more.length === PAGE)
  }

  const update = (p) => setPosts((list) => list.map((x) => (x.id === p.id ? p : x)))

  return (
    <main className="page page-with-tabs">
      <PageHeader
        title={group?.name ?? '팀'}
        subtitle={group ? `${KINDS[group.kind]} · 팀원 ${group.member_count}명` : ''}
        backTo="/community"
        right={
          <Link to={`/community/${id}/members`} className="icon-button" aria-label="팀원과 초대 코드">
            <TeamIcon />
          </Link>
        }
      />
      {group?.description && <p className="muted small group-desc">{group.description}</p>}

      <Link to={`/community/new?group=${id}`} className="card compose-card">
        <span className="cta-icon small-icon">
          <VideoIcon />
        </span>
        <span className="row-text">
          <strong>투구·타격 영상 공유하기</strong>
          <span className="muted small">코치와 팀원에게 의견을 받아 보세요</span>
        </span>
      </Link>

      {group && (
        <Link to={`/community/${id}/assignments`} className="card row-card">
          <span className="row-text">
            <strong>{group.my_role === 'member' ? '이 팀에서 받은 과제' : '과제 내기·현황'}</strong>
            <span className="muted small">
              {group.my_role === 'member' ? '코치가 낸 연습 과제를 확인하고 했어요로 표시해요' : '팀원에게 연습 과제를 내고, 누가 했는지 봐요'}
            </span>
          </span>
          <ChevronRight />
        </Link>
      )}

      <ErrorBox message={error} />
      {!posts && !error && <Loading />}
      {posts && posts.length === 0 && (
        <p className="card empty">아직 글이 없어요. 첫 투구·타격 영상을 공유해 보세요!</p>
      )}
      {posts && (
        <div className="feed">
          {posts.map((p) => (
            <PostCard key={p.id} post={p} onChange={update} />
          ))}
        </div>
      )}
      {hasMore && (
        <button type="button" className="outline-button" onClick={loadMore}>
          이전 글 더 보기
        </button>
      )}

      <TabBar />
    </main>
  )
}
