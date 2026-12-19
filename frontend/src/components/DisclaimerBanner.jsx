// 화면 맨 위에 '항상' 보이는 안내입니다. 닫을 수 없게 만들었습니다.
// 문구는 백엔드의 안내 자료(resources.json)에서 가져오므로, 서버가 꺼져 있어도 보입니다.
export default function DisclaimerBanner({ text }) {
  return (
    <aside className="disclaimer" role="note" aria-label="이용 전 안내">
      <p className="disclaimer__text">{text}</p>
      <p className="disclaimer__calls">
        <a href="tel:109" className="disclaimer__call">
          자살예방상담전화 <strong>109</strong>
        </a>
        <a href="tel:119" className="disclaimer__call">
          응급 <strong>119</strong>
        </a>
      </p>
    </aside>
  )
}
