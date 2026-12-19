"""실제 서버를 잠깐 띄워서, 답변이 조금씩 흘러나오는지와 '멈춤'이 되는지 확인합니다.

다른 테스트는 서버를 띄우지 않고 앱을 직접 부르지만, 연결을 중간에 끊는 동작은
진짜 서버(uvicorn)에서만 확인할 수 있어서 이 파일만 127.0.0.1에 서버를 엽니다.
"""

import json
import threading
import time

import httpx2 as httpx
import pytest
import uvicorn
from helpers import make_settings

from app.engines.fake import FakeEngine
from app.main import create_app

LONG_REPLY = " ".join(f"{number}번째 문장입니다." for number in range(1, 201))


@pytest.fixture
def live_server(tmp_path):
    engine = FakeEngine(replies=[LONG_REPLY, "두 번째 답변입니다."], chunk_size=4, delay=0.01)
    app = create_app(make_settings(tmp_path), engine)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "테스트용 서버가 켜지지 않았습니다"
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]

    yield f"http://127.0.0.1:{port}", app, engine

    server.should_exit = True
    thread.join(timeout=10)


def _wait_until(condition, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


def test_reply_arrives_piece_by_piece(live_server):
    base_url, _, _ = live_server
    arrival_times: list[float] = []
    events: list[dict] = []
    with (
        httpx.Client(base_url=base_url, trust_env=False, timeout=30) as http,
        http.stream("POST", "/api/chat", json={"message": "안녕하세요"}) as response,
    ):
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.strip():
                events.append(json.loads(line))
                arrival_times.append(time.monotonic())

    assert events[0]["type"] == "safety" and events[-1]["type"] == "done"
    deltas = [event for event in events if event["type"] == "delta"]
    assert len(deltas) > 50
    # 한꺼번에 오지 않고 시간을 두고 왔는지: 처음과 마지막 조각 사이에 간격이 있어야 합니다.
    assert arrival_times[-1] - arrival_times[0] > 0.5


def test_stopping_midway_stops_the_model_and_frees_the_turn(live_server):
    """브라우저가 '멈춤'을 눌러 연결을 끊으면, 모델도 멈추고 다음 요청을 받을 수 있어야 합니다."""
    base_url, app, engine = live_server
    lock = app.state.runtime.lock

    with (
        httpx.Client(base_url=base_url, trust_env=False, timeout=30) as http,
        http.stream("POST", "/api/chat", json={"message": "긴 답변을 주세요"}) as response,
    ):
        seen = 0
        for line in response.iter_lines():
            if line.strip():
                seen += 1
            if seen >= 5:
                assert lock.locked(), "답변을 만드는 동안에는 차례(잠금)를 잡고 있어야 합니다"
                break  # 여기서 연결을 끊습니다

    assert _wait_until(lambda: engine.cancelled == 1), "모델이 멈추지 않았습니다"
    assert _wait_until(lambda: not lock.locked()), "차례(잠금)가 풀리지 않았습니다"

    # 멈춘 뒤에도 다음 대화가 정상적으로 되어야 합니다.
    with httpx.Client(base_url=base_url, trust_env=False, timeout=30) as http:
        lines = http.post("/api/chat", json={"message": "다시 안녕하세요"}).text.splitlines()
    last = json.loads(lines[-1])
    assert last["type"] == "done" and last["reply"] == "두 번째 답변입니다."
