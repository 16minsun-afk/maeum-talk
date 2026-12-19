"""서버 상태(/api/health)와 안내 자료(/api/resources), 모델을 불러오는 동안의 동작."""

import time

from helpers import events_of, types_of

from app.engines.base import EngineError
from app.engines.fake import FakeEngine


def test_health_reports_ready_model(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ready"
    assert body["detail"] is None
    assert body["site_name"] == "마음톡"
    assert body["model"]["engine"] == "fake"
    assert body["limits"]["max_message_chars"] == 4000
    assert body["limits"]["max_image_bytes"] == 10 * 1024 * 1024


def test_model_is_loaded_once_at_startup_and_closed_at_shutdown(make_client):
    engine = FakeEngine()
    client = make_client(engine)
    assert engine.loaded is True
    for _ in range(3):
        client.post("/api/chat", json={"message": "안녕하세요"})
    assert engine.loaded is True and engine.closed is False
    client.__exit__(None, None, None)  # 서버 종료
    assert engine.closed is True
    client.__enter__()  # 뒷정리(fixture)가 다시 닫을 수 있게 열어 둡니다


def test_resources_lists_verified_hotlines(client):
    body = client.get("/api/resources").json()
    phones = [hotline["phone"] for hotline in body["hotlines"]]
    assert phones[0] == "109", "자살예방상담전화 109가 맨 위에 있어야 합니다"
    assert {"109", "1577-0199", "1388", "1588-9191"} <= set(phones)
    assert any("119" in phone for phone in phones)
    assert "전문 상담이나 진료를 대신하지 않습니다" in body["disclaimer"]
    assert "109" in body["disclaimer"]
    assert body["verified_on"]
    for hotline in body["hotlines"]:
        assert hotline["source_url"].startswith("https://"), "번호마다 확인한 공식 출처가 있어야 합니다"
        assert hotline["tel"].isdigit()


def test_while_model_is_loading_health_says_loading_and_chat_explains(make_client):
    client = make_client(FakeEngine(load_delay=0.3), load_in_background=True)
    assert client.get("/api/health").json()["status"] == "loading"

    events = events_of(client.post("/api/chat", json={"message": "안녕하세요"}))
    assert types_of(events) == ["safety", "error"]
    assert events[1]["code"] == "model_loading"

    deadline = time.monotonic() + 10
    while client.get("/api/health").json()["status"] != "ready":
        assert time.monotonic() < deadline, "모델 불러오기가 끝나지 않았습니다"
        time.sleep(0.05)
    assert "done" in types_of(events_of(client.post("/api/chat", json={"message": "안녕하세요"})))


def test_when_model_fails_to_load_health_shows_reason(make_client):
    client = make_client(FakeEngine(load_error=EngineError("모델 파일이 없습니다(테스트).")))
    body = client.get("/api/health").json()
    assert body["status"] == "error"
    assert body["detail"] == "모델 파일이 없습니다(테스트)."

    events = events_of(client.post("/api/chat", json={"message": "안녕하세요"}))
    assert types_of(events) == ["safety", "error"]
    assert events[1]["code"] == "model_error"


def test_unexpected_load_error_does_not_crash_server(make_client):
    client = make_client(FakeEngine(load_error=RuntimeError("boom")))
    body = client.get("/api/health").json()
    assert body["status"] == "error"
    assert "RuntimeError" in body["detail"]
