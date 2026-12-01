import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 개발할 때 /api, /media 요청은 FastAPI 서버(8000번 포트)로 넘겨요.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // 휴대폰·태블릿 전용 앱이라, 같은 와이파이의 기기에서 바로 열 수 있게 네트워크 주소로도 열어 둬요.
    host: true,
    proxy: {
      '/api': 'http://localhost:8000',
      '/media': 'http://localhost:8000',
    },
  },
})
