import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router-dom'
import App from './App.jsx'
import { AuthProvider } from './auth.jsx'
import DeviceGate from './components/DeviceGate.jsx'
import './styles.css'

// HashRouter: 주소가 /#/result/3 처럼 바뀌어요.
// FastAPI가 빌드된 화면을 그대로 보여 줄 때도 새로고침 문제가 없어요.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <DeviceGate>
      <HashRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </HashRouter>
    </DeviceGate>
  </StrictMode>,
)

// 빌드한 앱에서만 서비스 워커를 켜요 (개발 중에는 화면이 바로바로 바뀌어야 하니까).
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js'))
}
