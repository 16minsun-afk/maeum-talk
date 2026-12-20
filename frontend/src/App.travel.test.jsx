import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import App from './App.jsx'
import {
  chatCalls,
  controlledStream,
  doneEvent,
  installFetch,
  jsonResponse,
  ndjson,
  SAFE_EVENT,
  streamResponse,
  travelCalls,
} from './test/helpers.js'
import {
  dayReply,
  eventsReply,
  JS_KEY,
  OVERVIEW,
  planEvents,
  planReply,
  samplePlan,
  TRAVEL_CONFIG,
  TRAVEL_CRISIS,
  TRAVEL_OFF,
  TRAVEL_SAFE,
  travelServer,
} from './test/travelFixtures.js'

const bodyOf = (call) => JSON.parse(call[1].body)
const MSG_CRISIS = "지금은 여행 계획보다 마음이 먼저예요. 위에 적힌 상담 전화는 언제든 걸 수 있어요."

async function openTravel(user) {
  await user.click(screen.getByRole('button', { name: '여행 계획' }))
}

// 지역을 적고 '여행 계획 만들기'를 누릅니다.
async function askPlan(user, region = '부산') {
  await user.type(await screen.findByLabelText('어디로 가나요?'), region)
  await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))
}

// 여행 탭을 열고 계획 하나를 받아 둡니다.
async function withPlan({ plan = samplePlan(), overview = OVERVIEW, day } = {}) {
  const fetchMock = installFetch({ travel: travelServer({ plan: planReply(plan, overview), day }) })
  const user = userEvent.setup()
  const view = render(<App />)
  await openTravel(user)
  await askPlan(user)
  await screen.findByRole('heading', { name: '부산 여행 계획' })
  return { fetchMock, user, ...view }
}

const mapFrame = () => screen.getByTitle('카카오 지도')
// 여행 화면 안에서만 찾습니다(머리말의 서버 상태 표시도 role="status" 라서 구분합니다).
const travel = () => within(document.querySelector('.main--travel'))

// 테스트용 화면의 주소는 http://localhost:3000 이라서, 지도 칸은 '다른 이름'인 이 주소에서 열립니다.
const FRAME_ORIGIN = 'http://127.0.0.1:3000'

// 지도 칸이 바깥 화면으로 쪽지를 보낸 것처럼 흉내 냅니다.
function frameSays(data, source = mapFrame().contentWindow, origin = FRAME_ORIGIN) {
  act(() => {
    const event = new Event('message')
    Object.assign(event, { data, source, origin })
    window.dispatchEvent(event)
  })
}

// 바깥 화면이 지도 칸으로 보낸 쪽지를 모읍니다.
function watchFrame() {
  const sent = []
  vi.spyOn(mapFrame().contentWindow, 'postMessage').mockImplementation((message) => {
    sent.push(message)
  })
  return sent
}

// 만들어진 파일(Blob)의 글을 읽습니다.
function readBlob(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error)
    reader.readAsText(blob)
  })
}

const stopNames = () =>
  within(screen.getByRole('list', { name: /일차 일정$/ }))
    .getAllByRole('heading', { level: 3 })
    .map((heading) => heading.textContent)

describe('화면 고르기', () => {
  it('처음에는 마음 대화가 보이고, 여행 탭을 열기 전에는 여행 요청이 하나도 나가지 않는다', async () => {
    const fetchMock = installFetch()
    render(<App />)

    expect(screen.getByRole('button', { name: '마음 대화' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('button', { name: '여행 계획' })).not.toHaveAttribute('aria-current')
    expect(screen.getByLabelText('메시지 입력')).toBeVisible()
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(travelCalls(fetchMock)).toHaveLength(0)
    expect(document.querySelector('iframe')).toBeNull()
  })

  it('여행 탭을 누르면 여행 화면이 보이고 대화 입력 칸은 숨는다', async () => {
    installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    expect(await screen.findByRole('heading', { name: '어디로 떠나 볼까요?' })).toBeVisible()
    expect(screen.getByRole('button', { name: '여행 계획' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByLabelText('메시지 입력')).not.toBeVisible()
    expect(screen.queryByRole('button', { name: '새 대화' })).toBeNull()
  })

  it('여행 탭에서도 전문 상담 안내와 109는 그대로 보인다', async () => {
    installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await screen.findByLabelText('어디로 가나요?')

    const note = screen.getByRole('note', { name: '이용 전 안내' })
    expect(note).toBeVisible()
    expect(within(note).getByRole('link', { name: /109/ })).toHaveAttribute('href', 'tel:109')
    expect(screen.getByRole('button', { name: '도움받을 수 있는 곳' })).toBeVisible()
  })

  it('탭을 오가도 대화와 여행 계획이 지워지지 않고, 설정도 다시 묻지 않는다', async () => {
    const reply = '많이 힘드셨겠어요.'
    const fetchMock = installFetch({
      chat: () => streamResponse([ndjson([SAFE_EVENT, { type: 'delta', text: reply }, doneEvent(reply)])]),
      travel: travelServer({ plan: planReply() }),
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText('메시지 입력'), '요즘 지쳤어요')
    await user.click(screen.getByRole('button', { name: '보내기' }))
    await screen.findByText(reply)

    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })
    expect(screen.getByText(reply)).not.toBeVisible()

    await user.click(screen.getByRole('button', { name: '마음 대화' }))
    expect(screen.getByText(reply)).toBeVisible()
    expect(screen.getByText('요즘 지쳤어요')).toBeVisible()
    expect(screen.getByRole('heading', { name: '부산 여행 계획', hidden: true })).not.toBeVisible()

    await openTravel(user)
    expect(screen.getByRole('heading', { name: '부산 여행 계획' })).toBeVisible()
    expect(screen.getByLabelText('어디로 가나요?')).toHaveValue('부산')
    expect(travelCalls(fetchMock, '/api/travel/config')).toHaveLength(1)
    expect(travelCalls(fetchMock, '/api/travel/plan')).toHaveLength(1)
  })

  it('여행 요청에는 상담 대화의 내용이 실리지 않는다', async () => {
    const fetchMock = installFetch({
      chat: () => streamResponse([ndjson([SAFE_EVENT, doneEvent('네, 들을게요.')])]),
      travel: travelServer({ plan: planReply() }),
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText('메시지 입력'), '아무에게도 말 못 한 비밀')
    await user.click(screen.getByRole('button', { name: '보내기' }))
    await screen.findByText('네, 들을게요.')
    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })

    for (const call of travelCalls(fetchMock)) {
      expect(JSON.stringify(call)).not.toContain('비밀')
      expect(JSON.stringify(call)).not.toContain('들을게요')
    }
    expect(chatCalls(fetchMock)).toHaveLength(1)
  })
})

describe('카카오 키가 없을 때', () => {
  it.each([
    ['commented', '맨 앞에 # 이 남아 있어요'],
    ['bad_shape', '키의 모양이 올바르지 않아요'],
    ['missing_one', '키가 하나만 들어 있어요'],
  ])('키를 넣으려다 생긴 실수(%s)를 서버가 알려 주면 까닭을 먼저 보여 준다', async (problem, text) => {
    installFetch({ travel: travelServer({ config: { ...TRAVEL_OFF, problem } }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    await screen.findByRole('heading', { name: '여행 계획 기능이 꺼져 있어요' })
    expect(travel().getByRole('alert')).toHaveTextContent(text)
    expect(document.querySelector('iframe')).toBeNull()
  })

  it('실수가 없거나 모르는 종류면 까닭 칸을 만들지 않는다', async () => {
    for (const problem of [null, undefined, 'something_new', 'constructor']) {
      installFetch({ travel: travelServer({ config: { ...TRAVEL_OFF, problem } }) })
      const user = userEvent.setup()
      const { unmount } = render(<App />)
      await openTravel(user)
      await screen.findByRole('heading', { name: '여행 계획 기능이 꺼져 있어요' })
      expect(travel().queryByRole('alert')).toBeNull()
      unmount()
    }
  })

  it('꺼져 있다는 안내와 켜는 방법을 보여 주고, 카카오로는 아무것도 보내지 않는다고 알린다', async () => {
    const fetchMock = installFetch({ travel: travelServer({ config: TRAVEL_OFF }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    expect(await screen.findByRole('heading', { name: '여행 계획 기능이 꺼져 있어요' })).toBeVisible()
    expect(screen.getByText('MAEUM_KAKAO_JS_KEY')).toBeInTheDocument()
    expect(screen.getByText('MAEUM_KAKAO_REST_API_KEY')).toBeInTheDocument()
    expect(screen.getByText('키를 넣기 전에는 카카오로 아무것도 보내지 않습니다.')).toBeInTheDocument()
    // 카카오에 등록할 주소는 둘입니다: 이 화면의 주소와, 지도를 따로 여는 주소
    expect(screen.getByText('http://localhost:3000')).toBeInTheDocument()
    expect(screen.getByText(FRAME_ORIGIN)).toBeInTheDocument()
    expect(screen.queryByLabelText('어디로 가나요?')).toBeNull()
    expect(document.querySelector('iframe')).toBeNull()
    expect(travelCalls(fetchMock).map(([url]) => url)).toEqual(['/api/travel/config'])
  })

  it("'다시 확인'을 누르면 설정을 다시 묻고, 켜졌으면 입력 칸을 보여 준다", async () => {
    let config = TRAVEL_OFF
    installFetch({ travel: travelServer({ config: () => config }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await screen.findByRole('heading', { name: '여행 계획 기능이 꺼져 있어요' })

    config = TRAVEL_CONFIG
    await user.click(screen.getByRole('button', { name: '다시 확인' }))
    expect(await screen.findByLabelText('어디로 가나요?')).toBeVisible()
  })

  it('대화는 그대로 쓸 수 있다', async () => {
    const fetchMock = installFetch({
      chat: () => streamResponse([ndjson([SAFE_EVENT, doneEvent('네, 들을게요.')])]),
      travel: travelServer({ config: TRAVEL_OFF }),
    })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await screen.findByRole('heading', { name: '여행 계획 기능이 꺼져 있어요' })
    await user.click(screen.getByRole('button', { name: '마음 대화' }))
    await user.type(screen.getByLabelText('메시지 입력'), '안녕')
    await user.click(screen.getByRole('button', { name: '보내기' }))

    expect(await screen.findByText('네, 들을게요.')).toBeVisible()
    expect(chatCalls(fetchMock)).toHaveLength(1)
  })

  it('서버에 연결할 수 없으면 알려 주고 다시 확인할 수 있다', async () => {
    let config = 'offline'
    installFetch({ travel: travelServer({ config: () => config }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('백엔드 서버에 연결할 수 없어요')
    config = TRAVEL_CONFIG
    await user.click(screen.getByRole('button', { name: '다시 확인' }))
    expect(await screen.findByLabelText('어디로 가나요?')).toBeVisible()
  })
})

describe('여행 조건 적기', () => {
  it('고른 조건이 그대로 서버에 전달된다', async () => {
    const fetchMock = installFetch({ travel: travelServer({ plan: planReply() }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    await user.type(await screen.findByLabelText('어디로 가나요?'), '  제주   서귀포 ')
    fireEvent.change(screen.getByLabelText('출발 날짜'), { target: { value: '2026-12-27' } })
    await user.selectOptions(screen.getByLabelText('여행 기간'), '2박 3일')
    await user.selectOptions(screen.getByLabelText('하루를 시작하는 시각'), '09:30')
    await user.click(screen.getByRole('checkbox', { name: '맛집' }))
    await user.click(screen.getByRole('checkbox', { name: '자연·풍경' }))
    await user.click(screen.getByRole('radio', { name: /여유롭게/ }))
    await user.click(screen.getByRole('radio', { name: '대중교통' }))
    await user.type(screen.getByLabelText(/더 바라는 점/), '많이 걷지 않게')
    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))
    await screen.findByRole('heading', { name: '부산 여행 계획' })

    const [call] = travelCalls(fetchMock, '/api/travel/plan')
    expect(call[0]).toBe('/api/travel/plan')
    expect(call[1].method).toBe('POST')
    expect(bodyOf(call)).toEqual({
      region: '제주 서귀포',
      start_date: '2026-12-27',
      days: 3,
      themes: ['sights', 'nature', 'food'],
      pace: 'relaxed',
      mode: 'transit',
      note: '많이 걷지 않게',
      start_time: '09:30',
    })
  })

  it('처음 값은 내일 출발, 1박 2일, 명소, 보통, 자동차, 10시이다', async () => {
    const fetchMock = installFetch({ travel: travelServer({ plan: planReply() }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })

    const body = bodyOf(travelCalls(fetchMock, '/api/travel/plan')[0])
    const tomorrow = new Date()
    tomorrow.setDate(tomorrow.getDate() + 1)
    const pad = (number) => String(number).padStart(2, '0')
    expect(body).toEqual({
      region: '부산',
      start_date: `${tomorrow.getFullYear()}-${pad(tomorrow.getMonth() + 1)}-${pad(tomorrow.getDate())}`,
      days: 2,
      themes: ['sights'],
      pace: 'normal',
      mode: 'car',
      note: '',
      start_time: '10:00',
    })
  })

  it('지역 이름이 카카오로 전송된다는 것과 메모는 전송되지 않는다는 것을 칸 옆에 적어 둔다', async () => {
    installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    expect(await screen.findByLabelText('어디로 가나요?')).toHaveAccessibleDescription(
      /이 지역 이름은 장소를 찾기 위해 카카오로 전송됩니다/,
    )
    expect(screen.getByLabelText(/더 바라는 점/)).toHaveAccessibleDescription(
      /이 메모는 이 컴퓨터 안의 AI만 읽고, 카카오로 보내지 않습니다/,
    )
    expect(screen.getByText('카카오로 무엇이 전송되나요?')).toBeInTheDocument()
  })

  it.each([
    ['', '어디로 갈지 지역 이름을 적어 주세요.'],
    ['부산!!', /지역 이름은 한글·영문·숫자로 20자 안에서 적어 주세요/],
    ['<b>부산</b>', /지역 이름은 한글·영문·숫자로 20자 안에서 적어 주세요/],
    ['가'.repeat(21), /지역 이름은 한글·영문·숫자로 20자 안에서 적어 주세요/],
  ])('지역 이름이 잘못되면(%s) 보내지 않고 이유를 알려 준다', async (region, message) => {
    const fetchMock = installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    const input = await screen.findByLabelText('어디로 가나요?')
    if (region) fireEvent.change(input, { target: { value: region } })
    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))

    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(travelCalls(fetchMock, '/api/travel/plan')).toHaveLength(0)
  })

  it('관심사를 모두 빼면 하나 이상 고르라고 알려 준다', async () => {
    const fetchMock = installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await user.type(await screen.findByLabelText('어디로 가나요?'), '부산')
    await user.click(screen.getByRole('checkbox', { name: '명소·볼거리' }))
    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))

    expect(screen.getByRole('alert')).toHaveTextContent('관심사를 하나 이상 골라 주세요.')
    expect(travelCalls(fetchMock, '/api/travel/plan')).toHaveLength(0)
  })

  it('날짜를 지우면 날짜를 고르라고 알려 준다', async () => {
    const fetchMock = installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await user.type(await screen.findByLabelText('어디로 가나요?'), '부산')
    fireEvent.change(screen.getByLabelText('출발 날짜'), { target: { value: '' } })
    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))

    expect(screen.getByRole('alert')).toHaveTextContent('출발 날짜를 골라 주세요.')
    expect(travelCalls(fetchMock, '/api/travel/plan')).toHaveLength(0)
  })

  it('여행 기간은 서버가 알려 준 최대 일수까지만 고를 수 있다', async () => {
    const config = { ...TRAVEL_CONFIG, limits: { ...TRAVEL_CONFIG.limits, max_days: 3 } }
    installFetch({ travel: travelServer({ config }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)

    const options = within(await screen.findByLabelText('여행 기간')).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual(['당일치기', '1박 2일', '2박 3일'])
  })
})

describe('여행 계획 보기', () => {
  it('만드는 동안 지금 하는 일을 알려 주고, 계획이 오면 바로 보여 준다', async () => {
    const stream = controlledStream()
    installFetch({ travel: travelServer({ plan: () => stream.response }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await travel().findByRole('status')).toHaveTextContent('카카오에서 실제로 있는 장소를 찾는 중이에요')
    expect(screen.getByRole('button', { name: '여행 계획 만들기' })).toBeDisabled()

    stream.push([TRAVEL_SAFE, { type: 'status', stage: 'choosing' }])
    await waitFor(() => expect(travel().getByRole('status')).toHaveTextContent('조건에 맞는 곳을 고르는 중이에요'))
    stream.push([{ type: 'status', stage: 'routing' }])
    await waitFor(() => expect(travel().getByRole('status')).toHaveTextContent('길과 시간표를 만드는 중이에요'))

    stream.push([{ type: 'plan', plan: samplePlan() }, { type: 'status', stage: 'writing' }])
    expect(await screen.findByRole('heading', { name: '부산 여행 계획' })).toBeVisible()
    expect(screen.getByText('쓰는 중이에요…')).toBeInTheDocument()
    // 소개글을 쓰는 동안에는 코스를 고칠 수 없습니다.
    expect(screen.getByRole('button', { name: '바다식당 빼기' })).toBeDisabled()

    stream.push([{ type: 'delta', text: '바다를 따라 ' }])
    expect(await screen.findByText('바다를 따라')).toBeInTheDocument()
    stream.push([{ type: 'delta', text: '걷는 일정이에요.' }, { type: 'done', overview: '', meta: {} }])
    stream.close()

    expect(await screen.findByText('바다를 따라 걷는 일정이에요.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: '여행 계획 만들기' })).toBeEnabled())
    expect(screen.getByRole('button', { name: '바다식당 빼기' })).toBeEnabled()
  })

  it('날짜·기간·이동 수단과 카카오가 알아본 지역을 보여 준다', async () => {
    await withPlan()
    expect(
      screen.getByText('12월 27일(일) ~ 12월 28일(월) · 1박 2일 · 자동차 · 카카오가 알아본 지역: 부산광역시'),
    ).toBeInTheDocument()
  })

  it('첫날의 장소를 순서와 시각, 분류·주소·전화와 함께 보여 준다', async () => {
    await withPlan()
    const list = screen.getByRole('list', { name: '1일차 일정' })
    const items = within(list).getAllByRole('listitem')

    expect(items).toHaveLength(3)
    expect(items[0]).toHaveTextContent('10:00 ~ 11:30')
    expect(items[0]).toHaveTextContent('머무는 시간 90분')
    expect(items[0]).toHaveTextContent('바다전망대')
    expect(items[0]).toHaveTextContent('전망대 · 부산 어느구 바다전망대길 101 · 051-000-0101')
    expect(items[1]).toHaveTextContent('식사')
    expect(items[1]).toHaveTextContent('바다식당')
    expect(stopNames()).toEqual(['바다전망대', '식사바다식당', '동백숲길'])
  })

  it('장소 사이의 이동 시간과 거리를 보여 주고, 어림한 구간에는 어림값이라고 적는다', async () => {
    await withPlan()
    const items = within(screen.getByRole('list', { name: '1일차 일정' })).getAllByRole('listitem')

    expect(items[0]).toHaveTextContent('자동차 약 10분 · 4.0km')
    expect(within(items[0]).queryByText('어림값')).toBeNull()
    expect(items[1]).toHaveTextContent('자동차 약 15분 · 6.0km')
    expect(within(items[1]).getByText('어림값')).toBeInTheDocument()
    expect(items[2]).not.toHaveTextContent('약')
  })

  it('영업시간·요금은 확인하지 못했다는 것과 시각이 예상이라는 것을 항상 알린다', async () => {
    await withPlan()
    const notes = screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })
    expect(notes).toHaveTextContent('영업시간·휴무일·요금은 확인하지 못했어요.')
    expect(notes).toHaveTextContent('장소는 카카오 검색에 실제로 있는 곳만 넣었어요.')
    expect(notes).toHaveTextContent('도착·출발 시각은 예상이에요.')
  })

  it('길찾기 대신 어림한 구간이 있으면 그 이유를 알린다', async () => {
    await withPlan()
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).toHaveTextContent(
      "카카오가 길을 찾지 못한 구간이 있어서, '어림값'이라고 적힌 구간의 이동 시간은 직선거리로 어림했어요",
    )
  })

  it('길을 모두 찾았으면 어림했다는 안내를 띄우지 않는다', async () => {
    const plan = samplePlan({ routes: { estimated: false, problem: null } })
    plan.days[0].legs[1].estimated = false
    await withPlan({ plan })
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).not.toHaveTextContent('어림')
    expect(screen.queryByText('어림값')).toBeNull()
  })

  it.each([
    ['model_loading', 'AI 모델을 아직 불러오는 중이라, 장소는 카카오 검색 순서대로 넣었어요.'],
    ['model_busy', 'AI가 다른 답변을 쓰는 중이라, 장소는 카카오 검색 순서대로 넣었어요.'],
    ['few_candidates', '찾은 장소가 많지 않아서, 찾은 곳을 모두 넣었어요.'],
    ['something_new', 'AI 모델을 쓸 수 없어서, 장소는 카카오 검색 순서대로 넣었어요.'],
  ])('AI가 장소를 고르지 못했으면(%s) 그 사실을 알린다', async (reason, message) => {
    await withPlan({ plan: samplePlan({ selection: { by: 'order', reason } }), overview: '' })
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).toHaveTextContent(message)
  })

  it.each([
    ['walk', '걸어서 다니는 여행이라, 하루에 들르는 곳이 서로 가깝도록 골랐어요.'],
    ['transit', '대중교통으로 다니는 여행이라, 하루에 들르는 곳이 서로 가깝도록 골랐어요.'],
  ])('가까운 곳끼리 고른 계획(%s)이면 그렇게 골랐다는 것과 빠진 곳을 넣는 방법을 알린다', async (mode, message) => {
    await withPlan({ plan: samplePlan({ mode, nearby: true }) })
    const notes = screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })
    expect(notes).toHaveTextContent(message)
    expect(notes).toHaveTextContent('그래서 취향에 맞아도 멀리 떨어진 곳은 빠지고, 가까이 있는 다른 곳이 대신 들어갔을 수 있어요.')
    expect(notes).toHaveTextContent("코스에 넣지 않은 곳은 아래 '더 볼 만한 곳'에서 넣을 수 있어요.")
  })

  it('가까운 곳끼리 골랐어도 남은 후보가 없으면 "더 볼 만한 곳"을 말하지 않는다', async () => {
    await withPlan({ plan: samplePlan({ mode: 'walk', nearby: true, extras: [] }) })
    const notes = screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })
    expect(notes).toHaveTextContent('서로 가깝도록 골랐어요.')
    expect(notes).not.toHaveTextContent('더 볼 만한 곳')
  })

  it.each([
    ['자동차 여행', { mode: 'car', nearby: false }],
    ['가까이 모인 곳을 찾지 못한 도보 여행', { mode: 'walk', nearby: false }],
    ['이 값이 없는 예전 계획', { mode: 'walk' }],
  ])('%s에는 가까운 곳끼리 골랐다는 안내를 띄우지 않는다', async (_name, overrides) => {
    await withPlan({ plan: samplePlan(overrides) })
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).not.toHaveTextContent('서로 가깝도록')
  })

  it('걷기에 먼 날은 그날 일정 위에 걷는 시간을 알려 주고, 날짜 탭에도 표시한다', async () => {
    const plan = samplePlan({ mode: 'walk' })
    plan.days[0].legs[1] = { ...plan.days[0].legs[1], minutes: 165, distance_m: 11300, estimated: true }
    const { user } = await withPlan({ plan })

    const warnings = screen.getByRole('list', { name: '1일차에서 확인할 점' })
    expect(warnings).toHaveTextContent('이 날은 걷는 시간이 길어요.')
    expect(warnings).toHaveTextContent('장소 사이를 걷는 시간은 모두 약 2시간 55분이에요.')
    expect(warnings).toHaveTextContent('가장 긴 구간: 바다식당 → 동백숲길, 약 2시간 45분(11.3km, 어림값).')
    expect(within(warnings).getAllByRole('listitem')).toHaveLength(1)

    const tabs = screen.getAllByRole('tab')
    expect(tabs[0]).toHaveTextContent('확인할 점 있음')
    expect(tabs[1]).not.toHaveTextContent('확인할 점 있음')

    // 다른 날로 옮기면 그날의 것만 보여 줍니다(둘째 날은 15분만 걷습니다).
    await user.click(tabs[1])
    expect(screen.queryByRole('list', { name: /일차에서 확인할 점$/ })).toBeNull()
  })

  it('밤늦게 끝나는 날은 이동 수단과 상관없이 끝나는 시각을 알려 준다', async () => {
    const plan = samplePlan()
    plan.days[1].stops[1] = { ...plan.days[1].stops[1], arrive: '23:20', leave: '24:30' }
    const { user } = await withPlan({ plan })

    expect(screen.queryByRole('list', { name: /일차에서 확인할 점$/ })).toBeNull()
    const tabs = screen.getAllByRole('tab')
    expect(tabs[0]).not.toHaveTextContent('확인할 점 있음')
    expect(tabs[1]).toHaveTextContent('확인할 점 있음')

    await user.click(tabs[1])
    const warnings = screen.getByRole('list', { name: '2일차에서 확인할 점' })
    expect(warnings).toHaveTextContent('이 날은 밤늦게 끝나요(마지막 장소에서 나오는 시각: 다음 날 00:30).')
    expect(warnings).toHaveTextContent("장소를 '빼기'로 빼거나, 더 이른 시각에 시작하도록 다시 만들어 보세요.")
  })

  it('확인할 점이 없으면 그 칸도 날짜 탭의 표시도 만들지 않는다', async () => {
    await withPlan()
    expect(screen.queryByRole('list', { name: /일차에서 확인할 점$/ })).toBeNull()
    expect(screen.queryByText(/확인할 점 있음/)).toBeNull()
    expect(document.querySelector('.days__warn')).toBeNull()
  })

  it('AI가 쓴 소개글에는 AI가 썼다는 표시를 붙이고, 없으면 그 칸을 만들지 않는다', async () => {
    const first = await withPlan()
    expect(screen.getByText('AI가 쓴 소개글')).toBeInTheDocument()
    expect(screen.getByText(OVERVIEW)).toBeInTheDocument()
    first.unmount()

    await withPlan({ overview: '' })
    expect(screen.queryByText('AI가 쓴 소개글')).toBeNull()
  })

  it('찾은 장소가 적어 날짜가 모자라면 알려 준다', async () => {
    const plan = samplePlan({ days_requested: 4 })
    await withPlan({ plan })
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).toHaveTextContent(
      '찾은 장소가 적어서 4일 가운데 2일치만 만들었어요.',
    )
  })

  it('날짜 탭을 누르면 그날의 일정으로 바뀐다', async () => {
    const { user } = await withPlan()
    expect(screen.getByRole('tab', { name: /1일차/ })).toHaveAttribute('aria-selected', 'true')

    await user.click(screen.getByRole('tab', { name: /2일차 12월 28일\(월\)/ }))

    expect(screen.getByRole('tab', { name: /2일차/ })).toHaveAttribute('aria-selected', 'true')
    expect(stopNames()).toEqual(['언덕마을', '옛날시장'])
    expect(screen.getByRole('list', { name: '2일차 일정' })).toBeInTheDocument()
  })

  it('장소 이름은 카카오맵의 그 장소 화면으로 가는 링크이고, 새 창으로 열며 온 곳을 알리지 않는다', async () => {
    await withPlan()
    const link = screen.getByRole('link', { name: '바다전망대' })
    expect(link).toHaveAttribute('href', 'https://place.map.kakao.com/101')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  })

  it('서버가 준 주소가 이상하면 링크로 만들지 않는다', async () => {
    const plan = samplePlan()
    plan.days[0].stops[0].url = 'javascript:alert(1)'
    plan.extras[0].url = 'https://example.com/steal'
    await withPlan({ plan })

    expect(screen.queryByRole('link', { name: '바다전망대' })).toBeNull()
    expect(screen.queryByRole('link', { name: '강변공원' })).toBeNull()
    expect(screen.getByText('바다전망대')).toBeInTheDocument()
    for (const link of screen.getAllByRole('link')) {
      expect(link.getAttribute('href')).toMatch(/^(tel:|https:\/\/(place\.)?map\.kakao\.com\/)/)
    }
  })

  it('장소 이름에 HTML이 섞여 있어도 글자 그대로 보여 준다', async () => {
    const plan = samplePlan()
    plan.days[0].stops[0].name = '<img src=x onerror="alert(1)">바다'
    const { container } = await withPlan({ plan })

    expect(screen.getByText('<img src=x onerror="alert(1)">바다')).toBeInTheDocument()
    expect(container.querySelector('.plan img')).toBeNull()
  })

  it('자동차 여행은 그날의 장소를 한 번에 잇는 카카오맵 길찾기 링크를 준다', async () => {
    await withPlan()
    const link = screen.getByRole('link', { name: '카카오맵에서 1일차 길찾기 열기' })
    const href = decodeURIComponent(link.getAttribute('href'))

    expect(href).toBe(
      'https://map.kakao.com/link/by/car/바다전망대,35.1587,129.1604/바다식당,35.16,129.162/동백숲길,35.1535,129.1525',
    )
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByText('누르면 이 날 장소들의 이름과 위치가 카카오맵으로 전달돼요.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /까지 카카오맵에서 길 보기$/ })).toBeNull()
  })

  it('대중교통 여행은 구간마다 링크를 주고, 카카오가 알려 준 환승·요금을 보여 준다', async () => {
    const plan = samplePlan({ mode: 'transit' })
    Object.assign(plan.days[0].legs[0], { detail: '버스, 환승 1회', fare: 1550 })
    await withPlan({ plan })

    const items = within(screen.getByRole('list', { name: '1일차 일정' })).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('버스, 환승 1회 약 10분 · 4.0km · 요금 1,550원(카카오 기준)')
    expect(items[1]).toHaveTextContent('대중교통 약 15분')
    expect(screen.queryByRole('link', { name: '카카오맵에서 1일차 길찾기 열기' })).toBeNull()
    const link = screen.getByRole('link', { name: '바다전망대에서 바다식당까지 카카오맵에서 길 보기' })
    expect(decodeURIComponent(link.getAttribute('href'))).toBe(
      'https://map.kakao.com/link/by/traffic/바다전망대,35.1587,129.1604/바다식당,35.16,129.162',
    )
  })

  it('버스마다 요금이 다르면 요금을 범위로 보여 주고, 걸어가는 구간은 도보라고 적는다', async () => {
    const plan = samplePlan({ mode: 'transit', routes: { estimated: false, problem: null } })
    Object.assign(plan.days[0].legs[0], { detail: '버스', fare: 1550, fare_max: 2100 })
    Object.assign(plan.days[0].legs[1], { detail: '도보', estimated: false, fare: null, fare_max: null })
    Object.assign(plan.days[1].legs[0], { detail: '지하철', fare: 1600, fare_max: null })
    await withPlan({ plan })

    const items = within(screen.getByRole('list', { name: '1일차 일정' })).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('버스 약 10분 · 4.0km · 요금 1,550~2,100원(카카오 기준)')
    expect(items[1]).toHaveTextContent('도보 약 15분 · 6.0km')
    expect(items[1]).not.toHaveTextContent('요금')
    expect(screen.queryByText('어림값')).toBeNull()

    await userEvent.click(screen.getByRole('tab', { name: /2일차/ }))
    const second = within(screen.getByRole('list', { name: '2일차 일정' })).getAllByRole('listitem')
    expect(second[0]).toHaveTextContent('지하철 약 15분 · 6.0km · 요금 1,600원(카카오 기준)')
  })

  it('새 계획을 만들면 앞의 계획은 지워진다', async () => {
    const second = samplePlan({ region: { query: '강릉', recognized: null } })
    const replies = [planReply(), planReply(second, '')]
    installFetch({ travel: travelServer({ plan: (...args) => replies.shift()(...args) }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })

    await user.clear(screen.getByLabelText('어디로 가나요?'))
    await askPlan(user, '강릉')

    expect(await screen.findByRole('heading', { name: '강릉 여행 계획' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: '부산 여행 계획' })).toBeNull()
    expect(screen.queryByText(OVERVIEW)).toBeNull()
  })
})

describe('지도 칸', () => {
  it('계획이 생기기 전에는 지도 칸을 만들지 않는다(카카오에 접속하지 않는다)', async () => {
    installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await screen.findByLabelText('어디로 가나요?')
    expect(document.querySelector('iframe')).toBeNull()
  })

  it('지도는 이 화면과 주소가 다른 칸에 따로 넣고, 그 칸이 할 수 있는 일을 줄여 둔다', async () => {
    await withPlan()
    const frame = mapFrame()

    expect(frame.tagName).toBe('IFRAME')
    // 주소가 다르면 브라우저가 서로의 내용을 읽지 못하게 막습니다(이 화면은 localhost, 지도 칸은 127.0.0.1).
    const address = new URL(frame.getAttribute('src'))
    expect(address.origin).toBe(FRAME_ORIGIN)
    expect(address.origin).not.toBe(window.location.origin)
    expect(address.pathname).toBe('/travel-map.html')
    expect(address.search + address.hash).toBe('')
    const sandbox = frame.getAttribute('sandbox').split(' ')
    expect(sandbox).toContain('allow-scripts')
    expect(sandbox).not.toContain('allow-top-navigation')
    expect(sandbox).not.toContain('allow-top-navigation-by-user-activation')
    expect(sandbox).not.toContain('allow-forms')
    expect(sandbox).not.toContain('allow-modals')
    expect(sandbox).not.toContain('allow-downloads')
    expect(frame).toHaveAttribute('referrerpolicy', 'origin')
  })

  it('이 화면에는 카카오 스크립트를 직접 넣지 않는다', async () => {
    await withPlan()
    for (const script of document.querySelectorAll('script')) {
      expect(script.getAttribute('src') ?? '').not.toMatch(/kakao/)
    }
    expect(window.kakao).toBeUndefined()
  })

  it('지도 칸이 준비됐다고 하면 지도 키를 주고, 그릴 장소와 길을 넘긴다', async () => {
    await withPlan()
    const sent = watchFrame()

    frameSays({ type: 'maeum-map:hello' })
    expect(sent).toEqual([{ type: 'maeum-map:init', appKey: JS_KEY }])

    frameSays({ type: 'maeum-map:ready' })
    const show = sent.find((message) => message.type === 'maeum-map:show')
    expect(show.view.active).toBe(0)
    expect(show.view.days[0].stops.map((stop) => stop.name)).toEqual(['바다전망대', '바다식당', '동백숲길'])
    expect(show.view.days[0].legs).toHaveLength(2)
    expect(show.view.extras.map((place) => place.name)).toEqual(['강변공원', '바다박물관'])
  })

  it('지도 칸으로는 날짜·시각·주소·전화·메모를 넘기지 않는다', async () => {
    const fetchMock = installFetch({ travel: travelServer({ plan: planReply() }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await user.type(await screen.findByLabelText(/더 바라는 점/), '혼자 조용히 쉬고 싶어요')
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })
    const sent = watchFrame()
    frameSays({ type: 'maeum-map:hello' })
    frameSays({ type: 'maeum-map:ready' })

    const text = JSON.stringify(sent)
    for (const secret of ['조용히', '2026-12-27', '10:00', '어느구', '051-000']) expect(text).not.toContain(secret)
    expect(bodyOf(travelCalls(fetchMock, '/api/travel/plan')[0]).note).toBe('혼자 조용히 쉬고 싶어요')
  })

  it('목록에서 번호를 누르면 지도에서 그 장소를 보여 달라고 한다', async () => {
    const { user } = await withPlan()
    const sent = watchFrame()
    frameSays({ type: 'maeum-map:ready' })

    await user.click(screen.getByRole('button', { name: '지도에서 동백숲길 보기' }))
    expect(sent[sent.length - 1]).toEqual({ type: 'maeum-map:focus', day: 0, stop: 2 })
  })

  it('날짜 탭을 바꾸면 지도도 그날을 보여 달라고 한다', async () => {
    const { user } = await withPlan()
    const sent = watchFrame()
    frameSays({ type: 'maeum-map:ready' })

    await user.click(screen.getByRole('tab', { name: /2일차/ }))
    const shows = sent.filter((message) => message.type === 'maeum-map:show')
    expect(shows[shows.length - 1].view.active).toBe(1)
  })

  it('지도에서 장소를 누르면 그날로 옮겨 가서 그 장소를 강조한다', async () => {
    await withPlan()
    frameSays({ type: 'maeum-map:ready' })

    frameSays({ type: 'maeum-map:pick', day: 1, stop: 1 })

    expect(screen.getByRole('tab', { name: /2일차/ })).toHaveAttribute('aria-selected', 'true')
    const items = within(screen.getByRole('list', { name: '2일차 일정' })).getAllByRole('listitem')
    expect(items[1]).toHaveAttribute('aria-current', 'true')
    expect(items[0]).not.toHaveAttribute('aria-current')
  })

  it.each([
    ['없는 날', { type: 'maeum-map:pick', day: 9, stop: 0 }],
    ['없는 장소', { type: 'maeum-map:pick', day: 0, stop: 9 }],
    ['숫자가 아닌 값', { type: 'maeum-map:pick', day: '1', stop: '0' }],
    ['모르는 종류', { type: 'maeum-map:navigate', url: 'https://example.com' }],
    ['다른 머리말', { type: 'pick', day: 1, stop: 0 }],
    ['빈 쪽지', null],
  ])('지도 칸이 이상한 쪽지(%s)를 보내도 화면이 바뀌지 않는다', async (_label, message) => {
    await withPlan()
    frameSays({ type: 'maeum-map:ready' })
    frameSays(message)

    expect(screen.getByRole('tab', { name: /1일차/ })).toHaveAttribute('aria-selected', 'true')
    expect(document.querySelector('[aria-current="true"]')).toBeNull()
  })

  it('지도 칸이 아닌 곳에서 온 쪽지는 받지 않는다', async () => {
    await withPlan()
    const sent = watchFrame()

    frameSays({ type: 'maeum-map:hello' }, window)
    frameSays({ type: 'maeum-map:pick', day: 1, stop: 0 }, window)
    frameSays({ type: 'maeum-map:pick', day: 1, stop: 0 }, null)

    expect(sent).toEqual([])
    expect(screen.getByRole('tab', { name: /1일차/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('지도를 불러오지 못해도 일정표와 캘린더 내려받기는 그대로 쓸 수 있다', async () => {
    await withPlan()
    frameSays({ type: 'maeum-map:error', code: 'sdk' })

    expect(screen.getByRole('alert')).toHaveTextContent('지도를 불러오지 못했어요.')
    expect(screen.getByRole('alert')).toHaveTextContent('아래 일정표는 그대로 쓸 수 있어요.')
    expect(stopNames()).toEqual(['바다전망대', '식사바다식당', '동백숲길'])
    expect(screen.getByRole('button', { name: '캘린더 파일(.ics) 내려받기' })).toBeEnabled()
  })

  it('지도가 준비되기 전에는 그릴 것을 보내지 않는다', async () => {
    const { user } = await withPlan()
    const sent = watchFrame()
    await user.click(screen.getByRole('button', { name: '지도에서 동백숲길 보기' }))
    expect(sent).toEqual([])
  })
})

describe('코스 고치기', () => {
  it("'빼기'를 누르면 좌표와 머무는 시간만 보내 다시 계산하고, 새 시간표를 보여 준다", async () => {
    const { user, fetchMock } = await withPlan({ day: dayReply() })

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))

    const [call] = travelCalls(fetchMock, '/api/travel/day')
    expect(bodyOf(call)).toEqual({
      mode: 'car',
      start_time: '10:00',
      stops: [
        { x: 129.1604, y: 35.1587, stay_minutes: 90 },
        { x: 129.1525, y: 35.1535, stay_minutes: 90 },
      ],
    })
    // 장소 이름은 보내지 않습니다(길찾기에는 좌표만 있으면 됩니다).
    expect(call[1].body).not.toContain('바다')
    const items = within(screen.getByRole('list', { name: '1일차 일정' })).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('10:00 ~ 11:30')
    expect(items[0]).toHaveTextContent('자동차 약 20분 · 2.0km')
    expect(items[1]).toHaveTextContent('11:50 ~ 13:20')
  })

  it('명소를 빼면 "더 볼 만한 곳"으로 돌아가고, 식사 자리는 돌아가지 않는다', async () => {
    const { user } = await withPlan({ day: dayReply() })
    const extras = () =>
      within(screen.getByRole('region', { name: '더 볼 만한 곳' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent)

    await user.click(screen.getByRole('button', { name: '동백숲길 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '식사바다식당']))
    expect(extras()[0]).toContain('동백숲길')
    expect(extras()).toHaveLength(3)

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대']))
    expect(extras()).toHaveLength(3)
    // 마지막 한 곳은 뺄 수 없습니다.
    expect(screen.getByRole('button', { name: '바다전망대 빼기' })).toBeDisabled()
  })

  it('▲▼로 순서를 바꾸면 바뀐 순서의 좌표로 다시 계산한다', async () => {
    const { user, fetchMock } = await withPlan({ day: dayReply() })
    expect(screen.getByRole('button', { name: '바다전망대 앞으로 옮기기' })).toBeDisabled()
    expect(screen.getByRole('button', { name: '동백숲길 뒤로 옮기기' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: '동백숲길 앞으로 옮기기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길', '식사바다식당']))
    await user.click(screen.getByRole('button', { name: '바다전망대 뒤로 옮기기' }))
    await waitFor(() => expect(stopNames()).toEqual(['동백숲길', '바다전망대', '식사바다식당']))

    const calls = travelCalls(fetchMock, '/api/travel/day')
    expect(bodyOf(calls[0]).stops.map((stop) => stop.x)).toEqual([129.1604, 129.1525, 129.162])
    expect(bodyOf(calls[1]).stops.map((stop) => stop.x)).toEqual([129.1525, 129.1604, 129.162])
  })

  it('"더 볼 만한 곳"의 장소를 보고 있는 날의 맨 뒤에 넣을 수 있다', async () => {
    const { user, fetchMock } = await withPlan({ day: dayReply() })
    await user.click(screen.getByRole('tab', { name: /2일차/ }))

    await user.click(screen.getByRole('button', { name: '강변공원 2일차에 넣기' }))
    await waitFor(() => expect(stopNames()).toEqual(['언덕마을', '옛날시장', '강변공원']))

    expect(bodyOf(travelCalls(fetchMock, '/api/travel/day')[0]).stops[2]).toEqual({
      x: 129.118,
      y: 35.153,
      stay_minutes: 90,
    })
    const extras = within(screen.getByRole('region', { name: '더 볼 만한 곳' })).getAllByRole('listitem')
    expect(extras.map((item) => item.textContent).join()).not.toContain('강변공원')
    // 다른 날은 그대로입니다.
    await user.click(screen.getByRole('tab', { name: /1일차/ }))
    expect(stopNames()).toEqual(['바다전망대', '식사바다식당', '동백숲길'])
  })

  it('하루에 넣을 수 있는 곳 수를 다 채우면 더 넣을 수 없다', async () => {
    const config = { ...TRAVEL_CONFIG, limits: { ...TRAVEL_CONFIG.limits, max_stops_per_day: 3 } }
    installFetch({ travel: travelServer({ config, plan: planReply() }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('heading', { name: '부산 여행 계획' })

    expect(screen.getByRole('button', { name: '강변공원 1일차에 넣기' })).toBeDisabled()
    expect(screen.getByText(/하루에 3곳까지 넣을 수 있어요/)).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: /2일차/ }))
    expect(screen.getByRole('button', { name: '강변공원 2일차에 넣기' })).toBeEnabled()
  })

  it('다시 계산하는 동안에는 알려 주고 다른 고치기 버튼을 잠근다', async () => {
    let finish
    const day = (path, init) =>
      new Promise((resolve) => {
        finish = () => resolve(dayReply()(path, init))
      })
    const { user } = await withPlan({ day })

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    expect(await screen.findByText('길과 시간표를 다시 계산하는 중이에요…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '동백숲길 빼기' })).toBeDisabled()
    expect(screen.getByRole('button', { name: '캘린더 파일(.ics) 내려받기' })).toBeDisabled()

    await act(async () => finish())
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))
    expect(screen.queryByText('길과 시간표를 다시 계산하는 중이에요…')).toBeNull()
    expect(screen.getByRole('button', { name: '동백숲길 빼기' })).toBeEnabled()
  })

  it('다시 계산하지 못하면 이유를 알리고 코스는 그대로 둔다', async () => {
    const day = () => jsonResponse({ detail: '여행 기능이 꺼져 있습니다. backend 폴더의 .env 파일을 확인해 주세요.' }, 503)
    const { user } = await withPlan({ day })

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))

    expect(await screen.findByText(/여행 기능이 꺼져 있습니다/)).toBeInTheDocument()
    expect(stopNames()).toEqual(['바다전망대', '식사바다식당', '동백숲길'])
    expect(screen.getByRole('button', { name: '바다식당 빼기' })).toBeEnabled()
  })

  it('고친 뒤에 어림한 구간이 없어지면 어림했다는 안내도 사라진다', async () => {
    const { user } = await withPlan({ day: dayReply() })
    const notes = () => screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })
    expect(notes()).toHaveTextContent('어림값')

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))
    expect(notes()).not.toHaveTextContent('어림값')
  })

  it('고친 뒤에 어림한 구간이 새로 생기면 그 이유를 알린다', async () => {
    const plan = samplePlan({ routes: { estimated: false, problem: null } })
    plan.days[0].legs[1].estimated = false
    const { user } = await withPlan({ plan, day: dayReply({ estimated: true }) })

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))
    expect(screen.getByRole('list', { name: '계획을 볼 때 알아 둘 점' })).toHaveTextContent(
      '오늘 쓸 수 있는 카카오 길찾기 무료 사용량을 다 써서',
    )
  })

  it('먼 장소를 빼서 걷는 시간이 줄면 확인할 점도 사라진다', async () => {
    const plan = samplePlan({ mode: 'walk' })
    plan.days[0].legs[1] = { ...plan.days[0].legs[1], minutes: 165, distance_m: 11300 }
    const { user } = await withPlan({ plan, day: dayReply() })
    expect(screen.getByRole('list', { name: '1일차에서 확인할 점' })).toHaveTextContent('걷는 시간이 길어요')

    // 다시 계산한 결과: 남은 두 곳 사이는 걸어서 20분
    await user.click(screen.getByRole('button', { name: '동백숲길 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '식사바다식당']))
    expect(screen.queryByRole('list', { name: /일차에서 확인할 점$/ })).toBeNull()
    expect(screen.queryByText(/확인할 점 있음/)).toBeNull()
  })

  it('먼 장소를 넣어서 걷는 시간이 길어지면 확인할 점이 새로 생긴다', async () => {
    const far = (_path, init) => {
      const { stops } = JSON.parse(init.body)
      const legs = stops.slice(1).map((item, index) => ({
        distance_m: index === stops.length - 2 ? 6200 : 800,
        duration_s: index === stops.length - 2 ? 5400 : 700,
        minutes: index === stops.length - 2 ? 90 : 15,
        estimated: false,
        detail: '',
        fare: null,
        path: [
          [stops[index].x, stops[index].y],
          [item.x, item.y],
        ],
      }))
      const times = stops.map((_item, index) => ({ arrive: `1${index}:00`, leave: `1${index}:40` }))
      return jsonResponse({ legs, times, routes: { estimated: false, problem: null } })
    }
    const plan = samplePlan({ mode: 'walk', routes: { estimated: false, problem: null } })
    const { user } = await withPlan({ plan, day: far })
    expect(screen.queryByRole('list', { name: /일차에서 확인할 점$/ })).toBeNull()

    await user.click(screen.getByRole('button', { name: '강변공원 1일차에 넣기' }))
    const warnings = await screen.findByRole('list', { name: '1일차에서 확인할 점' })
    expect(warnings).toHaveTextContent('가장 긴 구간: 동백숲길 → 강변공원, 약 1시간 30분(6.2km).')
    expect(screen.getAllByRole('tab')[0]).toHaveTextContent('확인할 점 있음')
  })

  it('고친 코스가 지도에도 다시 그려진다', async () => {
    const { user } = await withPlan({ day: dayReply() })
    const sent = watchFrame()
    frameSays({ type: 'maeum-map:ready' })

    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))

    const shows = sent.filter((message) => message.type === 'maeum-map:show')
    expect(shows[shows.length - 1].view.days[0].stops.map((stop) => stop.name)).toEqual(['바다전망대', '동백숲길'])
  })
})

describe('캘린더에 넣기', () => {
  it('버튼을 누르면 일정이 담긴 .ics 파일을 이 브라우저 안에서 만들어 내려받는다', async () => {
    const { user, fetchMock } = await withPlan()
    const clicked = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      clicked.push(this.download)
    })
    const before = fetchMock.mock.calls.length

    await user.click(screen.getByRole('button', { name: '캘린더 파일(.ics) 내려받기' }))

    expect(clicked).toEqual(['마음톡-여행-부산-2026-12-27.ics'])
    const blob = URL.createObjectURL.mock.calls[0][0]
    expect(blob.type).toBe('text/calendar;charset=utf-8')
    // 내려받을 때 서버로는 아무것도 보내지 않습니다.
    expect(fetchMock.mock.calls.length).toBe(before)
  })

  it('고친 코스가 파일에 그대로 담긴다', async () => {
    const { user } = await withPlan({ day: dayReply() })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))

    await user.click(screen.getByRole('button', { name: '캘린더 파일(.ics) 내려받기' }))

    const blob = URL.createObjectURL.mock.calls[0][0]
    const text = (await readBlob(blob)).replace(/\r\n /g, '')
    expect(text.match(/BEGIN:VEVENT/g)).toHaveLength(4)
    expect(text).not.toContain('바다식당')
    expect(text).toContain('SUMMARY:동백숲길')
    expect(text).toContain('DTSTART:20261227T025000Z')
  })

  it('어떤 캘린더에 어떻게 넣는지 설명을 함께 보여 준다', async () => {
    await withPlan()
    const section = screen.getByRole('region', { name: '캘린더에 넣기' })
    expect(section).toHaveTextContent('구글·네이버·아웃룩·애플 캘린더')
    expect(section).toHaveTextContent('어디로도 전송되지 않아요')
  })
})

describe('위기 신호가 보일 때', () => {
  it('여행 계획 대신 상담 전화 안내를 가장 위에 보여 주고, 지도는 만들지 않는다', async () => {
    const fetchMock = installFetch({
      travel: travelServer({ plan: eventsReply([TRAVEL_CRISIS, { type: 'error', code: 'crisis', message: MSG_CRISIS }]) }),
    })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await user.type(await screen.findByLabelText(/더 바라는 점/), '다 끝내고 싶어서 마지막으로 가는 여행')
    await askPlan(user)

    const card = await screen.findByRole('alert', { name: '상담 전화 안내' })
    expect(within(card).getByRole('link', { name: /109/ })).toHaveAttribute('href', 'tel:109')
    expect(screen.getByText(MSG_CRISIS)).toBeInTheDocument()
    // 안내 카드가 입력 칸보다 앞에 놓입니다.
    const form = screen.getByRole('form', { name: '여행 조건' })
    expect(card.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /여행 계획$/ })).toBeNull()
    expect(document.querySelector('iframe')).toBeNull()
    expect(travelCalls(fetchMock, '/api/travel/day')).toHaveLength(0)
    // 따뜻한 말은 오류처럼 보이지 않게 합니다.
    expect(screen.getByText(MSG_CRISIS)).not.toHaveAttribute('role', 'alert')
  })

  it('안내가 떠 있어도 다시 계획을 만들 수 있고, 위기 신호가 없으면 안내는 사라진다', async () => {
    const replies = [eventsReply([TRAVEL_CRISIS, { type: 'error', code: 'crisis', message: MSG_CRISIS }]), planReply()]
    installFetch({ travel: travelServer({ plan: (...args) => replies.shift()(...args) }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)
    await screen.findByRole('alert', { name: '상담 전화 안내' })

    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))

    expect(await screen.findByRole('heading', { name: '부산 여행 계획' })).toBeVisible()
    expect(screen.queryByRole('alert', { name: '상담 전화 안내' })).toBeNull()
  })

  it('위기 신호가 없으면 안내 카드를 띄우지 않는다', async () => {
    await withPlan()
    expect(screen.queryByRole('alert', { name: '상담 전화 안내' })).toBeNull()
  })
})

describe('문제가 생겼을 때', () => {
  it.each([
    ['no_places', "이 지역 이름으로는 장소를 찾지 못했어요. '부산', '강릉'처럼 다시 적어 보세요."],
    ['kakao_quota', '오늘 쓸 수 있는 카카오 무료 사용량을 다 썼어요. 내일 다시 시도해 주세요.'],
    ['busy', '다른 여행 계획을 만드는 중이에요. 잠시 뒤에 다시 눌러 주세요.'],
  ])('서버가 오류(%s)를 알리면 그 문구를 보여 주고 다시 시도할 수 있다', async (code, message) => {
    const replies = [eventsReply([TRAVEL_SAFE, { type: 'error', code, message }]), planReply()]
    installFetch({ travel: travelServer({ plan: (...args) => replies.shift()(...args) }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(travel().queryByRole('status')).toBeNull()
    expect(document.querySelector('iframe')).toBeNull()

    await user.click(screen.getByRole('button', { name: '여행 계획 만들기' }))
    expect(await screen.findByRole('heading', { name: '부산 여행 계획' })).toBeVisible()
    expect(screen.queryByText(message)).toBeNull()
  })

  it('서버가 요청을 거절하면(422) 서버가 알려 준 이유를 보여 준다', async () => {
    installFetch({
      travel: travelServer({ plan: () => jsonResponse({ detail: '여행은 5일까지 짤 수 있습니다.' }, 422) }),
    })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('여행은 5일까지 짤 수 있습니다.')
  })

  it('서버에 연결할 수 없으면 알기 쉬운 안내를 보여 준다', async () => {
    installFetch({
      travel: travelServer({
        plan: () => {
          throw new TypeError('Failed to fetch')
        },
      }),
    })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('백엔드 서버에 연결할 수 없어요.')
  })

  it('계획을 받기 전에 연결이 끊기면 알려 준다', async () => {
    installFetch({ travel: travelServer({ plan: eventsReply([TRAVEL_SAFE, { type: 'status', stage: 'searching' }]) }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('계획을 받는 중에 연결이 끊겼어요.')
  })

  it('계획을 받은 뒤 소개글을 쓰다가 끊기면, 받은 계획은 그대로 보여 주고 끊겼다고 알린다', async () => {
    const events = planEvents().filter((event) => event.type !== 'done' && event.type !== 'delta')
    installFetch({ travel: travelServer({ plan: eventsReply(events) }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)

    expect(await screen.findByRole('heading', { name: '부산 여행 계획' })).toBeVisible()
    expect(await screen.findByText(/계획을 받는 중에 연결이 끊겼어요/)).toBeInTheDocument()
    expect(stopNames()).toEqual(['바다전망대', '식사바다식당', '동백숲길'])
    await waitFor(() => expect(screen.getByRole('button', { name: '바다식당 빼기' })).toBeEnabled())
  })

  it("'멈춤'을 누르면 요청을 끊고 오류 없이 처음 상태로 돌아간다", async () => {
    const stream = controlledStream()
    const fetchMock = installFetch({ travel: travelServer({ plan: () => stream.response }) })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await askPlan(user)
    await travel().findByRole('status')

    await user.click(screen.getByRole('button', { name: '멈춤' }))

    expect(travelCalls(fetchMock, '/api/travel/plan')[0][1].signal.aborted).toBe(true)
    expect(travel().queryByRole('status')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByRole('button', { name: '여행 계획 만들기' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: '멈춤' })).toBeNull()
  })
})

describe('여행 화면의 개인정보', () => {
  it('무엇이 카카오로 나가고 무엇이 나가지 않는지 화면에 적어 둔다', async () => {
    installFetch({ travel: travelServer() })
    const user = userEvent.setup()
    render(<App />)
    await openTravel(user)
    await screen.findByLabelText('어디로 가나요?')

    const details = screen.getByText('카카오로 무엇이 전송되나요?').closest('details')
    expect(details).toHaveTextContent('적어 주신 지역 이름에 정해진 낱말을 붙인 검색어')
    expect(details).toHaveTextContent('코스에 든 장소들의 좌표')
    expect(details).toHaveTextContent('이 컴퓨터의 인터넷 주소(IP)가 카카오에 전달됩니다')
    expect(details).toHaveTextContent('‘마음 대화’ 탭의 대화와 이미지')
    expect(details).toHaveTextContent('여기 적은 메모, 여행 날짜와 시간표')
    expect(
      screen.getByText(
        '여행 계획에서는 지역 이름이 든 검색어와 장소 좌표만 카카오로 전송됩니다. 대화·이미지·메모는 전송되지 않습니다.',
      ),
    ).toBeInTheDocument()
  })

  it('여행 계획을 브라우저 저장소나 쿠키에 남기지 않는다', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const { user } = await withPlan({ day: dayReply() })
    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))

    expect(setItem).not.toHaveBeenCalled()
    expect(window.localStorage).toHaveLength(0)
    expect(window.sessionStorage).toHaveLength(0)
    expect(document.cookie).toBe('')
  })

  it('브라우저가 보내는 요청은 모두 같은 주소의 /api 이고, 사용자가 적은 글은 주소에 붙이지 않는다', async () => {
    const { user, fetchMock } = await withPlan({ day: dayReply() })
    await user.click(screen.getByRole('button', { name: '바다식당 빼기' }))
    await waitFor(() => expect(stopNames()).toEqual(['바다전망대', '동백숲길']))

    const urls = fetchMock.mock.calls.map(([url]) => String(url))
    for (const url of urls) expect(url).toMatch(/^\/api\/(health|travel\/(config|plan|day))$/)
    expect(urls.join(' ')).not.toContain('부산')
  })

  it('이 화면이 직접 불러오는 바깥 주소는 없다(바깥으로 가는 것은 사용자가 누르는 카카오맵 링크뿐)', async () => {
    const { container } = await withPlan()
    const loaded = container.querySelectorAll('img, script, link, iframe, video, audio, source, embed, object')
    for (const element of loaded) {
      const address = element.getAttribute('src') ?? element.getAttribute('href') ?? element.getAttribute('data') ?? ''
      // 지도 칸 하나만 주소 전체를 적습니다. 그것도 이 컴퓨터(다른 이름의 우리 서버)입니다.
      if (element === mapFrame()) expect(address).toBe(`${FRAME_ORIGIN}/travel-map.html`)
      else expect(address).not.toMatch(/^(https?:)?\/\//)
    }
    expect([...loaded]).toContain(mapFrame())
    for (const link of container.querySelectorAll('.main--travel a[href]')) {
      expect(link.getAttribute('href')).toMatch(/^https:\/\/(place\.)?map\.kakao\.com\//)
      expect(link).toHaveAttribute('rel', 'noopener noreferrer')
      expect(link).toHaveAttribute('target', '_blank')
    }
  })
})
