import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { deleteGroup, getGroup, removeMember, resetInviteCode, setMemberRole } from '../api.js'
import { Avatar, ErrorBox, Loading, PageHeader, RoleBadge } from '../components/Common.jsx'
import { CopyIcon, ShareIcon } from '../components/Icons.jsx'
import { KINDS } from '../format.js'

// 클립보드 복사. https 가 아닌 주소(같은 와이파이 테스트 등)에서는 navigator.clipboard 가 없어서 예전 방식으로 복사해요.
async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text)
  const ta = document.createElement('textarea')
  ta.value = text
  ta.setAttribute('readonly', '')
  ta.style.position = 'fixed'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  const ok = document.execCommand('copy')
  document.body.removeChild(ta)
  if (!ok) throw new Error('복사하지 못했어요. 코드를 직접 길게 눌러 복사해 주세요.')
}

// 팀원 목록 + 초대 코드 + 팀장 관리 기능
export default function GroupMembers() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [group, setGroup] = useState(null)
  const [copied, setCopied] = useState(false)
  const [confirm, setConfirm] = useState(null) // { type, userId? }
  const [error, setError] = useState('')

  const load = () => getGroup(id).then(setGroup).catch((e) => setError(e.message))
  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (!group) {
    return (
      <main className="page">
        <PageHeader title="팀원" backTo={`/community/${id}`} />
        <ErrorBox message={error} />
        {!error && <Loading />}
      </main>
    )
  }

  const isOwner = group.my_role === 'owner'
  const me = group.members.find((m) => m.is_me)
  const inviteText = `[투구 노트] '${group.name}' 팀에 초대해요. 앱에서 '팀 > 초대 코드로 참여'에 ${group.invite_code} 를 입력하세요.`

  async function run(fn) {
    setError('')
    try {
      await fn()
    } catch (e) {
      setError(e.message)
    }
  }

  async function copy() {
    await run(async () => {
      await copyText(group.invite_code)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  async function share() {
    if (navigator.share) {
      await navigator.share({ title: '투구 노트 팀 초대', text: inviteText }).catch(() => {})
    } else {
      await run(() => copyText(inviteText))
      setCopied(true)
    }
  }

  return (
    <main className="page">
      <PageHeader title={group.name} subtitle={`${KINDS[group.kind]} · 팀원 ${group.member_count}명`} backTo={`/community/${id}`} />

      {params.get('created') && (
        <p className="success-box">팀을 만들었어요! 아래 초대 코드를 팀원에게 보내 주세요.</p>
      )}

      <section className="card invite-card">
        <span className="muted small">초대 코드</span>
        <strong className="invite-code">{group.invite_code}</strong>
        <div className="grid-2">
          <button type="button" className="outline-button" onClick={copy}>
            <CopyIcon />
            {copied ? '복사했어요' : '코드 복사'}
          </button>
          <button type="button" className="outline-button" onClick={share}>
            <ShareIcon />
            초대 보내기
          </button>
        </div>
        {isOwner && (
          <button type="button" className="text-button muted" onClick={() => run(async () => {
            const r = await resetInviteCode(id)
            setGroup({ ...group, invite_code: r.invite_code })
          })}>
            코드가 밖으로 새었다면: 새 코드로 바꾸기
          </button>
        )}
      </section>

      <section className="section">
        <h2>팀원</h2>
        <ul className="member-list">
          {group.members.map((m) => (
            <li key={m.id} className="card member-row">
              <Avatar name={m.nickname} />
              <span className="row-text">
                <strong>
                  {m.nickname} {m.is_me && <span className="muted tiny">(나)</span>}
                </strong>
              </span>
              <RoleBadge role={m.role} showMember />
              {isOwner && m.role !== 'owner' && (
                <div className="member-actions">
                  <button
                    type="button"
                    className="tiny-button"
                    onClick={() => run(async () => {
                      await setMemberRole(id, m.id, m.role === 'coach' ? 'member' : 'coach')
                      await load()
                    })}
                  >
                    {m.role === 'coach' ? '팀원으로' : '코치로 지정'}
                  </button>
                  {confirm?.type === 'kick' && confirm.userId === m.id ? (
                    <button type="button" className="tiny-button danger" onClick={() => run(async () => {
                      await removeMember(id, m.id)
                      setConfirm(null)
                      await load()
                    })}>
                      정말 내보내기
                    </button>
                  ) : (
                    <button type="button" className="tiny-button" onClick={() => setConfirm({ type: 'kick', userId: m.id })}>
                      내보내기
                    </button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>

      <ErrorBox message={error} />

      <section className="danger-zone">
        {isOwner ? (
          confirm?.type === 'delete' ? (
            <div className="confirm-row">
              <span className="small">팀의 모든 글과 댓글이 지워져요. 되돌릴 수 없어요.</span>
              <button type="button" className="danger-button" onClick={() => run(async () => {
                await deleteGroup(id)
                navigate('/community', { replace: true })
              })}>
                팀 삭제
              </button>
              <button type="button" className="text-button" onClick={() => setConfirm(null)}>
                취소
              </button>
            </div>
          ) : (
            <button type="button" className="text-button muted" onClick={() => setConfirm({ type: 'delete' })}>
              팀 삭제하기
            </button>
          )
        ) : confirm?.type === 'leave' ? (
          <div className="confirm-row">
            <span className="small">팀을 나가면 내가 이 팀에 올린 글도 함께 지워져요.</span>
            <button type="button" className="danger-button" onClick={() => run(async () => {
              await removeMember(id, me.id)
              navigate('/community', { replace: true })
            })}>
              나가기
            </button>
            <button type="button" className="text-button" onClick={() => setConfirm(null)}>
              취소
            </button>
          </div>
        ) : (
          <button type="button" className="text-button muted" onClick={() => setConfirm({ type: 'leave' })}>
            팀 나가기
          </button>
        )}
      </section>
    </main>
  )
}
