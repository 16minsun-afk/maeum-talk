// 지도 칸(public/travel-map.html, travel-map.js)의 동작 검사.
// 실제 카카오 지도 대신 "무엇을 그리라고 했는지 적어 두는" 가짜 지도를 끼워 넣습니다.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it, vi } from 'vitest'

// 테스트는 frontend 폴더에서 실행됩니다.
const read = (name) => readFileSync(resolve(process.cwd(), 'public', name), 'utf-8')
const SCRIPT = read('travel-map.js')
const HTML = read('travel-map.html')
const KEY = 'a1'.repeat(16)

function fakeKakao() {
  const made = { maps: [], lines: [], overlays: [] }
  class LatLng {
    constructor(lat, lng) {
      Object.assign(this, { lat, lng })
    }
  }
  class LatLngBounds {
    points = []
    extend(point) {
      this.points.push(point)
    }
  }
  class Map {
    calls = []
    constructor(element, options) {
      Object.assign(this, { element, options })
      made.maps.push(this)
    }
    setBounds(bounds, ...paddings) {
      this.calls.push(['setBounds', bounds.points.map((point) => [point.lng, point.lat]), paddings])
    }
    relayout() {
      this.calls.push(['relayout'])
    }
    panTo(point) {
      this.calls.push(['panTo', point.lng, point.lat])
    }
  }
  class Shape {
    constructor(options) {
      this.options = options
      this.map = options.map
    }
    setMap(map) {
      this.map = map
    }
  }
  class Polyline extends Shape {
    constructor(options) {
      super(options)
      made.lines.push(this)
    }
  }
  class CustomOverlay extends Shape {
    constructor(options) {
      super(options)
      made.overlays.push(this)
    }
  }
  const kakao = { maps: { load: (callback) => callback(), LatLng, LatLngBounds, Map, Polyline, CustomOverlay } }
  return { kakao, made }
}

// 지도 칸 문서를 흉내 내고 스크립트를 실행합니다.
function boot() {
  document.head.innerHTML = ''
  document.body.innerHTML = '<div id="map"></div><p id="status" role="status">지도를 불러오는 중이에요…</p>'
  const handlers = {}
  vi.spyOn(window, 'addEventListener').mockImplementation((type, handler) => {
    handlers[type] = handler
  })
  // 테스트에서는 window.parent 가 window 자신입니다. 바깥 화면으로 보내는 쪽지를 모읍니다.
  const sent = []
  vi.spyOn(window, 'postMessage').mockImplementation((message, target) => {
    sent.push({ ...message, target })
  })
  ;(0, eval)(SCRIPT)
  const say = (data, source = window) => handlers.message({ data, source })
  const sdk = () => document.head.querySelector('script')
  const status = document.getElementById('status')
  const types = () => sent.map((message) => message.type)
  return { sent, say, sdk, status, types, handlers }
}

// 지도가 준비된 상태까지 진행합니다.
function ready() {
  const frame = boot()
  const { kakao, made } = fakeKakao()
  frame.say({ type: 'maeum-map:init', appKey: KEY })
  vi.stubGlobal('kakao', kakao)
  frame.sdk().onload()
  return { ...frame, made, map: made.maps[0] }
}

const stop = (name, x, y, kind = 'attraction') => ({ name, kind, x, y })
const VIEW = {
  active: 0,
  days: [
    {
      color: '#2f6f61',
      stops: [stop('바다전망대', 129.16, 35.158), stop('바다식당', 129.162, 35.16, 'meal'), stop('동백숲길', 129.152, 35.153)],
      legs: [
        { estimated: false, path: [[129.16, 35.158], [129.161, 35.159], [129.162, 35.16]] },
        { estimated: true, path: [[129.162, 35.16], [129.152, 35.153]] },
      ],
    },
    {
      color: '#c2571a',
      stops: [stop('언덕마을', 129.01, 35.097)],
      legs: [],
    },
  ],
  extras: [{ name: '강변공원', x: 129.118, y: 35.153 }],
}

// 지도에 올린 것 가운데 장소 단추만 고릅니다(단추는 문서가 아니라 지도 위에 올라갑니다).
const pinsOf = (made) =>
  made.overlays.map((overlay) => overlay.options.content).filter((node) => node.tagName === 'BUTTON')
const alive = (shapes) => shapes.filter((shape) => shape.map !== null)

describe('지도 칸 문서(travel-map.html)', () => {
  const page = new DOMParser().parseFromString(HTML, 'text/html')

  it('문서 안에 직접 쓴 스크립트나 스타일이 없다(보안 규칙이 막기 때문에 모두 파일로 둔다)', () => {
    for (const script of page.querySelectorAll('script')) {
      expect(script.getAttribute('src')).toBeTruthy()
      expect(script.textContent.trim()).toBe('')
    }
    expect(page.querySelector('style')).toBeNull()
    for (const element of page.querySelectorAll('*')) {
      for (const attribute of element.getAttributeNames()) {
        expect(attribute).not.toMatch(/^on/)
        expect(attribute).not.toBe('style')
      }
    }
  })

  it('불러오는 파일은 모두 같은 주소의 것이다(카카오 스크립트는 키를 받은 뒤에만 불러온다)', () => {
    const addresses = [...page.querySelectorAll('[src], [href]')].map(
      (element) => element.getAttribute('src') ?? element.getAttribute('href'),
    )
    expect(addresses.sort()).toEqual(['/travel-map.css', '/travel-map.js'])
    expect(HTML).not.toMatch(/https?:\/\/[^\s"']*kakao/)
  })

  it('카카오에는 주소의 앞부분(origin)만 알린다', () => {
    expect(page.querySelector('meta[name="referrer"]').getAttribute('content')).toBe('origin')
  })
})

describe('지도 칸 스크립트: 시작과 지도 키', () => {
  it('시작하면 바깥 화면에 준비됐다고 알리고, 키를 받기 전에는 카카오 스크립트를 불러오지 않는다', () => {
    const { sent, sdk } = boot()
    expect(sent).toEqual([{ type: 'maeum-map:hello', target: '*' }])
    expect(sdk()).toBeNull()
  })

  it('키를 받으면 카카오 지도 스크립트를 그 키로 불러온다', () => {
    const { say, sdk } = boot()
    say({ type: 'maeum-map:init', appKey: KEY })
    expect(sdk().getAttribute('src')).toBe(`https://dapi.kakao.com/v2/maps/sdk.js?appkey=${KEY}&autoload=false`)
  })

  it('키를 여러 번 받아도 스크립트는 한 번만 불러온다', () => {
    const { say } = boot()
    say({ type: 'maeum-map:init', appKey: KEY })
    say({ type: 'maeum-map:init', appKey: KEY })
    expect(document.head.querySelectorAll('script')).toHaveLength(1)
  })

  it.each([
    ['빈 값', ''],
    ['너무 짧은 값', 'abc'],
    ['주소처럼 생긴 값', 'abc&libraries=services#'.padEnd(32, 'x')],
    ['글자가 아닌 값', 1234567890123456],
    ['없는 값', undefined],
  ])('키의 모양이 이상하면(%s) 불러오지 않고 문제를 알린다', (_label, appKey) => {
    const { say, sdk, status, sent } = boot()
    say({ type: 'maeum-map:init', appKey })
    expect(sdk()).toBeNull()
    expect(status.hidden).toBe(false)
    expect(status.textContent).toBe('지도 키의 모양이 올바르지 않아요.')
    expect(sent[sent.length - 1]).toMatchObject({ type: 'maeum-map:error', code: 'key' })
  })

  it('카카오 스크립트를 받지 못하면 문제를 알린다', () => {
    const { say, sdk, status, sent } = boot()
    say({ type: 'maeum-map:init', appKey: KEY })
    sdk().onerror()
    expect(status.textContent).toContain('카카오 지도를 불러오지 못했어요.')
    expect(sent[sent.length - 1]).toMatchObject({ type: 'maeum-map:error', code: 'sdk' })
  })

  it('스크립트는 받았는데 지도 기능이 없으면 문제를 알린다', () => {
    const { say, sdk, sent } = boot()
    say({ type: 'maeum-map:init', appKey: KEY })
    vi.stubGlobal('kakao', undefined)
    sdk().onload()
    expect(sent[sent.length - 1]).toMatchObject({ type: 'maeum-map:error', code: 'sdk' })
  })

  it('지도를 만들다 오류가 나면 문제를 알린다', () => {
    const { say, sdk, sent } = boot()
    const { kakao } = fakeKakao()
    kakao.maps.Map = class {
      constructor() {
        throw new Error('boom')
      }
    }
    say({ type: 'maeum-map:init', appKey: KEY })
    vi.stubGlobal('kakao', kakao)
    sdk().onload()
    expect(sent[sent.length - 1]).toMatchObject({ type: 'maeum-map:error', code: 'map' })
  })

  it('지도가 만들어지면 안내 글을 숨기고 준비됐다고 알린다', () => {
    const { status, types, map } = ready()
    expect(status.hidden).toBe(true)
    expect(types()).toEqual(['maeum-map:hello', 'maeum-map:ready'])
    expect(map.element).toBe(document.getElementById('map'))
    // 카카오 지도의 좌표는 (위도, 경도) 순서입니다.
    expect(map.options.center).toMatchObject({ lat: 36.35, lng: 127.8 })
  })
})

describe('지도 칸 스크립트: 그리기', () => {
  it('장소마다 순서 번호가 적힌 단추를, 길마다 선을 그린다', () => {
    const { say, made } = ready()
    say({ type: 'maeum-map:show', view: VIEW })

    const pins = pinsOf(made)
    expect(pins.map((pin) => pin.textContent)).toEqual(['1', '2', '3', '1'])
    expect(pins.map((pin) => pin.title)).toEqual(['바다전망대', '바다식당', '동백숲길', '언덕마을'])
    expect(pins[0].getAttribute('aria-label')).toBe('1일차 1번째 바다전망대')
    expect(pins[0].type).toBe('button')
    expect(made.lines).toHaveLength(2)
    expect(made.lines[0].options.path.map((point) => [point.lng, point.lat])).toEqual(VIEW.days[0].legs[0].path)
  })

  it('단추는 그 장소의 좌표(위도, 경도 순서)에 올리고, 누를 수 있게 한다', () => {
    const { say, made, map } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const first = made.overlays[0]
    expect(first.options.position).toMatchObject({ lat: 35.158, lng: 129.16 })
    expect(first.options.map).toBe(map)
    expect(first.options.clickable).toBe(true)
  })

  it('어림한 구간은 점선으로, 길을 찾은 구간은 실선으로 그린다', () => {
    const { say, made } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    expect(made.lines.map((line) => line.options.strokeStyle)).toEqual(['solid', 'shortdash'])
  })

  it('식사·카페 자리는 모양을 달리하고, 보고 있지 않은 날은 흐리게 그린다', () => {
    const { say, made } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const all = pinsOf(made)

    expect(all.map((pin) => pin.className)).toEqual(['pin', 'pin pin--break', 'pin', 'pin pin--faded'])
    expect(all[0].style.background).toBe('rgb(47, 111, 97)')
    expect(all[3].style.background).toBe('rgb(194, 87, 26)')
  })

  it('지도는 보고 있는 날의 장소가 모두 보이게 맞춘다', () => {
    const { say, map } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const fits = map.calls.filter(([name]) => name === 'setBounds')
    expect(fits[fits.length - 1][1]).toEqual([
      [129.16, 35.158],
      [129.162, 35.16],
      [129.152, 35.153],
    ])
  })

  it('코스에 넣지 않은 후보는 작은 점으로 그리고, 누를 수 없다', () => {
    const { say, made } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const dots = made.overlays.map((overlay) => overlay.options.content).filter((node) => node.className === 'dot')
    expect(dots).toHaveLength(1)
    expect(dots[0].title).toBe('강변공원')
    expect(dots[0].tagName).toBe('DIV')
  })

  it('장소 이름에 HTML이 섞여 있어도 글자로만 넣는다', () => {
    const { say, made } = ready()
    const nasty = '<img src=x onerror="alert(1)">'
    const view = { ...VIEW, days: [{ ...VIEW.days[0], stops: [stop(nasty, 129.16, 35.158)], legs: [] }], extras: [] }
    say({ type: 'maeum-map:show', view })

    const pin = made.overlays[0].options.content
    expect(pin.title).toBe(nasty)
    expect(pin.querySelector('img')).toBeNull()
    expect(pin.children).toHaveLength(0)
  })

  it('다시 그릴 때는 앞서 그린 것을 지운다', () => {
    const { say, made } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const before = [...made.overlays, ...made.lines]
    say({ type: 'maeum-map:show', view: { ...VIEW, active: 1 } })

    expect(alive(before)).toHaveLength(0)
    expect(alive(made.overlays)).toHaveLength(5)
    expect(alive(made.lines)).toHaveLength(2)
  })

  it('지도가 준비되기 전에 받은 그림은 기억해 두었다가 준비되면 그린다', () => {
    const frame = boot()
    const { kakao, made } = fakeKakao()
    frame.say({ type: 'maeum-map:init', appKey: KEY })
    frame.say({ type: 'maeum-map:show', view: VIEW })
    expect(made.overlays).toHaveLength(0)

    vi.stubGlobal('kakao', kakao)
    frame.sdk().onload()
    expect(made.overlays).toHaveLength(5)
  })

  it('좌표나 색이 이상한 자료는 건너뛰거나 기본값으로 바꾼다', () => {
    const { say, made } = ready()
    const view = {
      active: 0,
      days: [
        {
          color: 'red; background: url(https://example.com)',
          stops: [stop('좌표 없음', null, 35.1), stop('글자 좌표', '129.1', '35.1'), stop('정상', 129.1, 35.1)],
          legs: [{ estimated: false, path: [[129.1, 35.1], ['x', 'y'], null] }, { estimated: false }],
        },
      ],
    }
    say({ type: 'maeum-map:show', view })

    expect(made.overlays).toHaveLength(1)
    expect(made.overlays[0].options.content.style.background).toBe('rgb(47, 111, 97)')
    // 점이 둘 이상 남지 않은 선은 그리지 않습니다.
    expect(made.lines).toHaveLength(0)
  })

  it.each([
    ['빈 그림', undefined],
    ['날짜 목록이 없는 그림', { active: 0 }],
    ['장소가 하나도 없는 그림', { active: 0, days: [{ color: '#2f6f61', stops: [], legs: [] }], extras: [] }],
  ])('%s을 받아도 멈추지 않는다', (_label, view) => {
    const { say, map } = ready()
    expect(() => say({ type: 'maeum-map:show', view })).not.toThrow()
    expect(map.calls.filter(([name]) => name === 'setBounds')).toHaveLength(0)
  })
})

describe('지도 칸 스크립트: 누르기와 쪽지', () => {
  it('장소 단추를 누르면 몇 일차 몇 번째인지만 바깥 화면에 알린다', () => {
    const { say, made, sent } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    made.overlays[2].options.content.click()
    made.overlays[3].options.content.click()

    expect(sent.slice(-2)).toEqual([
      { type: 'maeum-map:pick', day: 0, stop: 2, target: '*' },
      { type: 'maeum-map:pick', day: 1, stop: 0, target: '*' },
    ])
  })

  it('바깥 화면이 장소를 가리키면 그 단추를 강조하고 지도를 그쪽으로 옮긴다', () => {
    const { say, made, map } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    say({ type: 'maeum-map:focus', day: 0, stop: 1 })

    const marked = () => pinsOf(made).map((pin) => pin.classList.contains('pin--focus'))
    expect(marked()).toEqual([false, true, false, false])
    expect(map.calls[map.calls.length - 1]).toEqual(['panTo', 129.162, 35.16])

    // 다른 장소를 가리키면 앞의 강조는 지웁니다.
    say({ type: 'maeum-map:focus', day: 1, stop: 0 })
    expect(marked()).toEqual([false, false, false, true])
    expect(map.calls[map.calls.length - 1]).toEqual(['panTo', 129.01, 35.097])
  })

  it('없는 장소를 가리켜도 멈추지 않는다', () => {
    const { say, map } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    const before = map.calls.length
    expect(() => say({ type: 'maeum-map:focus', day: 5, stop: 9 })).not.toThrow()
    expect(() => say({ type: 'maeum-map:focus', day: '0', stop: 1 })).not.toThrow()
    expect(map.calls).toHaveLength(before)
  })

  it('바깥 화면이 아닌 곳에서 온 쪽지는 받지 않는다', () => {
    const { say, sdk } = boot()
    say({ type: 'maeum-map:init', appKey: KEY }, {})
    say({ type: 'maeum-map:init', appKey: KEY }, null)
    expect(sdk()).toBeNull()
  })

  it.each([
    ['빈 쪽지', null],
    ['글자', 'maeum-map:init'],
    ['종류가 없는 쪽지', { appKey: KEY }],
    ['다른 머리말', { type: 'init', appKey: KEY }],
    ['모르는 종류', { type: 'maeum-map:eval', code: 'alert(1)' }],
  ])('모르는 쪽지(%s)는 무시한다', (_label, data) => {
    const { say, sdk, sent } = boot()
    expect(() => say(data)).not.toThrow()
    expect(sdk()).toBeNull()
    expect(sent).toHaveLength(1)
  })

  it('바깥 화면으로 보내는 쪽지에는 종류와 번호, 오류 종류만 담는다', () => {
    const { say, made, sent } = ready()
    say({ type: 'maeum-map:show', view: VIEW })
    made.overlays[0].options.content.click()
    for (const message of sent) {
      expect(Object.keys(message).every((key) => ['type', 'day', 'stop', 'code', 'target'].includes(key))).toBe(true)
    }
  })
})

describe('지도 칸 스크립트: 크기', () => {
  function resizeTo(width, height) {
    const element = document.getElementById('map')
    Object.defineProperty(element, 'clientWidth', { value: width, configurable: true })
    Object.defineProperty(element, 'clientHeight', { value: height, configurable: true })
  }

  it('다른 탭을 보다 돌아와 칸이 다시 보이면 지도를 다시 맞춘다', () => {
    const { say, map, handlers } = ready() // 처음에는 크기가 0(보이지 않음)
    say({ type: 'maeum-map:show', view: VIEW })
    const before = map.calls.length

    resizeTo(600, 380)
    handlers.resize()
    expect(map.calls.slice(before).map(([name]) => name)).toEqual(['relayout', 'setBounds'])
  })

  // 코스를 그리고 칸이 보이는 상태(600x380)까지 진행합니다.
  function shown() {
    const frame = ready()
    frame.say({ type: 'maeum-map:show', view: VIEW })
    resizeTo(600, 380)
    frame.handlers.resize()
    const touch = (type, target = document.getElementById('map')) =>
      target.dispatchEvent(new Event(type, { bubbles: true }))
    // 창 크기를 바꾼 뒤에 지도에 무엇을 시켰는지 돌려줍니다.
    const afterResize = (width, height) => {
      const before = frame.map.calls.length
      resizeTo(width, height)
      frame.handlers.resize()
      return frame.map.calls.slice(before).map(([name]) => name)
    }
    return { ...frame, touch, afterResize }
  }

  it('창 크기가 바뀌면 코스가 다시 한눈에 들어오게 맞춘다', () => {
    // 실제 카카오 지도는 크기만 스스로 맞추고 보이는 자리는 왼쪽 위에 붙여 두어서, 코스가 칸 밖으로 밀립니다.
    const { afterResize } = shown()
    expect(afterResize(300, 300)).toEqual(['relayout', 'setBounds'])
    expect(afterResize(763, 380)).toEqual(['relayout', 'setBounds'])
  })

  it('크기가 그대로면 아무것도 하지 않는다', () => {
    const { afterResize } = shown()
    expect(afterResize(600, 380)).toEqual([])
  })

  it.each([
    ['지도를 끌거나 누른 뒤', 'pointerdown'],
    ['휠로 확대·축소한 뒤', 'wheel'],
  ])('%s에는 창 크기가 바뀌어도 보던 자리를 건드리지 않는다', (_label, type) => {
    const { touch, afterResize } = shown()
    touch(type)
    expect(afterResize(300, 300)).toEqual([])
  })

  it('지도 안쪽 요소에서 일어난 조작도 알아챈다', () => {
    const { touch, afterResize } = shown()
    const tile = document.getElementById('map').appendChild(document.createElement('div'))
    touch('pointerdown', tile)
    expect(afterResize(300, 300)).toEqual([])
  })

  it('번호 동그라미를 누른 것은 지도를 움직인 것으로 치지 않는다', () => {
    const { touch, afterResize } = shown()
    const pin = document.getElementById('map').appendChild(document.createElement('button'))
    pin.className = 'pin'
    touch('pointerdown', pin)
    expect(afterResize(300, 300)).toEqual(['relayout', 'setBounds'])
  })

  it('목록에서 장소를 골라 보던 중에는 창 크기가 바뀌어도 그 자리를 그대로 둔다', () => {
    const { say, afterResize } = shown()
    say({ type: 'maeum-map:focus', day: 0, stop: 1 })
    expect(afterResize(300, 300)).toEqual([])
  })

  it('코스를 새로 그리면 다시 크기에 맞추기 시작한다', () => {
    const { say, touch, afterResize } = shown()
    touch('pointerdown')
    say({ type: 'maeum-map:show', view: { ...VIEW, active: 1 } })
    expect(afterResize(300, 300)).toEqual(['relayout', 'setBounds'])
  })

  it('지도를 움직였더라도, 다른 탭을 보다 돌아오면 다시 맞춘다', () => {
    const { touch, afterResize } = shown()
    touch('wheel')
    expect(afterResize(0, 0)).toEqual([])
    expect(afterResize(600, 380)).toEqual(['relayout', 'setBounds'])
  })
})
