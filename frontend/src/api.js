// 서버(FastAPI)와 통신하는 함수 모음. 화면 코드에서는 이 함수들만 불러 써요.
// 로그인 정보는 쿠키로 오가서, 따로 토큰을 챙길 필요가 없어요.

// 로그인이 풀렸을 때(401) 앱 전체에 알려서 로그인 화면으로 보내요.
function notifyExpired(path) {
  if (!path.startsWith('/api/auth/')) window.dispatchEvent(new Event('auth:expired'))
}

async function request(path, { method = 'GET', json, ...rest } = {}) {
  const options = { method, credentials: 'same-origin', ...rest }
  if (json !== undefined) {
    options.headers = { 'Content-Type': 'application/json' }
    options.body = JSON.stringify(json)
  }
  const res = await fetch(path, options)
  if (!res.ok) {
    if (res.status === 401) notifyExpired(path)
    let message = '서버와 통신하지 못했어요. 서버가 켜져 있는지 확인해 주세요.'
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* 본문이 JSON이 아니면 기본 메시지 사용 */
    }
    const err = new Error(message)
    err.status = res.status
    throw err
  }
  return res.status === 204 ? null : res.json()
}

// ----- 로그인 -----
export const me = () => request('/api/auth/me')
export const login = (username, password) => request('/api/auth/login', { method: 'POST', json: { username, password } })
export const signup = (username, nickname, password) =>
  request('/api/auth/signup', { method: 'POST', json: { username, nickname, password } })
export const logout = () => request('/api/auth/logout', { method: 'POST' })

// ----- 내 분석 (투구·타격) -----
// filters: { kind: 'pitch' | 'bat', q: '검색어' } — 서버가 메모·구종에서 검색어를 찾아요 (수업 21강 검색 API)
export function listAnalyses(status, filters = {}) {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  if (filters.kind) params.set('kind', filters.kind)
  if (filters.q?.trim()) params.set('q', filters.q.trim())
  const qs = params.toString()
  return request(qs ? `/api/analyses?${qs}` : '/api/analyses')
}
// ----- AI 코치 도우미 (PC 의 Ollama) -----
export const aiStatus = () => request('/api/ai/status')
export const aiChat = ({ question, analysisId = null, history = [] }) =>
  request('/api/ai/chat', { method: 'POST', json: { question, analysis_id: analysisId, history } })

// 내 완료 기록 CSV 파일 주소 (링크로 열면 로그인 쿠키가 같이 가서 바로 내려받아져요)
export const exportCsvUrl = (kind) => `/api/analyses/export.csv?kind=${kind}`
export const getAnalysis = (id) => request(`/api/analyses/${id}`)
export const deleteAnalysis = (id) => request(`/api/analyses/${id}`, { method: 'DELETE' })
export const getComparison = (before, after) => request(`/api/compare?before=${before}&after=${after}`)

// 영상 업로드는 진행률을 보여 주려고 XMLHttpRequest 를 써요 (fetch 는 업로드 진행률을 못 알려 줘요).
export function uploadAnalysis({ file, kind, hand, pitchType, armStyle, pitchCount, fatigue, pain, memo }, onProgress) {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    form.append('video', file)
    form.append('kind', kind ?? 'pitch')
    form.append('hand', hand)
    form.append('pitch_type', pitchType)
    form.append('arm_style', armStyle)
    form.append('pitch_count', pitchCount ?? '')
    form.append('fatigue', fatigue ?? '')
    form.append('pain', pain ? '1' : '0')
    form.append('memo', memo)

    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/analyses')
    xhr.withCredentials = true
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total)
    }
    xhr.onload = () => {
      let body = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        /* 무시 */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body)
      else {
        if (xhr.status === 401) notifyExpired('/api/analyses')
        reject(new Error(body?.detail || '업로드에 실패했어요.'))
      }
    }
    xhr.onerror = () => reject(new Error('서버와 연결되지 않았어요. 와이파이와 서버 상태를 확인해 주세요.'))
    xhr.send(form)
  })
}

// ----- 커뮤니티: 팀 -----
export const listGroups = () => request('/api/groups')
export const createGroup = (name, kind, description) =>
  request('/api/groups', { method: 'POST', json: { name, kind, description } })
export const joinGroup = (inviteCode) => request('/api/groups/join', { method: 'POST', json: { invite_code: inviteCode } })
export const getGroup = (id) => request(`/api/groups/${id}`)
export const deleteGroup = (id) => request(`/api/groups/${id}`, { method: 'DELETE' })
export const resetInviteCode = (id) => request(`/api/groups/${id}/invite-code`, { method: 'POST' })
export const setMemberRole = (groupId, userId, role) =>
  request(`/api/groups/${groupId}/members/${userId}`, { method: 'PATCH', json: { role } })
export const removeMember = (groupId, userId) =>
  request(`/api/groups/${groupId}/members/${userId}`, { method: 'DELETE' })

// ----- 커뮤니티: 게시글·댓글 -----
export const listPosts = (groupId, beforeId) =>
  request(`/api/groups/${groupId}/posts${beforeId ? `?before_id=${beforeId}` : ''}`)
export const createPost = (groupId, body, analysisId) =>
  request(`/api/groups/${groupId}/posts`, { method: 'POST', json: { body, analysis_id: analysisId ?? null } })
export const getPost = (id) => request(`/api/posts/${id}`)
export const deletePost = (id) => request(`/api/posts/${id}`, { method: 'DELETE' })
export const toggleLike = (id) => request(`/api/posts/${id}/like`, { method: 'POST' })
export const addComment = (postId, body, moment) =>
  request(`/api/posts/${postId}/comments`, { method: 'POST', json: { body, moment: moment || null } })
export const deleteComment = (id) => request(`/api/comments/${id}`, { method: 'DELETE' })

// ----- 코치 과제 -----
export const listGroupAssignments = (groupId) => request(`/api/groups/${groupId}/assignments`)
export const createAssignment = (groupId, { title, body, dueDate, assigneeIds }) =>
  request(`/api/groups/${groupId}/assignments`, {
    method: 'POST',
    json: { title, body, due_date: dueDate || null, assignee_ids: assigneeIds ?? [] },
  })
export const deleteAssignmentBatch = (groupId, batch) =>
  request(`/api/groups/${groupId}/assignments/${batch}`, { method: 'DELETE' })
export const myAssignments = () => request('/api/assignments/mine')
export const markAssignmentDone = (id, note) => request(`/api/assignments/${id}/done`, { method: 'POST', json: { note } })
export const undoAssignment = (id) => request(`/api/assignments/${id}/undo`, { method: 'POST' })

// ----- 새 댓글 알림 -----
export const getNotifications = () => request('/api/notifications')
export const markNotificationsRead = () => request('/api/notifications/read', { method: 'POST' })
