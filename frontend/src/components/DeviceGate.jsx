import { useEffect, useState } from 'react'
import QRCode from 'qrcode'

const BYPASS_KEY = 'pn_desktop_ok'

// 휴대폰·태블릿인지 확인해요.
// - 휴대폰·안드로이드 태블릿: 브라우저 정보(userAgent)에 Mobile, Android, iPhone, iPad 등이 들어 있어요.
// - 아이패드(iPadOS 13 이상): 맥처럼 보이지만 손가락 터치 지점이 여러 개(maxTouchPoints > 1)예요.
export function isMobileOrTablet() {
  const ua = navigator.userAgent || ''
  if (navigator.userAgentData?.mobile) return true
  if (/Android|iPhone|iPad|iPod|Mobile|Tablet|Silk|Kindle/i.test(ua)) return true
  if (/Macintosh/i.test(ua) && navigator.maxTouchPoints > 1) return true
  return false
}

export default function DeviceGate({ children }) {
  const [allowed] = useState(
    () => isMobileOrTablet() || (import.meta.env.DEV && sessionStorage.getItem(BYPASS_KEY) === '1'),
  )
  const [bypassed, setBypassed] = useState(false)

  if (allowed || bypassed) return children
  return (
    <DesktopNotice
      onBypass={
        import.meta.env.DEV
          ? () => {
              sessionStorage.setItem(BYPASS_KEY, '1')
              setBypassed(true)
            }
          : null
      }
    />
  )
}

function DesktopNotice({ onBypass }) {
  const [qr, setQr] = useState('')
  const url = window.location.href
  const isLocal = ['localhost', '127.0.0.1'].includes(window.location.hostname)

  useEffect(() => {
    QRCode.toDataURL(url, { width: 220, margin: 1, color: { dark: '#121826', light: '#FFFFFF' } })
      .then(setQr)
      .catch(() => setQr(''))
  }, [url])

  return (
    <main className="gate">
      <div className="gate-card">
        <img src="/icons/icon-192.png" alt="" width="64" height="64" className="gate-logo" />
        <h1>야구 노트는 휴대폰·태블릿 전용이에요</h1>
        <p className="muted">
          투구·타격 영상을 바로 찍어 올리고, 팀원과 의견을 나누기 좋게 만들었어요.
          <br />
          휴대폰 카메라로 아래 QR 코드를 찍으면 바로 열려요.
        </p>
        {qr && <img src={qr} alt="휴대폰으로 이 앱을 여는 QR 코드" width="220" height="220" className="gate-qr" />}
        <code className="gate-url">{url}</code>
        {isLocal && (
          <p className="gate-hint">
            지금 주소가 <strong>localhost</strong>라서 휴대폰에서는 열리지 않아요. PC와 휴대폰을 같은 와이파이에 연결하고,{' '}
            <code>npm run dev</code> 실행 화면에 나오는 <strong>Network</strong> 주소(예: http://192.168.0.5:5173)로 열어 주세요.
          </p>
        )}
        {onBypass && (
          <button type="button" className="text-button" onClick={onBypass}>
            개발용: 이 PC에서 계속 보기
          </button>
        )}
      </div>
    </main>
  )
}
