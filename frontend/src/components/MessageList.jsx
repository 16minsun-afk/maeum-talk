import { useEffect, useRef } from 'react'

import CrisisCard from './CrisisCard.jsx'
import MessageBubble from './MessageBubble.jsx'

export default function MessageList({ messages, onRetry }) {
  const endRef = useRef(null)

  // 새 글이 생기면 맨 아래가 보이도록 내려 줍니다.
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' })
  }, [messages])

  const last = messages[messages.length - 1]
  return (
    <div className="messages" role="log" aria-label="대화 내용">
      {messages.map((message) =>
        message.role === 'crisis' ? (
          <CrisisCard key={message.id} headline={message.headline} body={message.body} hotlines={message.hotlines} />
        ) : (
          <MessageBubble
            key={message.id}
            message={message}
            // '다시 시도'는 마지막 답변이 실패했을 때만 보여 줍니다.
            onRetry={message === last && message.state === 'error' ? onRetry : undefined}
          />
        ),
      )}
      <div ref={endRef} />
    </div>
  )
}
