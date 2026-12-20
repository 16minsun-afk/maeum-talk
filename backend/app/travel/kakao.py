"""카카오 서버에 묻는 곳(장소 검색·길찾기).

이 프로그램에서 인터넷으로 요청을 보내는 코드는 이 파일뿐입니다. 그래서 무엇이 밖으로
나가는지 여기만 보면 알 수 있습니다.

보내는 것
- 장소 검색: 검색어(지역 이름 + 우리가 정해 둔 낱말, 예: "부산 관광명소")와 좌표
- 길찾기: 좌표만

보내지 않는 것
- 상담 대화, 이미지, 여행 칸의 '취향 메모'(이 셋은 노트북 안의 모델만 읽습니다)

지키는 것
- 정해 둔 카카오 주소 두 곳으로만 요청합니다. 다른 주소로 넘기는 응답(리다이렉트)은 따라가지 않습니다.
- 키, 요청 주소, 검색어는 로그에 남기지 않습니다. 오류가 나도 '오류의 종류'만 알립니다.
- 받은 결과는 이 요청을 처리하는 동안 메모리에만 두고 저장하지 않습니다.

API 설명(2026-12-20 확인)
- 장소 검색·대중교통·도보: https://developers.kakao.com/docs/ko/kakaomap/rest-api
- 자동차 길찾기: https://developers.kakaomobility.com/guide/navi-api/start.html
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

LOCAL_HOST = "https://dapi.kakao.com"
NAVI_HOST = "https://apis-navi.kakaomobility.com"

KEYWORD_PATH = "/v2/local/search/keyword.json"
TRANSIT_PATH = "/v2/routing/publictraffic"
WALK_PATH = "/v2/routing/walk"
CAR_PATH = "/v1/directions"

# 자동차·도보 길찾기는 한 번에 경유지를 5곳까지 받습니다(출발 + 경유 5 + 도착 = 7곳).
MAX_POINTS_PER_ROUTE = 7
# 장소 검색에서 받을 수 있는 마지막 쪽(카카오 문서: page 는 1~45, 한 쪽에 15곳까지)
MAX_SEARCH_PAGE = 45
# 응답이 지나치게 크면 읽다가 그만둡니다.
_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
# 연결 문제(응답을 받지 못함)일 때 같은 요청을 보내 보는 횟수. 처음 1번 + 다시 1번
_NETWORK_TRIES = 2
# 지도에 그릴 선은 구간마다 이만큼의 점이면 충분합니다.
_MAX_PATH_POINTS = 240

Point = tuple[float, float]  # (경도 x, 위도 y)


class KakaoError(Exception):
    """카카오에 묻다가 생긴 문제. 무엇이 문제였는지는 `code` 로만 알립니다.

    code
    - auth      : 키가 틀렸거나 쓸 수 없음(401)
    - forbidden : 카카오맵 사용 설정이 꺼져 있거나 허용되지 않은 요청(403)
    - quota     : 무료 한도를 넘음
    - network   : 인터넷 연결이 안 되거나 응답이 늦음
    - server    : 카카오 서버 쪽 문제(5xx)
    - bad_response : 응답을 알아볼 수 없음
    - no_route  : 길을 찾지 못함(너무 멀거나 가깝거나, 길이 없음)
    """

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Place:
    """카카오 장소 검색 결과 한 곳. 카카오가 알려 준 값만 담습니다(영업시간·요금은 없습니다)."""

    id: str
    name: str
    category: str  # 예: "여행 > 관광,명소 > 해수욕장,해변"
    group_code: str  # 예: "AT4"(관광명소). 없으면 ""
    address: str
    road_address: str
    phone: str
    x: float  # 경도
    y: float  # 위도

    @property
    def point(self) -> Point:
        return (self.x, self.y)

    @property
    def url(self) -> str:
        # 카카오가 준 주소를 그대로 쓰지 않고, 숫자 id 로 우리가 만듭니다(다른 사이트 주소가 섞일 수 없게).
        return f"https://place.map.kakao.com/{self.id}"


@dataclass(frozen=True)
class SearchResult:
    places: list[Place]
    # 카카오가 검색어에서 알아본 지역 이름(예: "부산광역시"). 못 알아봤으면 None
    region: str | None = None
    # 이 쪽이 마지막 쪽인지. False면 다음 쪽(page)을 더 물을 수 있습니다.
    is_end: bool = True


@dataclass(frozen=True)
class Leg:
    """한 장소에서 다음 장소까지의 이동."""

    distance_m: int
    duration_s: int
    path: list[Point]
    # True면 카카오 길찾기가 아니라 직선거리로 어림한 값입니다.
    estimated: bool = False
    # 대중교통일 때의 설명(예: "버스·지하철, 환승 1회"). 그 가운데 걸어가는 구간은 "도보"
    detail: str = ""
    # 대중교통 요금(원). 타는 버스에 따라 요금이 다르면 fare 가 가장 싼 값, fare_max 가 가장 비싼 값입니다.
    fare: int | None = None
    fare_max: int | None = None


class KakaoClient(Protocol):
    def search_keyword(
        self,
        query: str,
        *,
        category_group_code: str | None = None,
        x: float | None = None,
        y: float | None = None,
        radius: int | None = None,
        size: int = 15,
        sort: str | None = None,
        page: int = 1,
    ) -> SearchResult:
        """검색어로 장소를 찾습니다. `page` 는 결과의 몇 번째 쪽인지(1부터)입니다."""

    def route_car(self, points: Sequence[Point]) -> list[Leg]:
        """자동차 길. 점이 n개면 구간 n-1개를 돌려줍니다(최대 7곳)."""

    def route_walk(self, points: Sequence[Point]) -> list[Leg]:
        """걷는 길. 점이 n개면 구간 n-1개를 돌려줍니다(최대 7곳)."""

    def route_transit(self, start: Point, end: Point) -> Leg:
        """대중교통 길(출발 → 도착 한 구간)."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """다른 주소로 가라는 응답을 따라가지 않습니다(키가 다른 곳으로 넘어가지 않게)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _default_opener() -> Callable:
    return urllib.request.build_opener(_NoRedirect).open


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _whole(value) -> int:
    number = _number(value)
    return max(0, round(number)) if number is not None else 0


def _text(value, limit: int = 200) -> str:
    return " ".join(str(value).split())[:limit] if isinstance(value, str) else ""


def _thin(points: list[Point]) -> list[Point]:
    """선을 이루는 점이 너무 많으면 일정한 간격으로 솎아 냅니다(처음과 끝은 남깁니다)."""
    if len(points) <= _MAX_PATH_POINTS:
        return points
    step = (len(points) - 1) / (_MAX_PATH_POINTS - 1)
    return [points[round(index * step)] for index in range(_MAX_PATH_POINTS)]


def _pairs(points) -> list[Point]:
    """[[x, y], ...] 모양을 읽습니다."""
    out: list[Point] = []
    if isinstance(points, list):
        for item in points:
            if isinstance(item, list | tuple) and len(item) >= 2:
                x, y = _number(item[0]), _number(item[1])
                if x is not None and y is not None:
                    out.append((x, y))
    return out


def _flat(values) -> list[Point]:
    """[x, y, x, y, ...] 모양을 읽습니다(자동차 길찾기)."""
    out: list[Point] = []
    if isinstance(values, list):
        for index in range(0, len(values) - 1, 2):
            x, y = _number(values[index]), _number(values[index + 1])
            if x is not None and y is not None:
                out.append((x, y))
    return out


def parse_places(data) -> SearchResult:
    """장소 검색 응답을 읽습니다. 모양이 이상한 항목은 건너뜁니다."""
    if not isinstance(data, dict) or not isinstance(data.get("documents"), list):
        raise KakaoError("bad_response")
    places: list[Place] = []
    for doc in data["documents"]:
        if not isinstance(doc, dict):
            continue
        place_id = _text(doc.get("id"), 20)
        name = _text(doc.get("place_name"), 80)
        x, y = _number(doc.get("x")), _number(doc.get("y"))
        if not place_id.isascii() or not place_id.isdigit() or not name or x is None or y is None:
            continue
        places.append(
            Place(
                id=place_id,
                name=name,
                category=_text(doc.get("category_name"), 120),
                group_code=_text(doc.get("category_group_code"), 8),
                address=_text(doc.get("address_name"), 120),
                road_address=_text(doc.get("road_address_name"), 120),
                phone=_text(doc.get("phone"), 30),
                x=x,
                y=y,
            )
        )
    region = None
    is_end = True
    meta = data.get("meta")
    if isinstance(meta, dict):
        if isinstance(meta.get("same_name"), dict):
            region = _text(meta["same_name"].get("selected_region"), 40) or None
        # 카카오가 분명하게 "더 있다"(false)고 할 때만 다음 쪽이 있다고 봅니다.
        is_end = meta.get("is_end") is not False
    return SearchResult(places=places, region=region, is_end=is_end)


def parse_car(data, legs_expected: int) -> list[Leg]:
    try:
        route = data["routes"][0]
    except (KeyError, IndexError, TypeError):
        raise KakaoError("bad_response") from None
    if not isinstance(route, dict):
        raise KakaoError("bad_response")
    if route.get("result_code") != 0:
        raise KakaoError("no_route")
    sections = route.get("sections")
    if not isinstance(sections, list) or len(sections) != legs_expected:
        raise KakaoError("bad_response")
    legs: list[Leg] = []
    for section in sections:
        if not isinstance(section, dict):
            raise KakaoError("bad_response")
        path: list[Point] = []
        for road in section.get("roads") or []:
            if isinstance(road, dict):
                path.extend(_flat(road.get("vertexes")))
        legs.append(
            Leg(
                distance_m=_whole(section.get("distance")),
                duration_s=_whole(section.get("duration")),
                path=_thin(path),
            )
        )
    return legs


def _path_of_steps(steps) -> list[Point]:
    path: list[Point] = []
    for step in steps if isinstance(steps, list) else []:
        if isinstance(step, dict) and isinstance(step.get("path"), dict):
            path.extend(_pairs(step["path"].get("points")))
    return path


def parse_walk(data, legs_expected: int) -> list[Leg]:
    if not isinstance(data, dict):
        raise KakaoError("bad_response")
    if data.get("status") == "SAME_POINT" and legs_expected == 1:
        # 카카오가 "출발지와 도착지가 같은 자리"라고 알려 준 경우: 이동이 없는 구간입니다.
        return [Leg(distance_m=0, duration_s=0, path=[])]
    if data.get("status") != "OK":
        raise KakaoError("no_route" if isinstance(data.get("status"), str) else "bad_response")
    route = data.get("route")
    raw_legs = route.get("legs") if isinstance(route, dict) else None
    if not isinstance(raw_legs, list) or len(raw_legs) != legs_expected:
        raise KakaoError("bad_response")
    legs: list[Leg] = []
    for raw in raw_legs:
        props = raw.get("properties") if isinstance(raw, dict) else None
        if not isinstance(props, dict):
            raise KakaoError("bad_response")
        legs.append(
            Leg(
                distance_m=_whole(props.get("distance")),
                duration_s=_whole(props.get("time")),
                path=_thin(_path_of_steps(raw.get("steps"))),
            )
        )
    return legs


_TRANSIT_LABELS = {"BUS": "버스", "SUBWAY": "지하철", "BUS_AND_SUBWAY": "버스·지하철"}


def _fare_range(fare) -> tuple[int | None, int | None]:
    """요금을 (가장 싼 값, 가장 비싼 값)으로 읽습니다. 값이 하나뿐이면 뒤쪽은 None 입니다.

    카카오는 요금을 {"value": 2100} 으로 주거나, 타는 버스에 따라 요금이 다르면
    {"min": 1550, "max": 2100} 으로 줍니다(2026-12-20 실제 응답에서 확인).
    """
    if not isinstance(fare, dict):
        return None, None
    value = _whole(fare.get("value")) or None
    if value is not None:
        return value, None
    low, high = _whole(fare.get("min")) or None, _whole(fare.get("max")) or None
    if low is None:
        return high, None
    return low, high if high is not None and high > low else None


def parse_transit(data) -> Leg:
    if not isinstance(data, dict):
        raise KakaoError("bad_response")
    if data.get("status") != "OK":
        raise KakaoError("no_route" if isinstance(data.get("status"), str) else "bad_response")
    routes = data.get("routes")
    if not isinstance(routes, list) or not routes or not isinstance(routes[0], dict):
        raise KakaoError("no_route")
    route = routes[0]
    props = route.get("properties")
    if not isinstance(props, dict):
        raise KakaoError("bad_response")
    label = _TRANSIT_LABELS.get(props.get("type"), "대중교통")
    transfers = _whole(props.get("transfers"))
    detail = f"{label}, 환승 {transfers}회" if transfers else label
    fare, fare_max = _fare_range(props.get("fare"))
    return Leg(
        distance_m=_whole(props.get("totalDistance")),
        duration_s=_whole(props.get("totalTime")),
        path=_thin(_path_of_steps(route.get("steps"))),
        detail=detail,
        fare=fare,
        fare_max=fare_max,
    )


def _coordinate(value: float) -> str:
    return f"{value:.7f}"


class HttpKakaoClient:
    """실제 카카오 서버에 묻는 클라이언트."""

    def __init__(self, rest_api_key: str, *, timeout: float = 6.0, opener: Callable | None = None) -> None:
        self._authorization = f"KakaoAK {rest_api_key}"
        self._timeout = timeout
        # opener: 테스트에서 가짜 통신으로 바꿔 끼울 수 있게 열어 둔 자리
        self._open = opener or _default_opener()
        # 지금까지 카카오에 보낸 요청 수(화면과 테스트에서 확인용)
        self.calls = 0

    def __repr__(self) -> str:  # 키가 실수로 출력되지 않게 합니다.
        return "HttpKakaoClient(rest_api_key=***)"

    def _get(self, host: str, path: str, params: dict[str, str]):
        url = f"{host}{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, method="GET")
        # 다른 주소로 넘어갈 때는 따라붙지 않는 방식으로 키를 싣습니다.
        request.add_unredirected_header("Authorization", self._authorization)
        request.add_unredirected_header("Accept", "application/json")
        raw = b""
        for attempt in range(_NETWORK_TRIES):
            self.calls += 1
            try:
                with self._open(request, timeout=self._timeout) as response:
                    raw = response.read(_MAX_RESPONSE_BYTES + 1)
                break
            except urllib.error.HTTPError as exc:
                # 오류 객체에는 요청 주소(검색어 포함)가 들어 있으므로 이어 붙이지 않고(from None) 종류만 알립니다.
                raise KakaoError(_code_for_status(exc.code, _error_code_in(exc))) from None
            except Exception:
                # 연결이 잠깐 끊긴 것일 수 있어 한 번만 다시 묻습니다(카카오가 답한 오류는 다시 묻지 않습니다).
                if attempt + 1 == _NETWORK_TRIES:
                    raise KakaoError("network") from None
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise KakaoError("bad_response")
        try:
            return json.loads(raw)
        except ValueError:
            raise KakaoError("bad_response") from None

    def search_keyword(
        self,
        query: str,
        *,
        category_group_code: str | None = None,
        x: float | None = None,
        y: float | None = None,
        radius: int | None = None,
        size: int = 15,
        sort: str | None = None,
        page: int = 1,
    ) -> SearchResult:
        params = {"query": query, "size": str(max(1, min(size, 15)))}
        if page > 1:  # 카카오가 받는 범위는 1~45쪽입니다.
            params["page"] = str(min(int(page), MAX_SEARCH_PAGE))
        if category_group_code:
            params["category_group_code"] = category_group_code
        if x is not None and y is not None:
            params["x"], params["y"] = _coordinate(x), _coordinate(y)
            if radius is not None:
                params["radius"] = str(max(0, min(int(radius), 20000)))
        if sort in ("accuracy", "distance"):
            params["sort"] = sort
        return parse_places(self._get(LOCAL_HOST, KEYWORD_PATH, params))

    def route_car(self, points: Sequence[Point]) -> list[Leg]:
        _check_points(points)
        params = {
            "origin": _xy(points[0]),
            "destination": _xy(points[-1]),
            "priority": "RECOMMEND",
        }
        if len(points) > 2:
            params["waypoints"] = "|".join(_xy(point) for point in points[1:-1])
        return parse_car(self._get(NAVI_HOST, CAR_PATH, params), len(points) - 1)

    def route_walk(self, points: Sequence[Point]) -> list[Leg]:
        _check_points(points)
        params = {
            "start_x": _coordinate(points[0][0]),
            "start_y": _coordinate(points[0][1]),
            "end_x": _coordinate(points[-1][0]),
            "end_y": _coordinate(points[-1][1]),
        }
        if len(points) > 2:
            params["via_x"] = ",".join(_coordinate(point[0]) for point in points[1:-1])
            params["via_y"] = ",".join(_coordinate(point[1]) for point in points[1:-1])
        return parse_walk(self._get(LOCAL_HOST, WALK_PATH, params), len(points) - 1)

    def route_transit(self, start: Point, end: Point) -> Leg:
        params = {
            "start_x": _coordinate(start[0]),
            "start_y": _coordinate(start[1]),
            "end_x": _coordinate(end[0]),
            "end_y": _coordinate(end[1]),
        }
        return parse_transit(self._get(LOCAL_HOST, TRANSIT_PATH, params))


def _xy(point: Point) -> str:
    return f"{_coordinate(point[0])},{_coordinate(point[1])}"


def _check_points(points: Sequence[Point]) -> None:
    if not 2 <= len(points) <= MAX_POINTS_PER_ROUTE:
        raise ValueError("길찾기는 2곳 이상 7곳 이하로만 묻습니다.")


def _error_code_in(exc: urllib.error.HTTPError) -> int | None:
    """오류 응답에 적힌 숫자 코드만 읽습니다(글은 읽지 않습니다)."""
    try:
        body = json.loads(exc.read(64 * 1024))
    except Exception:
        return None
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, int) else None


def _code_for_status(status: int, kakao_code: int | None) -> str:
    if status == 429 or kakao_code == -10:
        return "quota"
    if status == 401 or kakao_code == -401:
        return "auth"
    if status == 403:
        return "forbidden"
    if status >= 500:
        return "server"
    return "bad_response"
