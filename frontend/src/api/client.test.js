import { describe, expect, it } from 'vitest'

import { chatCalls, doneEvent, installFetch, jsonResponse, ndjson, pngFile, SAFE_EVENT, streamResponse } from '../test/helpers.js'
import { ApiError, streamChat } from './client.js'

const OK_STREAM = () => streamResponse([ndjson([SAFE_EVENT, { type: 'delta', text: '네, ' }, doneEvent('네, 듣고 있어요.')])])

describe('streamChat', () => {
  it('글만 보낼 때는 /api/chat 에 JSON으로 보낸다', async () => {
    const fetchMock = installFetch({ chat: OK_STREAM })
    const events = []
    await streamChat({
      message: '안녕하세요',
      history: [{ role: 'user', content: '이전 말' }],
      onEvent: (event) => events.push(event.type),
    })

    const [[url, init]] = chatCalls(fetchMock)
    expect(url).toBe('/api/chat')
    expect(init.method).toBe('POST')
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(JSON.parse(init.body)).toEqual({ message: '안녕하세요', history: [{ role: 'user', content: '이전 말' }] })
    expect(events).toEqual(['safety', 'delta', 'done'])
  })

  it('이미지가 있으면 /api/chat/image 에 파일을 담아 보낸다', async () => {
    const fetchMock = installFetch({ chat: OK_STREAM })
    const file = pngFile('그림.png')
    await streamChat({ message: '이 그림 좀 봐 주세요', history: [], image: file, onEvent: () => {} })

    const [[url, init]] = chatCalls(fetchMock)
    expect(url).toBe('/api/chat/image')
    expect(init.body).toBeInstanceOf(FormData)
    expect(init.body.get('message')).toBe('이 그림 좀 봐 주세요')
    expect(init.body.get('history')).toBe('[]')
    expect(init.body.get('image').name).toBe('그림.png')
    // Content-Type 은 브라우저가 경계값(boundary)과 함께 붙여야 하므로 직접 정하지 않습니다.
    expect(init.headers).toBeUndefined()
  })

  it('요청은 항상 같은 주소의 /api 로만 나간다(다른 서버로 보내지 않는다)', async () => {
    const fetchMock = installFetch({ chat: OK_STREAM })
    await streamChat({ message: '안녕', history: [], onEvent: () => {} })
    await streamChat({ message: '', history: [], image: pngFile(), onEvent: () => {} })
    for (const [url] of fetchMock.mock.calls) {
      expect(String(url)).toMatch(/^\/api\//)
    }
  })

  it('서버가 우리말로 이유를 알려 주면 그 문구를 그대로 쓴다', async () => {
    installFetch({ chat: () => jsonResponse({ detail: '메시지를 입력해 주세요.' }, 422) })
    const error = await streamChat({ message: ' ', history: [], onEvent: () => {} }).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(422)
    expect(error.message).toBe('메시지를 입력해 주세요.')
  })

  it('서버가 영어나 알 수 없는 형식으로 답하면 준비한 우리말 문구를 쓴다', async () => {
    installFetch({ chat: () => jsonResponse({ detail: 'Request body too large' }, 413) })
    const tooLarge = await streamChat({ message: 'a', history: [], onEvent: () => {} }).catch((e) => e)
    expect(tooLarge.message).toContain('너무 커요')

    installFetch({ chat: () => new Response('<html>Bad Gateway</html>', { status: 502 }) })
    const gateway = await streamChat({ message: 'a', history: [], onEvent: () => {} }).catch((e) => e)
    expect(gateway.status).toBe(502)
    expect(gateway.message).toContain('백엔드 서버')
  })
})
