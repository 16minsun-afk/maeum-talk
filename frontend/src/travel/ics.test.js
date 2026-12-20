import { describe, expect, it, vi } from 'vitest'

import { samplePlan } from '../test/travelFixtures.js'
import { buildIcs, downloadIcs, escapeText, foldLine, icsFileName, minutesOf, summaryOf, utcStamp } from './ics.js'

const encoder = new TextEncoder()
const bytes = (text) => encoder.encode(text).length
const NOW = new Date(Date.UTC(2026, 11, 20, 3, 4, 5))

// 접힌 줄을 다시 펴서 "이름:값" 줄 목록으로 만듭니다.
function unfold(ics) {
  return ics.replace(/\r\n /g, '').split('\r\n')
}

function build(plan = samplePlan()) {
  let count = 0
  return buildIcs(plan, { now: NOW, makeId: () => `id-${++count}` })
}

describe('글 바꾸기와 줄 접기', () => {
  it('쉼표·쌍반점·역빗금·줄바꿈을 정해진 방법으로 바꾼다', () => {
    expect(escapeText('한식, 분식; 카페\\빵')).toBe('한식\\, 분식\\; 카페\\\\빵')
    expect(escapeText('첫 줄\r\n둘째 줄\n셋째 줄')).toBe('첫 줄\\n둘째 줄\\n셋째 줄')
  })

  it('보이지 않는 제어 문자는 지우고, 빈 값은 빈 글로 바꾼다', () => {
    expect(escapeText('가\u0000나\u0007다\u007f')).toBe('가나다')
    expect(escapeText(null)).toBe('')
    expect(escapeText(undefined)).toBe('')
  })

  it('75바이트가 넘는 줄은 접고, 한글 글자를 중간에서 자르지 않는다', () => {
    const line = 'DESCRIPTION:' + '가나다라마바사'.repeat(20)
    const folded = foldLine(line)
    const parts = folded.split('\r\n')

    expect(parts.length).toBeGreaterThan(1)
    for (const part of parts) expect(bytes(part)).toBeLessThanOrEqual(75)
    for (const part of parts.slice(1)) expect(part.startsWith(' ')).toBe(true)
    // 다시 펴면 처음 글과 똑같아야 합니다(글자가 깨지지 않았다는 뜻).
    expect(folded.replace(/\r\n /g, '')).toBe(line)
  })

  it('짧은 줄은 그대로 둔다', () => {
    expect(foldLine('SUMMARY:바다')).toBe('SUMMARY:바다')
  })

  it('이모지처럼 4바이트인 글자도 자르지 않는다', () => {
    const line = 'SUMMARY:' + '🌊'.repeat(40)
    const folded = foldLine(line)
    for (const part of folded.split('\r\n')) expect(bytes(part)).toBeLessThanOrEqual(75)
    expect(folded.replace(/\r\n /g, '')).toBe(line)
  })
})

describe('시각 바꾸기', () => {
  it('한국 시각을 세계 표준시(9시간 전)로 바꾼다', () => {
    expect(utcStamp('2026-12-27', minutesOf('10:00'))).toBe('20261227T010000Z')
    expect(utcStamp('2026-12-27', minutesOf('18:30'))).toBe('20261227T093000Z')
  })

  it('아침 9시 전의 일정은 세계 표준시로 전날이 된다', () => {
    expect(utcStamp('2026-12-27', minutesOf('08:00'))).toBe('20261226T230000Z')
    expect(utcStamp('2027-01-01', minutesOf('05:00'))).toBe('20261231T200000Z')
  })

  it('자정을 넘긴 시각("24:30")은 다음 날로 넘어간다', () => {
    expect(minutesOf('24:30')).toBe(1470)
    expect(utcStamp('2026-12-31', minutesOf('24:30'))).toBe('20261231T153000Z')
    expect(utcStamp('2026-12-31', minutesOf('33:10'))).toBe('20270101T001000Z')
  })
})

describe('캘린더 파일 만들기', () => {
  it('줄 끝은 모두 CRLF이고, 어느 줄도 75바이트를 넘지 않는다', () => {
    const ics = build()
    expect(ics.endsWith('END:VCALENDAR\r\n')).toBe(true)
    expect(ics.replace(/\r\n/g, '')).not.toMatch(/[\r\n]/)
    for (const line of ics.split('\r\n')) expect(bytes(line)).toBeLessThanOrEqual(75)
  })

  it('머리말에 꼭 있어야 하는 줄이 들어 있다', () => {
    const lines = unfold(build())
    expect(lines[0]).toBe('BEGIN:VCALENDAR')
    expect(lines).toContain('VERSION:2.0')
    expect(lines).toContain('PRODID:-//maeum-talk//travel//KO')
    expect(lines).toContain('X-WR-CALNAME:부산 여행')
  })

  it('장소 하나가 일정 하나가 된다', () => {
    const lines = unfold(build())
    expect(lines.filter((line) => line === 'BEGIN:VEVENT')).toHaveLength(5)
    expect(lines.filter((line) => line === 'END:VEVENT')).toHaveLength(5)
    expect(lines.filter((line) => line.startsWith('SUMMARY:'))).toEqual([
      'SUMMARY:바다전망대',
      'SUMMARY:식사 · 바다식당',
      'SUMMARY:동백숲길',
      'SUMMARY:언덕마을',
      'SUMMARY:옛날시장',
    ])
  })

  it('일정마다 시작·끝 시각, 고유 번호, 만든 시각이 있다', () => {
    const lines = unfold(build())
    expect(lines.filter((line) => line.startsWith('DTSTART:'))).toEqual([
      'DTSTART:20261227T010000Z',
      'DTSTART:20261227T024000Z',
      'DTSTART:20261227T035500Z',
      'DTSTART:20261228T010000Z',
      'DTSTART:20261228T024500Z',
    ])
    expect(lines.filter((line) => line.startsWith('DTEND:'))[0]).toBe('DTEND:20261227T023000Z')
    expect(lines.filter((line) => line.startsWith('DTSTAMP:'))).toEqual(Array(5).fill('DTSTAMP:20261220T030405Z'))
    const ids = lines.filter((line) => line.startsWith('UID:'))
    expect(new Set(ids).size).toBe(5)
    expect(ids[0]).toBe('UID:id-1@maeum-talk.local')
  })

  it('장소의 주소·좌표·카카오맵 주소와 다음 장소까지의 이동을 적는다', () => {
    const lines = unfold(build())
    expect(lines).toContain('LOCATION:부산 어느구 바다전망대길 101')
    expect(lines).toContain('GEO:35.1587;129.1604')
    expect(lines).toContain('URL:https://place.map.kakao.com/101')
    const first = lines.find((line) => line.startsWith('DESCRIPTION:'))
    expect(first).toContain('부산 여행 1일차 · 1번째')
    expect(first).toContain('다음 장소(바다식당)까지: 자동차 약 10분 · 4.0km')
    expect(first).toContain('전화: 051-000-0101')
  })

  it('어림한 이동 시간에는 어림값이라고 적는다', () => {
    const lines = unfold(build())
    const second = lines.filter((line) => line.startsWith('DESCRIPTION:'))[1]
    expect(second).toContain('다음 장소(동백숲길)까지: 자동차 약 15분 · 6.0km · 직선거리로 어림한 값')
  })

  it('대중교통은 카카오가 알려 준 말(버스·환승, 도보)로 이동을 적고, 바로 옆이면 그렇게 적는다', () => {
    const plan = samplePlan({ mode: 'transit' })
    Object.assign(plan.days[0].legs[0], { detail: '버스, 환승 1회' })
    Object.assign(plan.days[0].legs[1], { detail: '도보', estimated: false })
    Object.assign(plan.days[1].legs[0], { minutes: 0, distance_m: 0 })
    const descriptions = unfold(build(plan)).filter((line) => line.startsWith('DESCRIPTION:'))

    expect(descriptions[0]).toContain('다음 장소(바다식당)까지: 버스\\, 환승 1회 약 10분 · 4.0km')
    expect(descriptions[1]).toContain('다음 장소(동백숲길)까지: 도보 약 15분 · 6.0km')
    expect(descriptions[1]).not.toContain('어림')
    expect(descriptions[3]).toContain('다음 장소(옛날시장)까지: 바로 옆')
    expect(descriptions[3]).not.toContain('약 0분')
  })

  it('카카오가 알려 준 말이 없는 대중교통 구간은 대중교통이라고 적는다', () => {
    const descriptions = unfold(build(samplePlan({ mode: 'transit' }))).filter((line) => line.startsWith('DESCRIPTION:'))
    expect(descriptions[0]).toContain('다음 장소(바다식당)까지: 대중교통 약 10분 · 4.0km')
  })

  it('모든 일정에 "영업시간·요금은 직접 확인"이라는 주의를 넣는다', () => {
    const descriptions = unfold(build()).filter((line) => line.startsWith('DESCRIPTION:'))
    expect(descriptions).toHaveLength(5)
    for (const text of descriptions) expect(text).toContain('영업시간·휴무일·요금은 가기 전에 직접 확인하세요.')
  })

  it('그날의 마지막 장소에는 다음 이동을 적지 않는다', () => {
    const descriptions = unfold(build()).filter((line) => line.startsWith('DESCRIPTION:'))
    expect(descriptions[2]).not.toContain('다음 장소')
    expect(descriptions[4]).not.toContain('다음 장소')
  })

  it('장소 이름에 특수 문자가 있어도 파일의 틀이 깨지지 않는다', () => {
    const plan = samplePlan()
    plan.days[0].stops[0].name = '바다; 전망대, 1호\nEND:VCALENDAR'
    const lines = unfold(build(plan))
    expect(lines).toContain('SUMMARY:바다\\; 전망대\\, 1호\\nEND:VCALENDAR')
    expect(lines.filter((line) => line === 'END:VCALENDAR')).toHaveLength(1)
  })

  it('좌표는 소수 여섯째 자리까지만 적는다(계산하다 생긴 긴 꼬리를 없앤다)', () => {
    const plan = samplePlan()
    // 카카오는 좌표를 "129.16042814826418" 처럼 긴 글로 줍니다. 평균을 내면 꼬리가 더 길어지기도 합니다.
    Object.assign(plan.days[0].stops[0], { x: (129.0145 + 129.0306) / 2, y: 35.100049999999996 })
    Object.assign(plan.days[0].stops[1], { x: Number('129.16042814826418'), y: Number('35.15869012345678') })
    const lines = unfold(build(plan))
    expect(lines).toContain('GEO:35.10005;129.02255')
    expect(lines).toContain('GEO:35.15869;129.160428')
  })

  it('카카오맵 장소 주소처럼 생기지 않은 주소는 파일에 적지 않는다', () => {
    const plan = samplePlan()
    plan.days[0].stops[0].url = 'https://place.map.kakao.com/101\r\nATTENDEE:mailto:someone@example.com'
    plan.days[0].stops[1].url = 'https://evil.example.com/101'
    const text = build(plan)
    expect(text).not.toContain('ATTENDEE')
    expect(text).not.toContain('evil.example.com')
    expect(unfold(text).filter((line) => line.startsWith('URL:'))).toHaveLength(3)
    expect(unfold(text).filter((line) => line === 'BEGIN:VEVENT')).toHaveLength(5)
  })

  it('주소나 좌표가 없으면 그 줄만 뺀다', () => {
    const plan = samplePlan()
    Object.assign(plan.days[0].stops[0], { address: '', url: '', x: null, y: null, phone: '' })
    const lines = unfold(build(plan))
    expect(lines.filter((line) => line.startsWith('LOCATION:'))).toHaveLength(4)
    expect(lines.filter((line) => line.startsWith('GEO:'))).toHaveLength(4)
    expect(lines.filter((line) => line.startsWith('URL:'))).toHaveLength(4)
    expect(lines.filter((line) => line === 'BEGIN:VEVENT')).toHaveLength(5)
  })

  it('따로 정해 주지 않으면 일정마다 다른 고유 번호를 만든다', () => {
    const ids = unfold(buildIcs(samplePlan())).filter((line) => line.startsWith('UID:'))
    expect(new Set(ids).size).toBe(5)
  })

  it('카페와 식사는 제목 앞에 종류를 붙인다', () => {
    expect(summaryOf({ kind: 'cafe', name: '바다카페' })).toBe('카페 · 바다카페')
    expect(summaryOf({ kind: 'meal', name: '바다식당' })).toBe('식사 · 바다식당')
    expect(summaryOf({ kind: 'attraction', name: '바다전망대' })).toBe('바다전망대')
  })
})

describe('파일로 내려받기', () => {
  it('파일 이름에 지역과 출발 날짜가 들어간다', () => {
    expect(icsFileName(samplePlan())).toBe('마음톡-여행-부산-2026-12-27.ics')
    expect(icsFileName(samplePlan({ region: { query: '제주 서귀포', recognized: null } }))).toBe(
      '마음톡-여행-제주-서귀포-2026-12-27.ics',
    )
  })

  it('브라우저 안에서 파일을 만들어 내려받고, 서버로는 아무것도 보내지 않는다', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const clicked = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      clicked.push({ href: this.getAttribute('href'), download: this.download })
    })

    downloadIcs(samplePlan())

    expect(clicked).toEqual([{ href: 'blob:test-image-1', download: '마음톡-여행-부산-2026-12-27.ics' }])
    const blob = URL.createObjectURL.mock.calls[0][0]
    expect(blob.type).toBe('text/calendar;charset=utf-8')
    expect(blob.size).toBeGreaterThan(500)
    expect(fetchMock).not.toHaveBeenCalled()
    // 내려받기에 쓴 링크는 화면에 남기지 않습니다.
    expect(document.querySelector('a[download]')).toBeNull()
  })
})
