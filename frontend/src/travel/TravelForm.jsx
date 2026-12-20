import { useId, useState } from 'react'

import { localDateText, START_TIMES, tripLengthLabel } from './labels.js'

// 서버(app/travel/schemas.py)와 같은 규칙: 한글·영문·숫자와 띄어쓰기만
const REGION_SHAPE = /^[가-힣A-Za-z0-9]+(?: [가-힣A-Za-z0-9]+)*$/
const DATE_SHAPE = /^\d{4}-\d{2}-\d{2}$/

// 어디로·언제·어떻게 갈지 적는 칸
//   config  : 서버가 알려 준 선택지(관심사·속도·이동 수단)와 제한값
//   working : 계획을 만드는 중인지
export default function TravelForm({ config, working, onSubmit, onStop }) {
  const { themes, paces, modes, limits } = config
  const id = useId()
  const [region, setRegion] = useState('')
  const [startDate, setStartDate] = useState(() => localDateText(1)) // 기본값: 내일
  const [days, setDays] = useState(Math.min(2, limits.max_days))
  const [picked, setPicked] = useState([config.default_theme])
  const [pace, setPace] = useState(paces.some((item) => item.id === 'normal') ? 'normal' : paces[0].id)
  const [mode, setMode] = useState(modes[0].id)
  const [startTime, setStartTime] = useState('10:00')
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState(null)

  function toggleTheme(themeId) {
    setPicked((current) =>
      current.includes(themeId) ? current.filter((item) => item !== themeId) : [...current, themeId],
    )
  }

  function submit(event) {
    event.preventDefault()
    if (working) return
    const name = region.trim().replace(/\s+/g, ' ')
    if (!name) return setProblem('어디로 갈지 지역 이름을 적어 주세요.')
    if (name.length > limits.max_region_chars || !REGION_SHAPE.test(name)) {
      return setProblem(`지역 이름은 한글·영문·숫자로 ${limits.max_region_chars}자 안에서 적어 주세요. (예: 부산, 제주 서귀포)`)
    }
    if (!DATE_SHAPE.test(startDate)) return setProblem('출발 날짜를 골라 주세요.')
    if (picked.length === 0) return setProblem('관심사를 하나 이상 골라 주세요.')
    setProblem(null)
    // 서버가 정한 순서대로 보냅니다.
    const chosen = themes.map((theme) => theme.id).filter((themeId) => picked.includes(themeId))
    return onSubmit({
      region: name,
      start_date: startDate,
      days,
      themes: chosen,
      pace,
      mode,
      note: note.trim(),
      start_time: startTime,
    })
  }

  return (
    <form className="tform" onSubmit={submit} aria-label="여행 조건" noValidate>
      <div className="tform__row">
        <div className="tform__field tform__field--wide">
          <label className="tform__label" htmlFor={`${id}-region`}>
            어디로 가나요?
          </label>
          <input
            id={`${id}-region`}
            className="tform__input"
            type="text"
            value={region}
            onChange={(event) => setRegion(event.target.value)}
            placeholder="예: 부산, 강릉, 제주 서귀포"
            maxLength={limits.max_region_chars * 2}
            autoComplete="off"
            aria-describedby={`${id}-region-hint`}
          />
          <p className="tform__hint" id={`${id}-region-hint`}>
            시·군·구 이름으로 적어 주세요. <strong>이 지역 이름은 장소를 찾기 위해 카카오로 전송됩니다.</strong>
          </p>
        </div>
      </div>

      <div className="tform__row">
        <div className="tform__field">
          <label className="tform__label" htmlFor={`${id}-date`}>
            출발 날짜
          </label>
          <input
            id={`${id}-date`}
            className="tform__input"
            type="date"
            value={startDate}
            min="2000-01-01"
            max="2100-12-31"
            onChange={(event) => setStartDate(event.target.value)}
          />
        </div>
        <div className="tform__field">
          <label className="tform__label" htmlFor={`${id}-days`}>
            여행 기간
          </label>
          <select
            id={`${id}-days`}
            className="tform__input"
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            {Array.from({ length: limits.max_days }, (_, index) => index + 1).map((count) => (
              <option key={count} value={count}>
                {tripLengthLabel(count)}
              </option>
            ))}
          </select>
        </div>
        <div className="tform__field">
          <label className="tform__label" htmlFor={`${id}-start`}>
            하루를 시작하는 시각
          </label>
          <select
            id={`${id}-start`}
            className="tform__input"
            value={startTime}
            onChange={(event) => setStartTime(event.target.value)}
          >
            {START_TIMES.map((time) => (
              <option key={time} value={time}>
                {time}
              </option>
            ))}
          </select>
        </div>
      </div>

      <fieldset className="tform__group">
        <legend className="tform__label">무엇을 좋아하나요? (여러 개 고를 수 있어요)</legend>
        <div className="tform__choices">
          {themes.map((theme) => (
            <label key={theme.id} className="choice">
              <input
                type="checkbox"
                checked={picked.includes(theme.id)}
                onChange={() => toggleTheme(theme.id)}
              />
              <span>{theme.label}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="tform__row">
        <fieldset className="tform__group">
          <legend className="tform__label">여행 속도</legend>
          <div className="tform__choices">
            {paces.map((item) => (
              <label key={item.id} className="choice">
                <input
                  type="radio"
                  name={`${id}-pace`}
                  checked={pace === item.id}
                  onChange={() => setPace(item.id)}
                />
                <span>
                  {item.label} <small>하루 {item.per_day}곳</small>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="tform__group">
          <legend className="tform__label">이동 수단</legend>
          <div className="tform__choices">
            {modes.map((item) => (
              <label key={item.id} className="choice">
                <input
                  type="radio"
                  name={`${id}-mode`}
                  checked={mode === item.id}
                  onChange={() => setMode(item.id)}
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <div className="tform__field">
        <label className="tform__label" htmlFor={`${id}-note`}>
          더 바라는 점 (안 적어도 돼요)
        </label>
        <textarea
          id={`${id}-note`}
          className="tform__input tform__input--note"
          rows={2}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="예: 많이 걷지 않게, 아이와 함께, 조용한 곳 위주로"
          maxLength={limits.max_note_chars}
          aria-describedby={`${id}-note-hint`}
        />
        <p className="tform__hint" id={`${id}-note-hint`}>
          이 메모는 이 컴퓨터 안의 AI만 읽고, 카카오로 보내지 않습니다. ({note.length}/{limits.max_note_chars}자)
        </p>
      </div>

      {problem && (
        <p className="tform__problem" role="alert">
          {problem}
        </p>
      )}

      <div className="tform__actions">
        <button type="submit" className="button button--primary" disabled={working}>
          여행 계획 만들기
        </button>
        {working && (
          <button type="button" className="button button--stop" onClick={onStop}>
            멈춤
          </button>
        )}
      </div>
    </form>
  )
}
