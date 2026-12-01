import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getComparison, listAnalyses } from '../api.js'
import { Disclaimer, ErrorBox, FeedbackCard, Loading, MomentChips, PageHeader, TabBar } from '../components/Common.jsx'
import { LayersIcon } from '../components/Icons.jsx'
import { METRICS, formatDate, formatDelta, formatValue, momentLabel, pitchLabel, shortDate } from '../format.js'

export default function Compare() {
  const [params, setParams] = useSearchParams()
  const [doneList, setDoneList] = useState(null)
  const [data, setData] = useState(null)
  const [moment, setMoment] = useState('foot_plant')
  const [overlay, setOverlay] = useState(false)
  const [error, setError] = useState('')

  const before = params.get('before')
  const after = params.get('after')

  // 완료된 기록 목록 (선택 상자용). 주소에 비교 대상이 없으면 최근 2개를 골라요.
  useEffect(() => {
    listAnalyses('done')
      .then(setDoneList)
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    if (doneList && doneList.length >= 2 && (!before || !after)) {
      setParams({ before: String(doneList[1].id), after: String(doneList[0].id) }, { replace: true })
    }
  }, [doneList, before, after, setParams])

  useEffect(() => {
    if (!before || !after) return
    setData(null)
    getComparison(before, after)
      .then(setData)
      .catch((e) => setError(e.message))
  }, [before, after])

  const choose = (which) => (e) => {
    const next = { before, after, [which]: e.target.value }
    setParams(next)
  }

  const notEnough = doneList && doneList.length < 2

  return (
    <main className="page page-with-tabs">
      <PageHeader title="비포·애프터 비교" />
      <ErrorBox message={error} />

      {notEnough && (
        <div className="stack">
          <p className="card empty">완료된 기록이 2개 이상 있어야 비교할 수 있어요.</p>
          <Link to="/upload" className="primary-button">
            새 영상 올리기
          </Link>
        </div>
      )}

      {doneList && !notEnough && (
        <div className="grid-2">
          <PickBox label="이전" tone="before" value={before} list={doneList} onChange={choose('before')} />
          <PickBox label="이후" tone="after" value={after} list={doneList} onChange={choose('after')} />
        </div>
      )}

      {!data && !notEnough && !error && <Loading />}
      {data && (
        <>
          <MomentChips value={moment} onChange={setMoment} />

          {overlay ? (
            <div className="compare-frame overlay">
              <img src={data.after.moments[moment]?.image_url} alt={`이후 ${momentLabel(moment)} 자세`} />
              <img src={data.before.moments[moment]?.image_url} alt={`이전 ${momentLabel(moment)} 자세`} className="overlay-top" />
              <span className="pill pill-before abs-left">이전 (반투명)</span>
              <span className="pill pill-after abs-right">이후</span>
            </div>
          ) : (
            <div className="grid-2">
              <Frame a={data.before} moment={moment} tone="before" />
              <Frame a={data.after} moment={moment} tone="after" />
            </div>
          )}

          <button type="button" className="outline-button" aria-pressed={overlay} onClick={() => setOverlay((v) => !v)}>
            <LayersIcon />
            {overlay ? '나란히 보기' : '겹쳐 보기'}
          </button>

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
                  {METRICS.map((m) => {
                    const d = data.comparison.deltas[m.key]
                    return (
                      <tr key={m.key}>
                        <th scope="row">
                          {m.label}
                          <span className="tiny muted block">{momentLabel(m.moment)} 기준</span>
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
      {src ? <img src={src} alt={`${tone === 'before' ? '이전' : '이후'} ${momentLabel(moment)} 자세`} /> : <p className="viewer-msg">이미지 없음</p>}
    </div>
  )
}
