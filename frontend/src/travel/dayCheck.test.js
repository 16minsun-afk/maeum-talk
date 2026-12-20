import { describe, expect, it } from 'vitest'

import { DAY_LIMITS, dayWarnings, durationLabel } from './dayCheck.js'

const stop = (name, arrive, leave) => ({ name, arrive, leave })
const leg = (minutes, distance_m, extra = {}) => ({ minutes, distance_m, estimated: false, ...extra })

// 2026-12-20 실제 카카오로 만든 강릉 당일치기 도보 계획(걷기에 너무 먼 코스)
const GANGNEUNG = {
  stops: [
    stop('하슬라아트월드', '10:00', '11:30'),
    stop('금광리소양가든', '14:15', '15:15'),
    stop('강릉솔향수목원', '17:15', '18:45'),
    stop('경포호', '22:30', '24:00'),
  ],
  legs: [leg(165, 11300, { estimated: true }), leg(120, 7400), leg(225, 15500, { estimated: true })],
}

// 같은 날 낮에 만든 강릉 도보 계획(안목해변 둘레, 구간이 모두 100~200m)
const ANMOK = {
  stops: [
    stop('안목해변', '09:30', '11:00'),
    stop('안목식당', '11:05', '12:05'),
    stop('커피거리', '12:10', '13:40'),
    stop('강릉항', '13:45', '15:15'),
  ],
  legs: [leg(5, 200), leg(5, 100), leg(5, 100)],
}

describe('걸리는 시간을 읽기 쉽게 적기', () => {
  it.each([
    [5, '5분'],
    [45, '45분'],
    [60, '1시간'],
    [120, '2시간'],
    [165, '2시간 45분'],
    [510, '8시간 30분'],
  ])('%i분은 "%s"', (minutes, label) => {
    expect(durationLabel(minutes)).toBe(label)
  })
})

describe('하루 일정에서 확인할 점', () => {
  it('걷기에 너무 먼 도보 코스는 걷는 시간과 가장 긴 구간을 알려 준다', () => {
    const [walking] = dayWarnings(GANGNEUNG, 'walk')
    expect(walking).toContain('이 날은 걷는 시간이 길어요.')
    expect(walking).toContain('장소 사이를 걷는 시간은 모두 약 8시간 30분이에요.')
    expect(walking).toContain('가장 긴 구간: 강릉솔향수목원 → 경포호, 약 3시간 45분(15.5km, 어림값).')
    expect(walking).toContain("먼 장소를 '빼기'로 빼거나, 이동 수단을 바꿔서 다시 만들어 보세요.")
  })

  it('밤 10시가 넘어 끝나는 날은 끝나는 시각을 알려 준다', () => {
    const warnings = dayWarnings(GANGNEUNG, 'walk')
    expect(warnings).toHaveLength(2)
    expect(warnings[1]).toContain('이 날은 밤늦게 끝나요(마지막 장소에서 나오는 시각: 다음 날 00:00).')
    expect(warnings[1]).toContain('더 이른 시각에 시작하도록 다시 만들어 보세요.')
  })

  it('가까운 곳끼리 걷는 날에는 아무것도 알리지 않는다', () => {
    expect(dayWarnings(ANMOK, 'walk')).toEqual([])
  })

  it('한 구간이 40분 이상이면 알리고, 그보다 짧으면 알리지 않는다', () => {
    const day = (minutes) => ({
      stops: [stop('가', '10:00', '11:00'), stop('나', '12:00', '13:00')],
      legs: [leg(minutes, minutes * 70)],
    })
    expect(DAY_LIMITS.walkLegMinutes).toBe(40)
    expect(dayWarnings(day(35), 'walk')).toEqual([])
    expect(dayWarnings(day(40), 'walk')).toHaveLength(1)
    expect(dayWarnings(day(40), 'walk')[0]).toContain('가장 긴 구간: 가 → 나, 약 40분(2.8km).')
  })

  it('구간은 짧아도 하루에 걷는 시간이 모두 2시간 이상이면 알린다', () => {
    const stops = ['가', '나', '다', '라', '마'].map((name, index) => stop(name, `1${index}:00`, `1${index}:30`))
    const short = { stops, legs: [leg(25, 1700), leg(30, 2000), leg(25, 1700), leg(30, 2000)] }
    const long = { stops, legs: [leg(30, 2000), leg(30, 2000), leg(30, 2000), leg(35, 2400)] }

    expect(DAY_LIMITS.walkDayMinutes).toBe(120)
    expect(dayWarnings(short, 'walk')).toEqual([])
    expect(dayWarnings(long, 'walk')[0]).toContain('모두 약 2시간 5분이에요. 가장 긴 구간: 라 → 마, 약 35분(2.4km).')
  })

  it('자동차·대중교통 여행에서는 이동 시간이 길어도 걷는 시간 안내를 하지 않는다', () => {
    const day = { stops: GANGNEUNG.stops.slice(0, 2), legs: [leg(165, 11300)] }
    expect(dayWarnings(day, 'car')).toEqual([])
    expect(dayWarnings(day, 'transit')).toEqual([])
  })

  it('밤늦게 끝나는지는 이동 수단과 상관없이 본다(22:00부터)', () => {
    const day = (leave) => ({ stops: [stop('가', '10:00', '11:00'), stop('나', '20:00', leave)], legs: [leg(20, 9000)] })
    expect(dayWarnings(day('21:55'), 'car')).toEqual([])
    expect(dayWarnings(day('22:00'), 'car')[0]).toContain('마지막 장소에서 나오는 시각: 22:00')
    expect(dayWarnings(day('25:10'), 'transit')[0]).toContain('마지막 장소에서 나오는 시각: 다음 날 01:10')
  })

  it('장소가 한 곳뿐인 날도 문제없이 본다', () => {
    expect(dayWarnings({ stops: [stop('가', '10:00', '11:30')], legs: [] }, 'walk')).toEqual([])
    expect(dayWarnings({ stops: [stop('가', '21:00', '22:30')], legs: [] }, 'walk')).toHaveLength(1)
    expect(dayWarnings({ stops: [], legs: [] }, 'walk')).toEqual([])
  })
})
