// NDJSON(한 줄에 JSON 하나) 풀이 도구
//
// 서버는 답변을 조금씩 흘려보냅니다. 그런데 네트워크는 줄 단위로 끊어서 주지 않기 때문에
// "한 줄이 두 조각으로 나뉘어 도착"하거나 "여러 줄이 한꺼번에 도착"할 수 있습니다.
// 그래서 받은 글을 모아 두었다가, 줄바꿈이 나올 때마다 한 줄씩 꺼내서 풉니다.

export function createNdjsonParser(onObject) {
  let buffer = ''

  function emit(line) {
    const trimmed = line.trim()
    if (trimmed) onObject(JSON.parse(trimmed))
  }

  return {
    // 새로 도착한 글 조각을 넣습니다.
    push(text) {
      buffer += text
      let newline = buffer.indexOf('\n')
      while (newline !== -1) {
        emit(buffer.slice(0, newline))
        buffer = buffer.slice(newline + 1)
        newline = buffer.indexOf('\n')
      }
    },
    // 연결이 끝났을 때 부릅니다. 줄바꿈 없이 남은 마지막 줄을 처리합니다.
    flush() {
      const rest = buffer
      buffer = ''
      emit(rest)
    },
  }
}

// fetch 응답의 본문을 읽으면서 이벤트(JSON)를 하나씩 onEvent 로 넘깁니다.
export async function readNdjsonStream(body, onEvent) {
  const reader = body.getReader()
  // stream: true → 한글처럼 여러 바이트로 된 글자가 조각 경계에서 잘려도 올바르게 이어 붙입니다.
  const decoder = new TextDecoder('utf-8')
  const parser = createNdjsonParser(onEvent)
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      parser.push(decoder.decode(value, { stream: true }))
    }
    parser.push(decoder.decode())
    parser.flush()
  } finally {
    reader.releaseLock()
  }
}
