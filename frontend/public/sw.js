// 서비스 워커: 앱 화면(HTML·JS·CSS·아이콘)만 저장해 두어 홈 화면 앱이 빨리 열리게 해요.
// 개인 정보가 담긴 /api, /media 요청은 저장하지 않고 항상 서버에서 받아요.
const CACHE = 'pitch-note-v3' // 아이콘·화면을 바꾸면 숫자를 올려요 (예전 저장본을 지우고 새로 받게)

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/manifest.webmanifest'])))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))),
  )
  self.clients.claim()
})

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)
  if (event.request.method !== 'GET' || url.origin !== location.origin) return
  if (url.pathname.startsWith('/api') || url.pathname.startsWith('/media')) return

  // 화면 이동: 먼저 서버에서 받고, 안 되면(오프라인) 저장해 둔 화면을 보여 줘요.
  if (event.request.mode === 'navigate') {
    event.respondWith(fetch(event.request).catch(() => caches.match('/')))
    return
  }

  // 빌드된 파일과 아이콘: 저장된 것을 먼저 쓰고, 없으면 받아서 저장해요.
  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/')) {
    event.respondWith(
      caches.match(event.request).then(
        (hit) =>
          hit ||
          fetch(event.request).then((res) => {
            const copy = res.clone()
            caches.open(CACHE).then((c) => c.put(event.request, copy))
            return res
          }),
      ),
    )
  }
})
