import { describe, expect, it } from 'vitest'

import { checkImage } from './imageCheck.js'

const MB = 1024 * 1024
const fileOf = (name, type, size) => ({ name, type, size })

describe('checkImage (올릴 수 있는 이미지인지 확인)', () => {
  it('JPG, PNG, WEBP, GIF, BMP 는 받는다', () => {
    for (const [name, type] of [
      ['a.jpg', 'image/jpeg'],
      ['a.png', 'image/png'],
      ['a.webp', 'image/webp'],
      ['a.gif', 'image/gif'],
      ['a.bmp', 'image/bmp'],
    ]) {
      expect(checkImage(fileOf(name, type, 1000), 10 * MB)).toBeNull()
    }
  })

  it('종류 정보가 비어 있어도 확장자가 이미지면 받는다', () => {
    expect(checkImage(fileOf('photo.JPEG', '', 1000), 10 * MB)).toBeNull()
  })

  it('이미지가 아닌 파일은 받지 않는다', () => {
    expect(checkImage(fileOf('report.pdf', 'application/pdf', 1000), 10 * MB)).toContain('이미지만')
    expect(checkImage(fileOf('drawing.svg', 'image/svg+xml', 1000), 10 * MB)).toContain('이미지만')
  })

  it('제한보다 크면 몇 MB까지인지 알려 준다', () => {
    expect(checkImage(fileOf('a.png', 'image/png', 10 * MB + 1), 10 * MB)).toContain('10MB')
    expect(checkImage(fileOf('a.png', 'image/png', 10 * MB), 10 * MB)).toBeNull()
  })

  it('빈 파일은 받지 않는다', () => {
    expect(checkImage(fileOf('a.png', 'image/png', 0), 10 * MB)).toContain('비어')
  })
})
