import { useEffect, useRef, useState } from 'react'

import { checkImage } from '../imageCheck.js'

// 글을 쓰고, 이미지를 붙이고, 보내는 입력 영역
export default function Composer({ onSend, onStop, busy, limits }) {
  const [text, setText] = useState('')
  // 붙인 이미지: { file, url }. url 은 미리 보기용 임시 주소로, 이 화면의 메모리 안에서만 씁니다.
  const [attachment, setAttachment] = useState(null)
  const [fileError, setFileError] = useState(null)
  const textareaRef = useRef(null)
  const fileInputRef = useRef(null)
  const attachmentRef = useRef(null)

  const file = attachment?.file ?? null
  const tooLong = text.length > limits.max_message_chars
  const canSend = !busy && !tooLong && (text.trim() !== '' || file !== null)

  function replaceAttachment(next) {
    if (attachmentRef.current) URL.revokeObjectURL(attachmentRef.current.url)
    attachmentRef.current = next
    setAttachment(next)
  }

  // 화면을 떠날 때 미리 보기 주소를 정리합니다.
  useEffect(
    () => () => {
      if (attachmentRef.current) URL.revokeObjectURL(attachmentRef.current.url)
    },
    [],
  )

  // 글이 길어지면 입력 칸이 함께 커지게 합니다.
  useEffect(() => {
    const area = textareaRef.current
    if (!area) return
    area.style.height = 'auto'
    // scrollHeight 에는 테두리 두께가 빠져 있어서 더해 줍니다(안 그러면 스크롤 막대가 생깁니다).
    const border = area.offsetHeight - area.clientHeight
    area.style.height = `${Math.min(area.scrollHeight + border, 180)}px`
  }, [text])

  function attach(candidate) {
    if (!candidate) return
    const problem = checkImage(candidate, limits.max_image_bytes)
    setFileError(problem)
    if (!problem) replaceAttachment({ file: candidate, url: URL.createObjectURL(candidate) })
    // 같은 파일을 다시 고를 수 있게 입력 값을 비워 둡니다.
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  function removeFile() {
    replaceAttachment(null)
    setFileError(null)
  }

  function submit() {
    if (!canSend) return
    if (onSend(text, file)) {
      setText('')
      removeFile()
    }
  }

  function handleKeyDown(event) {
    // Enter = 보내기, Shift+Enter = 줄바꿈.
    // 한글을 조합하는 중(isComposing)에 누른 Enter는 글자를 확정하는 것이므로 보내지 않습니다.
    if (event.key !== 'Enter' || event.shiftKey) return
    if (event.nativeEvent.isComposing || event.keyCode === 229) return
    event.preventDefault()
    submit()
  }

  function handlePaste(event) {
    // 캡처한 화면을 Ctrl+V 로 바로 붙일 수 있습니다.
    const pasted = Array.from(event.clipboardData?.files ?? []).find((item) => item.type.startsWith('image/'))
    if (pasted) {
      event.preventDefault()
      attach(pasted)
    }
  }

  function handleDrop(event) {
    const dropped = event.dataTransfer?.files?.[0]
    if (dropped) {
      event.preventDefault()
      attach(dropped)
    }
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
      onDragOver={(event) => event.preventDefault()}
      onDrop={handleDrop}
    >
      {attachment && (
        <div className="composer__preview">
          <img src={attachment.url} alt={`붙인 이미지 미리 보기: ${attachment.file.name}`} />
          <span className="composer__filename">{attachment.file.name}</span>
          <button type="button" className="button button--ghost button--small" onClick={removeFile}>
            이미지 빼기
          </button>
        </div>
      )}
      {fileError && (
        <p className="composer__error" role="alert">
          {fileError}
        </p>
      )}
      {tooLong && (
        <p className="composer__error" role="alert">
          글이 너무 길어요. {limits.max_message_chars.toLocaleString()}자 이하로 나눠서 보내 주세요. (지금 {text.length.toLocaleString()}자)
        </p>
      )}

      <div className="composer__row">
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif,image/bmp"
          className="visually-hidden"
          aria-label="이미지 파일 고르기"
          tabIndex={-1}
          onChange={(event) => attach(event.target.files?.[0])}
        />
        <button
          type="button"
          className="button button--ghost composer__attach"
          onClick={() => fileInputRef.current?.click()}
          disabled={busy}
        >
          이미지 붙이기
        </button>
        <textarea
          ref={textareaRef}
          className="composer__input"
          rows={1}
          value={text}
          placeholder="마음을 편하게 적어 보세요."
          aria-label="메시지 입력"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
        />
        {busy ? (
          <button type="button" className="button button--stop" onClick={onStop}>
            멈춤
          </button>
        ) : (
          <button type="submit" className="button button--primary" disabled={!canSend}>
            보내기
          </button>
        )}
      </div>
    </form>
  )
}
