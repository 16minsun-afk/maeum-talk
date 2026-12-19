import { useEffect, useState } from 'react'

import { getHealth } from '../api/client.js'

// 서버 상태를 주기적으로 물어봅니다.
//   state: 'connecting' 확인 중 | 'offline' 서버에 연결 안 됨 | 'loading' 모델 불러오는 중
//          | 'ready' 준비됨 | 'error' 모델을 불러오지 못함
const FAST = 2000 // 준비되기 전에는 2초마다
const SLOW = 20000 // 준비된 뒤에는 20초마다

export function useHealth() {
  const [health, setHealth] = useState({ state: 'connecting', info: null })

  useEffect(() => {
    let stopped = false
    let timer = null
    const controller = new AbortController()

    async function check() {
      let next
      try {
        const info = await getHealth(controller.signal)
        next = { state: info.status, info }
      } catch {
        next = { state: 'offline', info: null }
      }
      if (stopped) return
      setHealth(next)
      timer = setTimeout(check, next.state === 'ready' ? SLOW : FAST)
    }

    check()
    return () => {
      stopped = true
      controller.abort()
      clearTimeout(timer)
    }
  }, [])

  return health
}
