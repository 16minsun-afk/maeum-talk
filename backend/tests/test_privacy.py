"""대화와 이미지가 이 컴퓨터 밖으로 나가지 않고, 저장되거나 로그에 남지 않는지 확인합니다."""

import ipaddress
import logging
import os
import socket
import tempfile

import pytest
from helpers import events_of, image_bytes, reply_of
from starlette.formparsers import MultiPartParser

from app.engines.fake import FakeEngine
from app.main import TELEMETRY_OFF

# 로그나 디스크에서 찾아볼 '표식'. 실제 대화에 나올 리 없는 말로 정했습니다.
USER_MARK = "표식-사용자글-무지개고래-7731"
HISTORY_MARK = "표식-지난대화-초록기린-5520"
REPLY_MARK = "표식-모델답변-보라문어-9914"


@pytest.fixture
def marked_client(make_client):
    return make_client(FakeEngine(replies=[f"{REPLY_MARK} 라고 답했습니다."] * 5))


def _talk(client):
    history = [{"role": "user", "content": HISTORY_MARK}, {"role": "assistant", "content": "네."}]
    text = client.post("/api/chat", json={"message": USER_MARK, "history": history})
    image = client.post(
        "/api/chat/image",
        data={"message": USER_MARK},
        files={"image": ("photo.png", image_bytes(size=(300, 300)), "image/png")},
    )
    assert REPLY_MARK in reply_of(events_of(text))
    assert REPLY_MARK in reply_of(events_of(image))


def test_conversation_never_appears_in_logs(marked_client, caplog, capfd):
    """모든 로그(가장 자세한 DEBUG 단계 포함)와 터미널 출력에 대화가 없어야 합니다."""
    caplog.set_level(logging.DEBUG)
    _talk(marked_client)

    printed = capfd.readouterr()
    everything = caplog.text + printed.out + printed.err
    for mark in (USER_MARK, HISTORY_MARK, REPLY_MARK):
        assert mark not in everything


def test_conversation_never_appears_in_logs_when_things_fail(make_client, caplog, capfd):
    """오류가 났을 때 남기는 로그에도 대화가 섞이면 안 됩니다."""
    caplog.set_level(logging.DEBUG)
    client = make_client(FakeEngine(reply_error=RuntimeError(f"모델 오류: {USER_MARK}")))
    response = client.post("/api/chat", json={"message": USER_MARK})

    assert events_of(response)[-1]["code"] == "internal"
    printed = capfd.readouterr()
    assert USER_MARK not in caplog.text + printed.out + printed.err
    assert "RuntimeError" in caplog.text, "오류의 종류는 남겨야 원인을 찾을 수 있습니다"


def test_rejected_input_is_not_echoed_back(client):
    """잘못된 요청에 대한 오류 응답이 사용자가 보낸 내용을 그대로 되돌려 주지 않아야 합니다."""
    too_long = client.post("/api/chat", json={"message": USER_MARK + "가" * 4000})
    bad_role = client.post(
        "/api/chat", json={"message": "안녕", "history": [{"role": "system", "content": USER_MARK}]}
    )
    bad_type = client.post("/api/chat", json={"message": [USER_MARK]})
    for response in (too_long, bad_role, bad_type):
        assert response.status_code == 422
        assert USER_MARK not in response.text


def test_uploads_stay_in_memory(marked_client, monkeypatch, tmp_path):
    """큰 이미지를 올려도 임시 파일이 만들어지지 않아야 합니다."""
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))
    rolled_to_disk: list[int] = []
    original_rollover = tempfile.SpooledTemporaryFile.rollover

    def spy(self):
        rolled_to_disk.append(1)
        return original_rollover(self)

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", spy)

    big = image_bytes(size=(1400, 1400), fmt="BMP")  # 약 5.9MB (Starlette 기본 한도 1MB보다 큼)
    assert len(big) > 5 * 1024 * 1024
    response = marked_client.post(
        "/api/chat/image", data={"message": USER_MARK}, files={"image": ("big.bmp", big, "image/bmp")}
    )

    assert events_of(response)[-1]["type"] == "done"
    assert rolled_to_disk == [], "업로드가 임시 파일로 디스크에 내려갔습니다"
    assert os.listdir(temp_dir) == []


def test_upload_memory_limit_covers_the_largest_allowed_image(client):
    settings = client.app.state.settings
    assert MultiPartParser.spool_max_size > settings.max_image_bytes


def test_nothing_is_written_to_the_project_or_temp_folders(marked_client, monkeypatch, tmp_path):
    """대화 한 번이 끝난 뒤 새로 생긴 파일이 없어야 합니다."""
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))
    monkeypatch.chdir(tmp_path)
    before = {path for path in tmp_path.rglob("*")}

    _talk(marked_client)

    created = {path for path in tmp_path.rglob("*")} - before
    assert created == set()


def test_no_connection_leaves_this_computer(marked_client, monkeypatch):
    """대화 중에 외부로 나가는 연결을 시도하면 실패하게 해 두고, 그래도 대화가 되는지 봅니다."""
    attempts: list[str] = []
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def is_local(host) -> bool:
        if host in (None, "", "localhost"):
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    def guarded_connect(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if not is_local(host):
            attempts.append(str(host))
            raise AssertionError(f"외부 연결 시도: {host}")
        return real_connect(self, address)

    def guarded_getaddrinfo(host, *args, **kwargs):
        if not is_local(host):
            attempts.append(str(host))
            raise AssertionError(f"외부 주소 조회 시도: {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)

    _talk(marked_client)
    assert attempts == []


def test_server_does_not_remember_previous_conversations(make_client):
    """서버는 대화를 기억하지 않습니다. 지난 대화는 브라우저가 보낸 것만 모델에 전달됩니다."""
    engine = FakeEngine(record=True)
    client = make_client(engine)
    client.post("/api/chat", json={"message": USER_MARK})
    client.post("/api/chat", json={"message": "두 번째 대화"})

    second = engine.calls[-1]
    assert [turn.text for turn in second["turns"]] == ["두 번째 대화"]
    assert USER_MARK not in second["system_prompt"]


def test_practice_engine_keeps_nothing_by_default(make_client):
    engine = FakeEngine()  # record=False (기본값)
    client = make_client(engine)
    client.post("/api/chat", json={"message": USER_MARK})
    client.post(
        "/api/chat/image", data={"message": USER_MARK}, files={"image": ("a.png", image_bytes(), "image/png")}
    )
    assert engine.calls == [] and engine.screened == []


def test_external_telemetry_is_switched_off(client):
    """FastAPI에 들어 있는 외부 수집(OpenTelemetry) 기능이 꺼져 있어야 합니다."""
    assert TELEMETRY_OFF == {"tracing": False, "metrics": False, "logs": False, "auto_configure": False}
    assert client.app._native_telemetry.enabled() is False


def test_api_responses_are_never_cached_by_the_browser(client):
    for response in (
        client.get("/api/health"),
        client.get("/api/resources"),
        client.post("/api/chat", json={"message": "안녕하세요"}),
        client.post("/api/chat", json={"message": ""}),
    ):
        assert response.headers["cache-control"] == "no-store"


def test_api_docs_page_is_off_by_default(client, make_client):
    """API 설명 화면은 인터넷(CDN)에서 스크립트를 받아 오므로 기본으로는 꺼 둡니다."""
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/openapi.json").status_code == 404
    assert make_client(enable_docs=True).get("/api/docs").status_code == 200
