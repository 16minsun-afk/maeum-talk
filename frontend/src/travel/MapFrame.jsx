import { useCallback, useEffect, useRef, useState } from 'react'

import { MAP_FRAME_PATH, MAP_MESSAGE_PREFIX, mapFrameOrigin } from './mapView.js'

// 카카오 지도를 보여 주는 '지도 칸'
//
// 카카오 지도 스크립트는 다른 회사가 만든 코드입니다. 그래서 마음톡 화면에 직접 넣지 않고,
// 이 화면과 '주소가 다른' 칸(iframe)에 따로 넣습니다(mapView.js 의 mapFrameOrigin 설명 참고).
// - 주소가 다르면 브라우저가 서로의 내용을 읽지 못하게 막습니다.
//   그래서 그 칸의 스크립트는 이 화면의 내용(상담 대화 등)을 읽을 수 없습니다.
// - 이 화면이 칸에 보내는 것: 지도 키, 그릴 장소의 이름·좌표, 길의 좌표
// - 칸이 이 화면에 보내는 것: "준비됨 / 실패 / 몇 일차 몇 번째 장소를 눌렀음" 뿐
//
// 칸에서 오는 쪽지는 믿을 수 없는 자료로 다룹니다(종류와 숫자만 확인해서 씁니다).

// 이 시간 안에 지도가 준비되지 않으면 불러오지 못한 것으로 봅니다.
const READY_TIMEOUT_MS = 20000
const PREFIX = MAP_MESSAGE_PREFIX

export default function MapFrame({ appKey, view, focus, onPick }) {
  const frameRef = useRef(null)
  const [state, setState] = useState('loading') // loading | ready | error
  // 지도 칸의 주소(이 화면과 다른 주소). 없으면 지도를 보여 주지 않습니다.
  const [frameOrigin] = useState(() => mapFrameOrigin())

  const post = useCallback(
    (message) => {
      // 받는 쪽의 주소를 정해서 보냅니다. 칸 안의 문서가 우리 지도 칸이 아니면 쪽지가 전달되지 않습니다.
      if (frameOrigin) frameRef.current?.contentWindow?.postMessage(message, frameOrigin)
    },
    [frameOrigin],
  )

  const sendKey = useCallback(() => post({ type: `${PREFIX}init`, appKey }), [post, appKey])

  useEffect(() => {
    function onMessage(event) {
      const frame = frameRef.current
      // 우리 지도 칸에서, 지도 칸의 주소로 온 쪽지만 받습니다.
      if (!frame || event.source !== frame.contentWindow || event.origin !== frameOrigin) return
      const data = event.data
      if (!data || typeof data.type !== 'string' || !data.type.startsWith(PREFIX)) return
      const type = data.type.slice(PREFIX.length)
      if (type === 'hello') sendKey()
      else if (type === 'ready') setState('ready')
      else if (type === 'error') setState('error')
      else if (type === 'pick' && Number.isInteger(data.day) && Number.isInteger(data.stop)) {
        onPick?.(data.day, data.stop)
      }
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [sendKey, onPick, frameOrigin])

  useEffect(() => {
    const timer = setTimeout(() => setState((current) => (current === 'loading' ? 'error' : current)), READY_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [])

  useEffect(() => {
    if (state === 'ready') post({ type: `${PREFIX}show`, view })
  }, [state, view, post])

  useEffect(() => {
    if (state === 'ready' && focus) post({ type: `${PREFIX}focus`, day: focus.day, stop: focus.stop })
  }, [state, focus, post])

  if (!frameOrigin) {
    return (
      <div className="map map--off">
        <p className="map__problem" role="alert">
          지도는 주소창의 주소가 localhost 나 127.0.0.1 로 시작할 때만 볼 수 있어요. 아래 일정표는 그대로 쓸 수
          있어요.
        </p>
      </div>
    )
  }

  return (
    <div className="map">
      <iframe
        ref={frameRef}
        className="map__frame"
        title="카카오 지도"
        src={`${frameOrigin}${MAP_FRAME_PATH}`}
        // 칸 안에서 할 수 있는 일을 줄여 둡니다.
        // - allow-scripts: 지도 스크립트 실행
        // - allow-popups…: 지도의 카카오 로고를 눌러 카카오맵을 새 창으로 열기
        // - allow-same-origin: 칸이 '자기 주소'로 동작하게 합니다. 칸의 주소가 이 화면과 달라서,
        //   이 값을 줘도 칸 안의 스크립트가 이 화면을 읽을 수는 없습니다.
        // 주지 않는 것: 이 화면을 다른 곳으로 보내기(allow-top-navigation), 양식 제출(allow-forms), 알림창 등
        sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
        referrerPolicy="origin"
        onLoad={sendKey}
      />
      {state === 'error' && (
        <p className="map__problem" role="alert">
          지도를 불러오지 못했어요. 인터넷 연결과 카카오디벨로퍼스의 JavaScript 키를 확인해 주세요. 지도는{' '}
          {frameOrigin} 주소에서 불러오므로, 이 주소도 &lsquo;JavaScript SDK 도메인&rsquo;에 등록되어 있어야 해요.
          아래 일정표는 그대로 쓸 수 있어요.
        </p>
      )}
    </div>
  )
}
