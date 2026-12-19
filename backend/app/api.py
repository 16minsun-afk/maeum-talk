"""API 주소 모음. 모든 주소는 `/api` 로 시작합니다.

- GET  /api/health      서버와 모델의 상태
- GET  /api/resources   화면에 보여 줄 안내 문구와 상담 전화 목록
- POST /api/chat        글로 상담 (JSON)
- POST /api/chat/image  이미지와 함께 상담 (multipart/form-data)

두 chat 주소의 응답은 "한 줄에 JSON 하나"(NDJSON)로 조금씩 흘러나옵니다.
이벤트의 종류와 순서는 `chat_service.py` 맨 위 설명을 보세요.
"""

import json
import threading
import time
from collections.abc import AsyncIterator, Iterator

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from . import __version__
from .chat_service import run_chat
from .config import Settings
from .gpu import GpuStatus, query_gpu
from .images import ImageError, PreparedImage, prepare_image
from .runtime import ModelRuntime
from .safety.resources import public_resources
from .schemas import HISTORY_ADAPTER, ChatRequest, HistoryMessage, InputError, check_chat_input

router = APIRouter()

# nvidia-smi를 너무 자주 부르지 않도록 결과를 잠깐 기억해 둡니다.
_GPU_CACHE_SECONDS = 5.0
_gpu_cache: tuple[float, GpuStatus | None] = (0.0, None)
_gpu_cache_lock = threading.Lock()


def _gpu_status() -> GpuStatus | None:
    global _gpu_cache
    with _gpu_cache_lock:
        checked_at, status = _gpu_cache
        if time.monotonic() - checked_at > _GPU_CACHE_SECONDS:
            status = query_gpu()
            _gpu_cache = (time.monotonic(), status)
        return status


def _runtime(request: Request) -> ModelRuntime:
    return request.app.state.runtime


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/health")
def health(request: Request) -> dict:
    """서버가 켜져 있는지, 모델이 준비됐는지, 어떤 장치에서 도는지 알려 줍니다."""
    runtime, settings = _runtime(request), _settings(request)
    model = runtime.engine.describe()
    gpu = _gpu_status() if model.get("device") == "gpu" else None
    return {
        "status": runtime.status,  # loading / ready / error
        "detail": runtime.error,
        "version": __version__,
        "site_name": settings.site_name,
        "model": model,
        "gpu": gpu.to_dict() if gpu else None,
        "limits": {
            "max_message_chars": settings.max_message_chars,
            "max_history_messages": settings.max_history_messages,
            "max_image_bytes": settings.max_image_bytes,
        },
    }


@router.get("/resources")
def resources() -> dict:
    """화면에 항상 보여 줄 안내 문구와, 위기 때 안내할 상담 전화 목록."""
    return public_resources()


async def _ndjson(events: Iterator[dict]) -> AsyncIterator[bytes]:
    """이벤트를 한 줄에 하나씩 내보냅니다.

    모델은 한 글자씩 만드는 동안 시간이 걸리므로, 서버 전체가 멈추지 않도록 별도
    일꾼(스레드)에서 다음 이벤트를 꺼냅니다.
    """
    try:
        while True:
            event = await run_in_threadpool(next, events, None)
            if event is None:
                break
            yield (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    finally:
        # 브라우저가 중간에 연결을 끊어도 여기로 옵니다. 모델을 멈추고 차례(잠금)를 돌려줍니다.
        events.close()


def _stream(events: Iterator[dict]) -> StreamingResponse:
    return StreamingResponse(
        _ndjson(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def _checked(
    settings: Settings, message: str, history: list[HistoryMessage], *, allow_empty_message: bool = False
) -> str:
    try:
        return check_chat_input(settings, message, history, allow_empty_message=allow_empty_message)
    except InputError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    """글로 상담합니다. 보낼 것: {"message": "...", "history": [{"role": "user", "content": "..."}, ...]}"""
    settings = _settings(request)
    message = _checked(settings, body.message, body.history)
    return _stream(run_chat(_runtime(request), settings, message=message, history=body.history))


@router.post("/chat/image")
async def chat_image(
    request: Request,
    image: UploadFile = File(..., description="이미지 파일 1장 (JPG, PNG, WEBP, GIF, BMP)"),
    message: str = Form("", description="함께 보낼 글(비워도 됩니다)"),
    history: str = Form("[]", description="지난 대화(JSON 문자열)"),
) -> StreamingResponse:
    """이미지와 함께 상담합니다. 이미지는 메모리에서만 처리하고 저장하지 않습니다."""
    settings = _settings(request)
    try:
        past = HISTORY_ADAPTER.validate_json(history)
    except ValidationError:
        raise HTTPException(status_code=422, detail="지난 대화의 형식이 올바르지 않습니다.") from None
    text = _checked(settings, message, past, allow_empty_message=True)

    try:
        raw = await image.read()
    finally:
        await image.close()
    try:
        prepared: PreparedImage = await run_in_threadpool(
            prepare_image,
            raw,
            max_bytes=settings.max_image_bytes,
            max_side=settings.max_image_side,
        )
    except ImageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    finally:
        del raw

    return _stream(run_chat(_runtime(request), settings, message=text, history=past, image=prepared))
