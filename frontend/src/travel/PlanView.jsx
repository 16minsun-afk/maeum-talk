import { useEffect, useMemo, useRef, useState } from 'react'

import { dayWarnings } from './dayCheck.js'
import { downloadIcs } from './ics.js'
import {
  categoryLabel,
  clockLabel,
  dateLabel,
  distanceLabel,
  fareLabel,
  KIND_LABELS,
  MODE_LABELS,
  NEARBY_NOTES,
  ROUTE_NOTES,
  SELECTION_NOTES,
  tripLengthLabel,
} from './labels.js'
import { directionsUrl, safePlaceUrl } from './links.js'
import MapFrame from './MapFrame.jsx'
import { dayColor, mapViewOf } from './mapView.js'

// 바깥(카카오맵)으로 나가는 링크. 새 창으로 열고, 어디서 왔는지 알리지 않습니다.
function OutLink({ href, children, ...rest }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" {...rest}>
      {children}
    </a>
  )
}

// 다음 장소까지의 이동
function LegLine({ leg, mode, from, to, withLink }) {
  const url = withLink ? directionsUrl(mode, [from, to]) : null
  const fare = fareLabel(leg)
  return (
    <p className="leg">
      <span className="leg__arrow" aria-hidden="true">
        ↓
      </span>
      <span>
        {leg.minutes === 0
          ? '바로 옆이에요'
          : `${leg.detail || MODE_LABELS[mode]} 약 ${leg.minutes}분 · ${distanceLabel(leg.distance_m)}`}
        {fare ? ` · ${fare}` : ''}
      </span>
      {leg.estimated && <span className="tag tag--warn">어림값</span>}
      {url && (
        <OutLink className="leg__link" href={url} aria-label={`${from.name}에서 ${to.name}까지 카카오맵에서 길 보기`}>
          카카오맵에서 길 보기
        </OutLink>
      )}
    </p>
  )
}

// 만들어진 여행 계획: 소개글, 지도, 날짜별 코스와 시간표, 더 볼 만한 곳, 캘린더 파일
//   plan     : 서버가 만든 계획
//   overview : AI가 쓴 소개글(없을 수 있음) / writing : 소개글이 아직 오는 중인지
//   busy     : 다시 계산하는 중이라 고치기 버튼을 잠글지 / editError : 고치다 생긴 문제
export default function PlanView({
  plan,
  overview,
  writing,
  appKey,
  maxStops,
  busy,
  editError,
  onRemove,
  onMove,
  onAddExtra,
}) {
  const [activeDay, setActiveDay] = useState(0)
  // 지도에서 볼 장소(목록에서 누름)와, 목록에서 강조할 장소(지도에서 누름)
  const [focus, setFocus] = useState(null)
  const [picked, setPicked] = useState(null)
  const pickedRef = useRef(null)

  const dayIndex = Math.min(activeDay, plan.days.length - 1)
  const day = plan.days[dayIndex]
  const view = useMemo(() => mapViewOf(plan, dayIndex), [plan, dayIndex])
  // 날마다 확인할 점(걷는 시간이 긴 날, 밤늦게 끝나는 날). 코스를 고치면 다시 계산됩니다.
  const warningsByDay = useMemo(() => plan.days.map((item) => dayWarnings(item, plan.mode)), [plan])
  const warnings = warningsByDay[dayIndex]
  const dayUrl = directionsUrl(plan.mode, day.stops)
  const lastDate = plan.days[plan.days.length - 1].date
  const full = day.stops.length >= maxStops

  useEffect(() => {
    if (picked) pickedRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [picked])

  function showDay(index) {
    setActiveDay(index)
    setFocus(null)
    setPicked(null)
  }

  function pickFromMap(pickedDay, pickedStop) {
    if (!plan.days[pickedDay]?.stops[pickedStop]) return
    setActiveDay(pickedDay)
    setPicked({ day: pickedDay, stop: pickedStop })
  }

  // 코스를 고치면 순서가 바뀌므로 강조 표시를 지웁니다.
  function edit(action) {
    setFocus(null)
    setPicked(null)
    action()
  }

  const notes = []
  if (plan.days.length < plan.days_requested) {
    notes.push(`찾은 장소가 적어서 ${plan.days_requested}일 가운데 ${plan.days.length}일치만 만들었어요.`)
  }
  if (plan.selection.by === 'order') {
    notes.push(SELECTION_NOTES[plan.selection.reason] ?? SELECTION_NOTES.model_error)
  }
  if (plan.nearby && NEARBY_NOTES[plan.mode]) {
    const more = plan.extras.length > 0 ? " 코스에 넣지 않은 곳은 아래 '더 볼 만한 곳'에서 넣을 수 있어요." : ''
    notes.push(`${NEARBY_NOTES[plan.mode]}${more}`)
  }
  if (plan.routes.estimated) {
    const reason = ROUTE_NOTES[plan.routes.problem] ?? '카카오 길찾기를 쓰지 못한 구간이 있어서'
    notes.push(
      `${reason}, '어림값'이라고 적힌 구간의 이동 시간은 직선거리로 어림했어요(지도에는 점선). 실제와 많이 다를 수 있어요.`,
    )
  }

  return (
    <section className="plan" aria-label="여행 계획">
      <header className="plan__head">
        <h2 className="plan__title">{plan.region.query} 여행 계획</h2>
        <p className="plan__summary">
          {dateLabel(plan.start_date)}
          {plan.days.length > 1 ? ` ~ ${dateLabel(lastDate)}` : ''} · {tripLengthLabel(plan.days.length)} ·{' '}
          {MODE_LABELS[plan.mode]}
          {plan.region.recognized ? ` · 카카오가 알아본 지역: ${plan.region.recognized}` : ''}
        </p>
      </header>

      {(overview || writing) && (
        <div className="plan__overview">
          <p className="plan__tag">AI가 쓴 소개글</p>
          <p className="plan__text">
            {overview}
            {writing && !overview ? '쓰는 중이에요…' : ''}
          </p>
        </div>
      )}

      <ul className="plan__notes" aria-label="계획을 볼 때 알아 둘 점">
        <li>
          장소는 카카오 검색에 실제로 있는 곳만 넣었어요. <strong>영업시간·휴무일·요금은 확인하지 못했어요.</strong> 가기 전에
          꼭 확인해 주세요.
        </li>
        <li>도착·출발 시각은 예상이에요. 길 막힘이나 기다리는 시간은 들어 있지 않아요.</li>
        {notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>

      <MapFrame appKey={appKey} view={view} focus={focus} onPick={pickFromMap} />
      <p className="plan__maphelp">
        번호는 그날 들르는 순서예요. 회색 점은 코스에 넣지 않은 &lsquo;더 볼 만한 곳&rsquo;이에요. 지도와 장소·길 정보는
        카카오맵에서 받아 옵니다.
      </p>

      <div className="days" role="tablist" aria-label="날짜 고르기">
        {plan.days.map((item, index) => (
          <button
            key={item.day}
            type="button"
            role="tab"
            aria-selected={index === dayIndex}
            className={`days__tab${index === dayIndex ? ' days__tab--on' : ''}`}
            style={{ '--day-color': dayColor(index) }}
            onClick={() => showDay(index)}
          >
            {item.day}일차 <small>{dateLabel(item.date)}</small>
            {warningsByDay[index].length > 0 && (
              <>
                <span className="days__warn" aria-hidden="true">
                  !
                </span>
                <span className="visually-hidden"> 확인할 점 있음</span>
              </>
            )}
          </button>
        ))}
      </div>

      {editError && (
        <p className="tform__problem" role="alert">
          {editError}
        </p>
      )}

      {warnings.length > 0 && (
        <ul className="plan__warnings" aria-label={`${day.day}일차에서 확인할 점`}>
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      <ol className="stops" aria-label={`${day.day}일차 일정`}>
        {day.stops.map((stop, index) => {
          const url = safePlaceUrl(stop.url)
          const isPicked = picked?.day === dayIndex && picked.stop === index
          const next = day.stops[index + 1]
          const meta = [categoryLabel(stop.category), stop.address, stop.phone].filter(Boolean).join(' · ')
          return (
            <li
              key={`${stop.id}-${index}`}
              className={`stop${isPicked ? ' stop--picked' : ''}`}
              ref={isPicked ? pickedRef : null}
              aria-current={isPicked ? 'true' : undefined}
            >
              <div className="stop__main">
                <button
                  type="button"
                  className="stop__number"
                  style={{ background: dayColor(dayIndex) }}
                  onClick={() => setFocus({ day: dayIndex, stop: index })}
                  aria-label={`지도에서 ${stop.name} 보기`}
                >
                  {index + 1}
                </button>
                <div className="stop__body">
                  <p className="stop__time">
                    {clockLabel(stop.arrive)} ~ {clockLabel(stop.leave)}{' '}
                    <span className="stop__stay">머무는 시간 {stop.stay_minutes}분</span>
                  </p>
                  <h3 className="stop__name">
                    {KIND_LABELS[stop.kind] && <span className="tag">{KIND_LABELS[stop.kind]}</span>}
                    {url ? <OutLink href={url}>{stop.name}</OutLink> : stop.name}
                  </h3>
                  {meta && <p className="stop__meta">{meta}</p>}
                </div>
                <div className="stop__actions">
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => edit(() => onMove(dayIndex, index, -1))}
                    disabled={busy || index === 0}
                    aria-label={`${stop.name} 앞으로 옮기기`}
                  >
                    ▲
                  </button>
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => edit(() => onMove(dayIndex, index, 1))}
                    disabled={busy || index === day.stops.length - 1}
                    aria-label={`${stop.name} 뒤로 옮기기`}
                  >
                    ▼
                  </button>
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => edit(() => onRemove(dayIndex, index))}
                    disabled={busy || day.stops.length === 1}
                    aria-label={`${stop.name} 빼기`}
                  >
                    빼기
                  </button>
                </div>
              </div>
              {next && day.legs[index] && (
                <LegLine leg={day.legs[index]} mode={plan.mode} from={stop} to={next} withLink={!dayUrl} />
              )}
            </li>
          )
        })}
      </ol>

      {busy && (
        <p className="plan__busy" role="status">
          길과 시간표를 다시 계산하는 중이에요…
        </p>
      )}

      {dayUrl && (
        <p className="plan__dayactions">
          <OutLink className="button button--ghost plan__linkbutton" href={dayUrl}>
            카카오맵에서 {day.day}일차 길찾기 열기
          </OutLink>
          <span className="plan__hint">누르면 이 날 장소들의 이름과 위치가 카카오맵으로 전달돼요.</span>
        </p>
      )}

      {plan.extras.length > 0 && (
        <section className="extras" aria-label="더 볼 만한 곳">
          <h3 className="extras__title">더 볼 만한 곳</h3>
          <p className="plan__hint">
            코스에 넣지 않은 후보예요. 누르면 {day.day}일차 맨 뒤에 넣고 길과 시간표를 다시 계산해요.
            {full ? ` (하루에 ${maxStops}곳까지 넣을 수 있어요.)` : ''}
          </p>
          <ul className="extras__list">
            {plan.extras.map((place) => {
              const url = safePlaceUrl(place.url)
              return (
                <li key={place.id} className="extras__item">
                  <span className="extras__name">
                    {url ? <OutLink href={url}>{place.name}</OutLink> : place.name}
                    <small> {categoryLabel(place.category)}</small>
                  </span>
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => edit(() => onAddExtra(dayIndex, place))}
                    disabled={busy || full}
                    aria-label={`${place.name} ${day.day}일차에 넣기`}
                  >
                    {day.day}일차에 넣기
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      <section className="calendar" aria-label="캘린더에 넣기">
        <h3 className="extras__title">캘린더에 넣기</h3>
        <p className="plan__hint">
          일정을 캘린더 파일(.ics)로 내려받아요. 구글·네이버·아웃룩·애플 캘린더의 &lsquo;가져오기&rsquo;로 넣을 수 있어요. 파일은 이
          브라우저 안에서 만들어지고, 어디로도 전송되지 않아요.
        </p>
        <button type="button" className="button button--primary" onClick={() => downloadIcs(plan)} disabled={busy}>
          캘린더 파일(.ics) 내려받기
        </button>
      </section>
    </section>
  )
}
