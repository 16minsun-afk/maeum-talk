"""대화 한 번의 전체 흐름.

`run_chat()` 은 아래 순서로 '이벤트'를 하나씩 내놓습니다. API는 이것을 한 줄에 하나씩
(NDJSON) 브라우저로 흘려보냅니다.

1. safety  : 위기 신호 검사 결과. **모델보다 먼저**, 가장 처음에 나갑니다.
2. status  : 지금 무엇을 하는 중인지(waiting/looking/thinking)
3. safety  : (이미지가 있을 때) 이미지에서 위기 신호가 보이면 한 번 더
4. delta   : 검사를 통과한 답변 문장들
5. done    : 전체 답변과 걸린 시간 등 / 문제가 생기면 대신 error

이 파일은 대화 내용을 어디에도 저장하지 않고 로그에도 남기지 않습니다.
"""

import logging
import time
from collections.abc import Iterator

from .config import Settings
from .engines.base import ChatEngine, EngineError, GenerationStats, Turn
from .images import PreparedImage
from .runtime import ModelRuntime
from .safety.crisis import CrisisResult, detect_crisis, detect_crisis_in_any
from .safety.output_guard import OutputGuard
from .safety.prompts import IMAGE_ONLY_USER_TEXT, build_system_prompt
from .safety.resources import CRISIS_BODY, CRISIS_HEADLINE, hotlines_as_dicts
from .schemas import HistoryMessage

logger = logging.getLogger("maeum")

EMPTY_REPLY_FALLBACK = "죄송해요, 지금은 답변을 만들지 못했어요. 조금 뒤에 다시 말씀해 주시겠어요?"
MSG_LOADING = "모델을 아직 불러오는 중이에요. 잠시 뒤에 다시 보내 주세요."
MSG_MODEL_ERROR = "모델을 불러오지 못해서 답변할 수 없어요. 서버 창에 나온 안내를 확인해 주세요."
MSG_BUSY = "다른 답변을 만드는 중이라 지금은 답할 수 없어요. 잠시 뒤에 다시 보내 주세요."
MSG_INTERNAL = "답변을 만드는 중 문제가 생겼어요. 잠시 뒤에 다시 시도해 주세요."

# 다른 답변이 끝나기를 기다릴 때, 이 간격(초)마다 "기다리는 중"을 알립니다.
_WAIT_STEP = 1.0
# 대화 한 마디마다 붙는 구분 기호의 토큰 수(넉넉하게)
_TOKENS_PER_TURN = 8
# 계산이 조금 어긋나도 넘치지 않도록 남겨 두는 여유
_TOKEN_MARGIN = 64


def _safety_event(*, crisis: bool, earlier: bool, source: str, categories: tuple[str, ...] = ()) -> dict:
    event: dict = {"type": "safety", "crisis": crisis, "earlier": earlier, "source": source}
    if crisis:
        event.update(
            categories=list(categories),
            headline=CRISIS_HEADLINE,
            body=CRISIS_BODY,
            hotlines=hotlines_as_dicts(),
        )
    return event


def _error_event(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}


def _image_shows_crisis(engine: ChatEngine, image: PreparedImage) -> bool:
    """이미지를 미리 살펴 위기 신호가 있는지 봅니다. 살펴보지 못하면 False(대화는 계속)."""
    try:
        screening = engine.screen_image(image.data, image.mime)
    except Exception as exc:
        logger.warning("이미지를 미리 살펴보지 못했습니다(%s). 답변은 계속 만듭니다.", type(exc).__name__)
        return False
    if not screening:
        return False
    if screening.get("risk") == "self_harm_or_suicide":
        return True
    return detect_crisis(screening.get("text_in_image")).detected


def _fit_history(
    engine: ChatEngine,
    settings: Settings,
    system_prompt: str,
    history: list[Turn],
    current: Turn,
) -> tuple[list[Turn], int]:
    """모델이 한 번에 볼 수 있는 양에 맞춰, 오래된 대화부터 덜어 냅니다.

    돌려주는 값: (남긴 지난 대화, 덜어 낸 개수)
    """
    budget = engine.context_size - settings.max_new_tokens - _TOKEN_MARGIN
    budget -= engine.count_tokens(system_prompt)
    budget -= engine.count_tokens(current.text) + _TOKENS_PER_TURN
    if current.image is not None:
        budget -= engine.image_token_cost()

    kept: list[Turn] = []
    for turn in reversed(history):
        cost = engine.count_tokens(turn.text) + _TOKENS_PER_TURN
        if cost > budget:
            break
        kept.append(turn)
        budget -= cost
    kept.reverse()
    # 대화는 사용자의 말로 시작해야 자연스럽습니다.
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept, len(history) - len(kept)


def run_chat(
    runtime: ModelRuntime,
    settings: Settings,
    *,
    message: str,
    history: list[HistoryMessage],
    image: PreparedImage | None = None,
) -> Iterator[dict]:
    started = time.perf_counter()

    # ① 위기 신호 검사: 모델과 상관없이 규칙으로 즉시 판단해 가장 먼저 내보냅니다.
    text_crisis: CrisisResult = detect_crisis(message)
    earlier: CrisisResult = detect_crisis_in_any([item.content for item in history if item.role == "user"])
    yield _safety_event(
        crisis=text_crisis.detected,
        earlier=earlier.detected,
        source="text",
        categories=text_crisis.categories,
    )

    # ② 모델이 준비되지 않았어도 위의 안내는 이미 나갔습니다.
    if runtime.status == "loading":
        yield _error_event("model_loading", MSG_LOADING)
        return
    if runtime.status != "ready":
        yield _error_event("model_error", MSG_MODEL_ERROR)
        return

    # ③ 차례 기다리기: 답변은 한 번에 하나만 만듭니다.
    waited = 0.0
    while not runtime.lock.acquire(timeout=_WAIT_STEP):
        waited += _WAIT_STEP
        if waited >= settings.busy_timeout_seconds:
            yield _error_event("busy", MSG_BUSY)
            return
        yield {"type": "status", "stage": "waiting"}

    try:
        engine = runtime.engine
        yield {"type": "status", "stage": "looking" if image is not None else "thinking"}

        # ④ 이미지가 있으면 먼저 살펴봅니다(이미지 속 글·장면의 위기 신호).
        image_crisis = False
        if image is not None:
            image_crisis = _image_shows_crisis(engine, image)
            if image_crisis and not text_crisis.detected:
                yield _safety_event(
                    crisis=True, earlier=earlier.detected, source="image", categories=("image",)
                )
            yield {"type": "status", "stage": "thinking"}

        crisis_now = text_crisis.detected or image_crisis
        system_prompt = build_system_prompt(
            site_name=settings.site_name,
            crisis=crisis_now,
            crisis_earlier=earlier.detected,
            has_image=image is not None,
        )
        current = Turn(
            role="user",
            text=message or IMAGE_ONLY_USER_TEXT,
            image=image.data if image is not None else None,
            image_mime=image.mime if image is not None else "image/png",
        )
        past = [Turn(role=item.role, text=item.content) for item in history]
        kept, dropped = _fit_history(engine, settings, system_prompt, past, current)

        # ⑤ 답변 만들기: 문장마다 검사(OutputGuard)를 통과한 것만 내보냅니다.
        guard = OutputGuard()
        stats = GenerationStats()
        generation_started = time.perf_counter()
        first_piece_at: float | None = None
        stream = engine.stream_reply(
            system_prompt,
            [*kept, current],
            max_tokens=settings.max_new_tokens,
            stats=stats,
        )
        try:
            for piece in stream:
                if first_piece_at is None:
                    piece = piece.lstrip()
                    if not piece:
                        continue
                    first_piece_at = time.perf_counter()
                for sentence in guard.feed(piece):
                    yield {"type": "delta", "text": sentence}
        finally:
            # 중간에 그만두면(브라우저가 '멈춤'을 누르면) 모델도 바로 멈춥니다.
            stream.close()
        for sentence in guard.finish():
            yield {"type": "delta", "text": sentence}

        if not guard.text.strip():
            yield {"type": "delta", "text": EMPTY_REPLY_FALLBACK}
            reply = EMPTY_REPLY_FALLBACK
        else:
            reply = guard.text.rstrip()

        ended = time.perf_counter()
        output_tokens = engine.count_tokens(reply)
        writing_seconds = ended - (first_piece_at or generation_started)
        info = engine.describe()
        yield {
            "type": "done",
            "reply": reply,
            "meta": {
                "engine": info.get("engine"),
                "model": info.get("model"),
                "device": info.get("device"),
                "device_label": info.get("device_label"),
                # 요청을 받은 때부터 답변이 끝날 때까지
                "elapsed_ms": round((ended - started) * 1000),
                # 요청을 받은 때부터 첫 글자가 나올 때까지
                "first_token_ms": round((first_piece_at - started) * 1000) if first_piece_at else None,
                "output_tokens": output_tokens,
                "tokens_per_sec": round(output_tokens / writing_seconds, 1)
                if writing_seconds > 0.05
                else None,
                "finish_reason": stats.finish_reason,
                "guard": {"triggered": guard.triggered, "violations": list(guard.violations)},
                "history_used": len(kept),
                "history_dropped": dropped,
                "image": {"width": image.width, "height": image.height} if image is not None else None,
            },
        }
    except EngineError as exc:
        yield _error_event("engine", str(exc))
    except Exception as exc:
        # 오류의 '종류'만 남깁니다. 오류 메시지에는 대화 내용이 섞일 수 있어 적지 않습니다.
        logger.error("답변을 만드는 중 오류가 났습니다: %s", type(exc).__name__)
        yield _error_event("internal", MSG_INTERNAL)
    finally:
        runtime.lock.release()
