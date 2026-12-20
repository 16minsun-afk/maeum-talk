// 여행 탭 '지도 칸'(travel-map.html) 안에서만 도는 스크립트.
//
// 하는 일
// 1. 바깥 화면(마음톡)에서 지도 키를 받아 카카오 지도 스크립트를 불러옵니다.
// 2. 바깥 화면이 보내 준 장소와 길을 지도에 그립니다.
// 3. 지도에서 장소를 누르면 "몇 일차 몇 번째"인지만 바깥 화면에 알려 줍니다.
//
// 이 칸은 바깥 화면과 '주소가 다른' 문서라서(localhost ↔ 127.0.0.1) 바깥 화면의 내용을 볼 수 없고,
// 이 칸의 보안 규칙(CSP) 때문에 스크립트로 어떤 서버에도 자료를 보낼 수 없습니다.
// 바깥 화면과는 아래 쪽지만 주고받습니다.
//   받는 쪽지: maeum-map:init { appKey } / maeum-map:show { view } / maeum-map:focus { day, stop }
//   보내는 쪽지: maeum-map:hello / maeum-map:ready / maeum-map:error { code } / maeum-map:pick { day, stop }
;(function () {
  'use strict'

  var PREFIX = 'maeum-map:'
  var SDK_URL = 'https://dapi.kakao.com/v2/maps/sdk.js'
  var KEY_SHAPE = /^[A-Za-z0-9]{16,128}$/
  var COLOR_SHAPE = /^#[0-9a-fA-F]{6}$/
  // 처음에는 우리나라 전체가 보이게 합니다.
  var KOREA_CENTER = [127.8, 36.35]
  var KOREA_LEVEL = 13
  var MESSAGES = {
    key: '지도 키의 모양이 올바르지 않아요.',
    sdk: '카카오 지도를 불러오지 못했어요. 인터넷 연결과 JavaScript 키, 등록한 주소를 확인해 주세요.',
    map: '지도를 그리지 못했어요.',
  }

  var mapElement = document.getElementById('map')
  var statusElement = document.getElementById('status')
  var maps = null // window.kakao.maps
  var map = null
  var requested = false
  var drawn = [] // 지도에 올린 것들(다시 그릴 때 지웁니다)
  var pins = {} // "일차:순서" → 번호 동그라미
  var bounds = null
  var lastView = null
  var lastFocus = null
  var lastShape = '' // 지도 칸의 크기("너비x높이"). 보이지 않을 때는 ''
  // 사용자가 지도를 직접 움직였거나(끌기·확대) 목록에서 장소를 골라 그 자리를 보고 있는지
  var adjusted = false

  function tell(type, extra) {
    var message = { type: PREFIX + type }
    for (var key in extra || {}) message[key] = extra[key]
    // 받는 쪽지에는 번호와 오류 종류만 담깁니다.
    window.parent.postMessage(message, '*')
  }

  function fail(code) {
    statusElement.hidden = false
    statusElement.textContent = MESSAGES[code] || MESSAGES.sdk
    tell('error', { code: code })
  }

  function latLng(x, y) {
    return new maps.LatLng(y, x)
  }

  function finite(value) {
    return typeof value === 'number' && isFinite(value)
  }

  function loadSdk(appKey) {
    if (requested) return
    requested = true
    if (typeof appKey !== 'string' || !KEY_SHAPE.test(appKey)) {
      fail('key')
      return
    }
    var script = document.createElement('script')
    // autoload=false: 스크립트가 다 내려온 뒤 kakao.maps.load() 로 직접 시작합니다(나중에 끼워 넣는 방식).
    script.src = SDK_URL + '?appkey=' + encodeURIComponent(appKey) + '&autoload=false'
    script.async = true
    script.onerror = function () {
      fail('sdk')
    }
    script.onload = function () {
      var kakao = window.kakao
      if (!kakao || !kakao.maps || typeof kakao.maps.load !== 'function') {
        fail('sdk')
        return
      }
      kakao.maps.load(function () {
        try {
          maps = kakao.maps
          map = new maps.Map(mapElement, {
            center: latLng(KOREA_CENTER[0], KOREA_CENTER[1]),
            level: KOREA_LEVEL,
          })
        } catch {
          fail('map')
          return
        }
        lastShape = shapeOf()
        statusElement.hidden = true
        tell('ready')
        if (lastView) draw(lastView)
      })
    }
    document.head.appendChild(script)
  }

  function clear() {
    for (var index = 0; index < drawn.length; index++) drawn[index].setMap(null)
    drawn = []
    pins = {}
  }

  // 그날 코스가 한눈에 들어오게 맞춥니다.
  function fit() {
    if (map && bounds) map.setBounds(bounds, 48, 48, 48, 48)
    adjusted = false
  }

  function draw(view) {
    lastView = view
    if (!map || !view || !Array.isArray(view.days)) return
    clear()
    bounds = new maps.LatLngBounds()
    var any = false
    function reach(position) {
      bounds.extend(position)
      any = true
    }

    view.days.forEach(function (day, dayIndex) {
      var color = COLOR_SHAPE.test(day.color) ? day.color : '#2f6f61'
      var faded = finite(view.active) && view.active !== dayIndex

      ;(day.legs || []).forEach(function (leg) {
        var path = []
        ;(leg.path || []).forEach(function (pair) {
          if (Array.isArray(pair) && finite(pair[0]) && finite(pair[1])) path.push(latLng(pair[0], pair[1]))
        })
        if (path.length < 2) return
        drawn.push(
          new maps.Polyline({
            map: map,
            path: path,
            strokeWeight: faded ? 3 : 5,
            strokeColor: color,
            strokeOpacity: faded ? 0.3 : 0.85,
            // 직선거리로 어림한 구간은 점선으로 그립니다.
            strokeStyle: leg.estimated ? 'shortdash' : 'solid',
          }),
        )
      })

      ;(day.stops || []).forEach(function (stop, stopIndex) {
        if (!finite(stop.x) || !finite(stop.y)) return
        var position = latLng(stop.x, stop.y)
        var pin = document.createElement('button')
        pin.type = 'button'
        pin.className = 'pin' + (stop.kind === 'attraction' ? '' : ' pin--break') + (faded ? ' pin--faded' : '')
        pin.style.background = color
        // 장소 이름은 글자 그대로만 넣습니다(HTML로 해석하지 않습니다).
        pin.textContent = String(stopIndex + 1)
        pin.title = String(stop.name)
        pin.setAttribute('aria-label', dayIndex + 1 + '일차 ' + (stopIndex + 1) + '번째 ' + stop.name)
        pin.addEventListener('click', function () {
          tell('pick', { day: dayIndex, stop: stopIndex })
        })
        pins[dayIndex + ':' + stopIndex] = pin
        drawn.push(
          new maps.CustomOverlay({
            map: map,
            position: position,
            content: pin,
            xAnchor: 0.5,
            yAnchor: 0.5,
            zIndex: faded ? 1 : 3,
            clickable: true,
          }),
        )
        if (!faded) reach(position)
      })
    })

    ;(view.extras || []).forEach(function (place) {
      if (!finite(place.x) || !finite(place.y)) return
      var dot = document.createElement('div')
      dot.className = 'dot'
      dot.title = String(place.name)
      drawn.push(
        new maps.CustomOverlay({ map: map, position: latLng(place.x, place.y), content: dot, zIndex: 0 }),
      )
    })

    if (!any) bounds = null
    fit()
    if (lastFocus) focus(lastFocus.day, lastFocus.stop, false)
  }

  function focus(day, stop, move) {
    lastFocus = { day: day, stop: stop }
    for (var key in pins) pins[key].classList.remove('pin--focus')
    var pin = pins[day + ':' + stop]
    if (!pin || !map || !lastView) return
    pin.classList.add('pin--focus')
    var target = lastView.days[day] && lastView.days[day].stops[stop]
    if (move && target && finite(target.x) && finite(target.y)) {
      map.panTo(latLng(target.x, target.y))
      adjusted = true
    }
  }

  window.addEventListener('message', function (event) {
    // 바깥 화면(이 칸을 품은 마음톡)에서 온 쪽지만 받습니다.
    if (event.source !== window.parent) return
    var data = event.data
    if (!data || typeof data.type !== 'string' || data.type.indexOf(PREFIX) !== 0) return
    var type = data.type.slice(PREFIX.length)
    if (type === 'init') loadSdk(data.appKey)
    else if (type === 'show') {
      lastFocus = null
      draw(data.view)
    } else if (type === 'focus' && finite(data.day) && finite(data.stop)) focus(data.day, data.stop, true)
  })

  function shapeOf() {
    var width = mapElement.clientWidth
    var height = mapElement.clientHeight
    return width > 0 && height > 0 ? width + 'x' + height : ''
  }

  // 사용자가 지도를 직접 만졌는지 적어 둡니다(번호 동그라미를 누른 것은 빼고).
  function touched(event) {
    var target = event.target
    if (target && typeof target.closest === 'function' && target.closest('.pin')) return
    adjusted = true
  }
  mapElement.addEventListener('pointerdown', touched, true)
  mapElement.addEventListener('wheel', touched, { capture: true, passive: true })

  // 지도 칸의 크기가 바뀌면 코스가 다시 한눈에 들어오게 맞춥니다.
  // - 다른 탭을 보다가 돌아오면 칸의 크기가 0에서 다시 커집니다.
  // - 창 크기를 바꾸면 카카오 지도는 크기만 스스로 맞추고, 보이는 자리는 왼쪽 위에 붙은 채로 둡니다.
  //   그래서 코스가 한쪽으로 쏠리거나 칸 밖으로 밀립니다(2026-12-20 실제 지도에서 확인).
  // 사용자가 지도를 직접 움직여 보던 중이면 그 자리를 건드리지 않습니다.
  window.addEventListener('resize', function () {
    var shape = shapeOf()
    if (map && shape && shape !== lastShape && (!lastShape || !adjusted)) {
      map.relayout()
      fit()
    }
    lastShape = shape
  })

  // 준비됐다고 알립니다. 바깥 화면이 이 쪽지를 받고 지도 키를 보내 줍니다.
  tell('hello')
})()
