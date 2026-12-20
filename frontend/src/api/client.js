// 백엔드(FastAPI)와 이야기하는 부분
//
// 모든 요청은 같은 주소의 `/api/...` 로만 보냅니다. 다른 서버로는 아무것도 보내지 않습니다.
// (여행 계획에서 카카오에 묻는 일은 브라우저가 아니라 백엔드가 합니다.)

import { readNdjsonStream } from './ndjson.js'

// 서버가 "요청이 잘못됐다"고 답했을 때 던지는 오류. message 는 화면에 그대로 보여 줍니다.
export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const STATUS_MESSAGES = {
  400: '요청을 처리할 수 없어요. 다시 시도해 주세요.',
  403: '이 주소에서는 보낼 수 없어요. 주소창의 주소가 localhost 로 시작하는지 확인해 주세요.',
  413: '파일이 너무 커요. 더 작은 이미지로 다시 시도해 주세요.',
  415: '이미지 파일을 열 수 없어요. JPG, PNG, WEBP, GIF, BMP 파일을 올려 주세요.',
  422: '보낸 내용을 확인해 주세요.',
  500: '서버에 문제가 생겼어요. 잠시 뒤에 다시 시도해 주세요.',
  502: '백엔드 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요.',
  503: '서버가 아직 준비되지 않았어요. 잠시 뒤에 다시 시도해 주세요.',
  504: '백엔드 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요.',
}

async function errorFrom(response) {
  let detail = null
  try {
    const body = await response.json()
    if (typeof body?.detail === 'string') detail = body.detail
  } catch {
    // JSON이 아닌 오류 응답(예: 프록시가 만든 오류)은 아래 기본 문구를 씁니다.
  }
  // 서버가 우리말로 이유를 알려 준 경우(한글 포함)에만 그대로 쓰고, 아니면 준비한 문구를 씁니다.
  const hasKorean = detail && /[가-힣]/.test(detail)
  const message = hasKorean ? detail : (STATUS_MESSAGES[response.status] ?? STATUS_MESSAGES[500])
  return new ApiError(response.status, message)
}

async function getJson(path, signal) {
  const response = await fetch(path, { signal, cache: 'no-store' })
  if (!response.ok) throw await errorFrom(response)
  return response.json()
}

export function getHealth(signal) {
  return getJson('/api/health', signal)
}

export function getResources(signal) {
  return getJson('/api/resources', signal)
}

// 상담 메시지를 보내고, 서버가 흘려보내는 이벤트를 하나씩 onEvent 로 넘깁니다.
//   message : 사용자가 쓴 글
//   history : 지난 대화 [{ role: 'user' | 'assistant', content: '...' }]
//   image   : 함께 보낼 이미지 파일(File). 없으면 글만 보냅니다.
//   signal  : '멈춤'을 눌렀을 때 요청을 끊기 위한 신호(AbortController)
export async function streamChat({ message, history, image, signal, onEvent }) {
  let request
  if (image) {
    // 파일은 multipart/form-data 로 보냅니다. Content-Type 은 브라우저가 알아서 붙입니다.
    const form = new FormData()
    form.append('message', message)
    form.append('history', JSON.stringify(history))
    form.append('image', image, image.name || 'image')
    request = fetch('/api/chat/image', { method: 'POST', body: form, signal })
  } else {
    request = fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, history }),
      signal,
    })
  }

  const response = await request
  if (!response.ok) throw await errorFrom(response)
  if (!response.body) throw new ApiError(500, STATUS_MESSAGES[500])
  await readNdjsonStream(response.body, onEvent)
}

function postJson(path, body, signal) {
  // 사용자가 적은 글은 주소가 아니라 본문에 담아 보냅니다(주소는 서버 접속 기록에 남기 때문입니다).
  return fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
}

// ── 여행 계획 ────────────────────────────────────────────

// 여행 기능이 켜져 있는지와 화면에 보여 줄 선택지(관심사·속도·이동 수단)를 받아 옵니다.
export function getTravelConfig(signal) {
  return getJson('/api/travel/config', signal)
}

// 여행 계획을 부탁하고, 서버가 흘려보내는 이벤트를 하나씩 onEvent 로 넘깁니다.
//   request : { region, start_date, days, themes, pace, mode, note, start_time }
export async function streamTravelPlan({ request, signal, onEvent }) {
  const response = await postJson('/api/travel/plan', request, signal)
  if (!response.ok) throw await errorFrom(response)
  if (!response.body) throw new ApiError(500, STATUS_MESSAGES[500])
  await readNdjsonStream(response.body, onEvent)
}

// 하루 코스를 고친 뒤 길과 시간표를 다시 계산해 달라고 합니다.
// 보내는 것은 좌표와 머무는 시간뿐입니다(장소 이름은 보내지 않습니다).
export async function recomputeTravelDay({ mode, startTime, stops, signal }) {
  const body = {
    mode,
    start_time: startTime,
    stops: stops.map((stop) => ({ x: stop.x, y: stop.y, stay_minutes: stop.stay_minutes })),
  }
  const response = await postJson('/api/travel/day', body, signal)
  if (!response.ok) throw await errorFrom(response)
  return response.json()
}
