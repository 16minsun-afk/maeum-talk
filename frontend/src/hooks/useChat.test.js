import { describe, expect, it } from 'vitest'

import { HISTORY_TO_SEND } from '../constants.js'
import { toHistory } from './useChat.js'

describe('toHistory (서버에 보낼 지난 대화 만들기)', () => {
  it('사용자와 AI의 글만 남기고, 안내 카드는 뺀다', () => {
    const history = toHistory([
      { role: 'user', text: '안녕' },
      { role: 'crisis', headline: '안내', hotlines: [] },
      { role: 'assistant', text: '안녕하세요', state: 'done' },
    ])
    expect(history).toEqual([
      { role: 'user', content: '안녕' },
      { role: 'assistant', content: '안녕하세요' },
    ])
  })

  it('실패한 답변과 내용이 없는 답변은 뺀다', () => {
    const history = toHistory([
      { role: 'user', text: '첫 글' },
      { role: 'assistant', text: '쓰다 만 글', state: 'error' },
      { role: 'user', text: '둘째 글' },
      { role: 'assistant', text: '', state: 'stopped' },
    ])
    expect(history).toEqual([
      { role: 'user', content: '첫 글' },
      { role: 'user', content: '둘째 글' },
    ])
  })

  it('멈춘 답변은 받은 데까지 남긴다', () => {
    const history = toHistory([
      { role: 'user', text: '글' },
      { role: 'assistant', text: '여기까지 받음', state: 'stopped' },
    ])
    expect(history[1]).toEqual({ role: 'assistant', content: '여기까지 받음' })
  })

  it('이미지만 보낸 차례는 글로 바꿔서 전한다(이미지 자체는 다시 보내지 않는다)', () => {
    const history = toHistory([{ role: 'user', text: '', image: { url: 'blob:x', name: 'a.png' }, file: {} }])
    expect(history).toEqual([{ role: 'user', content: '(이미지를 보냈습니다)' }])
    expect(JSON.stringify(history)).not.toContain('blob:')
  })

  it('너무 오래된 대화는 잘라 내고 최근 것만 보낸다', () => {
    const many = Array.from({ length: 60 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', text: `글 ${i}`, state: 'done' }))
    const history = toHistory(many)
    expect(history).toHaveLength(HISTORY_TO_SEND)
    expect(history.at(-1).content).toBe('글 59')
  })
})
