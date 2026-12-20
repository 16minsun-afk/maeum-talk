// 여행 화면에서 쓰는 문구와 날짜·시간 도구

// 계획을 만드는 동안 보여 주는 문구(서버가 알려 주는 단계)
export const STAGE_LABELS = {
  searching: '카카오에서 실제로 있는 장소를 찾는 중이에요',
  choosing: '조건에 맞는 곳을 고르는 중이에요',
  routing: '가까운 곳끼리 묶고 길과 시간표를 만드는 중이에요',
  writing: '소개글을 쓰는 중이에요',
}

export const KIND_LABELS = { meal: '식사', cafe: '카페' }
export const MODE_LABELS = { car: '자동차', transit: '대중교통', walk: '도보' }

// AI가 장소를 고르지 못했을 때(카카오 검색 순서대로 넣었을 때)의 이유
export const SELECTION_NOTES = {
  model_loading: 'AI 모델을 아직 불러오는 중이라, 장소는 카카오 검색 순서대로 넣었어요.',
  model_error: 'AI 모델을 쓸 수 없어서, 장소는 카카오 검색 순서대로 넣었어요.',
  model_busy: 'AI가 다른 답변을 쓰는 중이라, 장소는 카카오 검색 순서대로 넣었어요.',
  context_small: '후보가 너무 많아 AI가 한 번에 읽지 못해서, 장소는 카카오 검색 순서대로 넣었어요.',
  unreadable: 'AI의 답을 읽을 수 없어서, 장소는 카카오 검색 순서대로 넣었어요.',
  few_candidates: '찾은 장소가 많지 않아서, 찾은 곳을 모두 넣었어요.',
}

// 도보·대중교통 여행에서, 하루에 들르는 곳이 서로 가깝도록 골랐을 때의 안내
const NEARBY_TAIL =
  '하루에 들르는 곳이 서로 가깝도록 골랐어요. 그래서 취향에 맞아도 멀리 떨어진 곳은 빠지고, 가까이 있는 다른 곳이 대신 들어갔을 수 있어요.'
export const NEARBY_NOTES = {
  walk: `걸어서 다니는 여행이라, ${NEARBY_TAIL}`,
  transit: `대중교통으로 다니는 여행이라, ${NEARBY_TAIL}`,
}

// 길찾기 대신 직선거리로 어림했을 때의 이유
export const ROUTE_NOTES = {
  auth: '카카오 REST API 키가 올바르지 않아서',
  forbidden: '카카오가 길찾기 요청을 거절해서(이 앱에서 길찾기를 쓸 수 없는 상태일 수 있어요)',
  quota: '오늘 쓸 수 있는 카카오 길찾기 무료 사용량을 다 써서',
  network: '카카오 서버에 연결하지 못해서',
  no_route: '카카오가 길을 찾지 못한 구간이 있어서',
}

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']
const pad = (number) => String(number).padStart(2, '0')

// "2026-12-27" → 날짜 값. 시간대에 따라 하루가 밀리지 않도록 세계 표준시 자정으로 만듭니다.
function utcDate(dateText) {
  const [year, month, day] = dateText.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day))
}

// "2026-12-27" → "12월 27일(일)"
export function dateLabel(dateText) {
  const date = utcDate(dateText)
  return `${date.getUTCMonth() + 1}월 ${date.getUTCDate()}일(${WEEKDAYS[date.getUTCDay()]})`
}

// 오늘에서 offset 일 뒤의 날짜를 "YYYY-MM-DD" 로 돌려줍니다(이 컴퓨터의 날짜 기준).
export function localDateText(offset = 0, now = new Date()) {
  const date = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

// 1 → "당일치기", 2 → "1박 2일"
export function tripLengthLabel(days) {
  return days === 1 ? '당일치기' : `${days - 1}박 ${days}일`
}

// "25:10"(자정을 넘긴 시각) → "다음 날 01:10"
export function clockLabel(clock) {
  const [hours, minutes] = String(clock).split(':').map(Number)
  return hours >= 24 ? `다음 날 ${pad(hours - 24)}:${pad(minutes)}` : `${pad(hours)}:${pad(minutes)}`
}

export function distanceLabel(meters) {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)}km` : `${Math.round(meters)}m`
}

// 대중교통 요금. 타는 버스에 따라 요금이 다르면 카카오가 범위(가장 싼 값~가장 비싼 값)로 알려 줍니다.
export function fareLabel(leg) {
  if (!leg.fare) return ''
  const won = (value) => value.toLocaleString('ko-KR')
  const range = leg.fare_max > leg.fare ? `${won(leg.fare)}~${won(leg.fare_max)}` : won(leg.fare)
  return `요금 ${range}원(카카오 기준)`
}

// 카카오 분류("여행 > 관광,명소 > 해수욕장")에서 마지막 말만 보여 줍니다.
export function categoryLabel(category) {
  const parts = String(category ?? '')
    .split('>')
    .map((part) => part.trim())
    .filter(Boolean)
  return parts.length > 0 ? parts[parts.length - 1] : ''
}

// 05:00부터 15:00까지 30분 간격(서버가 받는 범위와 같습니다)
export const START_TIMES = Array.from({ length: 21 }, (_, index) => {
  const minutes = 5 * 60 + index * 30
  return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`
})
