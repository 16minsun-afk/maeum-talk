import { act, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import MapFrame from './MapFrame.jsx'
import { mapViewOf } from './mapView.js'
import { JS_KEY, samplePlan } from '../test/travelFixtures.js'

const VIEW = mapViewOf(samplePlan(), 0)
// 테스트용 화면의 주소는 http://localhost:3000 이라서, 지도 칸은 '다른 이름'인 이 주소에서 열립니다.
const FRAME_ORIGIN = 'http://127.0.0.1:3000'

// 지도 칸이 쪽지를 보낸 것처럼 흉내 냅니다. origin: 쪽지를 보낸 문서의 주소
function frameSays(data, origin = FRAME_ORIGIN) {
  const frame = screen.getByTitle('카카오 지도')
  act(() => {
    const event = new Event('message')
    Object.assign(event, { data, source: frame.contentWindow, origin })
    window.dispatchEvent(event)
  })
}

// 주소창의 주소가 바뀐 것처럼 흉내 냅니다.
function openedAt(url) {
  vi.spyOn(window, 'location', 'get').mockReturnValue(new URL(url))
}

describe('지도 칸을 품는 쪽(MapFrame)', () => {
  it('20초 안에 지도가 준비되지 않으면 불러오지 못했다고 알린다', () => {
    vi.useFakeTimers()
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    expect(screen.queryByRole('alert')).toBeNull()

    act(() => vi.advanceTimersByTime(19000))
    expect(screen.queryByRole('alert')).toBeNull()
    act(() => vi.advanceTimersByTime(1500))
    expect(screen.getByRole('alert')).toHaveTextContent('지도를 불러오지 못했어요.')
  })

  it('준비됐다는 쪽지를 받았으면 시간이 지나도 문제로 보지 않는다', () => {
    vi.useFakeTimers()
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    frameSays({ type: 'maeum-map:ready' })

    act(() => vi.advanceTimersByTime(60000))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('문제를 알릴 때 카카오에 등록해야 하는 지도 칸의 주소를 함께 보여 준다', () => {
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    frameSays({ type: 'maeum-map:error', code: 'sdk' })
    expect(screen.getByRole('alert')).toHaveTextContent(FRAME_ORIGIN)
    expect(screen.getByRole('alert')).toHaveTextContent('JavaScript SDK 도메인')
  })

  it('지도 칸은 이 화면과 다른 주소(localhost ↔ 127.0.0.1)에서 연다', () => {
    expect(window.location.origin).toBe('http://localhost:3000')
    const { unmount } = render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    expect(screen.getByTitle('카카오 지도')).toHaveAttribute('src', 'http://127.0.0.1:3000/travel-map.html')
    unmount()

    openedAt('http://127.0.0.1:8000/')
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    expect(screen.getByTitle('카카오 지도')).toHaveAttribute('src', 'http://localhost:8000/travel-map.html')
  })

  it('지도 칸을 떼어 놓을 주소가 없으면 칸을 만들지 않고 까닭을 알린다', () => {
    openedAt('http://[::1]:8000/')
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    expect(document.querySelector('iframe')).toBeNull()
    expect(screen.getByRole('alert')).toHaveTextContent('localhost 나 127.0.0.1 로 시작할 때만')
  })

  it('지도 키와 그릴 것은 지도 칸의 주소로만 보낸다', () => {
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} />)
    const targets = []
    vi.spyOn(screen.getByTitle('카카오 지도').contentWindow, 'postMessage').mockImplementation((message, target) => {
      targets.push([message.type, target])
    })
    frameSays({ type: 'maeum-map:hello' })
    frameSays({ type: 'maeum-map:ready' })

    expect(targets).toEqual([
      ['maeum-map:init', FRAME_ORIGIN],
      ['maeum-map:show', FRAME_ORIGIN],
    ])
  })

  it('지도 칸의 주소가 아닌 곳에서 온 쪽지는 받지 않는다', () => {
    const onPick = vi.fn()
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} onPick={onPick} />)
    const sent = vi.spyOn(screen.getByTitle('카카오 지도').contentWindow, 'postMessage').mockImplementation(() => {})

    // 칸 안의 문서가 다른 곳으로 바뀌었거나, 이 화면과 같은 주소의 문서인 경우
    for (const origin of ['https://evil.example.com', 'null', window.location.origin, '']) {
      frameSays({ type: 'maeum-map:hello' }, origin)
      frameSays({ type: 'maeum-map:pick', day: 0, stop: 0 }, origin)
      frameSays({ type: 'maeum-map:error', code: 'sdk' }, origin)
    }
    expect(sent).not.toHaveBeenCalled()
    expect(onPick).not.toHaveBeenCalled()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('화면에서 사라지면 쪽지를 더 받지 않는다', () => {
    const onPick = vi.fn()
    const { unmount } = render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} onPick={onPick} />)
    const source = screen.getByTitle('카카오 지도').contentWindow
    unmount()

    const event = new Event('message')
    Object.assign(event, { data: { type: 'maeum-map:pick', day: 0, stop: 0 }, source, origin: FRAME_ORIGIN })
    window.dispatchEvent(event)
    expect(onPick).not.toHaveBeenCalled()
  })

  it('장소를 눌렀다는 쪽지를 받으면 몇 일차 몇 번째인지 알려 준다', () => {
    const onPick = vi.fn()
    render(<MapFrame appKey={JS_KEY} view={VIEW} focus={null} onPick={onPick} />)
    frameSays({ type: 'maeum-map:pick', day: 1, stop: 0 })
    frameSays({ type: 'maeum-map:pick', day: 1.5, stop: 0 })
    frameSays({ type: 'maeum-map:pick', day: '1', stop: 0 })
    expect(onPick.mock.calls).toEqual([[1, 0]])
  })
})
