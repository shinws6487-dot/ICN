import { createContext, useContext } from 'react'

// "지금 로그인한 사람" 정보를 앱 전체에 나눠 주는 통로(Context)와, 그 값을 꺼내 쓰는 Hook.
// 화면 부품(AuthProvider, RequireAuth)은 auth.jsx 에 있어요.
// 따로 둔 이유: 한 파일이 '화면 부품만' 내보내야 저장할 때 화면이 바로 바뀌는 기능(빠른 새로고침)이 잘 돼요.
export const AuthContext = createContext(null)

export const useAuth = () => useContext(AuthContext)
