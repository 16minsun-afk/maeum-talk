import { STARTERS } from '../constants.js'

// 대화를 시작하기 전에 보이는 첫 화면
export default function Welcome({ onPick, disabled }) {
  return (
    <section className="welcome" aria-label="시작 안내">
      <h2 className="welcome__title">안녕하세요. 오늘 마음은 어떠세요?</h2>
      <p className="welcome__lead">
        어떤 이야기든 편하게 적어 주세요. 글로 쓰기 어려우면 그림이나 사진, 메모를 찍은 이미지를 올려도 좋아요.
      </p>
      <ul className="welcome__points">
        <li>AI가 판단하지 않고 들어 드려요. 진단을 내리거나 약을 권하지는 않아요.</li>
        <li>대화와 이미지는 이 컴퓨터 안에서만 처리되고, 저장되지 않아요.</li>
        <li>위급할 때는 화면 위쪽의 상담 전화로 바로 연락해 주세요.</li>
      </ul>
      <div className="welcome__starters">
        {STARTERS.map((starter) => (
          <button key={starter} type="button" className="chip" onClick={() => onPick(starter)} disabled={disabled}>
            {starter}
          </button>
        ))}
      </div>
    </section>
  )
}
