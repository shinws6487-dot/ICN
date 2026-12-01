import { createContext, useContext, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import * as api from './api.js'
import { Loading } from './components/Common.jsx'

const AuthContext = createContext(null)

// 앱 전체에서 "지금 로그인한 사람"을 알 수 있게 해 줘요.
// user: undefined = 확인 중, null = 로그인 안 함, {id, nickname} = 로그인함
export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined)

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null))
    const onExpired = () => setUser(null)
    window.addEventListener('auth:expired', onExpired)
    return () => window.removeEventListener('auth:expired', onExpired)
  }, [])

  const value = {
    user,
    async login(username, password) {
      setUser(await api.login(username, password))
    },
    async signup(username, nickname, password) {
      setUser(await api.signup(username, nickname, password))
    },
    async logout() {
      await api.logout().catch(() => {})
      setUser(null)
    },
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)

// 로그인해야 볼 수 있는 화면을 감싸요. 로그인 안 했으면 로그인 화면으로 보내고,
// 로그인한 뒤에는 원래 가려던 화면(next)으로 돌아와요.
export function RequireAuth({ children }) {
  const { user } = useAuth()
  const location = useLocation()
  if (user === undefined) return <Loading />
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return children
}
