import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, streamChat } from '../api/client.js'
import { HISTORY_TO_SEND, IMAGE_ONLY_NOTE } from '../constants.js'

// 대화 상태를 관리합니다.
//
// 대화는 이 화면의 메모리(React state)에만 둡니다. localStorage 같은 저장소에 쓰지 않으므로
// 화면을 새로 고치면 사라집니다. 서버도 대화를 기억하지 않아서, 요청할 때마다 지난 대화를 함께 보냅니다.
//
// 목록에 들어가는 항목은 세 가지입니다.
//   { role: 'user',      text, image: { url, name } | null, file }
//   { role: 'assistant', text, state: 'streaming' | 'done' | 'error' | 'stopped', stage, error, meta }
//   { role: 'crisis',    headline, body, hotlines }   ← 위기 신호가 보였을 때 답변보다 먼저 넣는 안내

const MSG_OFFLINE = '서버에 연결할 수 없어요. 백엔드 서버가 켜져 있는지 확인한 뒤 다시 시도해 주세요.'
const MSG_CUT = '답변이 중간에 끊겼어요. 다시 시도해 주세요.'

let counter = 0
const newId = () => `m${++counter}`

// 지난 대화를 서버에 보낼 모양으로 바꿉니다(안내 카드와 실패한 답변은 뺍니다).
export function toHistory(messages) {
  return messages
    .filter((m) => (m.role === 'user' || m.role === 'assistant') && m.state !== 'error')
    .map((m) => ({ role: m.role, content: m.text || (m.image ? IMAGE_ONLY_NOTE : '') }))
    .filter((m) => m.content.trim() !== '')
    .slice(-HISTORY_TO_SEND)
}

function revokeImages(messages) {
  for (const message of messages) {
    if (message.image?.url) URL.revokeObjectURL(message.image.url)
  }
}

export function useChat() {
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  // 이벤트가 연달아 도착해도 항상 최신 목록을 보도록, 목록을 ref에도 함께 둡니다.
  const messagesRef = useRef([])
  const busyRef = useRef(false)
  const controllerRef = useRef(null)

  const update = useCallback((change) => {
    messagesRef.current = change(messagesRef.current)
    setMessages(messagesRef.current)
  }, [])

  const run = useCallback(
    async (user, earlier, isRetry) => {
      const assistantId = newId()
      const placeholder = { id: assistantId, role: 'assistant', text: '', state: 'streaming', stage: 'thinking' }
      update((list) => (isRetry ? [...list, placeholder] : [...list, user, placeholder]))

      const patch = (changes) =>
        update((list) =>
          list.map((m) => (m.id === assistantId ? { ...m, ...(typeof changes === 'function' ? changes(m) : changes) } : m)),
        )

      const controller = new AbortController()
      controllerRef.current = controller
      busyRef.current = true
      setBusy(true)
      let finished = false
      let cardShown = false

      const onEvent = (event) => {
        if (controller.signal.aborted) return
        if (event.type === 'safety') {
          // 글과 이미지 양쪽에서 신호가 잡혀도 안내 카드는 한 번만 보여 줍니다.
          if (!event.crisis || cardShown) return
          cardShown = true
          // 상담 전화 안내를 답변 '앞'에 끼워 넣습니다.
          const card = {
            id: newId(),
            role: 'crisis',
            headline: event.headline,
            body: event.body,
            hotlines: event.hotlines ?? [],
          }
          update((list) => {
            const at = list.findIndex((m) => m.id === assistantId)
            return [...list.slice(0, at), card, ...list.slice(at)]
          })
        } else if (event.type === 'status') {
          patch({ stage: event.stage })
        } else if (event.type === 'delta') {
          patch((m) => ({ text: m.text + event.text }))
        } else if (event.type === 'done') {
          finished = true
          patch({ text: event.reply, state: 'done', meta: event.meta })
        } else if (event.type === 'error') {
          finished = true
          patch({ state: 'error', error: event.message })
        }
      }

      try {
        await streamChat({
          message: user.text,
          history: toHistory(earlier),
          image: user.file ?? null,
          signal: controller.signal,
          onEvent,
        })
        if (!finished) patch({ state: 'error', error: MSG_CUT })
      } catch (error) {
        if (controller.signal.aborted) {
          patch({ state: 'stopped' })
        } else if (error instanceof ApiError) {
          patch({ state: 'error', error: error.message })
        } else {
          patch({ state: 'error', error: MSG_OFFLINE })
        }
      } finally {
        if (controllerRef.current === controller) controllerRef.current = null
        busyRef.current = false
        setBusy(false)
      }
    },
    [update],
  )

  // 새 메시지를 보냅니다. file 은 함께 보낼 이미지(없으면 null).
  const send = useCallback(
    (text, file = null) => {
      const trimmed = text.trim()
      if (busyRef.current || (!trimmed && !file)) return false
      const user = {
        id: newId(),
        role: 'user',
        text: trimmed,
        file,
        image: file ? { url: URL.createObjectURL(file), name: file.name } : null,
      }
      run(user, messagesRef.current, false)
      return true
    },
    [run],
  )

  // 실패한 마지막 답변을 다시 요청합니다(사용자 메시지는 그대로 둡니다).
  const retry = useCallback(() => {
    if (busyRef.current) return
    const list = messagesRef.current
    const last = list[list.length - 1]
    if (!last || last.role !== 'assistant' || last.state !== 'error') return
    const userIndex = list.findLastIndex((m) => m.role === 'user')
    if (userIndex === -1) return
    const earlier = list.slice(0, userIndex)
    const user = list[userIndex]
    update(() => [...earlier, user])
    run(user, earlier, true)
  }, [run, update])

  // 답변을 만드는 도중에 멈춥니다. 서버와의 연결을 끊으면 모델도 멈춥니다.
  const stop = useCallback(() => {
    controllerRef.current?.abort()
  }, [])

  // 대화를 모두 지우고 처음부터 다시 시작합니다.
  const reset = useCallback(() => {
    controllerRef.current?.abort()
    revokeImages(messagesRef.current)
    update(() => [])
  }, [update])

  useEffect(
    () => () => {
      controllerRef.current?.abort()
      revokeImages(messagesRef.current)
    },
    [],
  )

  return { messages, busy, send, retry, stop, reset }
}
