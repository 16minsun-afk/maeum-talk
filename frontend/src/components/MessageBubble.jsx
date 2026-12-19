import { STAGE_LABELS } from '../constants.js'

function MetaLine({ meta }) {
  if (!meta) return null
  const parts = []
  if (meta.device === 'gpu') parts.push('GPU')
  else if (meta.device === 'cpu') parts.push('CPU')
  else parts.push('연습용 모드')
  if (typeof meta.elapsed_ms === 'number') parts.push(`${(meta.elapsed_ms / 1000).toFixed(1)}초`)
  if (typeof meta.tokens_per_sec === 'number') parts.push(`초당 ${Math.round(meta.tokens_per_sec)}토큰`)
  return (
    <p className="bubble__meta">
      {parts.join(' · ')}
      {meta.finish_reason === 'length' ? ' · 답변이 길어져 여기서 끊겼어요' : ''}
    </p>
  )
}

export default function MessageBubble({ message, onRetry }) {
  if (message.role === 'user') {
    return (
      <article className="row row--user" aria-label="내가 보낸 메시지">
        <div className="bubble bubble--user">
          {message.image && <img className="bubble__image" src={message.image.url} alt={`보낸 이미지: ${message.image.name}`} />}
          {message.text && <p className="bubble__text">{message.text}</p>}
        </div>
      </article>
    )
  }

  const waiting = message.state === 'streaming' && !message.text
  return (
    <article className="row row--assistant" aria-label="마음톡의 답변">
      <div className="avatar" aria-hidden="true">
        마
      </div>
      <div className="bubble bubble--assistant">
        {waiting && (
          <p className="bubble__stage" role="status">
            {STAGE_LABELS[message.stage] ?? STAGE_LABELS.thinking}
            <span className="dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
          </p>
        )}
        {message.text && (
          // 글은 그대로(텍스트로만) 보여 줍니다. HTML로 해석하지 않으므로 안전합니다.
          <p className="bubble__text">{message.text}</p>
        )}
        {message.state === 'stopped' && <p className="bubble__note">답변을 멈췄어요.</p>}
        {message.state === 'error' && (
          <div className="bubble__error" role="alert">
            <p>{message.error}</p>
            {onRetry && (
              <button type="button" className="button button--small" onClick={onRetry}>
                다시 시도
              </button>
            )}
          </div>
        )}
        {message.state === 'done' && <MetaLine meta={message.meta} />}
      </div>
    </article>
  )
}
