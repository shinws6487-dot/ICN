import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { listAnalyses, uploadAnalysis } from '../api.js'
import { ErrorBox, PageHeader } from '../components/Common.jsx'
import CameraGuide from '../components/CameraGuide.jsx'
import { cameraGuideSupported } from '../components/cameraSupport.js'
import { CameraIcon, UploadIcon } from '../components/Icons.jsx'
import { ARM_STYLES, FATIGUE } from '../format.js'

const PITCH_TYPES = ['직구', '커브', '슬라이더', '체인지업', '기타']
// 투구폼 선택지: '자동'은 영상에서 팔 높이를 보고 알아서 나눠요.
const ARM_STYLE_CHOICES = [['auto', '자동'], ...Object.entries(ARM_STYLES)]
const MAX_MB = 200

// 영상 종류마다 다른 촬영 안내 (투구: 투수 옆 / 타격: 타자의 배가 보이는 쪽)
const GUIDE = {
  pitch: ['투수 옆(측면)에서 촬영', '머리부터 발끝까지 화면 안에', '휴대폰은 고정, 슬로모션 권장', '비교할 영상은 같은 자리에서'],
  bat: [
    '타자의 배가 보이는 쪽(홈플레이트 너머)에서 촬영',
    '머리부터 발끝, 배트 끝까지 화면 안에',
    '휴대폰은 고정, 슬로모션 권장',
    '비교할 영상은 같은 자리에서',
  ],
}

export default function Upload() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [kind, setKind] = useState(params.get('kind') === 'bat' ? 'bat' : 'pitch') // pitch 투구 / bat 타격
  const isBat = kind === 'bat'
  // 이 종류(투구·타격)로 신뢰도 '높음' 기록이 3개 이상이면 촬영에 익숙하다고 보고, 안내를 접어 둬요.
  const [goodCount, setGoodCount] = useState(0)
  useEffect(() => {
    listAnalyses('done')
      .then((list) => setGoodCount(list.filter((a) => a.kind === kind && a.reliability === 'high').length))
      .catch(() => {})
  }, [kind])
  const experienced = goodCount >= 3
  const inputRef = useRef(null)
  const cameraRef = useRef(null)
  const [file, setFile] = useState(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [hand, setHand] = useState('R')
  const [pitchType, setPitchType] = useState('직구')
  const [armStyle, setArmStyle] = useState('auto')
  const [pitchCount, setPitchCount] = useState('')
  const [fatigue, setFatigue] = useState('')
  const [pain, setPain] = useState(false)
  const [memo, setMemo] = useState('')
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [guideOpen, setGuideOpen] = useState(false)
  const guideOk = cameraGuideSupported()

  // 미리보기 주소는 다 쓰고 나면 정리해요 (메모리 낭비 방지).
  useEffect(() => () => previewUrl && URL.revokeObjectURL(previewUrl), [previewUrl])

  function pickFile(e) {
    acceptFile(e.target.files?.[0])
  }

  // 앨범·기본 카메라·촬영 도우미 어디서 온 영상이든 같은 방법으로 받아요.
  function acceptFile(f) {
    if (!f) return
    if (f.size > MAX_MB * 1024 * 1024) {
      setError(`영상은 ${MAX_MB}MB 이하만 올릴 수 있어요.`)
      return
    }
    setError('')
    setFile(f)
    setPreviewUrl(URL.createObjectURL(f))
  }

  async function submit(e) {
    e.preventDefault()
    if (!file) return
    setUploading(true)
    setError('')
    try {
      const created = await uploadAnalysis({ file, kind, hand, pitchType, armStyle, pitchCount, fatigue, pain, memo }, setProgress)
      navigate(`/analyzing/${created.id}`)
    } catch (err) {
      setError(err.message)
      setUploading(false)
    }
  }

  return (
    <main className="page">
      <PageHeader title={isBat ? '새 타격 영상' : '새 투구 영상'} />

      <form onSubmit={submit} className="stack">
        <fieldset className="field">
          <legend>무엇을 찍었나요?</legend>
          <div className="grid-2">
            {[
              ['pitch', '투구'],
              ['bat', '타격'],
            ].map(([v, label]) => (
              <button
                key={v}
                type="button"
                className={`toggle ${kind === v ? 'toggle-on' : ''}`}
                aria-pressed={kind === v}
                onClick={() => setKind(v)}
              >
                {label}
              </button>
            ))}
          </div>
        </fieldset>

        {/* 촬영 안내: 처음엔 펼쳐 두고, 잘 찍은 기록이 쌓이면 접어 둬요 (눌러서 다시 볼 수 있어요) */}
        <details className="card guide" open={!experienced} key={`${kind}-${experienced}`}>
          <summary>
            <h2>이렇게 찍어 주세요</h2>
            {experienced && <span className="muted tiny">잘 찍은 기록이 {goodCount}개 있어서 접어 뒀어요</span>}
          </summary>
          <div className="guide-body">
            {isBat ? (
              <svg width="112" height="84" viewBox="0 0 96 72" fill="none" role="img" aria-label="타자 정면 쪽에서 촬영하는 위치 그림" className="guide-art">
                <rect x="4" y="54" width="88" height="4" rx="2" fill="#B9BFB3" />
                <circle cx="62" cy="14" r="5" stroke="#15223B" strokeWidth="2" />
                <path d="M62 19v17l-9 18M62 36l9 18M62 24l-6 6 4 2M62 24l6 6-4 2" stroke="#15223B" strokeWidth="2" strokeLinecap="round" />
                <path d="M60 31l16-24" stroke="#B4532A" strokeWidth="2.6" strokeLinecap="round" />
                <rect x="8" y="22" width="16" height="12" rx="2" stroke="#1D5A3E" strokeWidth="2" />
                <path d="M24 28h22" stroke="#1D5A3E" strokeWidth="1.6" strokeDasharray="3 3" />
              </svg>
            ) : (
              <svg width="112" height="84" viewBox="0 0 96 72" fill="none" role="img" aria-label="투수 옆에서 촬영하는 위치 그림" className="guide-art">
                <rect x="4" y="54" width="88" height="4" rx="2" fill="#B9BFB3" />
                <circle cx="62" cy="16" r="5" stroke="#15223B" strokeWidth="2" />
                <path d="M62 21v16l-10 17M62 37l12 17M62 26l-12-6M62 26l14 4" stroke="#15223B" strokeWidth="2" strokeLinecap="round" />
                <rect x="8" y="22" width="16" height="12" rx="2" stroke="#1D5A3E" strokeWidth="2" />
                <path d="M24 28h22" stroke="#1D5A3E" strokeWidth="1.6" strokeDasharray="3 3" />
              </svg>
            )}
            <ul>
              {GUIDE[kind].map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </div>
        </details>

        {/* 앨범에서 고르기 / 바로 촬영하기 (capture: 휴대폰 뒤쪽 카메라를 바로 열어요) */}
        <input ref={inputRef} id="video" type="file" accept="video/*" onChange={pickFile} className="visually-hidden" />
        <input
          ref={cameraRef}
          id="video-camera"
          type="file"
          accept="video/*"
          capture="environment"
          onChange={pickFile}
          className="visually-hidden"
        />
        {file ? (
          <div className="card preview">
            <video src={previewUrl} controls playsInline muted className="preview-video" />
            <div className="preview-row">
              <span className="small">
                {file.name} · {(file.size / 1024 / 1024).toFixed(1)}MB
              </span>
              <button type="button" className="text-button" onClick={() => inputRef.current?.click()}>
                다시 고르기
              </button>
            </div>
          </div>
        ) : (
          <>
          {guideOk ? (
            <button type="button" className="secondary-button" onClick={() => setGuideOpen(true)}>
              <CameraIcon />촬영 도우미로 찍기 (사람 자리·바닥선 안내)
            </button>
          ) : (
            <p className="muted tiny center">
              촬영 도우미(화면에 자리 안내)는 https 주소에서만 열려요. 지금은 아래 기본 카메라로 찍어 주세요.
            </p>
          )}
          <div className="grid-2 pick-source">
            <label htmlFor="video-camera" className="dropzone">
              <CameraIcon size={30} />
              <strong>바로 촬영</strong>
              <span className="muted tiny">뒤쪽 카메라가 열려요</span>
            </label>
            <label htmlFor="video" className="dropzone">
              <UploadIcon size={30} />
              <strong>앨범에서 선택</strong>
              <span className="muted tiny">MP4·MOV · 20초 이내</span>
            </label>
          </div>
          </>
        )}
        {guideOpen && (
          <CameraGuide
            kind={kind}
            onClose={() => setGuideOpen(false)}
            onDone={(f) => {
              setGuideOpen(false)
              acceptFile(f)
            }}
          />
        )}

        <fieldset className="field">
          <legend>{isBat ? '타석' : '던지는 손'}</legend>
          <div className="grid-2">
            {[
              ['R', isBat ? '우타' : '우투'],
              ['L', isBat ? '좌타' : '좌투'],
            ].map(([v, label]) => (
              <button
                key={v}
                type="button"
                className={`toggle ${hand === v ? 'toggle-on' : ''}`}
                aria-pressed={hand === v}
                onClick={() => setHand(v)}
              >
                {label}
              </button>
            ))}
          </div>
        </fieldset>

        {/* 구종·투구폼은 투구일 때만 */}
        {!isBat && (
        <>
        <fieldset className="field">
          <legend>구종</legend>
          <div className="chips">
            {PITCH_TYPES.map((p) => (
              <button
                key={p}
                type="button"
                className={`chip chip-lg ${pitchType === p ? 'chip-on' : ''}`}
                aria-pressed={pitchType === p}
                onClick={() => setPitchType(p)}
              >
                {p}
              </button>
            ))}
          </div>
        </fieldset>

        <fieldset className="field">
          <legend>투구폼</legend>
          <div className="chips">
            {ARM_STYLE_CHOICES.map(([v, label]) => (
              <button
                key={v}
                type="button"
                className={`chip chip-lg ${armStyle === v ? 'chip-on' : ''}`}
                aria-pressed={armStyle === v}
                onClick={() => setArmStyle(v)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="muted tiny">
            {armStyle === 'auto'
              ? '잘 모르겠으면 자동으로 두세요. 영상에서 팔 높이를 보고 나눠요.'
              : '고른 투구폼으로 기록해요. 같은 투구폼끼리 먼저 비교해요.'}
          </span>
        </fieldset>
        </>
        )}

        <fieldset className="field">
          <legend>컨디션 (선택)</legend>
          <span className="muted tiny">지표가 달라졌을 때 폼 때문인지 피로 때문인지 같이 볼 수 있어요.</span>
          {!isBat && (
          <div className="condition-row">
            <label htmlFor="pitch-count" className="small">
              오늘 몇 번째 공?
            </label>
            <input
              id="pitch-count"
              type="number"
              inputMode="numeric"
              min="1"
              max="300"
              value={pitchCount}
              onChange={(e) => setPitchCount(e.target.value)}
              placeholder="예: 40"
              className="count-input"
            />
          </div>
          )}
          <div className="chips" role="group" aria-label="피로도">
            {Object.entries(FATIGUE).map(([v, label]) => (
              <button
                key={v}
                type="button"
                className={`chip ${fatigue === v ? 'chip-on' : ''}`}
                aria-pressed={fatigue === v}
                onClick={() => setFatigue(fatigue === v ? '' : v)}
              >
                {label}
              </button>
            ))}
            <button
              type="button"
              className={`chip ${pain ? 'chip-on' : ''}`}
              aria-pressed={pain}
              onClick={() => setPain((v) => !v)}
            >
              통증 있음
            </button>
          </div>
        </fieldset>

        <div className="field">
          <label htmlFor="memo">메모 (선택)</label>
          <input
            id="memo"
            type="text"
            maxLength={200}
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
            placeholder={isBat ? '예: 티배팅 20개째, 몸쪽 공 연습' : '예: 투구 수 40개째, 어깨 약간 뻐근함'}
          />
        </div>

        <ErrorBox message={error} />

        <div className="bottom-actions">
          <span className="muted small center">영상은 분석에만 쓰이고, 언제든 삭제할 수 있어요</span>
          <button type="submit" className="primary-button" disabled={!file || uploading}>
            {uploading ? `올리는 중… ${Math.round(progress * 100)}%` : '분석 시작'}
          </button>
        </div>
      </form>
    </main>
  )
}
