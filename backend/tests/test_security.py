"""이 컴퓨터의 우리 화면에서 온 요청만 받는지 확인합니다."""

import pytest
from helpers import make_settings

from app.config import Settings


def test_server_only_trusts_local_addresses_by_default(tmp_path):
    settings = make_settings(tmp_path)
    assert set(settings.allowed_hosts) == {"localhost", "127.0.0.1", "[::1]"}
    for origin in settings.allowed_origins:
        assert origin.startswith(("http://localhost:", "http://127.0.0.1:"))


def test_defaults_do_not_depend_on_a_local_env_file():
    settings = Settings(_env_file=None)
    assert settings.engine == "llama_cpp"
    assert settings.gguf_repo == "google/gemma-4-12B-it-qat-q4_0-gguf"
    assert settings.enable_docs is False


@pytest.mark.parametrize(
    "host", ["localhost:8000", "127.0.0.1:8000", "localhost", "[::1]:8000", "LOCALHOST:5173"]
)
def test_local_host_headers_are_accepted(client, host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host", ["evil.example", "evil.example:8000", "127.0.0.1.evil.example", "192.168.0.10:8000"]
)
def test_other_host_headers_are_rejected(client, host):
    """다른 주소가 이 서버를 가리키도록 속이는 공격(DNS 리바인딩)을 막습니다."""
    response = client.get("/api/health", headers={"Host": host})
    assert response.status_code == 400


@pytest.mark.parametrize(
    "origin", ["http://localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:8000"]
)
def test_requests_from_our_own_page_are_accepted(client, origin):
    response = client.post("/api/chat", json={"message": "안녕하세요"}, headers={"Origin": origin})
    assert response.status_code == 200


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://localhost:9999", "http://localhost.evil.example:5173", "null"]
)
def test_requests_from_other_websites_are_rejected(client, engine, origin):
    """다른 웹사이트가 사용자의 브라우저를 통해 몰래 상담 요청을 보내지 못해야 합니다."""
    response = client.post("/api/chat", json={"message": "안녕하세요"}, headers={"Origin": origin})
    assert response.status_code == 403
    assert engine.calls == []


def test_cross_site_fetch_is_rejected(client, engine):
    response = client.post(
        "/api/chat", json={"message": "안녕하세요"}, headers={"Sec-Fetch-Site": "cross-site"}
    )
    assert response.status_code == 403
    assert engine.calls == []


def test_other_websites_cannot_read_responses(client):
    """CORS 허용 머리말을 붙이지 않으므로, 다른 웹사이트는 응답을 읽을 수 없습니다."""
    response = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_json_must_be_sent_as_json(client, engine):
    """다른 사이트의 단순 폼 전송(text/plain)으로는 상담 요청을 만들 수 없어야 합니다."""
    response = client.post(
        "/api/chat", content='{"message": "안녕하세요"}', headers={"Content-Type": "text/plain"}
    )
    assert response.status_code == 422
    assert engine.calls == []


def test_oversized_json_body_is_rejected(make_client):
    client = make_client(max_image_bytes=1024)
    response = client.post("/api/chat", json={"message": "가" * (3 * 1024 * 1024)})
    assert response.status_code == 413


def test_security_headers_are_set(client):
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"


def test_only_documented_methods_are_allowed(client):
    assert client.get("/api/chat").status_code == 405
    assert client.delete("/api/health").status_code == 405
    assert client.get("/api/unknown").status_code == 404
