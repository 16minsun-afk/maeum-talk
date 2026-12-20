"""백엔드 서버의 시작점.

실행 (backend 폴더에서):
    .venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

서버가 켜질 때 모델을 한 번만 불러오고(`lifespan`), 꺼질 때 내립니다.
"""

import logging
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.formparsers import MultiPartParser

from . import __version__, api
from .config import Settings
from .engines import build_engine
from .engines.base import ChatEngine
from .middleware import LocalOnlyMiddleware, SecurityHeadersMiddleware
from .runtime import ModelRuntime
from .travel import api as travel_api
from .travel.kakao import HttpKakaoClient, KakaoClient
from .travel.setup_check import MESSAGES as SETUP_MESSAGES
from .travel.setup_check import setup_problem

# 이미지 말고도 지난 대화 글이 함께 오므로, 요청 전체 크기는 이만큼 더 받습니다.
_EXTRA_BODY_BYTES = 2 * 1024 * 1024

# FastAPI에는 요청 정보를 외부 수집 서버(OpenTelemetry)로 보낼 수 있는 기능이 들어 있습니다.
# 따로 설정하지 않으면 아무 데도 보내지 않지만, 상담 내용이 밖으로 나갈 길을 아예 닫아 둡니다.
TELEMETRY_OFF = {"tracing": False, "metrics": False, "logs": False, "auto_configure": False}


def _configure_logging() -> None:
    """우리 서버의 안내 문구("모델 준비 완료" 등)를 터미널에 보여 줍니다.

    대화 내용은 어떤 로그에도 남기지 않습니다. 여기에 찍히는 것은 서버 상태뿐입니다.
    """
    logger = logging.getLogger("maeum")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(levelname)s:     [마음톡] %(message)s"))
        logger.addHandler(handler)


def _keep_uploads_in_memory(settings: Settings) -> None:
    """올라온 이미지가 임시 파일로 디스크에 내려가지 않게 합니다.

    Starlette는 1MB가 넘는 업로드를 임시 파일에 씁니다. 그 기준을 우리가 받는
    최대 크기보다 크게 잡아서, 업로드가 항상 메모리에만 머물게 합니다.
    """
    MultiPartParser.spool_max_size = max(
        MultiPartParser.spool_max_size, settings.max_image_bytes + _EXTRA_BODY_BYTES
    )


def _kakao_client(settings: Settings, kakao: KakaoClient | None, problem: str | None) -> KakaoClient | None:
    """여행 기능에 쓸 카카오 클라이언트. 키 2개가 모두 있을 때만 만듭니다(없으면 None = 여행 기능 꺼짐).

    키가 없으면 카카오와 통신하는 물건 자체를 만들지 않으므로, 이 프로그램은 인터넷으로 아무것도 보내지 않습니다.
    problem: 키를 넣으려다 생긴 실수의 종류(travel/setup_check.py). 서버 창에 까닭을 적는 데 씁니다.
    """
    logger = logging.getLogger("maeum")
    if not settings.travel_enabled:
        if problem is not None:
            # 키 값은 적지 않습니다. 까닭과, 어느 쪽이 문제인지만 알립니다.
            logger.warning(
                "여행 기능을 켜지 않았습니다. %s (JavaScript 키: %s, REST API 키: %s)",
                SETUP_MESSAGES[problem],
                "있음" if settings.kakao_js_key_value else "없거나 모양이 다름",
                "있음" if settings.kakao_rest_api_key_value else "없거나 모양이 다름",
            )
        return None
    logger.info(
        "여행 기능이 켜졌습니다(카카오 키 2개 확인). 여행 탭에서 지역 이름과 좌표가 카카오로 전송됩니다."
    )
    if kakao is not None:
        return kakao
    return HttpKakaoClient(settings.kakao_rest_api_key_value, timeout=settings.kakao_timeout_seconds)


def create_app(
    settings: Settings | None = None,
    engine: ChatEngine | None = None,
    kakao: KakaoClient | None = None,
    env_file: Path | None = None,
) -> FastAPI:
    """앱을 만듭니다. 테스트에서는 `engine` 에 연습용 엔진을, `kakao` 에 가짜 카카오를 넣어 씁니다.

    env_file: 여행 기능이 꺼져 있을 때 까닭을 찾아볼 설정 파일. 설정을 직접 넘기지 않으면 backend/.env 입니다.
    """
    if settings is None:
        settings = Settings()
        env_file = env_file or Settings.model_config.get("env_file")
    _configure_logging()
    _keep_uploads_in_memory(settings)
    runtime = ModelRuntime(engine if engine is not None else build_engine(settings))
    travel_problem = setup_problem(settings, env_file)
    kakao = _kakao_client(settings, kakao, travel_problem)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.load_in_background:
            runtime.load_in_background()
        else:
            await run_in_threadpool(runtime.load)
        yield
        runtime.close()

    app = FastAPI(
        title=settings.site_name,
        version=__version__,
        lifespan=lifespan,
        # API 설명 화면(/api/docs)은 인터넷(CDN)에서 스크립트를 받아 오므로 기본으로는 꺼 둡니다.
        docs_url="/api/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.enable_docs else None,
        # 요청 전체 크기 제한(넘으면 413). 이미지 1장 + 지난 대화 글
        max_body_size=settings.max_image_bytes + _EXTRA_BODY_BYTES,
        form_limits={"max_files": 1, "max_fields": 8, "max_part_size": _EXTRA_BODY_BYTES},
        telemetry=TELEMETRY_OFF,
    )
    app.state.settings = settings
    app.state.runtime = runtime
    # None 이면 여행 기능이 꺼져 있다는 뜻입니다.
    app.state.kakao = kakao
    # 키를 넣으려다 생긴 실수의 종류(없으면 None). 화면이 까닭을 알려 주는 데 씁니다.
    app.state.travel_problem = travel_problem
    # 여행 계획은 한 번에 하나만 만듭니다.
    app.state.travel_lock = threading.Lock()

    # 나중에 추가한 것이 바깥쪽입니다. 요청은 LocalOnly → SecurityHeaders 순서로 지나갑니다.
    # 지도 칸(/travel-map.html)에만, 여행 기능이 켜져 있을 때만 카카오 지도 서버를 허용합니다.
    app.add_middleware(SecurityHeadersMiddleware, allow_map_frame=kakao is not None)
    app.add_middleware(
        LocalOnlyMiddleware,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 기본 오류 응답은 사용자가 보낸 내용을 그대로 되돌려 주므로, 어디가 틀렸는지만 알려 줍니다.
        fields = sorted({".".join(str(part) for part in error.get("loc", ())) for error in exc.errors()})
        return JSONResponse(
            status_code=422,
            content={"detail": "요청 형식이 올바르지 않습니다.", "fields": fields},
        )

    app.include_router(api.router, prefix="/api")
    app.include_router(travel_api.router, prefix="/api/travel")

    if (settings.static_dir / "index.html").is_file():
        # 빌드된 화면(frontend/dist)이 있으면 백엔드가 화면도 함께 내보냅니다.
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        def backend_only() -> dict:
            return {
                "message": "마음톡 백엔드가 실행 중입니다. 화면은 frontend 폴더에서 `npm run dev` 를 실행한 뒤 "
                "http://localhost:5173 에서 여세요.",
                "health": "/api/health",
            }

    return app


app = create_app()
