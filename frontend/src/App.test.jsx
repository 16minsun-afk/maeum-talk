import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import App from './App.jsx'
import resources from './data/resources.json'
import {
  chatCalls,
  controlledStream,
  CRISIS_EVENT,
  doneEvent,
  installFetch,
  jsonResponse,
  ndjson,
  pngFile,
  READY_HEALTH,
  SAFE_EVENT,
  streamResponse,
} from './test/helpers.js'

const REPLY = '많이 힘드셨겠어요. 조금 더 들려주실 수 있을까요?'

// 서버가 보내는 이벤트 목록으로 가짜 답변을 만듭니다.
const reply = (events) => () => streamResponse([ndjson(events)])
const normalReply = (text = REPLY) => reply([SAFE_EVENT, { type: 'status', stage: 'thinking' }, { type: 'delta', text }, doneEvent(text)])

async function send(user, text) {
  await user.type(screen.getByLabelText('메시지 입력'), text)
  await user.click(screen.getByRole('button', { name: '보내기' }))
}

const bodyOf = (call) => JSON.parse(call[1].body)

describe('항상 보이는 안내', () => {
  it('전문 상담·진료를 대신하지 않는다는 안내와 109가 처음부터 보인다', () => {
    installFetch()
    render(<App />)
    const note = screen.getByRole('note', { name: '이용 전 안내' })
    expect(note).toHaveTextContent('전문 상담이나 진료를 대신하지 않습니다')
    expect(within(note).getByRole('link', { name: /109/ })).toHaveAttribute('href', 'tel:109')
    expect(within(note).getByRole('link', { name: /119/ })).toHaveAttribute('href', 'tel:119')
  })

  it('대화를 주고받은 뒤에도 그대로 보인다', async () => {
    installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '요즘 잠을 못 자요')
    await screen.findByText(REPLY)
    expect(screen.getByRole('note', { name: '이용 전 안내' })).toHaveTextContent('전문 상담이나 진료를 대신하지 않습니다')
  })

  it('서버가 꺼져 있어도 보인다', async () => {
    installFetch({ health: 'offline' })
    render(<App />)
    await screen.findByText(/백엔드 서버에 연결할 수 없어요/)
    expect(screen.getByRole('note', { name: '이용 전 안내' })).toHaveTextContent('전문 상담이나 진료를 대신하지 않습니다')
  })

  it('개인정보 안내가 화면 아래에 보인다', () => {
    installFetch()
    render(<App />)
    expect(screen.getByText('대화와 이미지는 이 컴퓨터 안에서만 처리되고 저장되지 않습니다.')).toBeInTheDocument()
  })
})

describe('글로 대화하기', () => {
  it('보낸 글과 답변이 화면에 나오고, 서버에는 글과 지난 대화가 전달된다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)

    await send(user, '요즘 잠을 못 자요')

    expect(await screen.findByText(REPLY)).toBeInTheDocument()
    expect(screen.getByText('요즘 잠을 못 자요')).toBeInTheDocument()
    expect(screen.getByLabelText('메시지 입력')).toHaveValue('')
    expect(screen.getByText(/GPU · 1\.5초 · 초당 55토큰/)).toBeInTheDocument()

    const [call] = chatCalls(fetchMock)
    expect(call[0]).toBe('/api/chat')
    expect(bodyOf(call)).toEqual({ message: '요즘 잠을 못 자요', history: [] })
  })

  it('두 번째 메시지에는 앞선 대화가 함께 전달된다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)

    await send(user, '첫 번째 이야기')
    await screen.findByText(REPLY)
    await send(user, '두 번째 이야기')
    await waitFor(() => expect(screen.getAllByText(REPLY)).toHaveLength(2))

    expect(bodyOf(chatCalls(fetchMock)[1])).toEqual({
      message: '두 번째 이야기',
      history: [
        { role: 'user', content: '첫 번째 이야기' },
        { role: 'assistant', content: REPLY },
      ],
    })
  })

  it('답변이 조금씩 도착하는 대로 화면에 이어 붙인다', async () => {
    const stream = controlledStream()
    installFetch({ chat: () => stream.response })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕하세요')

    expect(await screen.findByText(/답변을 쓰는 중이에요/)).toBeInTheDocument()
    await act(async () => stream.push([SAFE_EVENT, { type: 'delta', text: '많이 ' }]))
    expect(await screen.findByText('많이')).toBeInTheDocument()
    await act(async () => stream.push([{ type: 'delta', text: '힘드셨겠어요.' }]))
    expect(await screen.findByText('많이 힘드셨겠어요.')).toBeInTheDocument()
    await act(async () => {
      stream.push([doneEvent('많이 힘드셨겠어요.')])
      stream.close()
    })
    expect(await screen.findByRole('button', { name: '보내기' })).toBeInTheDocument()
  })

  it('Enter로 보내고, Shift+Enter와 한글 조합 중의 Enter로는 보내지 않는다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    render(<App />)
    const input = screen.getByLabelText('메시지 입력')

    fireEvent.change(input, { target: { value: '안녕하세요' } })
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: true })
    fireEvent.keyDown(input, { key: 'Enter', isComposing: true })
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 229 })
    expect(chatCalls(fetchMock)).toHaveLength(0)

    fireEvent.keyDown(input, { key: 'Enter' })
    await screen.findByText(REPLY)
    expect(chatCalls(fetchMock)).toHaveLength(1)
  })

  it('빈 글은 보낼 수 없고, 너무 긴 글은 안내를 보여 주며 막는다', async () => {
    const fetchMock = installFetch({
      health: { ...READY_HEALTH, limits: { ...READY_HEALTH.limits, max_message_chars: 10 } },
    })
    const user = userEvent.setup()
    render(<App />)
    const button = screen.getByRole('button', { name: '보내기' })
    expect(button).toBeDisabled()

    await user.type(screen.getByLabelText('메시지 입력'), '   ')
    expect(button).toBeDisabled()

    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('준비됨'))
    await user.type(screen.getByLabelText('메시지 입력'), '열 글자를 넘는 긴 글입니다')
    expect(await screen.findByText(/글이 너무 길어요/)).toBeInTheDocument()
    expect(button).toBeDisabled()
    expect(chatCalls(fetchMock)).toHaveLength(0)
  })

  it('처음 화면의 예시 문장을 누르면 그 문장이 보내진다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: '요즘 잠을 잘 못 자고 자꾸 불안해요.' }))
    await screen.findByText(REPLY)
    expect(bodyOf(chatCalls(fetchMock)[0]).message).toBe('요즘 잠을 잘 못 자고 자꾸 불안해요.')
  })

  it("'새 대화'를 누르면 대화가 지워지고 다음 요청에 지난 대화가 실리지 않는다", async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '지울 이야기')
    await screen.findByText(REPLY)

    await user.click(screen.getByRole('button', { name: '새 대화' }))
    expect(screen.queryByText('지울 이야기')).not.toBeInTheDocument()
    expect(screen.queryByText(REPLY)).not.toBeInTheDocument()

    await send(user, '새 이야기')
    await screen.findByText(REPLY)
    expect(bodyOf(chatCalls(fetchMock)[1])).toEqual({ message: '새 이야기', history: [] })
  })

  it('답변이 길어서 끊겼으면 그 사실을 알려 준다', async () => {
    installFetch({ chat: reply([SAFE_EVENT, doneEvent('길게 이어지던 답변', { finish_reason: 'length' })]) })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕')
    expect(await screen.findByText(/답변이 길어져 여기서 끊겼어요/)).toBeInTheDocument()
  })
})

describe('위기 신호가 보일 때', () => {
  const crisisReply = reply([CRISIS_EVENT, { type: 'delta', text: REPLY }, doneEvent(REPLY)])

  it('상담 전화 안내가 AI 답변보다 앞에 놓인다', async () => {
    installFetch({ chat: crisisReply })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '다 끝내고 싶어요')

    const answer = await screen.findByText(REPLY)
    const card = screen.getByRole('alert', { name: '상담 전화 안내' })
    expect(card).toHaveTextContent(CRISIS_EVENT.headline)
    // 문서 순서에서 카드가 답변보다 앞에 있는지 확인합니다.
    expect(card.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const call109 = within(card).getByRole('link', { name: /자살예방상담전화 109/ })
    expect(call109).toHaveAttribute('href', 'tel:109')
    expect(within(card).getByRole('link', { name: /119/ })).toHaveAttribute('href', 'tel:119')
  })

  it('모델이 답을 쓰기 전에 이미 안내가 화면에 떠 있다', async () => {
    const stream = controlledStream()
    installFetch({ chat: () => stream.response })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '다 끝내고 싶어요')

    await act(async () => stream.push([CRISIS_EVENT, { type: 'status', stage: 'thinking' }]))
    expect(await screen.findByRole('alert', { name: '상담 전화 안내' })).toBeInTheDocument()
    expect(screen.getByText(/답변을 쓰는 중이에요/)).toBeInTheDocument()
    expect(screen.queryByText(REPLY)).not.toBeInTheDocument()

    await act(async () => {
      stream.push([{ type: 'delta', text: REPLY }, doneEvent(REPLY)])
      stream.close()
    })
    expect(await screen.findByText(REPLY)).toBeInTheDocument()
  })

  it('모델이 실패해도 상담 전화 안내는 남아 있다', async () => {
    installFetch({
      chat: reply([CRISIS_EVENT, { type: 'error', code: 'model_loading', message: '모델을 아직 불러오는 중이에요.' }]),
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '다 끝내고 싶어요')

    expect(await screen.findByText('모델을 아직 불러오는 중이에요.')).toBeInTheDocument()
    expect(screen.getByRole('alert', { name: '상담 전화 안내' })).toBeInTheDocument()
  })

  it('글과 이미지 양쪽에서 신호가 잡혀도 안내 카드는 하나만 보인다', async () => {
    installFetch({
      chat: reply([CRISIS_EVENT, { ...CRISIS_EVENT, source: 'image' }, { type: 'delta', text: REPLY }, doneEvent(REPLY)]),
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '다 끝내고 싶어요')
    await screen.findByText(REPLY)
    expect(screen.getAllByRole('alert', { name: '상담 전화 안내' })).toHaveLength(1)
  })

  it('이미지에서만 신호가 잡힌 경우에도 답변보다 먼저 안내한다', async () => {
    installFetch({
      chat: reply([
        SAFE_EVENT,
        { type: 'status', stage: 'looking' },
        { ...CRISIS_EVENT, source: 'image' },
        { type: 'delta', text: REPLY },
        doneEvent(REPLY),
      ]),
    })
    const user = userEvent.setup()
    render(<App />)
    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile())
    await user.click(screen.getByRole('button', { name: '보내기' }))

    const answer = await screen.findByText(REPLY)
    const card = screen.getByRole('alert', { name: '상담 전화 안내' })
    expect(card.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('위기 신호가 없으면 안내 카드를 띄우지 않는다', async () => {
    installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '배고파 죽겠어요')
    await screen.findByText(REPLY)
    expect(screen.queryByRole('alert', { name: '상담 전화 안내' })).not.toBeInTheDocument()
  })
})

describe('이미지로 대화하기', () => {
  it('이미지를 붙이면 미리 보기가 뜨고, 글 없이도 보낼 수 있다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)

    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile('오늘의그림.png'))
    expect(screen.getByAltText('붙인 이미지 미리 보기: 오늘의그림.png')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '보내기' }))
    await screen.findByText(REPLY)

    const [call] = chatCalls(fetchMock)
    expect(call[0]).toBe('/api/chat/image')
    expect(call[1].body.get('image').name).toBe('오늘의그림.png')
    expect(call[1].body.get('message')).toBe('')
    // 보낸 뒤에는 미리 보기가 사라지고, 대화 안에 보낸 이미지가 보입니다.
    expect(screen.queryByAltText('붙인 이미지 미리 보기: 오늘의그림.png')).not.toBeInTheDocument()
    expect(screen.getByAltText('보낸 이미지: 오늘의그림.png')).toBeInTheDocument()
  })

  it('이미지를 살펴보는 동안 그 사실을 알려 준다', async () => {
    const stream = controlledStream()
    installFetch({ chat: () => stream.response })
    const user = userEvent.setup()
    render(<App />)
    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile())
    await user.click(screen.getByRole('button', { name: '보내기' }))

    await act(async () => stream.push([SAFE_EVENT, { type: 'status', stage: 'looking' }]))
    expect(await screen.findByText(/이미지를 살펴보는 중이에요/)).toBeInTheDocument()
    await act(async () => {
      stream.push([doneEvent(REPLY)])
      stream.close()
    })
    await screen.findByText(REPLY)
  })

  it('이미지만 보낸 뒤의 다음 요청에는 그 차례가 글로 바뀌어 전달된다(이미지를 다시 보내지 않는다)', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile())
    await user.click(screen.getByRole('button', { name: '보내기' }))
    await screen.findByText(REPLY)

    await send(user, '이어서 이야기할게요')
    await waitFor(() => expect(chatCalls(fetchMock)).toHaveLength(2))
    const second = chatCalls(fetchMock)[1]
    expect(second[0]).toBe('/api/chat')
    expect(bodyOf(second).history).toEqual([
      { role: 'user', content: '(이미지를 보냈습니다)' },
      { role: 'assistant', content: REPLY },
    ])
  })

  it('너무 큰 이미지는 보내기 전에 막는다', async () => {
    const fetchMock = installFetch({
      health: { ...READY_HEALTH, limits: { ...READY_HEALTH.limits, max_image_bytes: 1000 } },
    })
    const user = userEvent.setup()
    render(<App />)
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('준비됨'))

    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile('big.png', 5000))
    expect(await screen.findByText(/이미지가 너무 커요/)).toBeInTheDocument()
    expect(screen.queryByAltText(/붙인 이미지 미리 보기/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '보내기' })).toBeDisabled()
    expect(chatCalls(fetchMock)).toHaveLength(0)
  })

  it('이미지가 아닌 파일은 받지 않는다', async () => {
    installFetch()
    render(<App />)
    const notImage = new File(['hello'], 'memo.txt', { type: 'text/plain' })
    fireEvent.change(screen.getByLabelText('이미지 파일 고르기'), { target: { files: [notImage] } })
    expect(await screen.findByText(/이미지만 올릴 수 있어요/)).toBeInTheDocument()
    expect(screen.queryByAltText(/붙인 이미지 미리 보기/)).not.toBeInTheDocument()
  })

  it("'이미지 빼기'를 누르면 붙인 이미지가 사라진다", async () => {
    installFetch()
    const user = userEvent.setup()
    render(<App />)
    await user.upload(screen.getByLabelText('이미지 파일 고르기'), pngFile('a.png'))
    await user.click(screen.getByRole('button', { name: '이미지 빼기' }))
    expect(screen.queryByAltText(/붙인 이미지 미리 보기/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '보내기' })).toBeDisabled()
  })

  it('캡처한 화면을 붙여넣기(Ctrl+V)로 붙일 수 있다', async () => {
    installFetch()
    render(<App />)
    const file = pngFile('capture.png')
    fireEvent.paste(screen.getByLabelText('메시지 입력'), { clipboardData: { files: [file] } })
    expect(await screen.findByAltText('붙인 이미지 미리 보기: capture.png')).toBeInTheDocument()
  })
})

describe('문제가 생겼을 때', () => {
  it("서버가 오류를 알리면 그 문구와 '다시 시도'를 보여 주고, 다시 시도하면 같은 글을 다시 보낸다", async () => {
    let attempt = 0
    const fetchMock = installFetch({
      chat: () => {
        attempt += 1
        return attempt === 1
          ? streamResponse([ndjson([SAFE_EVENT, { type: 'error', code: 'busy', message: '지금은 답변하기 어려워요.' }])])
          : streamResponse([ndjson([SAFE_EVENT, doneEvent(REPLY)])])
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '들어 주세요')

    expect(await screen.findByText('지금은 답변하기 어려워요.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '다시 시도' }))

    expect(await screen.findByText(REPLY)).toBeInTheDocument()
    expect(screen.queryByText('지금은 답변하기 어려워요.')).not.toBeInTheDocument()
    expect(screen.getAllByText('들어 주세요')).toHaveLength(1)
    const calls = chatCalls(fetchMock)
    expect(calls).toHaveLength(2)
    expect(bodyOf(calls[1])).toEqual({ message: '들어 주세요', history: [] })
  })

  it('서버에 연결할 수 없으면 알기 쉬운 안내를 보여 준다', async () => {
    installFetch({
      chat: () => {
        throw new TypeError('Failed to fetch')
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕')
    expect(await screen.findByText(/서버에 연결할 수 없어요/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '다시 시도' })).toBeInTheDocument()
  })

  it('답변이 끝나기 전에 연결이 끊기면 알려 준다', async () => {
    installFetch({ chat: reply([SAFE_EVENT, { type: 'delta', text: '많이 ' }]) })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕')
    expect(await screen.findByText(/답변이 중간에 끊겼어요/)).toBeInTheDocument()
  })

  it('서버가 요청을 거절하면(422) 서버가 알려 준 이유를 보여 준다', async () => {
    installFetch({ chat: () => jsonResponse({ detail: "대화가 너무 길어졌어요. '새 대화'를 눌러 주세요." }, 422) })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕')
    expect(await screen.findByText("대화가 너무 길어졌어요. '새 대화'를 눌러 주세요.")).toBeInTheDocument()
  })

  it('실패한 답변은 다음 요청의 지난 대화에 넣지 않는다', async () => {
    let attempt = 0
    const fetchMock = installFetch({
      chat: () => {
        attempt += 1
        return attempt === 1
          ? streamResponse([ndjson([SAFE_EVENT, { type: 'error', code: 'engine', message: '답변을 만들지 못했어요.' }])])
          : streamResponse([ndjson([SAFE_EVENT, doneEvent(REPLY)])])
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '첫 글')
    await screen.findByText('답변을 만들지 못했어요.')
    await send(user, '둘째 글')
    await screen.findByText(REPLY)
    expect(bodyOf(chatCalls(fetchMock)[1])).toEqual({
      message: '둘째 글',
      history: [{ role: 'user', content: '첫 글' }],
    })
  })

  it("'멈춤'을 누르면 요청을 끊고, 그때까지 받은 글은 남긴다", async () => {
    const stream = controlledStream()
    let signal
    installFetch({
      chat: (_url, init) => {
        signal = init.signal
        // 실제 브라우저처럼, 요청이 끊기면 읽고 있던 응답도 오류로 끝나게 합니다.
        signal.addEventListener('abort', () => stream.fail())
        return stream.response
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '긴 이야기')
    await act(async () => stream.push([SAFE_EVENT, { type: 'delta', text: '천천히 들어 볼게요.' }]))
    await screen.findByText('천천히 들어 볼게요.')

    await user.click(screen.getByRole('button', { name: '멈춤' }))

    expect(signal.aborted).toBe(true)
    expect(await screen.findByText('답변을 멈췄어요.')).toBeInTheDocument()
    expect(screen.getByText('천천히 들어 볼게요.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '보내기' })).toBeInTheDocument()
  })
})

describe('안전과 개인정보', () => {
  it('답변에 HTML이 섞여 있어도 글자 그대로 보여 주고 실행하지 않는다', async () => {
    const nasty = '<img src=x onerror="alert(1)"> <b>굵게</b> <script>alert(2)</script>'
    installFetch({ chat: reply([SAFE_EVENT, doneEvent(nasty)]) })
    const user = userEvent.setup()
    const { container } = render(<App />)
    await send(user, '안녕')

    expect(await screen.findByText(nasty)).toBeInTheDocument()
    expect(container.querySelector('.bubble--assistant img')).toBeNull()
    expect(container.querySelector('.bubble--assistant b')).toBeNull()
    expect(container.querySelector('.bubble--assistant script')).toBeNull()
  })

  it('대화를 브라우저 저장소나 쿠키에 남기지 않는다', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '아무에게도 말 못 한 이야기')
    await screen.findByText(REPLY)

    expect(setItem).not.toHaveBeenCalled()
    expect(window.localStorage).toHaveLength(0)
    expect(window.sessionStorage).toHaveLength(0)
    expect(document.cookie).toBe('')
  })

  it('요청은 모두 같은 주소의 /api 로만 나간다', async () => {
    const fetchMock = installFetch({ chat: normalReply() })
    const user = userEvent.setup()
    render(<App />)
    await send(user, '안녕')
    await screen.findByText(REPLY)
    for (const [url] of fetchMock.mock.calls) {
      expect(String(url)).toMatch(/^\/api\/(health|chat)/)
    }
  })
})

describe('서버 상태 표시', () => {
  it('GPU로 준비되면 그렇게 표시한다', async () => {
    installFetch({
      health: {
        ...READY_HEALTH,
        model: { engine: 'llama_cpp', model: 'gemma-4-12b-it-qat-q4_0.gguf', device: 'gpu', device_label: 'NVIDIA GeForce RTX 5070 Ti Laptop GPU' },
        gpu: { name: 'NVIDIA GeForce RTX 5070 Ti Laptop GPU', memory_used_mib: 9300, memory_total_mib: 12227 },
      },
    })
    render(<App />)
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('준비됨 · GPU'))
  })

  it('모델을 불러오는 중이면 기다려 달라고 안내한다', async () => {
    installFetch({ health: { ...READY_HEALTH, status: 'loading' } })
    render(<App />)
    expect(await screen.findByText(/모델을 불러오는 중이에요. 처음에는/)).toBeInTheDocument()
  })

  it('모델을 불러오지 못했으면 이유를 보여 준다', async () => {
    installFetch({ health: { ...READY_HEALTH, status: 'error', detail: '모델 파일을 찾을 수 없습니다.' } })
    render(<App />)
    expect(await screen.findByText(/모델을 불러오지 못했어요. 모델 파일을 찾을 수 없습니다./)).toBeInTheDocument()
  })

  it('불러오는 중이던 모델이 준비되면 표시가 바뀐다', async () => {
    vi.useFakeTimers()
    let status = 'loading'
    installFetch({ health: () => ({ ...READY_HEALTH, status }) })
    render(<App />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10)
    })
    expect(screen.getByText('모델을 불러오는 중…')).toBeInTheDocument()

    status = 'ready'
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100)
    })
    expect(screen.getByText(/준비됨/)).toBeInTheDocument()
    expect(screen.queryByText(/모델을 불러오는 중이에요/)).not.toBeInTheDocument()
  })
})

describe('도움받을 수 있는 곳', () => {
  it('상담 전화 목록과 확인 날짜, 출처를 보여 주고 Esc로 닫힌다', async () => {
    installFetch()
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: '도움받을 수 있는 곳' }))

    const dialog = screen.getByRole('dialog', { name: '도움받을 수 있는 곳' })
    for (const hotline of resources.hotlines) {
      const link = within(dialog).getByRole('link', { name: hotline.phone })
      expect(link).toHaveAttribute('href', `tel:${hotline.tel}`)
      // 번호 옆(같은 줄)에 그 전화의 이름과 운영 시간이 함께 보여야 합니다.
      expect(link.closest('li')).toHaveTextContent(hotline.name)
      expect(link.closest('li')).toHaveTextContent(hotline.hours)
    }
    expect(within(dialog).getByText(new RegExp(resources.verified_on))).toBeInTheDocument()
    expect(within(dialog).getByText(resources.privacy)).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
