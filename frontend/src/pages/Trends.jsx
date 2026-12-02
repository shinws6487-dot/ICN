import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { exportCsvUrl, listAnalyses } from '../api.js'
import { Disclaimer, ErrorBox, Loading, PageHeader, TabBar } from '../components/Common.jsx'
import { ARM_STYLES, VIDEO_KINDS, conditionLabel, formatDate, formatDelta, formatValue, metricsFor, pitchLabel, shortDate } from '../format.js'

// 지표 흐름: 기록이 쌓이며 지표 4개가 어떻게 변했는지 지표마다 작은 선 그래프로 보여 줘요.
// '좋아졌다/나빠졌다'는 말하지 않고, 값이 어떻게 움직였는지만 보여 줘요.
export default function Trends() {
  const [list, setList] = useState(null)
  const [style, setStyle] = useState('all')
  const [showTable, setShowTable] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listAnalyses('done')
      .then((rows) => setList([...rows].reverse())) // 오래된 기록 → 최근 기록 순서
      .catch((e) => setError(e.message))
  }, [])

  // 투구와 타격은 지표가 달라서 따로 봐요. 처음엔 가장 최근 기록의 종류로 시작해요.
  const kinds = useMemo(() => [...new Set((list ?? []).map((a) => a.kind))], [list])
  const [kindPicked, setKindPicked] = useState(null)
  const kind = kindPicked ?? list?.[list.length - 1]?.kind ?? 'pitch'
  const ofKind = useMemo(() => (list ?? []).filter((a) => a.kind === kind), [list, kind])

  // 기록에 있는 투구폼만 거르기 버튼으로 보여 줘요 (투구일 때만)
  const styles = useMemo(
    () => (kind === 'pitch' ? [...new Set(ofKind.map((a) => a.arm_style).filter(Boolean))] : []),
    [ofKind, kind],
  )
  // 신뢰도가 낮은 기록은 촬영 탓에 값이 튈 수 있어서 기본으로 빼요 (끄면 다 보여요)
  const [hideLow, setHideLow] = useState(true)
  const lowCount = ofKind.filter((a) => a.reliability === 'low').length
  const rows = useMemo(
    () => ofKind.filter((a) => (style === 'all' || a.arm_style === style) && !(hideLow && a.reliability === 'low')),
    [ofKind, style, hideLow],
  )

  return (
    <main className="page page-with-tabs">
      <PageHeader title="지표 흐름" subtitle="기록이 쌓이며 무엇이 어떻게 움직였는지 봐요" />
      <ErrorBox message={error} />
      {!list && !error && <Loading />}

      {kinds.length > 1 && (
        <div className="grid-2" role="group" aria-label="영상 종류">
          {['pitch', 'bat'].map((k) => (
            <button key={k} type="button" className={`toggle ${kind === k ? 'toggle-on' : ''}`} aria-pressed={kind === k}
              onClick={() => {
                setKindPicked(k)
                setStyle('all')
              }}>
              {VIDEO_KINDS[k]}
            </button>
          ))}
        </div>
      )}

      {list && ofKind.length < 2 && (
        <div className="stack">
          <p className="card empty">완료된 {VIDEO_KINDS[kind]} 기록이 2개 이상 있어야 흐름을 볼 수 있어요.</p>
          <Link to="/upload" className="primary-button">
            새 영상 올리기
          </Link>
        </div>
      )}

      {list && ofKind.length >= 2 && (
        <>
          {styles.length > 1 && (
            <div className="chips" role="group" aria-label="투구폼으로 거르기">
              {['all', ...styles].map((k) => (
                <button
                  key={k}
                  type="button"
                  className={`chip ${style === k ? 'chip-on' : ''}`}
                  aria-pressed={style === k}
                  onClick={() => setStyle(k)}
                >
                  {k === 'all' ? '전체' : ARM_STYLES[k]}
                </button>
              ))}
            </div>
          )}
          {styles.length > 1 && style === 'all' && (
            <p className="muted small">투구폼이 다른 기록이 섞여 있어요. 같은 폼끼리 보면 변화가 더 정확해요.</p>
          )}

          {lowCount > 0 && (
            <label className="check small">
              <input type="checkbox" checked={hideLow} onChange={(e) => setHideLow(e.target.checked)} />
              분석 신뢰도가 낮은 기록 {lowCount}개 빼고 보기
            </label>
          )}

          {metricsFor(kind).map((m) => (
            <TrendCard key={`${kind}-${m.key}-${style}-${hideLow}`} metric={m} rows={rows} />
          ))}

          <button type="button" className="outline-button" aria-pressed={showTable} onClick={() => setShowTable((v) => !v)}>
            {showTable ? '표 닫기' : '표로 보기'}
          </button>
          {showTable && <TrendTable rows={rows} kind={kind} />}

          {/* 엑셀·구글 시트에서 열 수 있는 표 파일. 휴대폰에서는 '파일' 앱(다운로드)에 저장돼요. */}
          <a href={exportCsvUrl(kind)} download className="secondary-button">
            {VIDEO_KINDS[kind]} 기록 CSV로 내려받기
          </a>
          <p className="muted small">
            완료된 {VIDEO_KINDS[kind]} 기록 전체가 한 줄에 하나씩 들어가요. 코치에게 보내거나 엑셀로 열어 볼 수 있어요.
          </p>

          <Disclaimer>
            같은 위치·같은 각도에서 찍은 영상끼리 비교해야 정확해요. 분석 결과는 참고용이며, 폼 교정은 코치와 상의해 주세요.
          </Disclaimer>
        </>
      )}

      <TabBar />
    </main>
  )
}

// 그래프 크기 (viewBox 기준, 화면 폭에 맞춰 늘어나요)
const W = 320
const H = 150
const PAD = { left: 34, right: 12, top: 12, bottom: 24 }

function TrendCard({ metric, rows }) {
  const points = rows
    .map((a, i) => ({ a, i, v: a.metrics?.[metric.key] }))
    .filter((p) => p.v !== null && p.v !== undefined)
  const [picked, setPicked] = useState(points.length - 1) // 처음엔 가장 최근 기록을 보여 줘요

  if (points.length < 2) {
    return (
      <section className="card trend-card">
        <TrendTitle metric={metric} />
        <p className="muted small">이 지표가 있는 기록이 2개 이상 쌓이면 그래프가 나와요.</p>
      </section>
    )
  }

  // 세로축 범위: 값보다 조금 넉넉하게, 너무 좁으면 기준값(변화 기준)만큼은 보이게
  const vals = points.map((p) => p.v)
  let lo = Math.min(...vals)
  let hi = Math.max(...vals)
  const span = Math.max(hi - lo, metric.threshold * 2)
  const mid = (hi + lo) / 2
  lo = mid - span * 0.6
  hi = mid + span * 0.6
  const n = rows.length
  const x = (i) => PAD.left + ((W - PAD.left - PAD.right) * i) / Math.max(n - 1, 1)
  const y = (v) => PAD.top + ((H - PAD.top - PAD.bottom) * (hi - v)) / (hi - lo)
  const ticks = [lo + (hi - lo) * 0.1, mid, hi - (hi - lo) * 0.1]
  const path = points.map((p, k) => `${k ? 'L' : 'M'}${x(p.i).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ')

  const sel = points[Math.min(picked, points.length - 1)]
  const first = points[0]
  const last = points[points.length - 1]

  return (
    <section className="card trend-card">
      <TrendTitle metric={metric} />
      <p className="small">
        최근 <strong className="num">{formatValue(last.v, metric.unit)}</strong>
        <span className="muted"> · 처음 기록보다 {formatDelta(last.v - first.v, metric.unit)}</span>
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} className="trend-chart" role="img"
        aria-label={`${metric.label} 흐름: ${points.map((p) => `${shortDate(p.a.created_at)} ${formatValue(p.v, metric.unit)}`).join(', ')}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="trend-grid" />
            <text x={PAD.left - 6} y={y(t) + 4} className="trend-tick" textAnchor="end">
              {Math.round(t)}
            </text>
          </g>
        ))}
        <text x={x(0)} y={H - 6} className="trend-tick" textAnchor="start">
          {shortDate(rows[0].created_at)}
        </text>
        <text x={x(n - 1)} y={H - 6} className="trend-tick" textAnchor="end">
          {shortDate(rows[n - 1].created_at)}
        </text>
        {/* 고른 기록 세로선 */}
        <line x1={x(sel.i)} x2={x(sel.i)} y1={PAD.top} y2={H - PAD.bottom} className="trend-cross" />
        <path d={path} className="trend-line" />
        {points.map((p, k) => (
          <g key={p.a.id}>
            <circle cx={x(p.i)} cy={y(p.v)} r={k === picked ? 6 : 4.5} className="trend-dot" />
            {/* 손가락으로 누르기 쉽게 보이는 점보다 큰 투명 영역을 둬요 */}
            <circle
              cx={x(p.i)}
              cy={y(p.v)}
              r={16}
              className="trend-hit"
              tabIndex={0}
              role="button"
              aria-label={`${formatDate(p.a.created_at)} ${formatValue(p.v, metric.unit)}`}
              onClick={() => setPicked(k)}
              onMouseEnter={() => setPicked(k)}
              onFocus={() => setPicked(k)}
            />
          </g>
        ))}
      </svg>
      <p className="small trend-pick">
        <span>
          {[formatDate(sel.a.created_at), pitchLabel(sel.a), conditionLabel(sel.a.condition)].filter(Boolean).join(' · ')} ·{' '}
          <strong className="num">{formatValue(sel.v, metric.unit)}</strong>
        </span>
        <Link to={`/result/${sel.a.id}`} className="link-text">
          기록 보기
        </Link>
      </p>
    </section>
  )
}

function TrendTitle({ metric }) {
  return (
    <h2 className="trend-title">
      {metric.label}
      {metric.estimated && <span className="badge-estimate">추정</span>}
    </h2>
  )
}

function TrendTable({ rows, kind }) {
  return (
    <div className="card table-card">
      <table>
        <thead>
          <tr>
            <th scope="col">날짜</th>
            {metricsFor(kind).map((m) => (
              <th key={m.key} scope="col" className="num-col">
                {m.short}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id}>
              <th scope="row">
                {shortDate(a.created_at)}
                <span className="tiny muted block">{pitchLabel(a)}</span>
                {conditionLabel(a.condition) && <span className="tiny muted block">{conditionLabel(a.condition)}</span>}
              </th>
              {metricsFor(kind).map((m) => (
                <td key={m.key} className="num-col">
                  {formatValue(a.metrics?.[m.key], m.unit)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
