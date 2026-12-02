import { useEffect, useRef, useState } from 'react'

// 촬영 도우미: 앱 안에서 카메라를 열고, 화면 위에 '사람이 들어갈 자리'와 '바닥선'을 겹쳐 보여 줘요.
// 처음부터 잘 찍으면 분석 정확도가 가장 크게 올라가요.
//
// 브라우저 보안 규칙상 카메라는 https 주소(또는 localhost)에서만 열려요.
// 같은 와이파이의 http://192.168... 주소에서는 안 되니, 그때는 기본 카메라 앱으로 찍어 주세요.
const MAX_SEC = 15 // 서버는 20초까지 받아요. 투구·스윙 한 번이면 충분해서 여유 있게 끊어요.

// 녹화 형식: 안드로이드 크롬은 webm, 아이폰 사파리는 mp4 를 만들어요.
function pickType() {
  if (typeof MediaRecorder === 'undefined') return null
  for (const t of ['video/mp4', 'video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm']) {
    if (MediaRecorder.isTypeSupported(t)) return t
  }
  return ''
}

export function cameraGuideSupported() {
  return Boolean(window.isSecureContext && navigator.mediaDevices?.getUserMedia && pickType() !== null)
}

export default function CameraGuide({ onDone, onClose, kind = 'pitch' }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const recRef = useRef(null)
  const timerRef = useRef(null)
  const [error, setError] = useState('')
  const [recording, setRecording] = useState(false)
  const [sec, setSec] = useState(0)
  const [fps, setFps] = useState(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let cancelled = false
    navigator.mediaDevices
      .getUserMedia({
        audio: false,
        // 뒤쪽 카메라, 가로가 넓게, 가능하면 초당 60프레임 (릴리스 순간이 더 정확해져요)
        video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 60 } },
      })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop())
          return
        }
        streamRef.current = stream
        if (videoRef.current) videoRef.current.srcObject = stream
        setFps(stream.getVideoTracks()[0]?.getSettings?.().frameRate ?? null)
        setReady(true)
      })
      .catch(() => setError('카메라를 열 수 없어요. 카메라 권한을 허용했는지 확인하거나, 기본 카메라 앱으로 찍어 주세요.'))
    return () => {
      cancelled = true
      clearInterval(timerRef.current)
      streamRef.current?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  function start() {
    const type = pickType()
    const chunks = []
    const rec = new MediaRecorder(streamRef.current, type ? { mimeType: type } : undefined)
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
    rec.onstop = () => {
      const mime = rec.mimeType || type || 'video/webm'
      const ext = mime.includes('mp4') ? 'mp4' : 'webm'
      const file = new File(chunks, `pitch-${Date.now()}.${ext}`, { type: mime.split(';')[0] })
      onDone(file)
    }
    rec.start()
    recRef.current = rec
    setRecording(true)
    setSec(0)
    const startedAt = Date.now()
    timerRef.current = setInterval(() => {
      const s = Math.floor((Date.now() - startedAt) / 1000)
      setSec(s)
      if (s >= MAX_SEC) stop()
    }, 250)
  }

  function stop() {
    clearInterval(timerRef.current)
    if (recRef.current?.state === 'recording') recRef.current.stop()
    setRecording(false)
  }

  return (
    <div className="camera-guide" role="dialog" aria-label="촬영 도우미">
      <video ref={videoRef} autoPlay muted playsInline className="camera-video" />

      {/* 가이드 겹쳐 보기: 사람이 들어갈 칸(화면 높이의 70%)과 바닥선 */}
      <svg className="camera-overlay" viewBox="0 0 160 90" preserveAspectRatio="none" aria-hidden="true">
        <rect x="45" y="8" width="70" height="72" rx="3" className="guide-box" />
        <line x1="4" x2="156" y1="80" y2="80" className="guide-ground" />
      </svg>

      <div className="camera-top">
        <button type="button" className="camera-close" onClick={onClose} aria-label="촬영 도우미 닫기">
          ✕
        </button>
        <ul className="camera-tips">
          {kind === 'bat' ? (
            <>
              <li>
                타자의 <strong>배가 보이는 쪽</strong>에서, 휴대폰은 가로로 고정
              </li>
              <li>점선 칸 안에 머리부터 발끝, 배트 끝까지</li>
              <li>앞발을 내딛는 자리까지 칸 안에</li>
              <li>발이 초록 바닥선에 오게</li>
            </>
          ) : (
            <>
              <li>
                투수 <strong>옆(측면)</strong>에서, 휴대폰은 가로로 고정
              </li>
              <li>점선 칸 안에 머리부터 발끝까지</li>
              <li>앞발 착지 자리가 칸 오른쪽(또는 왼쪽) 안에</li>
              <li>발이 초록 바닥선에 오게</li>
            </>
          )}
        </ul>
        {fps && fps < 50 && (
          <p className="camera-warn">
            지금 카메라가 초당 {Math.round(fps)}프레임이에요. 더 정확하게 보려면 휴대폰 카메라 앱의 슬로모션으로 찍어 올려 주세요.
          </p>
        )}
      </div>

      {error ? (
        <p className="camera-error">{error}</p>
      ) : (
        <div className="camera-bottom">
          {recording && <span className="camera-time">● {sec}초 / 최대 {MAX_SEC}초</span>}
          <button
            type="button"
            className={`camera-shutter ${recording ? 'is-recording' : ''}`}
            onClick={recording ? stop : start}
            disabled={!ready}
            aria-label={recording ? '촬영 멈추기' : '촬영 시작'}
          />
        </div>
      )}
    </div>
  )
}
