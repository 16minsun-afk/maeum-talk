"""여행 기능에서 무엇이 이 컴퓨터 밖(카카오)으로 나가고, 무엇이 나가지 않는지 확인합니다.

약속
- 여행 기능이 꺼져 있으면(키 없음) 밖으로 나가는 연결이 하나도 없습니다.
- 켜져 있어도 카카오로 나가는 것은 "지역 이름 + 정해 둔 낱말"인 검색어와 좌표뿐입니다.
- '메모'는 노트북 안의 모델만 읽습니다. 카카오로도, 로그로도, 디스크로도 가지 않습니다.
- 키는 응답·로그·오류 어디에도 나오지 않습니다(지도 키만 여행 설정 응답에 담깁니다).
- 카카오 지도 스크립트는 '지도 칸' 문서에서만 허용됩니다. 대화 화면의 규칙은 그대로입니다.
"""

import ipaddress
import logging
import socket
import tempfile
import urllib.parse

import pytest
from helpers import events_of, make_settings
from travel_fakes import JS_KEY, REST_KEY, TRAVEL_ON, FakeKakao, StubKakaoServer

from app.engines.fake import FakeEngine
from app.middleware import MAP_FRAME_CONTENT_SECURITY_POLICY, MAP_FRAME_PATH
from app.travel.kakao import HttpKakaoClient, KakaoError
from app.travel.planner import THEMES

# 로그나 요청에서 찾아볼 '표식'. 실제 여행 계획에 나올 리 없는 말로 정했습니다.
REGION_MARK = "표식지역무지개고래7731"
NOTE_MARK = "표식-여행메모-초록기린-5520"
REPLY_MARK = "표식-모델소개글-보라문어-9914"
PLAN = {
    "region": REGION_MARK,
    "start_date": "2026-12-27",
    "days": 2,
    "themes": ["sights", "culture", "food", "cafe"],
    "pace": "normal",
    "mode": "car",
    "note": NOTE_MARK,
    "start_time": "10:00",
}
ALLOWED_HOSTS = {"dapi.kakao.com", "apis-navi.kakaomobility.com"}
FIXED_WORDS = {search.keyword for theme in THEMES for search in theme.searches} | {"맛집", "카페"}


@pytest.fixture
def stub_server():
    return StubKakaoServer()


@pytest.fixture
def real_client_app(make_client, stub_server):
    """진짜 카카오 클라이언트 코드를 쓰되, 통신 자리만 가짜 서버로 바꾼 앱."""
    kakao = HttpKakaoClient(REST_KEY, opener=stub_server)
    engine = FakeEngine(replies=["1, 2, 3, 4, 5, 6", f"{REPLY_MARK} 라고 소개했습니다."] * 4, record=True)
    return make_client(engine, kakao=kakao, **TRAVEL_ON), engine


def _guard_sockets(monkeypatch) -> list[str]:
    """외부로 나가는 연결을 시도하면 실패하게 해 두고, 시도한 곳을 적어 둡니다."""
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
    return attempts


# ── 꺼져 있을 때 ──────────────────────────────────────────────


def test_no_connection_leaves_this_computer_when_travel_is_off(client, monkeypatch):
    attempts = _guard_sockets(monkeypatch)

    assert client.app.state.kakao is None, "키가 없으면 카카오와 통신하는 물건 자체를 만들지 않습니다"
    assert client.get("/api/travel/config").json()["enabled"] is False
    assert client.post("/api/travel/plan", json=PLAN).status_code == 503
    assert (
        client.post("/api/travel/day", json={"stops": [{"x": 129, "y": 35, "stay_minutes": 1}]}).status_code
        == 503
    )
    assert client.post("/api/chat", json={"message": "안녕하세요"}).status_code == 200
    assert attempts == []


def test_a_real_kakao_client_is_built_only_when_both_keys_exist(tmp_path):
    from app.main import create_app

    off = create_app(make_settings(tmp_path), FakeEngine())
    on = create_app(make_settings(tmp_path, **TRAVEL_ON), FakeEngine())
    assert off.state.kakao is None
    assert isinstance(on.state.kakao, HttpKakaoClient)


# ── 카카오로 나가는 것 ────────────────────────────────────────


def test_only_region_fixed_words_and_coordinates_go_to_kakao(real_client_app, stub_server):
    """진짜 클라이언트가 만든 요청 주소를 하나하나 뜯어 봅니다."""
    client, _ = real_client_app
    events = events_of(client.post("/api/travel/plan", json=PLAN))
    assert events[-1]["type"] == "done"
    client.post(
        "/api/travel/day",
        json={
            "mode": "transit",
            "stops": [
                {"x": 129.1, "y": 35.1, "stay_minutes": 30},
                {"x": 129.2, "y": 35.2, "stay_minutes": 30},
            ],
        },
    )
    assert len(stub_server.requests) >= 8

    for request in stub_server.requests:
        url = urllib.parse.urlsplit(request.full_url)
        params = dict(urllib.parse.parse_qsl(url.query))
        assert url.scheme == "https" and url.netloc in ALLOWED_HOSTS
        assert request.get_method() == "GET" and request.data is None
        # 머리말에는 키와 받을 형식만 있습니다(쿠키나 그 밖의 정보 없음).
        assert {name.lower() for name, _ in request.header_items()} == {"authorization", "accept"}
        assert REST_KEY not in request.full_url and JS_KEY not in request.full_url

        if "query" in params:
            words = params["query"].split()
            if "x" in params:  # 좌표 근처의 식사·카페 자리: 정해 둔 낱말만
                assert params["query"] in {"맛집", "카페"}
            else:  # 명소 찾기: 지역 이름 + 정해 둔 낱말
                assert words[0] == REGION_MARK and words[1] in FIXED_WORDS and len(words) == 2
            assert set(params) <= {"query", "size", "category_group_code", "x", "y", "radius"}
        else:  # 길찾기: 좌표뿐
            for value in params.values():
                assert all(char in "0123456789.,|-RECOMMEND" for char in value), value


def test_memo_and_model_text_never_reach_kakao(real_client_app, stub_server):
    client, _ = real_client_app
    events_of(client.post("/api/travel/plan", json=PLAN))

    sent = " ".join(stub_server.urls)
    assert NOTE_MARK not in sent and REPLY_MARK not in sent
    for request in stub_server.requests:
        assert NOTE_MARK not in str(request.header_items())


def test_memo_is_read_by_the_local_model_only(real_client_app):
    client, engine = real_client_app
    events_of(client.post("/api/travel/plan", json=PLAN))
    assert all(NOTE_MARK in call["turns"][0].text for call in engine.calls[:2])


def test_fake_kakao_plan_makes_no_real_connection(make_client, monkeypatch):
    attempts = _guard_sockets(monkeypatch)
    client = make_client(kakao=FakeKakao(), **TRAVEL_ON)
    assert events_of(client.post("/api/travel/plan", json=PLAN))[-1]["type"] == "done"
    assert attempts == []


# ── 로그와 디스크 ─────────────────────────────────────────────


def _everything(caplog, capfd) -> str:
    printed = capfd.readouterr()
    return caplog.text + printed.out + printed.err


def test_trip_details_and_keys_never_appear_in_logs(real_client_app, caplog, capfd):
    """모든 로그(가장 자세한 DEBUG 단계 포함)와 터미널 출력에 여행 내용과 키가 없어야 합니다."""
    caplog.set_level(logging.DEBUG)
    client, _ = real_client_app
    events_of(client.post("/api/travel/plan", json=PLAN))
    client.get("/api/travel/config")

    everything = _everything(caplog, capfd)
    for secret in (REGION_MARK, NOTE_MARK, REPLY_MARK, REST_KEY, JS_KEY):
        assert secret not in everything


def test_nothing_leaks_into_logs_when_things_fail(make_client, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    broken_engine = FakeEngine(reply_error=RuntimeError(f"모델 오류: {NOTE_MARK}"))
    for kakao in (
        FakeKakao(search_error=KakaoError("auth")),
        FakeKakao(route_error=KakaoError("network")),
        FakeKakao(),
    ):
        client = make_client(broken_engine, kakao=kakao, **TRAVEL_ON)
        client.post("/api/travel/plan", json={**PLAN, "days": 1})

    everything = _everything(caplog, capfd)
    for secret in (REGION_MARK, NOTE_MARK, REST_KEY, JS_KEY):
        assert secret not in everything
    assert "RuntimeError" in everything, "오류의 종류는 남겨야 원인을 찾을 수 있습니다"


def test_unexpected_kakao_failure_is_reported_without_details(make_client, caplog, capfd):
    class Exploding(FakeKakao):
        def search_keyword(self, query, **options):
            raise ValueError(f"응답 처리 실패: {query}")

    caplog.set_level(logging.DEBUG)
    client = make_client(kakao=Exploding(), **TRAVEL_ON)
    events = events_of(client.post("/api/travel/plan", json=PLAN))

    assert events[-1]["code"] == "internal" and REGION_MARK not in events[-1]["message"]
    everything = _everything(caplog, capfd)
    assert REGION_MARK not in everything and "ValueError" in everything


def test_rejected_travel_input_is_not_echoed_back(make_client):
    client = make_client(kakao=FakeKakao(), **TRAVEL_ON)
    for changes in (
        {"region": f"{REGION_MARK}!!"},
        {"note": NOTE_MARK + "가" * 400},
        {"themes": [NOTE_MARK]},
        {"start_time": NOTE_MARK},
    ):
        response = client.post("/api/travel/plan", json={**PLAN, **changes})
        assert response.status_code == 422
        assert REGION_MARK not in response.text and NOTE_MARK not in response.text


def test_plan_writes_nothing_to_disk(real_client_app, monkeypatch, tmp_path):
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.rglob("*"))

    client, _ = real_client_app
    events_of(client.post("/api/travel/plan", json=PLAN))

    assert set(tmp_path.rglob("*")) - before == set()


def test_server_remembers_nothing_between_plans(real_client_app):
    client, engine = real_client_app
    events_of(client.post("/api/travel/plan", json=PLAN))
    seen = len(engine.calls)
    events_of(client.post("/api/travel/plan", json={**PLAN, "region": "강릉", "note": "두 번째 계획"}))

    for call in engine.calls[seen:]:
        text = call["system_prompt"] + call["turns"][0].text
        assert NOTE_MARK not in text and REGION_MARK not in text


# ── 키 ────────────────────────────────────────────────────────


def test_keys_are_hidden_when_settings_are_printed(tmp_path):
    settings = make_settings(tmp_path, **TRAVEL_ON)
    shown = f"{settings!r} {settings} {settings.model_dump()}"
    assert REST_KEY not in shown and JS_KEY not in shown
    assert settings.kakao_rest_api_key_value == REST_KEY


def test_rest_key_is_never_in_any_response(make_client):
    client = make_client(kakao=FakeKakao(), **TRAVEL_ON)
    responses = [
        client.get("/api/health"),
        client.get("/api/resources"),
        client.get("/api/travel/config"),
        client.post("/api/travel/plan", json=PLAN),
        client.post("/api/travel/plan", json={**PLAN, "days": 99}),
    ]
    for response in responses:
        assert REST_KEY not in response.text
        assert REST_KEY not in str(response.headers)


def test_travel_responses_are_never_cached_by_the_browser(make_client):
    client = make_client(kakao=FakeKakao(), **TRAVEL_ON)
    for response in (
        client.get("/api/travel/config"),
        client.post("/api/travel/plan", json=PLAN),
        client.post("/api/travel/day", json={"stops": [{"x": 129, "y": 35, "stay_minutes": 1}]}),
    ):
        assert response.headers["cache-control"] == "no-store"


# ── 다른 곳에서 온 요청 ───────────────────────────────────────


@pytest.mark.parametrize("origin", ["null", "https://evil.example.com", "https://dapi.kakao.com"])
def test_travel_requests_from_elsewhere_are_refused(make_client, origin):
    """지도 칸(샌드박스 프레임, Origin 이 'null')이나 다른 사이트는 여행 API를 부를 수 없습니다."""
    kakao = FakeKakao()
    client = make_client(kakao=kakao, **TRAVEL_ON)
    response = client.post("/api/travel/plan", json=PLAN, headers={"Origin": origin})
    assert response.status_code == 403
    assert kakao.calls == 0


# ── 화면에 붙는 규칙(CSP) ─────────────────────────────────────


@pytest.fixture
def site(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>마음톡</title>", encoding="utf-8")
    (dist / "travel-map.html").write_text("<!doctype html><title>지도</title>", encoding="utf-8")
    (dist / "travel-map.js").write_text("// 지도", encoding="utf-8")
    return dist


def test_main_page_rules_do_not_change_when_travel_is_on(make_client, site):
    """여행 기능을 켜도 대화 화면은 여전히 외부 스크립트를 실행할 수 없고 외부로 보낼 수 없습니다."""
    off = make_client(static_dir=site).get("/")
    on = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get("/")

    assert on.headers["content-security-policy"] == off.headers["content-security-policy"]
    policy = on.headers["content-security-policy"]
    assert "http:" not in policy and "https:" not in policy and "*" not in policy
    assert on.headers["x-frame-options"] == "DENY"
    assert on.headers["referrer-policy"] == "no-referrer"
    # 지도 스크립트 파일도 대화 화면과 같은 규칙을 받습니다(지도 칸 '문서'만 다릅니다).
    script = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get("/travel-map.js")
    assert script.headers["content-security-policy"] == policy


def test_map_frame_allows_only_the_kakao_map_servers(make_client, site):
    response = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get(MAP_FRAME_PATH)
    policy = response.headers["content-security-policy"]

    assert policy == MAP_FRAME_CONTENT_SECURITY_POLICY
    directives = dict(part.strip().split(" ", 1) for part in policy.split(";") if " " in part.strip())
    assert directives["default-src"] == "'none'"
    assert directives["script-src"].split() == ["'self'", "https://dapi.kakao.com", "https://t1.kakaocdn.net"]
    assert directives["img-src"].split() == [
        "'self'",
        "data:",
        "https://t1.kakaocdn.net",
        "https://mts.kakaocdn.net",
    ]
    # 지도 칸은 스크립트로 어떤 서버에도(우리 서버 포함) 자료를 보낼 수 없습니다.
    assert directives["connect-src"] == "'none'" and directives["form-action"] == "'none'"
    assert directives["frame-ancestors"] == "'self'"
    assert "upgrade-insecure-requests" in policy
    assert "http:" not in policy and "*" not in policy and "unsafe-eval" not in policy
    hosts = {word.rstrip(";") for word in policy.split() if word.startswith("https://")}
    assert hosts == {"https://dapi.kakao.com", "https://t1.kakaocdn.net", "https://mts.kakaocdn.net"}
    # 우리 화면 안에만 넣을 수 있고, 카카오에는 주소 앞부분(localhost:8000)만 알립니다.
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["referrer-policy"] == "origin"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_map_frame_gets_the_strict_rules_when_travel_is_off(make_client, site):
    client = make_client(static_dir=site)
    frame, page = client.get(MAP_FRAME_PATH), client.get("/")
    assert frame.headers["content-security-policy"] == page.headers["content-security-policy"]
    assert frame.headers["x-frame-options"] == "DENY"
    assert frame.headers["referrer-policy"] == "no-referrer"
