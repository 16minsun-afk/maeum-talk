// 모든 테스트 파일이 실행되기 전에 한 번 불러오는 준비 코드
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// 테스트용 가짜 브라우저(jsdom)는 파일의 실제 내용을 그려 주지 못합니다.
// 미리 보기 주소를 만드는 기능은 "주소만 돌려주는" 간단한 것으로 바꿔 둡니다.
let imageCounter = 0
beforeEach(() => {
  imageCounter = 0
  URL.createObjectURL = vi.fn(() => `blob:test-image-${++imageCounter}`)
  URL.revokeObjectURL = vi.fn()
})

// jsdom에는 없는 기능을 채워 넣습니다.
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {}
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
