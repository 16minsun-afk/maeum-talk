import { IMAGE_TYPES } from './constants.js'

// 사용자가 고른 파일이 올릴 수 있는 이미지인지 확인합니다. 문제가 있으면 안내 문구를 돌려줍니다.
export function checkImage(file, maxBytes) {
  const looksLikeImage = IMAGE_TYPES.includes(file.type) || /\.(jpe?g|png|webp|gif|bmp)$/i.test(file.name)
  if (!looksLikeImage) return 'JPG, PNG, WEBP, GIF, BMP 이미지만 올릴 수 있어요.'
  if (file.size > maxBytes) return `이미지가 너무 커요. ${Math.floor(maxBytes / (1024 * 1024))}MB 이하로 올려 주세요.`
  if (file.size === 0) return '이미지 파일이 비어 있어요.'
  return null
}
