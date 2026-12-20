"""여행 기능에서 무엇이 이 컴퓨터 밖(카카오)으로 나가고, 무엇이 나가지 않는지 확인합니다.

약속
- 여행 기능이 꺼져 있으면(키 없음) 밖으로 나가는 연결이 하나도 없습니다.
- 켜져 있어도 카카오로 나가는 것은 "지역 이름 + 정해 둔 낱말"인 검색어와 좌표뿐입니다.
- '메모'는 노트북 안의 모델만 읽습니다. 카카오로도, 로그로도, 디스크로도 가지 않습니다.
- 키는 응답·로그·오류 어디에도 나오지 않습니다(지도 키만 여행 설정 응답에 담깁니다).
- 카카오 지도 스크립트는 '지도 칸' 문서에서만 허용됩니다. 지도 칸은 대화 화면과 다른 주소에서만 열립니다.
  대화 화면의 규칙은 '그 지도 칸을 넣을 수 있다'는 것 하나만 늘어납니다.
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
from app.middleware import MAP_FRAME_PATH, map_frame_policy, twin_origin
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
            assert set(params) <= {"query", "size", "category_group_code", "x", "y", "radius", "page"}
            assert params.get("page", "2").isdigit(), "쪽 번호는 숫자뿐입니다"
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
    """다른 사이트나 출처가 없는 문서(Origin 이 'null')는 여행 API를 부를 수 없습니다."""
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


def directives_of(policy: str) -> dict[str, str]:
    """규칙(CSP) 한 줄을 {이름: 값} 으로 나눕니다."""
    parts = [part.strip().split(" ", 1) for part in policy.split(";") if part.strip()]
    return {part[0]: part[1] if len(part) > 1 else "" for part in parts}


def test_main_page_gains_only_the_map_frame_address_when_travel_is_on(make_client, site):
    """여행 기능을 켜도 대화 화면은 여전히 외부 스크립트를 실행할 수 없고 외부로 보낼 수 없습니다.

    늘어나는 것은 하나뿐입니다: '다른 이름의 우리 서버'에 있는 지도 칸을 화면에 넣을 수 있습니다.
    (테스트용 브라우저의 주소는 http://127.0.0.1:8000 이라서 지도 칸은 http://localhost:8000 입니다.)
    """
    off = make_client(static_dir=site).get("/")
    on = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get("/")

    before, after = off.headers["content-security-policy"], on.headers["content-security-policy"]
    assert "frame-src" not in before
    assert after == f"{before}; frame-src http://localhost:8000"
    assert "https:" not in after and "*" not in after and "kakao" not in after
    assert on.headers["x-frame-options"] == "DENY"
    assert on.headers["referrer-policy"] == "no-referrer"
    # 지도 스크립트 파일도 대화 화면과 같은 규칙을 받습니다(지도 칸 '문서'만 다릅니다).
    script = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get("/travel-map.js")
    assert script.headers["content-security-policy"] == after


def test_pages_are_cut_off_from_windows_they_open(make_client, site):
    """화면이 연 창·화면을 연 창과 서로 건드릴 수 없습니다(지도 칸이 새 창을 열어 조종하는 일도 막습니다)."""
    for client in (
        make_client(static_dir=site),
        make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON),
    ):
        assert client.get("/").headers["cross-origin-opener-policy"] == "same-origin"


def test_map_frame_allows_only_the_kakao_map_servers(make_client, site):
    response = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON).get(MAP_FRAME_PATH)
    policy = response.headers["content-security-policy"]

    assert policy == map_frame_policy("http://localhost:8000")
    directives = directives_of(policy)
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
    assert "upgrade-insecure-requests" in directives
    assert "*" not in policy and "unsafe-eval" not in policy
    hosts = {word for value in directives.values() for word in value.split() if "://" in word}
    assert hosts == {
        "https://dapi.kakao.com",
        "https://t1.kakaocdn.net",
        "https://mts.kakaocdn.net",
        "http://localhost:8000",  # 이 문서를 칸으로 넣을 수 있는 우리 화면(frame-ancestors)
    }
    # 카카오에는 주소 앞부분(예: http://127.0.0.1:8000)만 알립니다.
    assert response.headers["referrer-policy"] == "origin"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("travel", [True, False], ids=["여행 켜짐", "여행 꺼짐"])
@pytest.mark.parametrize("path", [MAP_FRAME_PATH, "/travel-map.js"])
def test_browser_must_ask_the_server_before_reusing_a_map_frame_file(make_client, site, path, travel):
    """지도 칸의 파일은 이름에 지문이 없어서, 새 버전에서도 이름이 같습니다.

    브라우저가 기억해 둔 예전 지도 스크립트를 새 화면과 함께 쓰면 서로 말이 안 통할 수 있으므로,
    이 파일들도 쓸 때마다 서버에 바뀌었는지 묻게 합니다(Cache-Control: no-cache).
    """
    options = {"kakao": FakeKakao(), **TRAVEL_ON} if travel else {}
    client = make_client(static_dir=site, **options)
    first = client.get(path)
    assert first.status_code == 200
    assert first.headers["cache-control"] == "no-cache"

    again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    ("host", "other"),
    [
        ("localhost:8000", "http://127.0.0.1:8000"),
        ("127.0.0.1:8000", "http://localhost:8000"),
        ("LOCALHOST:8000", "http://127.0.0.1:8000"),
    ],
)
def test_map_frame_and_page_must_live_at_different_addresses(make_client, site, host, other):
    """지도 칸은 '다른 이름의 우리 화면' 안에만 들어갑니다. 같은 주소의 화면에는 넣을 수 없습니다.

    주소가 다르면 브라우저가 서로의 내용을 읽지 못하게 막습니다. 그래서 카카오 지도 스크립트는
    상담 대화가 있는 화면을 들여다볼 수 없습니다.
    """
    client = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON)
    frame = client.get(MAP_FRAME_PATH, headers={"Host": host})
    page = client.get("/", headers={"Host": host})

    assert directives_of(frame.headers["content-security-policy"])["frame-ancestors"] == other
    assert directives_of(page.headers["content-security-policy"])["frame-src"] == other
    # X-Frame-Options 로는 '다른 주소 하나만 허용'을 적을 수 없어서, 지도 칸에는 붙이지 않습니다.
    assert "x-frame-options" not in frame.headers
    assert "'self'" not in directives_of(frame.headers["content-security-policy"])["frame-ancestors"]


def test_map_frame_cannot_be_used_from_an_address_without_a_twin(make_client, site):
    """localhost·127.0.0.1 이 아닌 이름([::1])으로 열면, 지도 칸을 따로 떼어 놓을 주소가 없어서 넣지 못합니다."""
    client = make_client(static_dir=site, kakao=FakeKakao(), **TRAVEL_ON)
    frame = client.get(MAP_FRAME_PATH, headers={"Host": "[::1]:8000"})
    page = client.get("/", headers={"Host": "[::1]:8000"})

    assert directives_of(frame.headers["content-security-policy"])["frame-ancestors"] == "'none'"
    assert "frame-src" not in page.headers["content-security-policy"]


@pytest.mark.parametrize(
    ("scheme", "host", "expected"),
    [
        ("http", "localhost:8000", "http://127.0.0.1:8000"),
        ("http", "127.0.0.1:8000", "http://localhost:8000"),
        ("http", "localhost:5173", "http://127.0.0.1:5173"),
        ("https", "localhost", "https://127.0.0.1"),
        ("http", " LocalHost:8000 ", "http://127.0.0.1:8000"),
        ("http", "[::1]:8000", None),
        ("http", "example.com", None),
        ("http", "localhost:80; script-src *", None),
        ("http", "localhost:", "http://127.0.0.1"),
        ("javascript", "localhost:8000", None),
        ("http", "", None),
        ("http", None, None),
    ],
)
def test_twin_origin(scheme, host, expected):
    assert twin_origin(scheme, host) == expected


def test_map_frame_gets_the_strict_rules_when_travel_is_off(make_client, site):
    client = make_client(static_dir=site)
    frame, page = client.get(MAP_FRAME_PATH), client.get("/")
    assert frame.headers["content-security-policy"] == page.headers["content-security-policy"]
    assert frame.headers["x-frame-options"] == "DENY"
    assert frame.headers["referrer-policy"] == "no-referrer"
    assert "frame-src" not in page.headers["content-security-policy"]
