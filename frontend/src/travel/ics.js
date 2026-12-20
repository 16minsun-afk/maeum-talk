// 여행 일정을 캘린더 파일(.ics)로 만드는 도구
//
// .ics 는 구글·네이버·아웃룩·애플 캘린더가 모두 읽을 수 있는 일정 파일 형식(RFC 5545)입니다.
// 파일은 이 브라우저 안에서 만들어 내려받습니다. 어디로도 전송하지 않습니다.
//
// 지키는 규칙
// - 줄 끝은 CRLF(\r\n)
// - 한 줄은 75바이트까지. 넘으면 다음 줄 맨 앞에 띄어쓰기를 하나 두고 이어 씁니다(글자 중간은 자르지 않음).
// - 글 속의 \ ; , 줄바꿈은 정해진 방법으로 바꿔 씁니다.
// - 시각은 세계 표준시(UTC, 끝에 Z)로 적습니다. 한국 시각 = UTC + 9시간이고 서머타임이 없습니다.

import { coordText, safePlaceUrl } from './links.js'

const KST_OFFSET_MINUTES = 9 * 60
const MAX_LINE_BYTES = 75
const encoder = new TextEncoder()

const KIND_LABELS = { meal: '식사', cafe: '카페' }
const MODE_LABELS = { car: '자동차', transit: '대중교통', walk: '도보' }

const pad = (number, width = 2) => String(number).padStart(width, '0')

// 글 속에 넣으면 안 되는 문자를 바꿉니다.
// 줄바꿈과 탭 말고는 화면에 보이지 않는 제어 문자인지 봅니다.
function isControl(char) {
  const code = char.codePointAt(0)
  return (code < 32 && code !== 10 && code !== 9) || code === 127
}

export function escapeText(value) {
  const visible = [...String(value ?? '').replace(/\r\n?/g, '\n')].filter((char) => !isControl(char)).join('')
  return visible.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n')
}

// 긴 줄을 75바이트마다 접습니다. 한글은 한 글자가 3바이트라서, 글자 중간에서 잘리지 않게 글자 단위로 셉니다.
export function foldLine(line) {
  const parts = []
  let current = ''
  let bytes = 0
  let limit = MAX_LINE_BYTES
  for (const char of line) {
    const size = encoder.encode(char).length
    if (bytes + size > limit) {
      parts.push(current)
      current = ''
      bytes = 0
      limit = MAX_LINE_BYTES - 1 // 이어지는 줄은 맨 앞의 띄어쓰기 1바이트를 뺍니다.
    }
    current += char
    bytes += size
  }
  parts.push(current)
  return parts.join('\r\n ')
}

// 날짜("2026-12-27")와 자정부터 센 분(한국 시각)을 UTC 시각 글자("20261227T010000Z")로 바꿉니다.
export function utcStamp(dateText, minutes) {
  const [year, month, day] = dateText.split('-').map(Number)
  const time = new Date(Date.UTC(year, month - 1, day, 0, minutes - KST_OFFSET_MINUTES))
  return stampOf(time)
}

function stampOf(time) {
  return (
    `${pad(time.getUTCFullYear(), 4)}${pad(time.getUTCMonth() + 1)}${pad(time.getUTCDate())}` +
    `T${pad(time.getUTCHours())}${pad(time.getUTCMinutes())}${pad(time.getUTCSeconds())}Z`
  )
}

// "10:30" → 630. 자정을 넘긴 "24:30" 같은 값도 받습니다.
export function minutesOf(clock) {
  const [hours, minutes] = String(clock).split(':').map(Number)
  return hours * 60 + minutes
}

export function distanceText(meters) {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)}km` : `${Math.round(meters)}m`
}

function legText(leg, mode) {
  if (leg.minutes === 0) return '바로 옆'
  // 대중교통은 카카오가 알려 준 말(예: "버스, 환승 1회", 걸어가는 구간은 "도보")을 씁니다.
  const how = leg.detail || MODE_LABELS[mode] || '이동'
  const parts = [`${how} 약 ${leg.minutes}분`, distanceText(leg.distance_m)]
  if (leg.estimated) parts.push('직선거리로 어림한 값')
  return parts.join(' · ')
}

function randomId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
}

export function summaryOf(stop) {
  const label = KIND_LABELS[stop.kind]
  return label ? `${label} · ${stop.name}` : stop.name
}

// 여행 계획 전체를 .ics 글로 만듭니다. 장소 하나가 일정 하나가 됩니다.
//   now, makeId : 테스트에서 늘 같은 결과가 나오게 바꿔 끼우는 자리
export function buildIcs(plan, { now = new Date(), makeId = randomId } = {}) {
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//maeum-talk//travel//KO',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    `X-WR-CALNAME:${escapeText(`${plan.region.query} 여행`)}`,
  ]
  const stamp = stampOf(now)

  for (const day of plan.days) {
    day.stops.forEach((stop, index) => {
      const description = [`${plan.region.query} 여행 ${day.day}일차 · ${index + 1}번째`]
      // 기대한 모양(카카오맵 장소 주소)일 때만 파일에 적습니다.
      const url = safePlaceUrl(stop.url)
      if (stop.category) description.push(`분류: ${stop.category}`)
      if (stop.phone) description.push(`전화: ${stop.phone}`)
      const leg = day.legs[index]
      if (leg && day.stops[index + 1]) {
        description.push(`다음 장소(${day.stops[index + 1].name})까지: ${legText(leg, plan.mode)}`)
      }
      if (url) description.push(`카카오맵: ${url}`)
      description.push('※ 시각은 예상입니다. 영업시간·휴무일·요금은 가기 전에 직접 확인하세요.')

      lines.push(
        'BEGIN:VEVENT',
        `UID:${makeId()}@maeum-talk.local`,
        `DTSTAMP:${stamp}`,
        `DTSTART:${utcStamp(day.date, minutesOf(stop.arrive))}`,
        `DTEND:${utcStamp(day.date, minutesOf(stop.leave))}`,
        `SUMMARY:${escapeText(summaryOf(stop))}`,
      )
      if (stop.address) lines.push(`LOCATION:${escapeText(stop.address)}`)
      if (Number.isFinite(stop.y) && Number.isFinite(stop.x)) {
        lines.push(`GEO:${coordText(stop.y)};${coordText(stop.x)}`)
      }
      if (url) lines.push(`URL:${url}`)
      lines.push(`DESCRIPTION:${escapeText(description.join('\n'))}`, 'TRANSP:OPAQUE', 'END:VEVENT')
    })
  }
  lines.push('END:VCALENDAR')
  return lines.map(foldLine).join('\r\n') + '\r\n'
}

// 파일 이름에 쓸 수 없는 글자를 뺍니다.
export function icsFileName(plan) {
  const region = String(plan.region.query).replace(/[^가-힣A-Za-z0-9]+/g, '-')
  return `마음톡-여행-${region}-${plan.start_date}.ics`
}

// 만든 파일을 브라우저의 '다운로드'로 내려받습니다(서버로 보내지 않습니다).
export function downloadIcs(plan) {
  const blob = new Blob([buildIcs(plan)], { type: 'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = icsFileName(plan)
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 내려받기가 시작된 뒤에 임시 주소를 지웁니다.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
