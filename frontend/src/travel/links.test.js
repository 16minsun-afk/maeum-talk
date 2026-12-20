import { describe, expect, it } from 'vitest'

import { clockLabel, categoryLabel, dateLabel, distanceLabel, localDateText, START_TIMES, tripLengthLabel } from './labels.js'
import { coordText, directionsUrl, MAX_LINK_STOPS, safePlaceUrl } from './links.js'
import { DAY_COLORS, dayColor, mapFrameOrigin, mapViewOf } from './mapView.js'
import { samplePlan } from '../test/travelFixtures.js'

const A = { name: '바다전망대', x: 129.1604, y: 35.1587 }
const B = { name: '동백숲길', x: 129.1525, y: 35.1535 }
const C = { name: '강변공원', x: 129.118, y: 35.153 }

describe('카카오맵 길찾기 링크', () => {
  it('자동차는 들르는 곳을 차례로 잇는다(이름,위도,경도 순서)', () => {
    expect(directionsUrl('car', [A, B, C])).toBe(
      'https://map.kakao.com/link/by/car/' +
        `${encodeURIComponent('바다전망대')},35.1587,129.1604/` +
        `${encodeURIComponent('동백숲길')},35.1535,129.1525/` +
        `${encodeURIComponent('강변공원')},35.153,129.118`,
    )
  })

  it('도보와 대중교통은 카카오가 정한 이름(walk, traffic)을 쓴다', () => {
    expect(directionsUrl('walk', [A, B])).toMatch(/^https:\/\/map\.kakao\.com\/link\/by\/walk\//)
    expect(directionsUrl('transit', [A, B])).toMatch(/^https:\/\/map\.kakao\.com\/link\/by\/traffic\//)
  })

  it('대중교통은 경유지를 넣을 수 없어서 두 곳만 이을 수 있다', () => {
    expect(directionsUrl('transit', [A, B, C])).toBeNull()
  })

  it('한 번에 7곳(출발·도착과 경유지 5곳)까지만 잇는다', () => {
    const many = Array.from({ length: MAX_LINK_STOPS }, (_, index) => ({ ...A, name: `장소${index}` }))
    expect(directionsUrl('car', many)).not.toBeNull()
    expect(directionsUrl('car', [...many, B])).toBeNull()
  })

  it('한 곳뿐이거나 모르는 이동 수단이면 링크를 만들지 않는다', () => {
    expect(directionsUrl('car', [A])).toBeNull()
    expect(directionsUrl('rocket', [A, B])).toBeNull()
  })

  it('좌표는 소수 여섯째 자리까지만 적는다', () => {
    expect(coordText(35.100049999999996)).toBe('35.10005')
    expect(coordText(Number('129.16042814826418'))).toBe('129.160428')
    expect(coordText(129.1604)).toBe('129.1604')
    expect(coordText(35)).toBe('35')
    expect(coordText(-0.0000001)).toBe('0')
    const url = directionsUrl('car', [{ ...A, y: 35.100049999999996, x: (129.0145 + 129.0306) / 2 }, B])
    expect(url).toContain(',35.10005,129.02255/')
  })

  it('이름 속의 쉼표와 빗금은 구분 기호와 섞이지 않게 바꾼다', () => {
    const url = directionsUrl('car', [{ ...A, name: '바다/전망대, 1호' }, B])
    expect(url.split('/link/by/car/')[1].split('/')).toHaveLength(2)
    expect(decodeURIComponent(url)).toContain('바다 전망대 1호,35.1587,129.1604')
  })
})

describe('장소 링크 확인', () => {
  it('카카오 장소 주소 모양일 때만 링크로 쓴다', () => {
    expect(safePlaceUrl('https://place.map.kakao.com/101')).toBe('https://place.map.kakao.com/101')
  })

  it.each([
    'javascript:alert(1)',
    'http://place.map.kakao.com/101',
    'https://place.map.kakao.com/101?next=https://example.com',
    'https://place.map.kakao.com.example.com/101',
    'https://example.com/',
    '',
    null,
    undefined,
    101,
  ])('다른 모양(%s)은 링크로 쓰지 않는다', (value) => {
    expect(safePlaceUrl(value)).toBeNull()
  })
})

describe('날짜와 시간 문구', () => {
  it('날짜에 요일을 붙인다', () => {
    expect(dateLabel('2026-12-27')).toBe('12월 27일(일)')
    expect(dateLabel('2026-12-28')).toBe('12월 28일(월)')
    expect(dateLabel('2027-01-01')).toBe('1월 1일(금)')
  })

  it('여행 기간을 "몇 박 며칠"로 적는다', () => {
    expect(tripLengthLabel(1)).toBe('당일치기')
    expect(tripLengthLabel(2)).toBe('1박 2일')
    expect(tripLengthLabel(5)).toBe('4박 5일')
  })

  it('자정을 넘긴 시각은 "다음 날"이라고 적는다', () => {
    expect(clockLabel('10:05')).toBe('10:05')
    expect(clockLabel('24:30')).toBe('다음 날 00:30')
    expect(clockLabel('25:10')).toBe('다음 날 01:10')
  })

  it('거리는 1km부터 km로 적는다', () => {
    expect(distanceLabel(850)).toBe('850m')
    expect(distanceLabel(3240)).toBe('3.2km')
  })

  it('카카오 분류에서 마지막 말만 보여 준다', () => {
    expect(categoryLabel('여행 > 관광,명소 > 전망대')).toBe('전망대')
    expect(categoryLabel('음식점')).toBe('음식점')
    expect(categoryLabel('')).toBe('')
    expect(categoryLabel(null)).toBe('')
  })

  it('오늘에서 며칠 뒤의 날짜를 이 컴퓨터의 날짜 기준으로 만든다', () => {
    const now = new Date(2026, 11, 31, 23, 30)
    expect(localDateText(0, now)).toBe('2026-12-31')
    expect(localDateText(1, now)).toBe('2027-01-01')
  })

  it('하루를 시작하는 시각은 05:00부터 15:00까지 30분 간격이다', () => {
    expect(START_TIMES[0]).toBe('05:00')
    expect(START_TIMES[START_TIMES.length - 1]).toBe('15:00')
    expect(START_TIMES).toContain('10:00')
    expect(START_TIMES).toHaveLength(21)
  })
})

describe('지도 칸으로 넘기는 자료', () => {
  it('장소 이름·종류·좌표와 길의 좌표만 넘긴다(날짜·시각·주소·전화는 넘기지 않는다)', () => {
    const view = mapViewOf(samplePlan(), 0)
    expect(view.active).toBe(0)
    expect(view.days).toHaveLength(2)
    expect(view.days[0].stops[0]).toEqual({ name: '바다전망대', kind: 'attraction', x: 129.1604, y: 35.1587 })
    expect(Object.keys(view.days[0].legs[0]).sort()).toEqual(['estimated', 'path'])
    expect(view.extras[0]).toEqual({ name: '강변공원', x: 129.118, y: 35.153 })

    const text = JSON.stringify(view)
    for (const secret of ['2026-12-27', '10:00', '11:30', '051-000', '어느구', 'place.map.kakao.com']) {
      expect(text).not.toContain(secret)
    }
  })

  it('날짜마다 다른 색을 쓰고, 색이 모자라면 처음부터 다시 쓴다', () => {
    expect(new Set(DAY_COLORS).size).toBe(DAY_COLORS.length)
    expect(dayColor(0)).toBe(DAY_COLORS[0])
    expect(dayColor(DAY_COLORS.length)).toBe(DAY_COLORS[0])
    for (const color of DAY_COLORS) expect(color).toMatch(/^#[0-9a-f]{6}$/)
  })
})

describe('지도 칸을 여는 주소', () => {
  const at = (url) => mapFrameOrigin(new URL(url))

  it('같은 컴퓨터를 가리키는 다른 이름으로 바꾼다(localhost ↔ 127.0.0.1)', () => {
    expect(at('http://localhost:8000/')).toBe('http://127.0.0.1:8000')
    expect(at('http://127.0.0.1:8000/')).toBe('http://localhost:8000')
    // 개발용 화면(5173번)도 같은 방식입니다.
    expect(at('http://localhost:5173/?x=1#y')).toBe('http://127.0.0.1:5173')
    expect(at('http://localhost/')).toBe('http://127.0.0.1')
  })

  it('언제나 이 화면과 다른 주소를 돌려준다', () => {
    for (const url of ['http://localhost:8000/', 'http://127.0.0.1:8000/', 'http://LOCALHOST:8000/']) {
      expect(at(url)).not.toBe(new URL(url).origin)
    }
  })

  it('떼어 놓을 주소가 없으면 null 을 돌려준다(지도를 보여 주지 않는다)', () => {
    expect(at('http://[::1]:8000/')).toBeNull()
    expect(at('http://example.com/')).toBeNull()
    expect(at('http://localhost.example.com/')).toBeNull()
    expect(at('file:///C:/index.html')).toBeNull()
    // 물건의 기본 속성 이름과 같은 이름으로 열어도 속지 않습니다.
    expect(mapFrameOrigin({ hostname: 'constructor', protocol: 'http:', port: '8000' })).toBeNull()
    expect(mapFrameOrigin({ hostname: 'localhost', protocol: 'javascript:', port: '' })).toBeNull()
  })

  it('주소를 주지 않으면 지금 화면의 주소로 계산한다', () => {
    expect(window.location.origin).toBe('http://localhost:3000')
    expect(mapFrameOrigin()).toBe('http://127.0.0.1:3000')
  })
})
