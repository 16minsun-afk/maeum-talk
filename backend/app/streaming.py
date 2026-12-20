"""이벤트를 "한 줄에 JSON 하나"(NDJSON)로 조금씩 흘려보내는 도우미. 대화와 여행 계획이 함께 씁니다."""

import json
from collections.abc import AsyncIterator, Iterator

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse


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


def stream_events(events: Iterator[dict]) -> StreamingResponse:
    return StreamingResponse(
        _ndjson(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
