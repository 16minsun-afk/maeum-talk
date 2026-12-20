import { useState } from 'react'

import Composer from './components/Composer.jsx'
import DisclaimerBanner from './components/DisclaimerBanner.jsx'
import MessageList from './components/MessageList.jsx'
import ResourcesPanel from './components/ResourcesPanel.jsx'
import StatusBadge from './components/StatusBadge.jsx'
import Welcome from './components/Welcome.jsx'
import { DEFAULT_LIMITS } from './constants.js'
// 안내 문구와 상담 전화 목록. 백엔드의 app/safety/resources.py 에서 내보낸 파일이라
// 서버가 꺼져 있어도 화면에 보입니다. (고칠 때는 backend/scripts/export_resources.py 실행)
import resources from './data/resources.json'
import { useChat } from './hooks/useChat.js'
import { useHealth } from './hooks/useHealth.js'
import TravelView from './travel/TravelView.jsx'

const STATE_NOTICES = {
  offline: '백엔드 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요. 연결되면 자동으로 다시 확인합니다.',
  loading: '모델을 불러오는 중이에요. 처음에는 20초쯤 걸릴 수 있어요.',
}

export default function App() {
  const health = useHealth()
  const { messages, busy, send, retry, stop, reset } = useChat()
  const [showResources, setShowResources] = useState(false)
  // 지금 보고 있는 화면: 'chat' 마음 대화 | 'travel' 여행 계획
  const [tab, setTab] = useState('chat')
  // 여행 화면은 처음 열었을 때 만들고, 그 뒤로는 탭을 옮겨도 내용을 그대로 둡니다.
  // (대화만 쓰는 동안에는 여행 쪽 요청이 하나도 나가지 않습니다.)
  const [travelOpened, setTravelOpened] = useState(false)

  function openTab(next) {
    setTab(next)
    if (next === 'travel') setTravelOpened(true)
  }

  const limits = health.info?.limits ?? DEFAULT_LIMITS
  const notice =
    health.state === 'error'
      ? `모델을 불러오지 못했어요. ${health.info?.detail ?? ''}`.trim()
      : (STATE_NOTICES[health.state] ?? null)

  return (
    <div className="app">
      {/* 화면이 작을 때는 이 영역 전체가 함께 스크롤되고, 안내 배너만 맨 위에 붙어 남습니다(styles.css 참고). */}
      <div className="app__scroll">
        <header className="header">
          <div className="header__brand">
            <h1 className="header__title">마음톡</h1>
            <StatusBadge health={health} />
          </div>
          <nav className="tabs" aria-label="화면 고르기">
            <button
              type="button"
              className="tabs__tab"
              aria-current={tab === 'chat' ? 'page' : undefined}
              onClick={() => openTab('chat')}
            >
              마음 대화
            </button>
            <button
              type="button"
              className="tabs__tab"
              aria-current={tab === 'travel' ? 'page' : undefined}
              onClick={() => openTab('travel')}
            >
              여행 계획
            </button>
          </nav>
          <div className="header__actions">
            <button type="button" className="button button--ghost" onClick={() => setShowResources(true)}>
              도움받을 수 있는 곳
            </button>
            {tab === 'chat' && (
              <button type="button" className="button button--ghost" onClick={reset} disabled={messages.length === 0}>
                새 대화
              </button>
            )}
          </div>
        </header>

        {/* 전문 상담·진료를 대신하지 않는다는 안내는 어떤 상황에서도 항상 보입니다. */}
        <DisclaimerBanner text={resources.disclaimer} />

        {/* 탭을 옮겨도 대화는 지워지지 않습니다(보이지 않게만 합니다). */}
        <main className="main" hidden={tab !== 'chat'}>
          {notice && (
            <p className="notice" role="status">
              {notice}
            </p>
          )}
          {messages.length === 0 ? (
            <Welcome onPick={(text) => send(text)} disabled={busy} />
          ) : (
            <MessageList messages={messages} onRetry={retry} />
          )}
        </main>

        {travelOpened && (
          <main className="main main--travel" hidden={tab !== 'travel'}>
            <TravelView />
          </main>
        )}
      </div>

      <footer className="footer" hidden={tab !== 'chat'}>
        <Composer onSend={send} onStop={stop} busy={busy} limits={limits} />
        <p className="footer__privacy">
          대화와 이미지는 이 컴퓨터 안에서만 처리되고 저장되지 않습니다.
          <span className="footer__keys"> · Enter 보내기, Shift+Enter 줄바꿈</span>
        </p>
      </footer>

      {showResources && (
        <ResourcesPanel resources={resources} health={health} onClose={() => setShowResources(false)} />
      )}
    </div>
  )
}
