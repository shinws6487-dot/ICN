// 이 휴대폰 브라우저가 앱 안 촬영(촬영 도우미)을 할 수 있는지 확인하는 함수들.
// 화면 부품(CameraGuide.jsx)과 따로 둬요 (한 파일은 화면 부품만 내보내기 — ESLint react-refresh 규칙).

// 녹화 형식: 안드로이드 크롬은 webm, 아이폰 사파리는 mp4 를 만들어요.
export function pickType() {
  if (typeof MediaRecorder === 'undefined') return null
  for (const t of ['video/mp4', 'video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm']) {
    if (MediaRecorder.isTypeSupported(t)) return t
  }
  return ''
}

export function cameraGuideSupported() {
  return Boolean(window.isSecureContext && navigator.mediaDevices?.getUserMedia && pickType() !== null)
}
