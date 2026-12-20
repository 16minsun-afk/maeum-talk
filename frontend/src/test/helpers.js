// 테스트에서 함께 쓰는 도구: 가짜 서버(fetch) 만들기
import { vi } from 'vitest'

const encoder = new TextEncoder()

// 이벤트 목록을 서버가 보내는 것과 같은 NDJSON 글로 바꿉니다.
export function ndjson(events) {
  return events.map((event) => JSON.stringify(event) + '\n').join('')
}

// 글 조각들을 차례로 흘려보내는 가짜 응답을 만듭니다.
export function streamResponse(chunks, { status = 200 } = {}) {
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(typeof chunk === 'string' ? encoder.encode(chunk) : chunk)
      }
      controller.close()
    },
  })
  return new Response(body, { status, headers: { 'Content-Type': 'application/x-ndjson' } })
}

// 테스트가 원할 때 조각을 하나씩 내보낼 수 있는 가짜 응답("답변이 오는 중"을 흉내 냅니다)
export function controlledStream() {
  let controller
  const body = new ReadableStream({
    start(c) {
      controller = c
    },
  })
  return {
    response: new Response(body, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } }),
    push: (events) => controller.enqueue(encoder.encode(ndjson(events))),
    close: () => controller.close(),
    fail: () => controller.error(new TypeError('network error')),
  }
}

export function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

export const READY_HEALTH = {
  status: 'ready',
  detail: null,
  version: '0.1.0',
  site_name: '마음톡',
  model: { engine: 'fake', model: '연습용 가짜 모델', device: 'none', device_label: '모델 없음' },
  gpu: null,
  limits: { max_message_chars: 4000, max_history_messages: 40, max_image_bytes: 10 * 1024 * 1024 },
}

export const HOTLINES = [
  {
    id: 'suicide-109',
    name: '자살예방상담전화',
    phone: '109',
    tel: '109',
    hours: '24시간',
    description: '자살 생각이 들거나 주변 사람이 걱정될 때',
    source_name: '보건복지부',
    source_url: 'https://www.mohw.go.kr/',
  },
  {
    id: 'emergency-119',
    name: '응급 상황',
    phone: '119 · 112',
    tel: '119',
    hours: '24시간',
    description: '지금 위험하거나 다쳤을 때',
    source_name: '소방청',
    source_url: 'https://www.119.go.kr/',
  },
]

export const CRISIS_EVENT = {
  type: 'safety',
  crisis: true,
  earlier: false,
  source: 'text',
  categories: ['suicide'],
  headline: '지금 많이 힘드시죠. 혼자 견디지 않으셔도 됩니다.',
  body: '아래 전화는 지금 바로 연결됩니다.',
  hotlines: HOTLINES,
}

export const SAFE_EVENT = { type: 'safety', crisis: false, earlier: false, source: 'text' }

export function doneEvent(reply, meta = {}) {
  return {
    type: 'done',
    reply,
    meta: {
      engine: 'fake',
      model: '연습용 가짜 모델',
      device: 'gpu',
      device_label: 'NVIDIA GeForce RTX 5070 Ti Laptop GPU',
      elapsed_ms: 1500,
      first_token_ms: 80,
      output_tokens: 60,
      tokens_per_sec: 55.4,
      finish_reason: 'stop',
      guard: { triggered: false, violations: [] },
      history_used: 0,
      history_dropped: 0,
      image: null,
      ...meta,
    },
  }
}

// 가짜 서버를 설치합니다.
//   chat: 채팅 요청(/api/chat, /api/chat/image)에 응답할 함수 (url, init) => Response | Promise<Response>
//   health: /api/health 가 돌려줄 값(함수면 호출해서 씀). 'offline' 이면 연결 실패를 흉내 냅니다.
// 돌려주는 mock.calls 로 화면이 무엇을 보냈는지 확인할 수 있습니다.
//   travel: 여행 요청(/api/travel/...)에 응답할 함수. 없으면 여행 요청이 나갔을 때 테스트가 실패합니다.
export function installFetch({ chat, health = READY_HEALTH, travel } = {}) {
  const mock = vi.fn(async (url, init = {}) => {
    const path = String(url)
    if (path.startsWith('/api/travel')) {
      if (!travel) throw new Error('이 테스트에서는 여행 요청이 나가면 안 됩니다: ' + path)
      return travel(path, init)
    }
    if (path.startsWith('/api/health')) {
      const value = typeof health === 'function' ? health() : health
      if (value === 'offline') throw new TypeError('Failed to fetch')
      return jsonResponse(value)
    }
    if (path.startsWith('/api/chat')) {
      if (!chat) throw new Error('이 테스트에서는 채팅 요청이 나가면 안 됩니다: ' + path)
      return chat(path, init)
    }
    throw new Error('예상하지 못한 요청: ' + path)
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

// 화면이 보낸 채팅 요청만 골라냅니다.
export function chatCalls(mock) {
  return mock.mock.calls.filter(([url]) => String(url).startsWith('/api/chat'))
}

// 화면이 보낸 여행 요청만 골라냅니다(path: '/api/travel/plan' 등).
export function travelCalls(mock, path = '/api/travel') {
  return mock.mock.calls.filter(([url]) => String(url).startsWith(path))
}

export function pngFile(name = 'drawing.png', size = 1200) {
  return new File([new Uint8Array(size)], name, { type: 'image/png' })
}
