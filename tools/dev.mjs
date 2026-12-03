// 개발 서버 한 번에 켜기:  맨 위 폴더(C:\SWS\pitch-note)에서  npm run dev:api
//
// 하는 일
// - [api] 백엔드:  backend 폴더에서  python -m uvicorn app.main:app --reload   (8000번)
// - [web] 화면:    frontend 폴더에서  npm run dev                                (5173번)
// 두 서버의 출력을 한 터미널에 이름표([api]/[web])를 붙여 보여 주고,
// Ctrl+C 한 번이면 둘 다 꺼져요. 한쪽이 오류로 꺼지면 다른 쪽도 같이 꺼요.
//
// 새 패키지 없이 Node 에 들어 있는 기능(child_process, readline, net)만 써요.
import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import net from 'node:net'
import path from 'node:path'
import readline from 'node:readline'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const BACKEND = path.join(ROOT, 'backend')
const FRONTEND = path.join(ROOT, 'frontend')
const isWin = process.platform === 'win32'

// 파이썬: 환경 변수 PITCH_NOTE_PYTHON > 프로젝트 옆 가상환경(C:\SWS\penv) > 그냥 python
function findPython() {
  if (process.env.PITCH_NOTE_PYTHON) return process.env.PITCH_NOTE_PYTHON
  const venv = isWin
    ? path.join(ROOT, '..', 'penv', 'Scripts', 'python.exe')
    : path.join(ROOT, '..', 'penv', 'bin', 'python')
  return existsSync(venv) ? venv : 'python'
}

const COLORS = { api: '\x1b[36m', web: '\x1b[32m', info: '\x1b[33m' } // 하늘색, 초록색, 노란색
const RESET = '\x1b[0m'
const say = (msg) => console.log(`${COLORS.info}[dev]${RESET} ${msg}`)

// 포트가 이미 쓰이고 있는지 (이미 켜 둔 서버가 있는지) 확인.
// 그 포트에 직접 접속해 봐요. 화면 서버(Vite)는 IPv6(::)로, 백엔드는 IPv4(127.0.0.1)로 열려서 둘 다 확인해요.
function canConnect(port, host) {
  return new Promise((resolve) => {
    const socket = net.connect({ port, host })
    const done = (ok) => {
      socket.destroy()
      resolve(ok)
    }
    socket.setTimeout(500, () => done(false))
    socket.once('connect', () => done(true))
    socket.once('error', () => done(false))
  })
}

async function portInUse(port) {
  const results = await Promise.all([canConnect(port, '127.0.0.1'), canConnect(port, '::1')])
  return results.some(Boolean)
}

// 자식 프로그램을 켜고, 출력 한 줄마다 이름표를 붙여요
function start(name, command, args, options) {
  const child = spawn(command, args, { ...options, stdio: ['ignore', 'pipe', 'pipe'] })
  for (const stream of [child.stdout, child.stderr]) {
    readline.createInterface({ input: stream }).on('line', (line) => {
      console.log(`${COLORS[name]}[${name}]${RESET} ${line}`)
      hint(name, line)
    })
  }
  return child
}

// 자주 나는 오류에 한국어 도움말을 덧붙여요
function hint(name, line) {
  if (line.includes('Found another Vite dev process')) {
    say('화면 서버가 이미 다른 터미널에서 켜져 있어요. 그 터미널에서 Ctrl+C 로 끈 다음 다시 실행해 주세요.')
  } else if (line.includes("No module named 'uvicorn'") || line.includes('No module named uvicorn')) {
    say('이 파이썬에 패키지가 없어요. backend 폴더에서  pip install -r requirements.txt  를 먼저 해 주세요.')
  }
}

// 자식과 그 자식(손자)까지 모두 끄기. Windows 는 taskkill /T 로 '가족 전체'를 꺼요.
function stop(child) {
  if (!child || child.exitCode !== null || child.killed) return
  if (isWin) spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' })
  else child.kill('SIGTERM')
}

async function main() {
  const apiPort = Number(process.env.PITCH_NOTE_API_PORT || 8000)
  const webPort = Number(process.env.PITCH_NOTE_WEB_PORT || 5173)

  // 미리 확인: 준비가 안 됐으면 무엇을 하면 되는지 알려 주고 멈춰요
  if (!existsSync(path.join(FRONTEND, 'node_modules'))) {
    say('frontend 패키지가 없어요.  cd frontend  →  npm install  을 먼저 해 주세요.')
    process.exit(1)
  }
  const busy = []
  if (await portInUse(apiPort)) busy.push(`${apiPort}번(백엔드)`)
  if (await portInUse(webPort)) busy.push(`${webPort}번(화면)`)
  if (busy.length) {
    say(`${busy.join(', ')} 포트가 이미 쓰이고 있어요. 다른 터미널에서 켜 둔 서버를 Ctrl+C 로 끈 다음 다시 실행해 주세요.`)
    process.exit(1)
  }

  const python = findPython()
  say(`백엔드 http://localhost:${apiPort}  ·  화면 http://localhost:${webPort}  (끄기: Ctrl+C)`)
  say(`파이썬: ${python}`)

  const api = start('api', python, ['-m', 'uvicorn', 'app.main:app', '--reload', '--port', String(apiPort)], {
    cwd: BACKEND,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUNBUFFERED: '1' },
  })
  // npm 은 Windows 에서 npm.cmd 라서 셸을 거쳐 켜요
  const web = start('web', 'npm', ['run', 'dev', '--', '--port', String(webPort), '--strictPort'], {
    cwd: FRONTEND,
    shell: isWin,
    env: process.env,
  })

  let closing = false
  function shutdown(code, why) {
    if (closing) return
    closing = true
    if (why) say(why)
    stop(api)
    stop(web)
    setTimeout(() => process.exit(code), 300)
  }

  api.on('error', (e) => shutdown(1, `백엔드를 켜지 못했어요 (${e.message}). 파이썬 경로를 확인해 주세요: ${python}`))
  web.on('error', (e) => shutdown(1, `화면 서버를 켜지 못했어요 (${e.message}).`))
  api.on('exit', (c) => shutdown(c ?? 1, closing ? '' : `백엔드가 꺼졌어요 (코드 ${c}). 화면 서버도 같이 끌게요.`))
  web.on('exit', (c) => shutdown(c ?? 1, closing ? '' : `화면 서버가 꺼졌어요 (코드 ${c}). 백엔드도 같이 끌게요.`))

  process.on('SIGINT', () => shutdown(0, '끄는 중이에요…'))
  process.on('SIGTERM', () => shutdown(0, '끄는 중이에요…'))
}

main()
