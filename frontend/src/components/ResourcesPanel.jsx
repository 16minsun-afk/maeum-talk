import { useEffect, useRef } from 'react'

// '도움받을 수 있는 곳' 창: 상담 전화 목록, 번호를 확인한 날짜와 출처, 개인정보 안내, 모델 정보
export default function ResourcesPanel({ resources, health, onClose }) {
  const closeRef = useRef(null)

  useEffect(() => {
    closeRef.current?.focus()
    const onKey = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const info = health.info
  return (
    <div className="overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="panel" role="dialog" aria-modal="true" aria-labelledby="resources-title">
        <div className="panel__head">
          <h2 id="resources-title">도움받을 수 있는 곳</h2>
          <button ref={closeRef} type="button" className="button button--ghost button--small" onClick={onClose}>
            닫기
          </button>
        </div>

        <ul className="panel__list">
          {resources.hotlines.map((hotline) => (
            <li key={hotline.id} className="panel__item">
              <a className="panel__phone" href={`tel:${hotline.tel}`}>
                {hotline.phone}
              </a>
              <div>
                <p className="panel__name">
                  {hotline.name} <span className="panel__hours">{hotline.hours}</span>
                </p>
                <p className="panel__desc">{hotline.description}</p>
                <p className="panel__source">
                  출처:{' '}
                  <a href={hotline.source_url} target="_blank" rel="noreferrer noopener">
                    {hotline.source_name}
                  </a>
                </p>
              </div>
            </li>
          ))}
        </ul>
        <p className="panel__verified">전화번호는 {resources.verified_on}에 공식 누리집에서 확인했습니다.</p>

        <h3>개인정보</h3>
        <p className="panel__text">{resources.privacy}</p>

        <h3>지금 쓰는 모델</h3>
        {info ? (
          <dl className="panel__facts">
            <dt>모델</dt>
            <dd>{info.model?.model ?? '-'}</dd>
            <dt>실행 장치</dt>
            <dd>{info.model?.device_label ?? '-'}</dd>
            {info.gpu && (
              <>
                <dt>GPU 메모리</dt>
                <dd>
                  {(info.gpu.memory_used_mib / 1024).toFixed(1)} / {(info.gpu.memory_total_mib / 1024).toFixed(1)} GB 사용 중
                </dd>
              </>
            )}
            {info.detail && (
              <>
                <dt>문제</dt>
                <dd>{info.detail}</dd>
              </>
            )}
          </dl>
        ) : (
          <p className="panel__text">서버에 연결되면 모델 정보가 여기에 보입니다.</p>
        )}
      </div>
    </div>
  )
}
