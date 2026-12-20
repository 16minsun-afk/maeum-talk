import { useEffect, useRef } from 'react'

import CrisisCard from '../components/CrisisCard.jsx'
import { useTravel } from '../hooks/useTravel.js'
import { STAGE_LABELS } from './labels.js'
import { mapFrameOrigin } from './mapView.js'
import PlanView from './PlanView.jsx'
import TravelForm from './TravelForm.jsx'

// 키를 넣으려다 자주 하는 실수. 서버가 찾아서 종류만 알려 줍니다(키 값은 오지 않습니다).
const SETUP_PROBLEMS = {
  commented: (
    <>
      <code>.env</code> 파일에 키가 적혀 있지만, 그 줄 맨 앞에 <code>#</code> 이 남아 있어요.{' '}
      <code>#</code> 로 시작하는 줄은 메모로 취급되어 읽지 않습니다. 두 줄 맨 앞의 <code>#</code> 과 띄어쓰기를 지우고
      저장한 뒤, 마음톡을 껐다가 다시 켜 주세요.
    </>
  ),
  bad_shape: (
    <>
      넣은 키의 모양이 올바르지 않아요. <code>=</code> 뒤에 띄어쓰기나 따옴표 없이 키만 붙여 넣었는지 확인하고, 저장한 뒤
      마음톡을 껐다가 다시 켜 주세요.
    </>
  ),
  missing_one: (
    <>키가 하나만 들어 있어요. JavaScript 키와 REST API 키가 모두 있어야 켜집니다.</>
  ),
}

// 카카오 키가 없어서 여행 기능이 꺼져 있을 때의 안내
function TravelOff({ problem, onRetry }) {
  // 카카오에 등록할 주소: 이 화면의 주소와, 지도를 따로 여는 주소
  const addresses = [window.location.origin, mapFrameOrigin()].filter(Boolean)
  const hint = Object.hasOwn(SETUP_PROBLEMS, problem) ? SETUP_PROBLEMS[problem] : null
  return (
    <section className="tcard" aria-label="여행 기능 안내">
      <h2 className="tcard__title">여행 계획 기능이 꺼져 있어요</h2>
      {hint && (
        <p className="tform__problem" role="alert">
          {hint}
        </p>
      )}
      <p className="tcard__lead">
        이 기능은 카카오맵에서 실제 장소와 길을 찾아 여행 계획을 만들어요. 쓰려면 카카오에서 무료로 받는 키 2개가
        필요해요.
      </p>
      <ol className="tcard__steps">
        <li>카카오디벨로퍼스(developers.kakao.com)에서 앱을 만들고, [카카오맵]의 사용 설정을 켭니다.</li>
        <li>
          JavaScript 키의 &lsquo;JavaScript SDK 도메인&rsquo;에 아래 주소를 모두 등록합니다.
          <ul className="tcard__addresses">
            {addresses.map((address) => (
              <li key={address}>
                <code>{address}</code>
              </li>
            ))}
          </ul>
          지도는 상담 화면과 떨어뜨려 놓으려고 두 번째 주소에서 따로 엽니다.
        </li>
        <li>
          <code>backend</code> 폴더의 <code>.env</code> 파일에 <code>MAEUM_KAKAO_JS_KEY</code>와{' '}
          <code>MAEUM_KAKAO_REST_API_KEY</code>를 넣습니다. 이때 두 줄 맨 앞의 <code>#</code> 을 지워야 합니다.
        </li>
        <li>마음톡을 껐다가 다시 켭니다.</li>
      </ol>
      <p className="tcard__lead">
        자세한 순서는 <code>README.md</code>의 &lsquo;여행 계획&rsquo; 부분에 있어요.{' '}
        <strong>키를 넣기 전에는 카카오로 아무것도 보내지 않습니다.</strong> &lsquo;마음 대화&rsquo;는 그대로 쓸 수 있어요.
      </p>
      <button type="button" className="button button--ghost" onClick={onRetry}>
        다시 확인
      </button>
    </section>
  )
}

// 무엇이 카카오로 나가고 무엇이 나가지 않는지. 여행 화면에 항상 놓아 둡니다.
function PrivacyDetails() {
  return (
    <details className="tcard__privacy">
      <summary>카카오로 무엇이 전송되나요?</summary>
      <p>
        <strong>전송되는 것</strong>
      </p>
      <ul>
        <li>장소를 찾을 때: 적어 주신 지역 이름에 정해진 낱말을 붙인 검색어 (예: &ldquo;부산 관광명소&rdquo;)</li>
        <li>식사·카페 자리를 찾을 때: 정해진 낱말(&ldquo;맛집&rdquo;, &ldquo;카페&rdquo;)과 코스에 든 장소의 좌표</li>
        <li>길을 찾을 때: 코스에 든 장소들의 좌표</li>
        <li>
          지도를 볼 때: 브라우저가 카카오에서 지도 그림을 받아 옵니다. 이때 보고 있는 지도의 범위와 이 컴퓨터의 인터넷
          주소(IP)가 카카오에 전달됩니다.
        </li>
        <li>카카오맵 링크를 직접 눌렀을 때: 그 장소의 이름과 위치</li>
      </ul>
      <p>
        <strong>전송되지 않는 것</strong>
      </p>
      <ul>
        <li>&lsquo;마음 대화&rsquo; 탭의 대화와 이미지</li>
        <li>여기 적은 메모, 여행 날짜와 시간표</li>
        <li>캘린더 파일 (이 브라우저 안에서 만들어집니다)</li>
      </ul>
      <p>
        카카오의 지도 프로그램은 이 화면과 주소가 다른 칸에서 따로 실행됩니다. 그래서 이 화면에 있는 글(대화·메모)을
        읽을 수 없습니다.
      </p>
      <p>여행 계획은 서버에 저장되지 않고, 이 화면을 새로 고치면 사라집니다.</p>
    </details>
  )
}

// '여행 계획' 탭 전체
export default function TravelView() {
  const { config, reloadConfig, run, edit, busy, submit, stop, removeStop, moveStop, addExtra } = useTravel()
  const crisisRef = useRef(null)
  const planRef = useRef(null)
  const hasCrisis = Boolean(run.crisis)
  const hasPlan = Boolean(run.plan)

  // 상담 전화 안내나 새 계획이 나오면 그쪽으로 화면을 옮깁니다.
  useEffect(() => {
    if (hasCrisis) crisisRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [hasCrisis])
  useEffect(() => {
    if (hasPlan) planRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [hasPlan])

  if (config.state === 'loading') {
    return (
      <p className="notice" role="status">
        여행 기능을 확인하는 중이에요…
      </p>
    )
  }
  if (config.state === 'error') {
    return (
      <section className="tcard" aria-label="여행 기능 안내">
        <p className="tform__problem" role="alert">
          {config.error}
        </p>
        <button type="button" className="button button--ghost" onClick={reloadConfig}>
          다시 확인
        </button>
      </section>
    )
  }
  if (!config.data.enabled) return <TravelOff problem={config.data.problem} onRetry={reloadConfig} />

  const working = run.phase === 'working'
  return (
    <div className="travel">
      {/* 위기 신호가 보이면 다른 무엇보다 먼저 상담 전화를 안내합니다(이때는 카카오에 아무것도 묻지 않습니다). */}
      {run.crisis && (
        <div ref={crisisRef} className="travel__crisis">
          <CrisisCard headline={run.crisis.headline} body={run.crisis.body} hotlines={run.crisis.hotlines} />
          {run.error?.code === 'crisis' && <p className="notice">{run.error.message}</p>}
        </div>
      )}

      <section className="tcard" aria-label="여행 계획 만들기">
        <h2 className="tcard__title">어디로 떠나 볼까요?</h2>
        <p className="tcard__lead">
          지역과 날짜, 좋아하는 것을 알려 주시면 카카오맵에 실제로 있는 장소로 날짜별 코스와 일정을 만들어 드려요.
        </p>
        <PrivacyDetails />
        <TravelForm config={config.data} working={working} onSubmit={submit} onStop={stop} />

        {working && (
          <p className="notice travel__status" role="status">
            {STAGE_LABELS[run.stage] ?? '여행 계획을 만드는 중이에요'}…
          </p>
        )}
        {run.error && run.error.code !== 'crisis' && (
          <p className="tform__problem" role="alert">
            {run.error.message}
          </p>
        )}
      </section>

      {run.plan && (
        <div ref={planRef}>
          <PlanView
            plan={run.plan}
            overview={run.overview}
            writing={working && run.stage === 'writing'}
            appKey={config.data.js_key}
            maxStops={config.data.limits.max_stops_per_day}
            busy={busy}
            editError={edit.error}
            onRemove={removeStop}
            onMove={moveStop}
            onAddExtra={addExtra}
          />
        </div>
      )}

      <p className="travel__privacy">
        여행 계획에서는 지역 이름이 든 검색어와 장소 좌표만 카카오로 전송됩니다. 대화·이미지·메모는 전송되지 않습니다.
      </p>
    </div>
  )
}
