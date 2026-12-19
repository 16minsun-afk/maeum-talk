// 위기 신호가 보였을 때 AI 답변보다 '먼저' 보여 주는 상담 전화 안내
export default function CrisisCard({ headline, body, hotlines }) {
  return (
    <section className="crisis" role="alert" aria-label="상담 전화 안내">
      <h2 className="crisis__headline">{headline}</h2>
      <p className="crisis__body">{body}</p>
      <ul className="crisis__list">
        {hotlines.map((hotline) => (
          <li key={hotline.id} className="crisis__item">
            <a className="crisis__phone" href={`tel:${hotline.tel}`} aria-label={`${hotline.name} ${hotline.phone} 전화 걸기`}>
              {hotline.phone}
            </a>
            <div className="crisis__info">
              <span className="crisis__name">
                {hotline.name} <span className="crisis__hours">{hotline.hours}</span>
              </span>
              <span className="crisis__desc">{hotline.description}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
