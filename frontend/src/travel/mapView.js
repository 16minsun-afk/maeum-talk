// 지도 칸(MapFrame)과 주고받는 자료의 모양

// 날짜마다 다른 색으로 그립니다(흰 글자가 잘 보이는 짙은 색).
export const DAY_COLORS = ['#2f6f61', '#c2571a', '#3b5bbf', '#8a3ea8', '#b0333f', '#6b6b1f', '#1f7a8c']
export const dayColor = (index) => DAY_COLORS[index % DAY_COLORS.length]

export const MAP_FRAME_PATH = '/travel-map.html'
export const MAP_MESSAGE_PREFIX = 'maeum-map:'

// 같은 컴퓨터를 가리키는 두 이름. 화면과 지도 칸이 서로 다른 이름을 씁니다.
const TWIN_HOSTS = new Map([
  ['localhost', '127.0.0.1'],
  ['127.0.0.1', 'localhost'],
])

// 지도 칸을 여는 주소의 앞부분(출처)을 돌려줍니다. 이 화면과는 반드시 다른 주소입니다.
//   화면이 http://localhost:8000 이면  → http://127.0.0.1:8000
//   화면이 http://127.0.0.1:8000 이면 → http://localhost:8000
// 브라우저는 주소가 다른 문서끼리 서로의 내용을 읽지 못하게 막습니다. 그래서 지도 칸에서 도는
// 카카오 지도 스크립트는 이 화면(상담 대화 등)을 들여다볼 수 없습니다.
// 다른 이름으로 열었으면 지도 칸을 떼어 놓을 주소가 없으므로 null 을 돌려주고, 지도를 보여 주지 않습니다.
export function mapFrameOrigin(location = window.location) {
  const twin = TWIN_HOSTS.get(location.hostname)
  if (!twin || (location.protocol !== 'http:' && location.protocol !== 'https:')) return null
  return `${location.protocol}//${twin}${location.port ? `:${location.port}` : ''}`
}

// 계획에서 지도에 그릴 것만 추립니다. active: 지금 보고 있는 날(0부터)
// 지도 칸으로 넘어가는 것은 장소 이름·종류·좌표와 길의 좌표뿐입니다(날짜·시각·메모는 넘기지 않습니다).
export function mapViewOf(plan, active) {
  return {
    active,
    days: plan.days.map((day, index) => ({
      color: dayColor(index),
      stops: day.stops.map((stop) => ({ name: stop.name, kind: stop.kind, x: stop.x, y: stop.y })),
      legs: day.legs.map((leg) => ({ estimated: leg.estimated, path: leg.path })),
    })),
    extras: plan.extras.map((place) => ({ name: place.name, x: place.x, y: place.y })),
  }
}
