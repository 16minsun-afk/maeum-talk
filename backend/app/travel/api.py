"""여행 계획 API. 모든 주소는 `/api/travel` 로 시작합니다.

- GET  /api/travel/config  여행 기능이 켜져 있는지, 화면에 보여 줄 선택지(관심사·속도·이동 수단)
- POST /api/travel/plan    지역·날짜·취향으로 여행 계획 만들기 (NDJSON, 이벤트 순서는 `service.py` 참고)
- POST /api/travel/day     고친 하루 코스의 길과 시간표 다시 계산하기

사용자가 적은 글은 모두 요청 '본문'으로 받습니다(주소에 붙이면 서버 접속 기록에 남기 때문입니다).
"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..config import Settings
from ..streaming import stream_events
from .kakao import KakaoClient
from .planner import DEFAULT_THEME, MAX_STOPS_PER_DAY, MODES, PACES, THEMES
from .schemas import MAX_REGION_CHARS, TravelDayRequest, TravelPlanRequest
from .service import recompute_day, run_travel_plan

router = APIRouter()

MSG_DISABLED = (
    "여행 기능이 꺼져 있습니다. backend 폴더의 .env 파일에 카카오 키 2개를 넣고 서버를 다시 켜 주세요."
)


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _kakao(request: Request) -> KakaoClient:
    kakao = request.app.state.kakao
    if kakao is None:
        # 키가 없으면 카카오에 아무것도 묻지 않습니다.
        raise HTTPException(status_code=503, detail=MSG_DISABLED)
    return kakao


@router.get("/config")
def config(request: Request) -> dict:
    """여행 화면을 그리는 데 필요한 것. 지도 키(JavaScript 키)는 기능이 켜져 있을 때만 줍니다.

    REST API 키는 여기에도, 다른 어떤 응답에도 넣지 않습니다.
    """
    settings = _settings(request)
    enabled = request.app.state.kakao is not None
    return {
        "enabled": enabled,
        # 꺼져 있을 때, 키를 넣으려다 생긴 실수가 보이면 그 종류를 알려 줍니다(없으면 null). 키 값은 담지 않습니다.
        "problem": None if enabled else getattr(request.app.state, "travel_problem", None),
        "js_key": settings.kakao_js_key_value if enabled else None,
        "themes": [{"id": theme.id, "label": theme.label} for theme in THEMES],
        "default_theme": DEFAULT_THEME,
        "paces": [{"id": key, "label": label, "per_day": per_day} for key, (label, per_day) in PACES.items()],
        "modes": [{"id": key, "label": label} for key, label in MODES.items()],
        "limits": {
            "max_days": settings.travel_max_days,
            "max_note_chars": settings.travel_max_note_chars,
            "max_region_chars": MAX_REGION_CHARS,
            "max_stops_per_day": MAX_STOPS_PER_DAY,
        },
    }


@router.post("/plan")
async def plan(body: TravelPlanRequest, request: Request) -> StreamingResponse:
    """여행 계획을 만듭니다.

    보낼 것: {"region": "부산", "start_date": "2026-12-27", "days": 2, "themes": ["sights", "food"],
              "pace": "normal", "mode": "car", "note": "많이 걷지 않게", "start_time": "10:00"}
    """
    settings, kakao = _settings(request), _kakao(request)
    if body.days > settings.travel_max_days:
        raise HTTPException(
            status_code=422, detail=f"여행은 {settings.travel_max_days}일까지 짤 수 있습니다."
        )
    if len(body.note) > settings.travel_max_note_chars:
        raise HTTPException(
            status_code=422, detail=f"메모는 {settings.travel_max_note_chars}자까지 적을 수 있습니다."
        )
    return stream_events(
        run_travel_plan(request.app.state.runtime, settings, kakao, request.app.state.travel_lock, body)
    )


@router.post("/day")
async def day(body: TravelDayRequest, request: Request) -> dict:
    """하루 코스를 고친 뒤 길과 시간표를 다시 계산합니다. 보낼 것: 장소들의 좌표와 머무는 시간."""
    return await run_in_threadpool(recompute_day, _kakao(request), body)
