// ESLint 설정 — 코드를 꼼꼼히 읽어 주는 선배 (수업 20강).
// 실행: npm run lint
// npm create vite@latest 로 React 프로젝트를 만들 때 들어가는 기본 설정과 같아요.
import js from '@eslint/js'
import { defineConfig, globalIgnores } from 'eslint/config'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import globals from 'globals'

export default defineConfig([
  globalIgnores(['dist']), // 빌드 결과물은 검사하지 않아요
  {
    files: ['**/*.{js,jsx}'],
    extends: [
      js.configs.recommended, // 자바스크립트 기본 규칙 (안 쓰는 변수, 없는 변수 등)
      reactHooks.configs.flat.recommended, // useEffect 등 Hook 규칙
      reactRefresh.configs.vite, // 저장하면 화면이 바로 바뀌는 기능(HMR)이 잘 되게
    ],
    languageOptions: {
      ecmaVersion: 'latest',
      globals: globals.browser,
      parserOptions: { ecmaFeatures: { jsx: true }, sourceType: 'module' },
    },
    rules: {
      // 대문자로 시작하는 이름(컴포넌트·상수)은 '안 쓰는 변수' 검사에서 빼요
      'no-unused-vars': ['error', { varsIgnorePattern: '^[A-Z_]' }],
    },
  },
  {
    // 서비스 워커는 브라우저 창이 아니라 서비스 워커 환경에서 돌아가요 (self, caches 같은 이름을 써요)
    files: ['public/sw.js'],
    languageOptions: { globals: globals.serviceworker },
  },
])
