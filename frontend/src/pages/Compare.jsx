import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getComparison, listAnalyses } from '../api.js'
import { Disclaimer, ErrorBox, FeedbackCard, Loading, MissingFilesNote, MomentChips, PageHeader, TabBar } from '../components/Common.jsx'
import { LayersIcon } from '../components/Icons.jsx'
import { VIDEO_KINDS, formatDate, formatDelta, formatValue, metricsFor, momentLabel, pitchLabel, shortDate } from '../format.js'

export default function Compare() {
  const [params, setParams] = useSearchParams()
  const [doneList, setDoneList] = useState(null)
  // 비교 결과 + 어느 두 기록(before-after)의 결과인지 이름표. 고른 기록이 바뀌면 이름표가 달라져서 자동으로 '불러오는 중'이 돼요.
  const [result, setResult] = useState(null)
  const [moment, setMoment] = useState('foot_plant')
  const [overlay, setOverlay] = useState(false)
  const [error, setError] = useState('')

  const before = params.get('before')
  const after = params.get('after')

  // 완료된 기록 목록 (선택 상자용)
  useEffect(() => {
    listAnalyses('done')
      .then(setDoneList)
      .catch((e) => setError(e.message))
  }, [])

  // 투구와 타격은 서로 비교할 수 없어서, 한 종류만 골라 보여 줘요.
  // 주소에 비교 대상이 있으면 그 기록의 종류, 없으면 가장 최근 기록의 종류로 시작해요.
  const kinds = [...new Set((doneList ?? []).map((a) => a.kind))]
  const picked = doneList?.find((a) => String(a.id) === after)
  const kind = params.get('kind') ?? picked?.kind ?? doneList?.[0]?.kind ?? 'pitch'
  const list = (doneList ?? []).filter((a) => a.kind === kind)

  // 비교 대상이 없으면 최근 2개를 골라요. 사진 파일이 지워진 기록은 사진이 안 나와서,
  // 사진이 있는 기록 2개가 있으면 그쪽을 먼저 골라요.
  useEffect(() => {
    if (doneList && list.length >= 2 && (!before || !after)) {
      const withFiles = list.filter((a) => !a.files_missing)
      const pool = withFiles.length >= 2 ? withFiles : list
      setParams({ kind, before: String(pool[1].id), after: String(pool[0].id) }, { replace: true })
    }
  }, [doneList, list, kind, before, after, setParams])

  const pairKey = `${before}-${after}`
  const data = result?.key === pairKey ? result.value : null

  useEffect(() => {
    if (!before || !after) return
    getComparison(before, after)
      .then((value) => setResult({ key: `${before}-${after}`, value }))
      .catch((e) => setError(e.message))
  }, [before, after])

  const choose = (which) => (e) => {
    const next = { kind, before, after, [which]: e.target.value }
    setParams(next)
  }

  function switchKind(k) {
    setResult(null)
    setParams({ kind: k })    // 비교 대상은 그 종류의 최근 2개로 다시 골라요
  }

  const notEnough = doneList && list.length < 2
  const beforeSrc = data?.before.moments[moment]?.image_url
  const afterSrc = data?.after.moments[moment]?.image_url

  return (
    <main className="page page-with-tabs">
      <PageHeader title="비포·애프터 비교" />
      <ErrorBox message={error} />

      {kinds.length > 1 && (
        <div className="grid-2" role="group" aria-label="비교할 영상 종류">
          {['pitch', 'bat'].map((k) => (
            <button key={k} type="button" className={`toggle ${kind === k ? 'toggle-on' : ''}`} aria-pressed={kind === k}
              onClick={() => switchKind(k)}>
              {VIDEO_KINDS[k]}
            </button>
          ))}
        </div>
      )}

      {notEnough && (
        <div className="stack">
          <p className="card empty">완료된 {VIDEO_KINDS[kind]} 기록이 2개 이상 있어야 비교할 수 있어요.</p>
          <Link to="/upload" className="primary-button">
            새 영상 올리기
          </Link>
        </div>
      )}

      {doneList && !notEnough && (
        <div className="grid-2">
          <PickBox label="이전" tone="before" value={before} list={list} onChange={choose('before')} />
          <PickBox label="이후" tone="after" value={after} list={list} onChange={choose('after')} />
        </div>
      )}

      {!data && !notEnough && !error && <Loading />}
      {data && (
        <>
          <MomentChips value={moment} onChange={setMoment} kind={kind} />

          {data.before.files_missing && <MissingFilesNote label={`이전 기록(${shortDate(data.before.created_at)})`} />}
          {data.after.files_missing && <MissingFilesNote label={`이후 기록(${shortDate(data.after.created_at)})`} />}

          {overlay && beforeSrc && afterSrc ? (
            <div className="compare-frame overlay">
              <img src={afterSrc} alt={`이후 ${momentLabel(moment, kind)} 자세`} />
              <img src={beforeSrc} alt={`이전 ${momentLabel(moment, kind)} 자세`} className="overlay-top" />
              <span className="pill pill-before abs-left">이전 (반투명)</span>
              <span className="pill pill-after abs-right">이후</span>
            </div>
          ) : (
            <div className="grid-2">
              <Frame a={data.before} moment={moment} tone="before" />
              <Frame a={data.after} moment={moment} tone="after" />
            </div>
          )}

          {/* 겹쳐 보기는 두 장면 사진이 다 있을 때만 돼요. */}
          <button
            type="button"
            className="outline-button"
            aria-pressed={overlay}
            disabled={!beforeSrc || !afterSrc}
            onClick={() => setOverlay((v) => !v)}
          >
            <LayersIcon />
            {overlay ? '나란히 보기' : '겹쳐 보기'}
          </button>

          {data.before.video_url && data.after.video_url && (
            <SyncVideos before={data.before} after={data.after} />
          )}

          <section className="section">
            <h2>지표 변화</h2>
            <div className="card table-card">
              <table>
                <thead>
                  <tr>
                    <th scope="col">지표</th>
                    <th scope="col" className="num-col text-before">이전</th>
                    <th scope="col" className="num-col text-after">이후</th>
                    <th scope="col" className="num-col">변화</th>
                  </tr>
                </thead>
                <tbody>
                  {metricsFor(kind).map((m) => {
                    const d = data.comparison.deltas[m.key]
                    return (
                      <tr key={m.key}>
                        <th scope="row">
                          {m.label}
                          <span className="tiny muted block">{momentLabel(m.moment, kind)} 기준</span>
                        </th>
                        <td className="num-col">{formatValue(d.before, m.unit)}</td>
                        <td className="num-col">{formatValue(d.after, m.unit)}</td>
                        <td className={`num-col strong ${d.changed ? 'text-after' : ''}`}>{formatDelta(d.delta, m.unit)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="section">
            <h2>이번 비교 요약</h2>
            {data.comparison.summary.map((card, i) => (
              <FeedbackCard key={i} card={card} />
            ))}
          </section>

          <section className="next-check">
            <h3>다음 영상에서 확인해 볼 것</h3>
            <p>{data.comparison.next_check}</p>
          </section>

          {data.comparison.notes.map((n) => (
            <p key={n} className="error-box">
              {n}
            </p>
          ))}

          <Disclaimer>
            같은 위치·같은 각도에서 찍은 영상끼리 비교해야 정확해요. 분석 결과는 참고용이며, 폼 교정은 코치와 상의해 주세요.
          </Disclaimer>

          <Link to="/trends" className="secondary-button">
            전체 기록의 지표 흐름 보기
          </Link>
          <Link to="/upload" className="primary-button">
            새 영상 올리기
          </Link>
        </>
      )}

      <TabBar />
    </main>
  )
}

function PickBox({ label, tone, value, list, onChange }) {
  const id = `pick-${tone}`
  return (
    <div className={`pick pick-${tone}`}>
      <label htmlFor={id} className={`tiny strong text-${tone}`}>
        {label}
      </label>
      <select id={id} value={value ?? ''} onChange={onChange}>
        {list.map((a) => (
          <option key={a.id} value={a.id}>
            {formatDate(a.created_at)} · {pitchLabel(a)}
            {a.files_missing ? ' · 사진 없음' : ''}
            {a.reliability === 'low' ? ' · 신뢰도 낮음' : ''}
          </option>
        ))}
      </select>
    </div>
  )
}

function Frame({ a, moment, tone }) {
  const src = a.moments[moment]?.image_url
  return (
    <div className="compare-frame">
      <span className={`pill pill-${tone} abs-left`}>
        {tone === 'before' ? '이전' : '이후'} {shortDate(a.created_at)}
      </span>
      {src ? (
        <img src={src} alt={`${tone === 'before' ? '이전' : '이후'} ${momentLabel(moment, a.kind)} 자세`} />
      ) : (
        <p className="viewer-msg">{a.files_missing ? '사진 파일이 지워졌어요' : '이미지 없음'}</p>
      )}
    </div>
  )
}

// 두 영상을 '릴리스(투구)·컨택(타격) 순간'에 맞춰 같이 재생해요. 찍은 시점·길이가 달라도 같은 동작끼리 겹쳐 보여요.
const SPEEDS = [0.25, 0.5, 1]
const LEAD_SEC = 1.0 // 기준 순간 몇 초 전부터 보여 줄지

function SyncVideos({ before, after }) {
  const refs = { before: useRef(null), after: useRef(null) }
  const [speed, setSpeed] = useState(0.5)
  const [playing, setPlaying] = useState(false)
  const [failed, setFailed] = useState(false)
  // 맞출 기준 순간: 투구는 릴리스, 타격은 컨택
  const key = after.kind === 'bat' ? 'contact' : 'release'
  const keyName = after.kind === 'bat' ? '컨택' : '릴리스'
  const rel = { before: before.moments[key]?.time ?? 0, after: after.moments[key]?.time ?? 0 }
  // 둘 다 같은 시간만큼 앞에서 시작해야 릴리스가 같은 순간에 와요 (영상 시작보다 앞으로는 못 가요)
  const lead = Math.min(LEAD_SEC, rel.before, rel.after)

  function each(fn) {
    for (const k of ['before', 'after']) if (refs[k].current) fn(refs[k].current, k)
  }

  async function playTogether() {
    each((v, k) => {
      v.pause()
      v.playbackRate = speed
      v.currentTime = rel[k] - lead
    })
    try {
      await Promise.all([refs.before.current?.play(), refs.after.current?.play()])
      setPlaying(true)
    } catch {
      setFailed(true)
    }
  }

  function stop() {
    each((v) => v.pause())
    setPlaying(false)
  }

  function jumpToRelease() {
    stop()
    each((v, k) => {
      v.currentTime = rel[k]
    })
  }

  function changeSpeed(s) {
    setSpeed(s)
    each((v) => {
      v.playbackRate = s
    })
  }

  return (
    <section className="section">
      <h2>영상으로 같이 보기</h2>
      <div className="grid-2">
        {['before', 'after'].map((k) => (
          <div key={k} className="compare-frame">
            <span className={`pill pill-${k} abs-left`}>{k === 'before' ? '이전' : '이후'}</span>
            <video
              ref={refs[k]}
              src={(k === 'before' ? before : after).video_url}
              muted
              playsInline
              preload="metadata"
              onEnded={() => setPlaying(false)}
              onError={() => setFailed(true)}
            />
          </div>
        ))}
      </div>
      {failed && <p className="error-box">이 기기에서 재생할 수 없는 영상 형식이 있어요. 장면 사진으로 비교해 주세요.</p>}
      <div className="chips" role="group" aria-label="재생 속도">
        {SPEEDS.map((s) => (
          <button key={s} type="button" className={`chip ${speed === s ? 'chip-on' : ''}`} aria-pressed={speed === s}
            onClick={() => changeSpeed(s)}>
            {s}배속
          </button>
        ))}
      </div>
      <div className="grid-2">
        <button type="button" className="primary-button" onClick={playing ? stop : playTogether}>
          {playing ? '멈추기' : `${keyName}에 맞춰 같이 재생`}
        </button>
        <button type="button" className="outline-button" onClick={jumpToRelease}>
          {keyName} 장면으로
        </button>
      </div>
      <p className="muted tiny">
        두 영상 모두 {keyName} {lead.toFixed(1)}초 전부터 재생해서, {after.kind === 'bat' ? '공을 맞히는' : '공을 놓는'} 순간이 같이 와요.
      </p>
    </section>
  )
}
