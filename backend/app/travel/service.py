"""여행 계획 한 번의 전체 흐름.

`run_travel_plan()` 은 아래 순서로 '이벤트'를 하나씩 내놓습니다(대화와 같은 NDJSON 방식).

1. safety : 위기 신호 검사 결과. **카카오에 묻거나 모델을 쓰기 전에**, 가장 처음에 나갑니다.
            위기 신호가 있으면 상담 전화 안내만 하고 여기서 멈춥니다(밖으로 아무것도 보내지 않습니다).
2. status : 지금 무엇을 하는 중인지(searching 찾는 중 / choosing 고르는 중 / routing 길 찾는 중 / writing 소개글 쓰는 중)
3. plan   : 날짜별 코스·길·시간표가 담긴 계획
4. delta  : 모델이 쓴 짧은 소개글(검사를 통과한 문장만). 모델을 쓸 수 없으면 건너뜁니다.
5. done   : 끝 / 문제가 생기면 대신 error

누가 무엇을 보는가
- 카카오 : 지역 이름이 들어간 검색어("부산 관광명소")와 좌표
- 모델   : 위 결과로 받은 장소 목록 + 사용자가 적은 조건과 메모(노트북 밖으로 나가지 않습니다)

이 파일은 요청 내용을 어디에도 저장하지 않고 로그에도 남기지 않습니다.
"""

import contextlib
import datetime as dt
import logging
import threading
import time
from collections.abc import Iterator, Sequence

from ..config import Settings
from ..engines.base import Turn
from ..runtime import ModelRuntime
from ..safety.crisis import detect_crisis_in_any
from ..safety.output_guard import NOTICE, OutputGuard
from ..safety.resources import CRISIS_BODY, CRISIS_HEADLINE, hotlines_as_dicts
from .kakao import KakaoClient, KakaoError, Place
from .planner import (
    NEAR_ENOUGH_M,
    NEARBY_LIMITS,
    PACES,
    SEARCH_PAGES,
    RouteLog,
    Stop,
    add_breaks,
    apply_schedule,
    clock_text,
    gather_candidates,
    leg_json,
    order_tour,
    pick_nearby_days,
    place_json,
    route_stops,
    schedule,
    split_days,
    spread_m,
    stop_json,
)
from .prompts import (
    OVERVIEW_SYSTEM_PROMPT,
    SELECT_SYSTEM_PROMPT,
    build_overview_message,
    build_select_message,
    is_unverified_claim,
    parse_selection,
)
from .schemas import TravelDayRequest, TravelPlanRequest

logger = logging.getLogger("maeum")

MSG_CRISIS = (
    "지금은 여행 계획보다 마음이 먼저예요. 위에 적힌 상담 전화는 언제든 걸 수 있어요. "
    "'마음 대화' 탭에서 이야기를 들려주셔도 좋아요."
)
MSG_BUSY = "다른 여행 계획을 만드는 중이에요. 잠시 뒤에 다시 눌러 주세요."
MSG_NO_PLACES = (
    "이 지역 이름으로는 장소를 찾지 못했어요. '부산', '강릉', '제주 서귀포'처럼 "
    "시·군·구 이름으로 다시 적어 보세요."
)
MSG_INTERNAL = "여행 계획을 만드는 중 문제가 생겼어요. 잠시 뒤에 다시 시도해 주세요."
KAKAO_MESSAGES = {
    "auth": "카카오 키가 올바르지 않아요. backend 폴더의 .env 파일에 넣은 REST API 키를 다시 확인해 주세요.",
    "forbidden": "카카오가 요청을 거절했어요. 카카오디벨로퍼스에서 [카카오맵] > [사용 설정]이 ON인지 확인해 주세요.",
    "quota": "오늘 쓸 수 있는 카카오 무료 사용량을 다 썼어요. 내일 다시 시도해 주세요.",
    "network": "카카오 서버에 연결하지 못했어요. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.",
}
MSG_KAKAO_OTHER = "카카오 서버가 지금 답하지 못하고 있어요. 잠시 뒤에 다시 시도해 주세요."

# 다른 답변(상담 대화 등)이 끝나기를 기다리는 최대 시간(초). 넘으면 모델 없이 계속합니다.
_AI_WAIT_SECONDS = 20.0
_SELECT_MAX_TOKENS = 96
_OVERVIEW_MAX_TOKENS = 320
_OVERVIEW_MAX_SENTENCES = 8
_TOKEN_MARGIN = 96
# 코스에 넣지 않은 후보를 '더 볼 만한 곳'으로 이만큼 보여 줍니다.
_MAX_EXTRAS = 10
# 가까운 곳끼리 묶어야 할 때(도보·대중교통) 모델에게 고르게 할 수의 위쪽 끝.
# 답이 번호 한 줄이라 너무 많이 고르게 하면 답이 중간에 잘립니다.
_MAX_SHORTLIST = 24


def _error(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}


def kakao_error_event(exc: KakaoError) -> dict:
    return _error(f"kakao_{exc.code}", KAKAO_MESSAGES.get(exc.code, MSG_KAKAO_OTHER))


def _safety_event(crisis: bool, categories: Sequence[str]) -> dict:
    event: dict = {"type": "safety", "crisis": crisis, "earlier": False, "source": "travel"}
    if crisis:
        event.update(
            categories=list(categories),
            headline=CRISIS_HEADLINE,
            body=CRISIS_BODY,
            hotlines=hotlines_as_dicts(),
        )
    return event


def _fits(runtime: ModelRuntime, system_prompt: str, message: str, max_tokens: int) -> bool:
    engine = runtime.engine
    needed = engine.count_tokens(system_prompt) + engine.count_tokens(message) + max_tokens + _TOKEN_MARGIN
    return needed <= engine.context_size


def _stream_from_model(
    runtime: ModelRuntime, system_prompt: str, message: str, max_tokens: int
) -> Iterator[str]:
    """모델의 차례(잠금)를 얻어 답을 조각조각 내놓습니다. 차례를 못 얻으면 아무것도 내놓지 않습니다."""
    if not runtime.lock.acquire(timeout=_AI_WAIT_SECONDS):
        return
    try:
        stream = runtime.engine.stream_reply(
            system_prompt, [Turn(role="user", text=message)], max_tokens=max_tokens
        )
        try:
            yield from stream
        finally:
            stream.close()
    finally:
        runtime.lock.release()


def choose_places(
    runtime: ModelRuntime, candidates: Sequence[Place], count: int, body: TravelPlanRequest
) -> tuple[list[Place], dict]:
    """후보 가운데 `count` 곳을 고릅니다. 모델이 고르고, 모자라면 카카오 검색 순서대로 채웁니다.

    돌려주는 값: (고른 장소들, 어떻게 골랐는지)
    """
    in_order = list(candidates[:count])
    if runtime.status != "ready":
        return in_order, {
            "by": "order",
            "reason": "model_loading" if runtime.status == "loading" else "model_error",
        }

    if len(candidates) <= count:
        # 후보가 필요한 수와 같거나 적으면 고를 것이 없습니다.
        return in_order, {"by": "order", "reason": "few_candidates"}

    # 답은 "3, 12, 7" 같은 번호 한 줄입니다. 번호 하나에 토큰이 네 개쯤 들어서(숫자 둘, 쉼표, 띄어쓰기)
    # 고를 수가 많으면 그만큼 길게 받습니다. (실제 모델의 낱말 조각으로 세어 보니 두 자리 번호 24개가 94개였습니다.)
    max_tokens = max(_SELECT_MAX_TOKENS, count * 4 + 16)

    # 모델이 한 번에 볼 수 있는 양을 넘으면 뒤쪽 후보부터 덜어 내고 보여 줍니다.
    shown = list(candidates)
    message = None
    while len(shown) > count:
        draft = build_select_message(
            shown,
            count=count,
            region=body.region,
            days=body.days,
            pace=body.pace,
            theme_ids=body.themes,
            note=body.note,
        )
        if _fits(runtime, SELECT_SYSTEM_PROMPT, draft, max_tokens):
            message = draft
            break
        shown = shown[: max(count, len(shown) * 2 // 3)]
    if message is None:
        return in_order, {"by": "order", "reason": "context_small"}

    try:
        answer = "".join(_stream_from_model(runtime, SELECT_SYSTEM_PROMPT, message, max_tokens))
    except Exception as exc:
        # 오류의 '종류'만 남깁니다. 오류 메시지에는 요청 내용이 섞일 수 있어 적지 않습니다.
        logger.warning("모델이 장소를 고르지 못했습니다(%s). 검색 순서대로 고릅니다.", type(exc).__name__)
        return in_order, {"by": "order", "reason": "model_error"}
    if not answer:
        return in_order, {"by": "order", "reason": "model_busy"}

    picked = [shown[index] for index in parse_selection(answer, len(shown), count)]
    # 절반도 못 골랐으면 모델의 답을 믿지 않습니다.
    if len(picked) * 2 < count:
        return in_order, {"by": "order", "reason": "unreadable"}
    chosen = {place.id for place in picked}
    for place in candidates:  # 모자란 만큼은 검색 순서대로 채웁니다.
        if len(picked) >= count:
            break
        if place.id not in chosen:
            picked.append(place)
            chosen.add(place.id)
    return picked, {"by": "model", "reason": None}


def shortlist_size(count: int, available: int) -> int:
    """가까운 곳끼리 묶을 때 모델에게 고르게 할 수. 필요한 수의 두 배까지 받아, 묶을 여지를 둡니다.

    다만 후보의 절반을 넘겨 고르게 하지는 않습니다. 2026-12-20 실제 모델로 해 보니, 후보 15곳에서
    14곳을 고르라고 하면 6~7개만 답해서 답을 못 쓰게 됐습니다(9곳까지는 시킨 수대로 골랐습니다).
    필요한 수가 이미 후보의 절반을 넘으면, 자동차 여행과 똑같이 필요한 수만 고르게 합니다.
    """
    return max(count, min(count * 2, _MAX_SHORTLIST, available // 2))


def write_overview(
    runtime: ModelRuntime, days: Sequence[Sequence[Stop]], body: TravelPlanRequest
) -> Iterator[str]:
    """모델이 쓴 소개글을 문장 단위로 내놓습니다. 검사를 통과한 문장만 나갑니다."""
    if runtime.status != "ready":
        return
    message = build_overview_message(
        days, region=body.region, pace=body.pace, theme_ids=body.themes, note=body.note
    )
    if not _fits(runtime, OVERVIEW_SYSTEM_PROMPT, message, _OVERVIEW_MAX_TOKENS):
        return
    guard = OutputGuard()  # 상담 대화와 같은 출력 검사(진단·약 조언·전문가 사칭)
    names = [stop.place.name for stops in days for stop in stops]
    sent = 0

    def passed(sentences: list[str]) -> Iterator[str]:
        nonlocal sent
        for sentence in sentences:
            if sent >= _OVERVIEW_MAX_SENTENCES or NOTICE in sentence:
                continue
            # 영업시간·요금처럼 확인할 수 없는 말은 뺍니다(장소 이름에 든 숫자는 이름으로 봅니다).
            if is_unverified_claim(sentence, names):
                continue
            sent += 1
            yield sentence

    stream = _stream_from_model(runtime, OVERVIEW_SYSTEM_PROMPT, message, _OVERVIEW_MAX_TOKENS)
    try:
        started = False
        for piece in stream:
            if not started:
                piece = piece.lstrip()
                if not piece:
                    continue
                started = True
            yield from passed(guard.feed(piece))
            if sent >= _OVERVIEW_MAX_SENTENCES:
                break
    finally:
        stream.close()
    yield from passed(guard.finish())


def _calls(kakao: KakaoClient) -> int:
    return int(getattr(kakao, "calls", 0))


def _route_summary(log: RouteLog) -> dict:
    return {"estimated": log.estimated, "problem": sorted(log.problems)[0] if log.problems else None}


def run_travel_plan(
    runtime: ModelRuntime,
    settings: Settings,
    kakao: KakaoClient,
    lock: threading.Lock,
    body: TravelPlanRequest,
) -> Iterator[dict]:
    started = time.perf_counter()

    # ① 위기 신호 검사: 카카오에 묻거나 모델을 쓰기 전에, 규칙으로 즉시 판단해 가장 먼저 내보냅니다.
    crisis = detect_crisis_in_any([body.note, body.region])
    yield _safety_event(crisis.detected, crisis.categories)
    if crisis.detected:
        yield _error("crisis", MSG_CRISIS)
        return

    # ② 여행 계획은 한 번에 하나만 만듭니다(카카오 사용량을 아끼고 순서를 지키기 위해).
    if not lock.acquire(blocking=False):
        yield _error("busy", MSG_BUSY)
        return
    calls_before = _calls(kakao)
    try:
        # ③ 카카오에서 실제 장소 후보를 찾습니다.
        yield {"type": "status", "stage": "searching"}
        # 도보·대중교통은 가까이 모인 곳을 찾아야 하므로, 후보가 모자라면 검색 결과를 몇 쪽 더 받습니다.
        candidates = gather_candidates(kakao, body.region, body.themes, pages=SEARCH_PAGES.get(body.mode, 1))
        if not candidates.places:
            yield _error("no_places", MSG_NO_PLACES)
            return

        # ④ 후보 가운데 조건에 맞는 곳을 고릅니다(모델 → 안 되면 검색 순서).
        yield {"type": "status", "stage": "choosing"}
        count = min(len(candidates.places), body.days * PACES[body.pace][1])
        # 도보·대중교통은 하루에 들르는 곳이 서로 가까워야 하므로, 넉넉히 고르게 한 뒤 가까운 묶음을 찾습니다.
        limits = NEARBY_LIMITS.get(body.mode)
        wanted = count if limits is None else shortlist_size(count, len(candidates.places))
        picked, selection = choose_places(runtime, candidates.places, wanted, body)

        # ⑤ 가까운 곳끼리 같은 날로 묶고, 식사 자리를 넣고, 길과 시간표를 만듭니다.
        yield {"type": "status", "stage": "routing"}
        if limits is None:
            order = order_tour([place.point for place in picked])
            day_places = split_days([picked[index] for index in order], body.days)
            nearby = False
        else:
            day_places = pick_nearby_days(
                candidates.places,
                picked,
                count=count,
                days=body.days,
                limits=limits,
                near_m=NEAR_ENOUGH_M[body.mode],
            )
            # 화면에 '가까운 곳끼리 골랐다'고 알릴지: 두 곳 이상 들르는 날이 있고, 모든 날이 실제로 모여 있을 때만
            nearby = any(len(places) > 1 for places in day_places) and all(
                spread_m(places) <= NEAR_ENOUGH_M[body.mode] for places in day_places
            )
        used = {place.id for places in day_places for place in places}
        log = RouteLog()
        days: list[list[Stop]] = []
        days_json: list[dict] = []
        for number, attractions in enumerate(day_places, start=1):
            stops = add_breaks(
                kakao, attractions, pace=body.pace, theme_ids=body.themes, used=used, mode=body.mode
            )
            legs = route_stops(kakao, body.mode, [stop.place.point for stop in stops], log)
            apply_schedule(stops, legs, body.start_minutes)
            days.append(stops)
            days_json.append(
                {
                    "day": number,
                    "date": (body.start_date + dt.timedelta(days=number - 1)).isoformat(),
                    "stops": [stop_json(stop) for stop in stops],
                    "legs": [leg_json(leg) for leg in legs],
                }
            )
        # 코스에 넣지 않은 후보: 모델이 골랐지만 멀어서 뺀 곳을 앞에, 그 밖의 후보를 뒤에 둡니다.
        left_out = [place for place in picked if place.id not in used]
        seen = used | {place.id for place in left_out}
        left_out += [place for place in candidates.places if place.id not in seen]
        extras = left_out[:_MAX_EXTRAS]
        yield {
            "type": "plan",
            "plan": {
                "region": {"query": body.region, "recognized": candidates.region},
                "start_date": body.start_date.isoformat(),
                "days_requested": body.days,
                "mode": body.mode,
                "pace": body.pace,
                "themes": body.themes,
                "start_time": body.start_time,
                "days": days_json,
                "extras": [place_json(place) for place in extras],
                "selection": selection,
                # 도보·대중교통이라 하루에 들르는 곳이 서로 가깝도록 골랐고, 실제로 그렇게 모였으면 True
                "nearby": nearby,
                "routes": _route_summary(log),
            },
        }

        # ⑥ 모델이 짧은 소개글을 씁니다(쓸 수 없으면 건너뜁니다. 계획은 이미 나갔습니다).
        overview: list[str] = []
        try:
            # closing: 브라우저가 중간에 끊어도 모델을 바로 멈추고 차례(잠금)를 돌려줍니다.
            with contextlib.closing(write_overview(runtime, days, body)) as sentences:
                for sentence in sentences:
                    if not overview:
                        yield {"type": "status", "stage": "writing"}
                    overview.append(sentence)
                    yield {"type": "delta", "text": sentence}
        except Exception as exc:
            logger.warning("소개글을 쓰지 못했습니다(%s). 계획은 그대로 보여 줍니다.", type(exc).__name__)

        yield {
            "type": "done",
            "overview": "".join(overview).strip(),
            "meta": {
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "kakao_requests": _calls(kakao) - calls_before,
                "selection": selection["by"],
            },
        }
    except KakaoError as exc:
        yield kakao_error_event(exc)
    except Exception as exc:
        logger.error("여행 계획을 만드는 중 오류가 났습니다: %s", type(exc).__name__)
        yield _error("internal", MSG_INTERNAL)
    finally:
        lock.release()


def recompute_day(kakao: KakaoClient, body: TravelDayRequest) -> dict:
    """고친 하루 코스의 길과 시간표를 다시 계산합니다. 카카오로 나가는 것은 좌표뿐입니다."""
    log = RouteLog()
    legs = route_stops(kakao, body.mode, [(stop.x, stop.y) for stop in body.stops], log)
    times = schedule([stop.stay_minutes for stop in body.stops], legs, body.start_minutes)
    return {
        "legs": [leg_json(leg) for leg in legs],
        "times": [{"arrive": clock_text(arrive), "leave": clock_text(leave)} for arrive, leave in times],
        "routes": _route_summary(log),
    }
