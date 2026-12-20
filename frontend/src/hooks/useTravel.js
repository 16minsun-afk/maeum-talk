import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, getTravelConfig, recomputeTravelDay, streamTravelPlan } from '../api/client.js'

// 여행 탭의 상태와 동작을 한곳에 모아 둔 훅
//
// config : 여행 기능이 켜져 있는지와 선택지 { state: 'loading' | 'ready' | 'error', data, error }
// run    : 계획 만들기의 진행 상황
//          phase  'idle' 처음 | 'working' 만드는 중 | 'done' 계획 있음 | 'error' 만들지 못함
//          stage  지금 하는 일(searching / choosing / routing / writing)
//          crisis 위기 신호가 보였을 때의 상담 전화 안내(서버가 가장 먼저 보냅니다)
//          plan   날짜별 코스·길·시간표 / overview 모델이 쓴 소개글
// edit   : 코스를 고친 뒤 다시 계산하는 중인지 { busy, error }
//
// 계획은 브라우저의 메모리에만 있습니다. 새로 고치면 사라지고, 저장소나 쿠키에 남기지 않습니다.

const OFFLINE = '백엔드 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요.'
const CUT = '계획을 받는 중에 연결이 끊겼어요. 다시 시도해 주세요.'
const IDLE = { phase: 'idle', stage: null, crisis: null, error: null, plan: null, overview: '' }
const DEFAULT_STAY_MINUTES = 90

function messageOf(error) {
  if (error instanceof ApiError) return error.message
  return error instanceof TypeError ? OFFLINE : CUT
}

// 실패했을 때: 이미 받은 계획이 있으면 그대로 보여 주고, 없으면 오류 화면으로 갑니다.
const failed = (code, message) => (run) => ({
  ...run,
  phase: run.plan ? 'done' : 'error',
  stage: null,
  error: { code, message },
})

const placeOf = ({ id, name, category, address, phone, x, y, url }) => ({ id, name, category, address, phone, x, y, url })

export function useTravel() {
  const [config, setConfig] = useState({ state: 'loading', data: null, error: null })
  const [attempt, setAttempt] = useState(0)
  const [run, setRun] = useState(IDLE)
  const [edit, setEdit] = useState({ busy: false, error: null })
  const controllerRef = useRef(null)

  // 여행 탭을 처음 열었을 때 설정을 받아 옵니다. (대화만 쓰는 동안에는 이 요청이 나가지 않습니다.)
  useEffect(() => {
    const controller = new AbortController()
    getTravelConfig(controller.signal)
      .then((data) => setConfig({ state: 'ready', data, error: null }))
      .catch((error) => {
        if (!controller.signal.aborted) setConfig({ state: 'error', data: null, error: messageOf(error) })
      })
    return () => controller.abort()
  }, [attempt])

  const reloadConfig = useCallback(() => {
    setConfig({ state: 'loading', data: null, error: null })
    setAttempt((count) => count + 1)
  }, [])

  // 화면을 떠날 때 진행 중인 요청을 끊습니다.
  useEffect(() => () => controllerRef.current?.abort(), [])

  const submit = useCallback(async (request) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setEdit({ busy: false, error: null })
    setRun({ ...IDLE, phase: 'working', stage: 'searching' })

    let finished = false
    const onEvent = (event) => {
      if (controller.signal.aborted) return
      if (event.type === 'safety') {
        if (event.crisis) setRun((current) => ({ ...current, crisis: event }))
      } else if (event.type === 'status') {
        setRun((current) => ({ ...current, stage: event.stage }))
      } else if (event.type === 'plan') {
        setRun((current) => ({ ...current, plan: event.plan }))
      } else if (event.type === 'delta') {
        setRun((current) => ({ ...current, overview: current.overview + event.text }))
      } else if (event.type === 'done') {
        finished = true
        setRun((current) => ({ ...current, phase: 'done', stage: null }))
      } else if (event.type === 'error') {
        finished = true
        setRun(failed(event.code, event.message))
      }
    }

    try {
      await streamTravelPlan({ request, signal: controller.signal, onEvent })
      if (!finished && !controller.signal.aborted) setRun(failed('cut', CUT))
    } catch (error) {
      // '멈춤'을 눌러 끊은 것은 오류가 아닙니다.
      if (!controller.signal.aborted) setRun(failed('request', messageOf(error)))
    }
  }, [])

  const stop = useCallback(() => {
    controllerRef.current?.abort()
    setRun((current) =>
      current.phase === 'working' ? { ...current, phase: current.plan ? 'done' : 'idle', stage: null } : current,
    )
  }, [])

  const reset = useCallback(() => {
    controllerRef.current?.abort()
    setRun(IDLE)
    setEdit({ busy: false, error: null })
  }, [])

  // 하루 코스를 바꾼 뒤 길과 시간표를 다시 계산합니다(서버에는 좌표와 머무는 시간만 보냅니다).
  const plan = run.plan
  const busy = edit.busy || run.phase === 'working'
  const changeDay = useCallback(
    async (dayIndex, stops, extras) => {
      if (!plan || busy || stops.length === 0) return
      setEdit({ busy: true, error: null })
      try {
        const result = await recomputeTravelDay({ mode: plan.mode, startTime: plan.start_time, stops })
        const days = plan.days.map((day, index) =>
          index === dayIndex
            ? { ...day, stops: stops.map((stop, at) => ({ ...stop, ...result.times[at] })), legs: result.legs }
            : day,
        )
        const estimated = days.some((day) => day.legs.some((leg) => leg.estimated))
        const routes = { estimated, problem: estimated ? (result.routes.problem ?? plan.routes.problem) : null }
        // 그 사이에 새 계획을 만들었다면 덮어쓰지 않습니다.
        setRun((current) => (current.plan === plan ? { ...current, plan: { ...plan, days, extras, routes } } : current))
        setEdit({ busy: false, error: null })
      } catch (error) {
        setEdit({ busy: false, error: messageOf(error) })
      }
    },
    [plan, busy],
  )

  // 장소 빼기: 명소를 빼면 '더 볼 만한 곳'으로 돌려놓아 다시 넣을 수 있게 합니다.
  const removeStop = useCallback(
    (dayIndex, stopIndex) => {
      const stops = plan.days[dayIndex].stops
      const removed = stops[stopIndex]
      const extras = removed.kind === 'attraction' ? [placeOf(removed), ...plan.extras] : plan.extras
      return changeDay(
        dayIndex,
        stops.filter((_, index) => index !== stopIndex),
        extras,
      )
    },
    [plan, changeDay],
  )

  // 순서 바꾸기: step 이 -1 이면 앞으로, +1 이면 뒤로 한 칸
  const moveStop = useCallback(
    (dayIndex, stopIndex, step) => {
      const stops = [...plan.days[dayIndex].stops]
      const target = stopIndex + step
      if (target < 0 || target >= stops.length) return undefined
      ;[stops[stopIndex], stops[target]] = [stops[target], stops[stopIndex]]
      return changeDay(dayIndex, stops, plan.extras)
    },
    [plan, changeDay],
  )

  // '더 볼 만한 곳'의 장소를 그날 코스 맨 뒤에 넣습니다.
  const addExtra = useCallback(
    (dayIndex, place) => {
      const sample = plan.days.flatMap((day) => day.stops).find((stop) => stop.kind === 'attraction')
      const stop = { ...place, kind: 'attraction', stay_minutes: sample?.stay_minutes ?? DEFAULT_STAY_MINUTES }
      return changeDay(
        dayIndex,
        [...plan.days[dayIndex].stops, stop],
        plan.extras.filter((extra) => extra.id !== place.id),
      )
    },
    [plan, changeDay],
  )

  return { config, reloadConfig, run, edit, busy, submit, stop, reset, removeStop, moveStop, addExtra }
}
