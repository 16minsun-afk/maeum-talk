"""모든 테스트가 함께 쓰는 준비물.

테스트는 실제 모델 대신 '연습용 엔진(FakeEngine)'을 씁니다. 그래서 GPU가 없는
GitHub Actions에서도 그대로 돌아갑니다.
"""

import pytest
from fastapi.testclient import TestClient
from helpers import BASE_URL, make_settings

from app.engines.fake import FakeEngine
from app.main import create_app


def pytest_addoption(parser):
    parser.addoption(
        "--run-gpu",
        action="store_true",
        default=False,
        help="실제 모델(GPU)로 하는 테스트도 실행합니다. 모델 파일과 GPU가 있는 컴퓨터에서만 쓰세요.",
    )


def pytest_collection_modifyitems(config, items):
    """`gpu` 표시가 붙은 테스트는 `--run-gpu` 를 붙였을 때만 실행합니다."""
    if config.getoption("--run-gpu"):
        return
    skip = pytest.mark.skip(reason="실제 모델 테스트입니다. 실행하려면 --run-gpu 를 붙이세요.")
    for item in items:
        if "gpu" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def engine() -> FakeEngine:
    # record=True: 엔진이 무엇을 받았는지 테스트에서 들여다볼 수 있게 합니다.
    return FakeEngine(record=True)


@pytest.fixture
def make_client(tmp_path):
    """원하는 엔진·설정으로 테스트용 브라우저(클라이언트)를 만들어 주는 도우미."""
    opened: list[TestClient] = []

    def _make(engine: FakeEngine | None = None, kakao=None, **settings_overrides) -> TestClient:
        # kakao: 여행 기능 테스트에서 쓰는 가짜 카카오(`travel_fakes.FakeKakao`). 실제 카카오에는 접속하지 않습니다.
        app = create_app(
            make_settings(tmp_path, **settings_overrides), engine or FakeEngine(record=True), kakao=kakao
        )
        client = TestClient(app, base_url=BASE_URL)
        client.__enter__()  # 서버 시작(모델 불러오기)까지 실행
        opened.append(client)
        return client

    yield _make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client, engine) -> TestClient:
    return make_client(engine)
