import { useState } from 'react'
import { MomentChips } from './Common.jsx'
import { deltaText, formatValue, metricsFor, momentLabel } from '../format.js'

// 핵심 순간 장면(뼈대 그림) + 원본 영상 보기. 결과 화면과 커뮤니티 게시글에서 같이 써요.
export function AnalysisViewer({ analysis, moment, onMomentChange }) {
  const [showVideo, setShowVideo] = useState(false)
  const [videoError, setVideoError] = useState(false)
  const m = analysis.moments?.[moment]

  return (
    <div className="viewer-block">
      <div className="viewer">
        {showVideo && analysis.video_url ? (
          videoError ? (
            <p className="viewer-msg">이 기기에서 재생할 수 없는 영상 형식이에요. 장면 보기로 확인해 주세요.</p>
          ) : (
            <video
              src={analysis.video_url}
              controls
              playsInline
              preload="metadata"
              className="viewer-media"
              onError={() => setVideoError(true)}
            />
          )
        ) : (
          <>
            <span className="viewer-badge">
              {momentLabel(moment, analysis.kind)}
              {m?.time != null ? ` · ${m.time.toFixed(2)}초` : ''}
            </span>
            {m?.image_url ? (
              <img src={m.image_url} alt={`${momentLabel(moment, analysis.kind)} 순간의 자세와 관절 뼈대`} className="viewer-media" />
            ) : (
              <p className="viewer-msg">
                {analysis.files_missing
                  ? '이 기록의 장면 이미지 파일이 서버에서 지워졌어요.'
                  : '이 장면 이미지를 만들지 못했어요.'}
              </p>
            )}
          </>
        )}
      </div>
      <div className="viewer-controls">
        {!showVideo && <MomentChips value={moment} onChange={onMomentChange} kind={analysis.kind} />}
        {analysis.video_url && (
          <button type="button" className="text-button" onClick={() => setShowVideo((v) => !v)}>
            {showVideo ? '장면별로 보기' : '원본 영상 보기'}
          </button>
        )}
      </div>
    </div>
  )
}

// 지표 4개 카드. 누르면 그 지표를 재는 장면으로 이동해요.
// kind: pitch 투구 / bat 타격 — 종류마다 지표 4개가 달라요
export function MetricGrid({ metrics, previous, onPick, kind }) {
  return (
    <div className="metric-grid">
      {metricsFor(kind).map((metric) => {
        const value = metrics?.[metric.key]
        const d = previous !== undefined ? deltaText(metric, value, previous?.[metric.key]) : null
        return (
          <button
            key={metric.key}
            type="button"
            className="card metric-card"
            onClick={() => onPick?.(metric.moment)}
            title={metric.help}
          >
            <span className="muted small">
              {metric.label}
              {metric.estimated && <span className="badge-estimate">추정</span>}
            </span>
            <span className="num-lg">{formatValue(value, metric.unit)}</span>
            {d && <span className={`small ${d.changed ? 'text-after' : 'muted'}`}>{d.text}</span>}
            <span className="tiny muted">{momentLabel(metric.moment, kind)} 기준</span>
          </button>
        )
      })}
    </div>
  )
}
