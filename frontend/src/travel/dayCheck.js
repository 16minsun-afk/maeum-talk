// 하루 일정을 보고 미리 알려 둘 점을 찾습니다: 걷는 시간이 긴 날, 밤늦게 끝나는 날.
//
// 서버가 준 시각과 구간 시간만으로 계산합니다. 그래서 코스를 고쳐서(빼기·넣기·순서 바꾸기)
// 길과 시간표가 다시 계산되면, 이 안내도 그 결과에 맞춰 바로 바뀝니다.

import { clockLabel, distanceLabel } from './labels.js'

export const DAY_LIMITS = {
  // 걷는 구간 하나가 이만큼(분) 이상이면 먼 구간으로 봅니다.
  walkLegMinutes: 40,
  // 하루에 장소 사이를 걷는 시간이 모두 이만큼(분) 이상이면 많이 걷는 날로 봅니다.
  walkDayMinutes: 120,
  // 마지막 장소에서 나오는 시각이 이 시각(자정부터 센 분, 22:00)이거나 더 늦으면 밤늦게 끝나는 날로 봅니다.
  lateMinutes: 22 * 60,
}

// 45 → "45분", 120 → "2시간", 165 → "2시간 45분"
export function durationLabel(minutes) {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest}분`
  return rest === 0 ? `${hours}시간` : `${hours}시간 ${rest}분`
}

// "24:30" → 1470 (자정부터 센 분)
function minutesOf(clock) {
  const [hours, minutes] = String(clock).split(':').map(Number)
  return hours * 60 + minutes
}

// 하루 일정에서 알려 줄 문장들을 돌려줍니다(없으면 빈 배열).
//   day  : 서버가 만든 하루치 { stops, legs }
//   mode : 이동 수단('car' | 'transit' | 'walk')
export function dayWarnings(day, mode) {
  const warnings = []
  const legs = day.legs ?? []

  // ① 걸어서 다니는 날인데 걷는 시간이 긴 경우
  if (mode === 'walk' && legs.length > 0) {
    const total = legs.reduce((sum, leg) => sum + leg.minutes, 0)
    const longest = legs.reduce((best, leg, index) => (leg.minutes > legs[best].minutes ? index : best), 0)
    const leg = legs[longest]
    if (leg.minutes >= DAY_LIMITS.walkLegMinutes || total >= DAY_LIMITS.walkDayMinutes) {
      const from = day.stops[longest]?.name ?? '앞 장소'
      const to = day.stops[longest + 1]?.name ?? '다음 장소'
      const estimated = leg.estimated ? ', 어림값' : ''
      warnings.push(
        `이 날은 걷는 시간이 길어요. 장소 사이를 걷는 시간은 모두 약 ${durationLabel(total)}이에요. ` +
          `가장 긴 구간: ${from} → ${to}, 약 ${durationLabel(leg.minutes)}(${distanceLabel(leg.distance_m)}${estimated}). ` +
          `먼 장소를 '빼기'로 빼거나, 이동 수단을 바꿔서 다시 만들어 보세요.`,
      )
    }
  }

  // ② 밤늦게 끝나는 경우(이동 수단과 상관없이)
  const last = day.stops[day.stops.length - 1]
  if (last && minutesOf(last.leave) >= DAY_LIMITS.lateMinutes) {
    warnings.push(
      `이 날은 밤늦게 끝나요(마지막 장소에서 나오는 시각: ${clockLabel(last.leave)}). ` +
        `장소를 '빼기'로 빼거나, 더 이른 시각에 시작하도록 다시 만들어 보세요.`,
    )
  }
  return warnings
}
