// 카카오맵으로 가는 링크를 만드는 도구
//
// 링크 모양은 카카오 지도 Web API 가이드의 "지도 URL"을 따릅니다(2026-12-20 확인).
//   https://map.kakao.com/link/by/{car|traffic|walk}/이름,위도,경도/이름,위도,경도/...
//   - 경유지는 5곳까지(출발·도착 포함 7곳)
//   - 대중교통(traffic)은 경유지를 넣을 수 없어서 두 곳만 이을 수 있습니다.
// 링크는 사용자가 눌렀을 때만 열립니다. 누르면 그 장소들의 이름과 좌표가 카카오맵으로 전달됩니다.

const BY_MODE = { car: 'car', transit: 'traffic', walk: 'walk' }
export const MAX_LINK_STOPS = 7

const PLACE_URL = /^https:\/\/place\.map\.kakao\.com\/\d+$/

// 서버가 준 장소 주소가 우리가 기대한 모양일 때만 링크로 씁니다.
export function safePlaceUrl(url) {
  return typeof url === 'string' && PLACE_URL.test(url) ? url : null
}

// 좌표를 글로 적습니다. 소수 여섯째 자리(약 10cm)까지면 충분하고, 캘린더 파일 규칙(RFC 5545)도
// 여섯째 자리까지를 권합니다. 계산하다 생긴 긴 꼬리(35.100049999999996)도 여기서 없어집니다.
export function coordText(value) {
  return String(Number(Number(value).toFixed(6)))
}

function point(stop) {
  // 이름 속의 쉼표와 빗금은 링크의 구분 기호와 겹치므로 띄어쓰기로 바꿉니다.
  const name = String(stop.name).replace(/[,/\s]+/g, ' ').trim() || '장소'
  return `${encodeURIComponent(name)},${coordText(stop.y)},${coordText(stop.x)}`
}

// 장소들을 차례로 잇는 길찾기 링크. 만들 수 없으면 null 을 돌려줍니다.
export function directionsUrl(mode, stops) {
  const by = BY_MODE[mode]
  if (!by || stops.length < 2) return null
  if (stops.length > (mode === 'transit' ? 2 : MAX_LINK_STOPS)) return null
  return `https://map.kakao.com/link/by/${by}/${stops.map(point).join('/')}`
}
