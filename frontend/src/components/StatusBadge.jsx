// 서버와 모델의 상태를 한눈에 보여 주는 작은 표시
const LABELS = {
  connecting: '서버 확인 중…',
  offline: '서버에 연결할 수 없어요',
  loading: '모델을 불러오는 중…',
  error: '모델을 불러오지 못했어요',
}

function readyLabel(info) {
  const model = info?.model ?? {}
  if (model.device === 'gpu') return `준비됨 · GPU`
  if (model.device === 'cpu') return '준비됨 · CPU(느림)'
  return '준비됨 · 연습용 모드'
}

function describe(info) {
  if (!info) return ''
  const parts = []
  if (info.model?.model) parts.push(`모델: ${info.model.model}`)
  if (info.model?.device_label) parts.push(`장치: ${info.model.device_label}`)
  if (info.gpu) {
    const used = (info.gpu.memory_used_mib / 1024).toFixed(1)
    const total = (info.gpu.memory_total_mib / 1024).toFixed(1)
    parts.push(`GPU 메모리: ${used} / ${total} GB`)
  }
  return parts.join('\n')
}

export default function StatusBadge({ health }) {
  const { state, info } = health
  const label = state === 'ready' ? readyLabel(info) : (LABELS[state] ?? LABELS.connecting)
  return (
    <span className={`status status--${state}`} role="status" title={describe(info)}>
      <span className="status__dot" aria-hidden="true" />
      {label}
    </span>
  )
}
