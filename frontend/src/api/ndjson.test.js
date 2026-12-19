import { describe, expect, it } from 'vitest'

import { streamResponse } from '../test/helpers.js'
import { createNdjsonParser, readNdjsonStream } from './ndjson.js'

function collect() {
  const seen = []
  return { seen, parser: createNdjsonParser((value) => seen.push(value)) }
}

describe('createNdjsonParser', () => {
  it('한 줄에 하나씩 JSON을 풀어 준다', () => {
    const { seen, parser } = collect()
    parser.push('{"type":"a"}\n{"type":"b"}\n')
    expect(seen).toEqual([{ type: 'a' }, { type: 'b' }])
  })

  it('한 줄이 여러 조각으로 나뉘어 와도 이어 붙인다', () => {
    const { seen, parser } = collect()
    parser.push('{"type":"del')
    expect(seen).toEqual([])
    parser.push('ta","text":"안녕')
    parser.push('하세요"}\n')
    expect(seen).toEqual([{ type: 'delta', text: '안녕하세요' }])
  })

  it('빈 줄은 건너뛴다', () => {
    const { seen, parser } = collect()
    parser.push('\n\n{"n":1}\n\r\n{"n":2}\n')
    expect(seen).toEqual([{ n: 1 }, { n: 2 }])
  })

  it('끝에 줄바꿈이 없어도 flush 하면 마지막 줄을 처리한다', () => {
    const { seen, parser } = collect()
    parser.push('{"n":1}\n{"n":2}')
    expect(seen).toEqual([{ n: 1 }])
    parser.flush()
    expect(seen).toEqual([{ n: 1 }, { n: 2 }])
  })

  it('JSON이 아닌 줄을 만나면 오류를 낸다', () => {
    const { parser } = collect()
    expect(() => parser.push('<html>오류</html>\n')).toThrow()
  })
})

describe('readNdjsonStream', () => {
  it('한글 글자가 바이트 중간에서 잘려 도착해도 깨지지 않는다', async () => {
    const bytes = new TextEncoder().encode('{"type":"delta","text":"마음이 힘드셨겠어요"}\n{"type":"done"}\n')
    // '마'(3바이트)의 가운데에서 일부러 자릅니다.
    const cut = bytes.indexOf(0xeb) + 1
    const response = streamResponse([bytes.slice(0, cut), bytes.slice(cut, cut + 7), bytes.slice(cut + 7)])
    const seen = []
    await readNdjsonStream(response.body, (event) => seen.push(event))
    expect(seen).toEqual([{ type: 'delta', text: '마음이 힘드셨겠어요' }, { type: 'done' }])
  })
})
