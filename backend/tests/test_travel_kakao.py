"""카카오 서버와 통신하는 부분(`travel/kakao.py`)을 확인합니다. 실제 통신은 하지 않습니다.

가짜 통신(`FakeOpener`)을 끼워서, 어떤 주소로 무엇을 보내는지와 응답을 어떻게 읽는지를 봅니다.
"""

import io
import json
import urllib.error
import urllib.parse

import pytest
from travel_fakes import REST_KEY

from app.travel import kakao
from app.travel.kakao import HttpKakaoClient, KakaoError

A = (129.1604, 35.1587)
B = (129.0306, 35.0967)
C = (129.2233, 35.1884)


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def read(self, limit: int = -1) -> bytes:
        return self._body if limit < 0 else self._body[:limit]


class FakeOpener:
    """urllib 의 통신을 대신합니다. 받은 요청을 적어 두고, 정해 둔 응답이나 오류를 돌려줍니다."""

    def __init__(self, body=None, error: Exception | None = None) -> None:
        self._body = body if isinstance(body, bytes) else json.dumps(body or {}).encode("utf-8")
        self._error = error
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        self.timeout = timeout
        if self._error is not None:
            raise self._error
        return FakeResponse(self._body)

    @property
    def url(self) -> urllib.parse.SplitResult:
        return urllib.parse.urlsplit(self.requests[-1].full_url)

    @property
    def params(self) -> dict[str, str]:
        return dict(urllib.parse.parse_qsl(self.url.query))


def http_error(status: int, body: dict | None = None) -> urllib.error.HTTPError:
    url = "https://dapi.kakao.com/v2/local/search/keyword.json?query=SECRET-QUERY"
    return urllib.error.HTTPError(
        url, status, "error", {}, io.BytesIO(json.dumps(body or {}).encode("utf-8"))
    )


def client_with(body=None, error: Exception | None = None) -> tuple[HttpKakaoClient, FakeOpener]:
    opener = FakeOpener(body, error)
    return HttpKakaoClient(REST_KEY, timeout=3.0, opener=opener), opener


PLACE_DOC = {
    "id": "26338954",
    "place_name": "연습해수욕장",
    "category_name": "여행 > 관광,명소 > 해수욕장,해변",
    "category_group_code": "AT4",
    "phone": "051-000-0000",
    "address_name": "부산 연습구 연습동 1",
    "road_address_name": "부산 연습구 연습로 1",
    "x": "129.1604",
    "y": "35.1587",
    "place_url": "http://evil.example.com/steal",
    "distance": "",
}


# ── 장소 검색 ─────────────────────────────────────────────────


def test_keyword_search_asks_the_kakao_local_api_with_the_key_in_the_header():
    client, opener = client_with(
        {"documents": [PLACE_DOC], "meta": {"same_name": {"selected_region": "부산광역시"}}}
    )
    result = client.search_keyword("부산 관광명소", category_group_code="AT4")

    assert (opener.url.scheme, opener.url.netloc, opener.url.path) == (
        "https",
        "dapi.kakao.com",
        "/v2/local/search/keyword.json",
    )
    assert opener.params == {"query": "부산 관광명소", "size": "15", "category_group_code": "AT4"}
    request = opener.requests[0]
    assert request.get_method() == "GET"
    assert request.get_header("Authorization") == f"KakaoAK {REST_KEY}"
    assert REST_KEY not in request.full_url, "키는 주소가 아니라 머리말(헤더)에만 싣습니다"
    assert opener.timeout == 3.0
    assert result.region == "부산광역시"
    assert client.calls == 1


def test_search_result_keeps_only_what_kakao_told_us():
    client, _ = client_with({"documents": [PLACE_DOC], "meta": {}})
    place = client.search_keyword("부산 관광명소").places[0]

    assert (place.id, place.name, place.group_code) == ("26338954", "연습해수욕장", "AT4")
    assert (place.x, place.y) == (129.1604, 35.1587)
    assert place.road_address == "부산 연습구 연습로 1"
    # 장소 주소는 카카오가 준 글을 그대로 쓰지 않고 숫자 id 로 직접 만듭니다.
    assert place.url == "https://place.map.kakao.com/26338954"


def test_first_page_is_asked_without_a_page_number_and_later_pages_with_one():
    client, opener = client_with({"documents": []})

    client.search_keyword("부산 관광명소", category_group_code="AT4", page=1)
    assert "page" not in opener.params, "첫 쪽은 예전과 똑같은 요청입니다"

    client.search_keyword("부산 관광명소", category_group_code="AT4", page=2)
    assert opener.params == {
        "query": "부산 관광명소",
        "size": "15",
        "category_group_code": "AT4",
        "page": "2",
    }

    client.search_keyword("부산 관광명소", page=999)
    assert opener.params["page"] == "45", "카카오가 받는 마지막 쪽은 45쪽입니다"


@pytest.mark.parametrize(
    ("meta", "is_end"),
    [
        ({"is_end": False}, False),
        ({"is_end": True}, True),
        ({}, True),  # 알려 주지 않으면 더 없다고 봅니다.
        ({"is_end": "false"}, True),  # 참·거짓이 아닌 값은 믿지 않습니다.
        (None, True),
    ],
)
def test_search_result_says_whether_more_pages_exist(meta, is_end):
    client, _ = client_with({"documents": [PLACE_DOC], "meta": meta})
    assert client.search_keyword("부산 관광명소").is_end is is_end


def test_search_near_a_point_sends_coordinates_and_a_bounded_radius():
    client, opener = client_with({"documents": []})
    client.search_keyword("맛집", category_group_code="FD6", x=129.16, y=35.15, radius=99999, sort="accuracy")

    assert opener.params["x"] == "129.1600000" and opener.params["y"] == "35.1500000"
    assert opener.params["radius"] == "20000", "카카오가 받는 최대 반경은 20km 입니다"
    assert opener.params["sort"] == "accuracy"


@pytest.mark.parametrize(
    "doc",
    [
        {**PLACE_DOC, "id": "12ab"},  # 숫자가 아닌 id
        {**PLACE_DOC, "id": "../../x"},
        {**PLACE_DOC, "place_name": ""},
        {**PLACE_DOC, "x": "여기"},
        {**PLACE_DOC, "y": None},
        "문자열",
    ],
)
def test_odd_search_items_are_skipped(doc):
    client, _ = client_with({"documents": [doc, PLACE_DOC]})
    assert [place.id for place in client.search_keyword("부산 관광명소").places] == ["26338954"]


@pytest.mark.parametrize(
    "body",
    [{}, {"documents": "없음"}, [], pytest.param(b"<html>not json</html>", id="not-json")],
)
def test_unreadable_search_response_is_reported_as_bad_response(body):
    client, _ = client_with(body)
    with pytest.raises(KakaoError) as caught:
        client.search_keyword("부산 관광명소")
    assert caught.value.code == "bad_response"


# ── 길찾기 ────────────────────────────────────────────────────


def _car_section(distance: int, duration: int, vertexes: list[float]) -> dict:
    return {"distance": distance, "duration": duration, "roads": [{"vertexes": vertexes}]}


def test_car_route_sends_only_coordinates_to_kakao_mobility():
    body = {
        "routes": [
            {
                "result_code": 0,
                "sections": [
                    _car_section(12000, 1500, [129.16, 35.15, 129.10, 35.12, 129.03, 35.09]),
                    _car_section(21000, 2400, [129.03, 35.09, 129.22, 35.18]),
                ],
            }
        ]
    }
    client, opener = client_with(body)
    legs = client.route_car([A, B, C])

    assert (opener.url.netloc, opener.url.path) == ("apis-navi.kakaomobility.com", "/v1/directions")
    assert opener.params == {
        "origin": "129.1604000,35.1587000",
        "destination": "129.2233000,35.1884000",
        "waypoints": "129.0306000,35.0967000",
        "priority": "RECOMMEND",
    }
    assert opener.requests[0].get_header("Authorization") == f"KakaoAK {REST_KEY}"
    assert [(leg.distance_m, leg.duration_s) for leg in legs] == [(12000, 1500), (21000, 2400)]
    assert legs[0].path == [(129.16, 35.15), (129.10, 35.12), (129.03, 35.09)]
    assert not legs[0].estimated


def test_car_route_without_a_result_is_no_route():
    client, _ = client_with(
        {"routes": [{"result_code": 104, "result_msg": "출발지와 도착지가 너무 가깝습니다"}]}
    )
    with pytest.raises(KakaoError) as caught:
        client.route_car([A, B])
    assert caught.value.code == "no_route"


def test_car_route_with_the_wrong_number_of_sections_is_not_trusted():
    client, _ = client_with({"routes": [{"result_code": 0, "sections": [_car_section(1, 1, [])]}]})
    with pytest.raises(KakaoError) as caught:
        client.route_car([A, B, C])
    assert caught.value.code == "bad_response"


def test_walk_route_sends_via_points_as_comma_lists():
    leg = {
        "properties": {"distance": 900, "time": 800},
        "steps": [{"path": {"points": [[129.16, 35.15], [129.15, 35.15]]}}],
    }
    client, opener = client_with({"status": "OK", "route": {"legs": [leg, leg]}})
    legs = client.route_walk([A, B, C])

    assert (opener.url.netloc, opener.url.path) == ("dapi.kakao.com", "/v2/routing/walk")
    assert opener.params == {
        "start_x": "129.1604000",
        "start_y": "35.1587000",
        "end_x": "129.2233000",
        "end_y": "35.1884000",
        "via_x": "129.0306000",
        "via_y": "35.0967000",
    }
    assert [(item.distance_m, item.duration_s) for item in legs] == [(900, 800), (900, 800)]
    assert legs[0].path == [(129.16, 35.15), (129.15, 35.15)]


def test_walk_route_that_is_too_far_is_no_route():
    client, _ = client_with({"status": "TOO_FAR_AWAY"})
    with pytest.raises(KakaoError) as caught:
        client.route_walk([A, B])
    assert caught.value.code == "no_route"


def test_transit_route_reads_time_fare_and_transfers():
    body = {
        "status": "OK",
        "routes": [
            {
                "properties": {
                    "type": "BUS_AND_SUBWAY",
                    "totalDistance": 15400,
                    "totalTime": 2700,
                    "transfers": 1,
                    "fare": {"value": 1600, "min": 1600, "max": 1800},
                },
                "steps": [
                    {
                        "properties": {"type": "WALKING"},
                        "path": {"points": [[129.16, 35.15], [129.15, 35.15]]},
                    },
                    {
                        "properties": {"type": "SUBWAY"},
                        "path": {"points": [[129.15, 35.15], [129.03, 35.09]]},
                    },
                ],
            },
            {"properties": {"type": "BUS", "totalDistance": 1, "totalTime": 1}},
        ],
    }
    client, opener = client_with(body)
    leg = client.route_transit(A, B)

    assert (opener.url.netloc, opener.url.path) == ("dapi.kakao.com", "/v2/routing/publictraffic")
    assert set(opener.params) == {"start_x", "start_y", "end_x", "end_y"}
    assert (leg.distance_m, leg.duration_s, leg.fare) == (15400, 2700, 1600)
    assert leg.detail == "버스·지하철, 환승 1회"
    assert len(leg.path) == 4


def test_transit_without_routes_is_no_route():
    for body in ({"status": "NO_RESULTS"}, {"status": "OK", "routes": []}):
        client, _ = client_with(body)
        with pytest.raises(KakaoError) as caught:
            client.route_transit(A, B)
        assert caught.value.code == "no_route"


@pytest.mark.parametrize(
    ("code", "message"),
    [(102, "시작 지점 주변의 도로를 탐색할 수 없음"), (103, "도착 지점 주변의 도로를 탐색할 수 없음")],
)
def test_car_route_from_a_place_far_from_any_road_is_no_route(code, message):
    """실제 카카오 응답(2026-12-20): 산 위 전망대에서 출발·도착하는 길을 물었을 때"""
    client, _ = client_with({"trans_id": "0", "routes": [{"result_code": code, "result_msg": message}]})
    with pytest.raises(KakaoError) as caught:
        client.route_car([A, B, C])
    assert caught.value.code == "no_route"


def test_walk_between_the_same_point_is_a_leg_without_travel():
    """실제 카카오 응답(2026-12-20): 같은 자리 두 곳의 걷는 길은 status 가 SAME_POINT 입니다."""
    same = {"status": "SAME_POINT", "route": {"properties": {"totalDistance": 0, "totalTime": 0}}}
    client, _ = client_with(same)
    (leg,) = client.route_walk([A, A])
    assert (leg.distance_m, leg.duration_s, leg.estimated) == (0, 0, False)

    # 여러 구간을 한꺼번에 물었을 때는 어느 구간이 같은 자리인지 알 수 없으므로 '길 없음'으로 둡니다.
    client, _ = client_with(same)
    with pytest.raises(KakaoError) as caught:
        client.route_walk([A, A, B])
    assert caught.value.code == "no_route"


@pytest.mark.parametrize(
    ("fare", "expected"),
    [
        ({"value": 2100}, (2100, None)),
        ({"min": 1550, "max": 2100}, (1550, 2100)),
        ({"min": 1500, "max": 1500}, (1500, None)),
        ({"max": 2100}, (2100, None)),
        ({"value": 1600, "min": 1600, "max": 1800}, (1600, None)),
        ({}, (None, None)),
        ("무료", (None, None)),
        (None, (None, None)),
    ],
)
def test_transit_fare_is_one_value_or_a_range(fare, expected):
    """실제 카카오 응답(2026-12-20)에서 본 모양: {"value": 2100}, {"min": 1550, "max": 2100}, 요금 없음"""
    props = {"type": "BUS", "totalDistance": 1396, "totalTime": 868, "transfers": 0}
    if fare is not None:
        props["fare"] = fare
    client, _ = client_with({"status": "OK", "routes": [{"properties": props, "steps": []}]})
    leg = client.route_transit(A, B)
    assert (leg.fare, leg.fare_max) == expected
    assert leg.detail == "버스"


def test_route_refuses_more_points_than_kakao_accepts():
    client, opener = client_with({})
    with pytest.raises(ValueError):
        client.route_car([A] * 8)
    with pytest.raises(ValueError):
        client.route_walk([A])
    assert opener.requests == []


def test_long_paths_are_thinned_but_keep_both_ends():
    points = [(129.0 + index * 0.0001, 35.0) for index in range(2000)]
    thin = kakao._thin(points)
    assert len(thin) == kakao._MAX_PATH_POINTS
    assert thin[0] == points[0] and thin[-1] == points[-1]


# ── 오류 ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (http_error(401, {"errorType": "AccessDeniedError", "message": "wrong appKey"}), "auth"),
        (http_error(400, {"code": -401, "msg": "ip mismatched! callerIp=1.2.3.4"}), "auth"),
        (
            http_error(
                403, {"errorType": "NotAuthorizedError", "message": "disabled OPEN_MAP_AND_LOCAL service"}
            ),
            "forbidden",
        ),
        (http_error(429), "quota"),
        (http_error(400, {"code": -10, "msg": "API limit has been exceeded."}), "quota"),
        (http_error(500), "server"),
        (http_error(302), "bad_response"),
        (urllib.error.URLError("no network"), "network"),
        (TimeoutError("timed out"), "network"),
    ],
)
def test_errors_become_a_short_code(error, code):
    client, _ = client_with(error=error)
    with pytest.raises(KakaoError) as caught:
        client.search_keyword("SECRET-QUERY")
    assert caught.value.code == code


class FlakyOpener(FakeOpener):
    """처음 몇 번은 연결 오류를 내고, 그 뒤에는 응답을 돌려줍니다."""

    def __init__(self, body, failures: int) -> None:
        super().__init__(body)
        self._failures = failures

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        self.timeout = timeout
        if len(self.requests) <= self._failures:
            raise urllib.error.URLError("connection reset")
        return FakeResponse(self._body)


def test_a_dropped_connection_is_tried_once_more():
    opener = FlakyOpener({"documents": [PLACE_DOC], "meta": {}}, failures=1)
    client = HttpKakaoClient(REST_KEY, timeout=3.0, opener=opener)
    result = client.search_keyword("부산 관광명소")

    assert [place.name for place in result.places] == ["연습해수욕장"]
    assert client.calls == 2, "다시 보낸 요청도 요청 수에 셉니다"
    first, second = opener.requests
    assert first.full_url == second.full_url
    assert second.get_header("Authorization") == f"KakaoAK {REST_KEY}"


def test_a_connection_that_stays_down_is_given_up_after_two_tries():
    opener = FlakyOpener({}, failures=9)
    client = HttpKakaoClient(REST_KEY, timeout=3.0, opener=opener)
    with pytest.raises(KakaoError) as caught:
        client.search_keyword("부산 관광명소")
    assert caught.value.code == "network"
    assert len(opener.requests) == 2 and client.calls == 2


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500])
def test_an_answer_from_kakao_is_not_asked_again(status):
    """카카오가 거절이나 오류로 '답한' 요청은 다시 보내지 않습니다(같은 답에 한도만 더 씁니다)."""
    client, opener = client_with(error=http_error(status))
    with pytest.raises(KakaoError):
        client.search_keyword("부산 관광명소")
    assert len(opener.requests) == 1 and client.calls == 1


def test_error_never_carries_the_key_the_query_or_the_address():
    """오류에 요청 주소(검색어 포함)나 키가 붙어 다니면 로그로 샐 수 있습니다."""
    client, _ = client_with(error=http_error(401, {"msg": "SECRET-QUERY"}))
    with pytest.raises(KakaoError) as caught:
        client.search_keyword("SECRET-QUERY")

    shown = f"{caught.value} {caught.value!r} {caught.value.args}"
    assert "SECRET-QUERY" not in shown and REST_KEY not in shown and "http" not in shown
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_client_does_not_show_its_key_when_printed():
    client, _ = client_with({})
    assert REST_KEY not in repr(client) and REST_KEY not in str(client)
    assert REST_KEY not in str(vars(client).keys())


def test_redirects_to_other_addresses_are_not_followed():
    """다른 주소로 가라는 응답을 따라가면 키가 그쪽으로 넘어갈 수 있으므로 따라가지 않습니다."""
    handler = kakao._NoRedirect()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example.com/") is None


def test_only_the_two_kakao_hosts_are_ever_used():
    assert kakao.LOCAL_HOST == "https://dapi.kakao.com"
    assert kakao.NAVI_HOST == "https://apis-navi.kakaomobility.com"
