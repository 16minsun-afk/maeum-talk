// 화면 곳곳에서 쓰는 값들

// 서버(/api/health)가 알려 주기 전까지 쓰는 기본 제한값. 백엔드의 기본값과 같습니다.
export const DEFAULT_LIMITS = {
  max_message_chars: 4000,
  max_history_messages: 40,
  max_image_bytes: 10 * 1024 * 1024,
}

// 서버에 함께 보내는 지난 대화의 최대 개수(서버 제한 40개보다 작게 잡습니다)
export const HISTORY_TO_SEND = 20

// 지난 대화에서 "이미지만 보낸 메시지"를 글로 바꿔 전할 때 쓰는 말
export const IMAGE_ONLY_NOTE = '(이미지를 보냈습니다)'

// 받을 수 있는 이미지 종류
export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp']

// 답변을 기다리는 동안 보여 주는 문구
export const STAGE_LABELS = {
  waiting: '앞선 답변이 끝나기를 기다리는 중이에요',
  looking: '이미지를 살펴보는 중이에요',
  thinking: '답변을 쓰는 중이에요',
}

// 처음 화면에 보여 주는 대화 시작 문장들
export const STARTERS = [
  '요즘 잠을 잘 못 자고 자꾸 불안해요.',
  '사람들과의 관계가 힘들어요.',
  '그냥 누군가에게 이야기하고 싶어요.',
]
