// 여행 화면 테스트에서 함께 쓰는 가짜 자료(서버가 보내는 것과 같은 모양)
import { HOTLINES, jsonResponse, ndjson, streamResponse } from './helpers.js'

export const JS_KEY = 'a1'.repeat(16)

export const TRAVEL_CONFIG = {
  enabled: true,
  js_key: JS_KEY,
  themes: [
    { id: 'sights', label: '명소·볼거리' },
    { id: 'nature', label: '자연·풍경' },
    { id: 'culture', label: '역사·문화' },
    { id: 'market', label: '시장·거리' },
    { id: 'activity', label: '체험·놀거리' },
    { id: 'food', label: '맛집' },
    { id: 'cafe', label: '카페' },
  ],
  default_theme: 'sights',
  paces: [
    { id: 'relaxed', label: '여유롭게', per_day: 2 },
    { id: 'normal', label: '보통', per_day: 3 },
    { id: 'packed', label: '알차게', per_day: 4 },
  ],
  modes: [
    { id: 'car', label: '자동차' },
    { id: 'transit', label: '대중교통' },
    { id: 'walk', label: '도보' },
  ],
  limits: { max_days: 5, max_note_chars: 300, max_region_chars: 20, max_stops_per_day: 8 },
}

export const TRAVEL_OFF = { ...TRAVEL_CONFIG, enabled: false, js_key: null, problem: null }

function place(id, name, x, y, category = '여행 > 관광,명소') {
  return {
    id: String(id),
    name,
    category,
    address: `부산 어느구 ${name}길 ${id}`,
    phone: `051-000-${String(id).padStart(4, '0')}`,
    x,
    y,
    url: `https://place.map.kakao.com/${id}`,
  }
}

const stop = (base, kind, stay, arrive, leave) => ({ ...base, kind, stay_minutes: stay, arrive, leave })

function leg(from, to, minutes, extra = {}) {
  return {
    distance_m: minutes * 400,
    duration_s: minutes * 60 - 20,
    minutes,
    estimated: false,
    detail: '',
    fare: null,
    path: [
      [from.x, from.y],
      [(from.x + to.x) / 2, (from.y + to.y) / 2 + 0.001],
      [to.x, to.y],
    ],
    ...extra,
  }
}

export const BEACH = place(101, '바다전망대', 129.1604, 35.1587, '여행 > 관광,명소 > 전망대')
export const LUNCH = place(201, '바다식당', 129.162, 35.16, '음식점 > 한식')
export const ISLAND = place(102, '동백숲길', 129.1525, 35.1535, '여행 > 관광,명소 > 산책로')
export const VILLAGE = place(103, '언덕마을', 129.0106, 35.0975, '여행 > 관광,명소 > 테마거리')
export const MARKET = place(104, '옛날시장', 129.0283, 35.1018, '가정,생활 > 시장')
export const EXTRA_PARK = place(105, '강변공원', 129.118, 35.153, '여행 > 관광,명소 > 공원')
export const EXTRA_MUSEUM = place(106, '바다박물관', 129.08, 35.078, '문화,예술 > 박물관')

// 1박 2일 계획. 둘째 구간은 길찾기 대신 어림한 값입니다.
export function samplePlan(overrides = {}) {
  const day1 = [
    stop(BEACH, 'attraction', 90, '10:00', '11:30'),
    stop(LUNCH, 'meal', 60, '11:40', '12:40'),
    stop(ISLAND, 'attraction', 90, '12:55', '14:25'),
  ]
  const day2 = [stop(VILLAGE, 'attraction', 90, '10:00', '11:30'), stop(MARKET, 'attraction', 70, '11:45', '12:55')]
  return {
    region: { query: '부산', recognized: '부산광역시' },
    start_date: '2026-12-27',
    days_requested: 2,
    mode: 'car',
    pace: 'normal',
    themes: ['sights'],
    start_time: '10:00',
    days: [
      {
        day: 1,
        date: '2026-12-27',
        stops: day1,
        legs: [leg(BEACH, LUNCH, 10), leg(LUNCH, ISLAND, 15, { estimated: true })],
      },
      { day: 2, date: '2026-12-28', stops: day2, legs: [leg(VILLAGE, MARKET, 15)] },
    ],
    extras: [EXTRA_PARK, EXTRA_MUSEUM],
    selection: { by: 'model', reason: null },
    routes: { estimated: true, problem: 'no_route' },
    ...overrides,
  }
}

export const TRAVEL_SAFE = { type: 'safety', crisis: false, earlier: false, source: 'travel' }

export const TRAVEL_CRISIS = {
  type: 'safety',
  crisis: true,
  earlier: false,
  source: 'travel',
  categories: ['suicide'],
  headline: '지금 많이 힘드시죠. 혼자 견디지 않으셔도 됩니다.',
  body: '아래 전화는 지금 바로 연결됩니다.',
  hotlines: HOTLINES,
}

export const OVERVIEW = '바다를 따라 천천히 걷는 일정이에요. 둘째 날은 골목과 시장을 둘러봐요.'

// 계획 하나가 만들어질 때 서버가 차례로 보내는 이벤트
export function planEvents(plan = samplePlan(), overview = OVERVIEW) {
  const events = [
    TRAVEL_SAFE,
    { type: 'status', stage: 'searching' },
    { type: 'status', stage: 'choosing' },
    { type: 'status', stage: 'routing' },
    { type: 'plan', plan },
  ]
  if (overview) events.push({ type: 'status', stage: 'writing' }, { type: 'delta', text: overview })
  events.push({ type: 'done', overview, meta: { elapsed_ms: 2400, kakao_requests: 9, selection: plan.selection.by } })
  return events
}

export const planReply = (plan, overview) => () => streamResponse([ndjson(planEvents(plan, overview))])
export const eventsReply = (events) => () => streamResponse([ndjson(events)])

// 하루 코스를 다시 계산해 달라는 요청에 대한 가짜 답. 장소 수에 맞춰 만들어 줍니다.
export function dayReply({ estimated = false } = {}) {
  return (_path, init) => {
    const { stops } = JSON.parse(init.body)
    let clock = 10 * 60
    const text = (minutes) => `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
    const times = stops.map((item) => {
      const arrive = clock
      clock += item.stay_minutes + 20
      return { arrive: text(arrive), leave: text(arrive + item.stay_minutes) }
    })
    const legs = stops.slice(1).map((item, index) => ({
      distance_m: 2000,
      duration_s: 1150,
      minutes: 20,
      estimated,
      detail: '',
      fare: null,
      path: [
        [stops[index].x, stops[index].y],
        [item.x, item.y],
      ],
    }))
    return jsonResponse({ legs, times, routes: { estimated, problem: estimated ? 'quota' : null } })
  }
}

// 가짜 여행 서버. installFetch({ travel: travelServer({...}) }) 로 씁니다.
//   config : /api/travel/config 가 돌려줄 값(함수면 호출해서 씀)
//   plan   : /api/travel/plan 에 답할 함수 / day : /api/travel/day 에 답할 함수
export function travelServer({ config = TRAVEL_CONFIG, plan, day } = {}) {
  return (path, init) => {
    if (path === '/api/travel/config') {
      const value = typeof config === 'function' ? config() : config
      if (value === 'offline') throw new TypeError('Failed to fetch')
      return jsonResponse(value)
    }
    if (path === '/api/travel/plan' && plan) return plan(path, init)
    if (path === '/api/travel/day' && day) return day(path, init)
    throw new Error('이 테스트에서는 나가면 안 되는 여행 요청: ' + path)
  }
}
