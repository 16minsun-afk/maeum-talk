"""여행 기능 테스트에서 쓰는 가짜 카카오와 연습용 장소들.

테스트와 CI(GitHub Actions)에는 카카오 키가 없습니다. 그래서 인터넷을 쓰지 않고 정해 둔
장소와 길을 돌려주는 가짜를 씁니다. 받은 요청은 `requests` 에 적어 두어, 카카오로 무엇이
나가는지 테스트에서 들여다볼 수 있습니다.
"""

import json
import math
import urllib.parse
from collections.abc import Sequence

from app.travel.kakao import (
    CAR_PATH,
    KEYWORD_PATH,
    TRANSIT_PATH,
    WALK_PATH,
    KakaoError,
    Leg,
    Place,
    Point,
    SearchResult,
)
from app.travel.planner import distance_m

# 실제 키가 아닙니다. 모양(영문·숫자 32자)만 맞춘 테스트용 값입니다.
JS_KEY = "a1" * 16
REST_KEY = "b2" * 16
TRAVEL_ON = {"kakao_js_key": JS_KEY, "kakao_rest_api_key": REST_KEY}


def spot(place_id: str, name: str, x: float, y: float, category="여행 > 관광,명소", group="AT4") -> Place:
    return Place(
        id=place_id,
        name=name,
        category=category,
        group_code=group,
        address=f"부산 연습구 연습동 {place_id}",
        road_address=f"부산 연습구 연습로 {place_id}",
        phone="051-000-0000",
        x=x,
        y=y,
    )


def east_of(point: Point, meters: float) -> Point:
    """point 에서 동쪽으로 meters 만큼 떨어진 곳"""
    x, y = point
    return (x + meters / (111_195 * math.cos(math.radians(y))), y)


def row_of_spots(prefix: str, start: Point, gap_m: float, count: int) -> list[Place]:
    """start 에서 동쪽으로 gap_m 미터씩 떨어진 장소 count 곳(이름은 "연습<prefix>1", "연습<prefix>2" …)"""
    return [
        spot(f"{prefix}{number}", f"연습{prefix}{number}", *east_of(start, gap_m * (number - 1)))
        for number in range(1, count + 1)
    ]


# 세 동네에 세 곳씩(동쪽 바닷가 / 원도심 / 북동쪽). 가까운 곳끼리 같은 날이 되는지 볼 때 씁니다.
EAST = [
    spot("101", "연습해수욕장", 129.1604, 35.1587),
    spot("102", "연습섬산책로", 129.1520, 35.1530),
    spot("103", "연습달맞이길", 129.1790, 35.1570),
]
OLD_TOWN = [
    spot("201", "연습시장", 129.0306, 35.0967, "가정,생활 > 시장 > 전통시장", ""),
    spot("202", "연습타워공원", 129.0325, 35.1006),
    spot("203", "연습문화마을", 129.0106, 35.0975),
]
NORTH_EAST = [
    spot("301", "연습바다절", 129.2233, 35.1884),
    spot("302", "연습과학관", 129.2130, 35.2040, "문화,예술 > 문화시설 > 과학관", "CT1"),
    spot("303", "연습해안공원", 129.2300, 35.1950),
]
# 검색 결과처럼 동네가 뒤섞인 순서
ATTRACTIONS = [
    EAST[0],
    OLD_TOWN[0],
    NORTH_EAST[0],
    EAST[1],
    OLD_TOWN[1],
    NORTH_EAST[1],
    EAST[2],
    OLD_TOWN[2],
    NORTH_EAST[2],
]
# 명소가 아닌 것들(후보에서 빠져야 합니다)
NOT_ATTRACTIONS = [
    spot("901", "연습호텔", 129.16, 35.16, "여행 > 숙박 > 호텔", "AD5"),
    spot("902", "연습주차장", 129.16, 35.16, "교통,수송 > 주차장", "PK6"),
    spot("903", "연습부동산", 129.16, 35.16, "부동산 > 부동산서비스", ""),
]


class FakeKakao:
    def __init__(
        self,
        *,
        places: Sequence[Place] | None = None,
        by_keyword: dict[str, Sequence[Place]] | None = None,
        region: str | None = "부산광역시",
        search_error: KakaoError | None = None,
        break_error: KakaoError | None = None,
        route_error: KakaoError | None = None,
        breaks: bool = True,
        breaks_from_m: int = 0,
        page_size: int | None = None,
        page_error: KakaoError | None = None,
        errors: dict[str, KakaoError] | None = None,
        off_road: Sequence[Point] = (),
        no_transit_under_m: float = 0.0,
        walk_detour: float = 1.2,
    ) -> None:
        """
        places      : 명소 검색이 돌려줄 장소들(비우면 ATTRACTIONS)
        by_keyword  : 검색어의 마지막 낱말별로 다른 결과를 주고 싶을 때
        search_error: 명소 검색에서 낼 오류 / break_error: 식사·카페 검색에서 낼 오류
        route_error : 길찾기에서 낼 오류(자동차·도보·대중교통 모두)
        breaks      : False면 식사·카페 자리를 하나도 돌려주지 않습니다.
        breaks_from_m : 이보다 좁은 반경으로 찾으면 식사·카페 자리가 없습니다(가까이에 가게가 없는 곳 흉내).
        page_size   : 명소 검색 결과를 한 쪽에 이만큼씩 나눠 줍니다(비우면 한 쪽에 모두 줍니다).
        page_error  : 둘째 쪽부터 낼 오류

        아래는 실제 카카오에서 본 동작을 흉내 낼 때 씁니다.
        errors      : 길찾기 종류("car"·"walk"·"transit")별로 낼 오류
        off_road    : 찻길·보행로에서 먼 곳들. 자동차·도보 요청에 하나라도 들어 있으면 '길 없음'
        no_transit_under_m : 두 곳이 이보다 가까우면 대중교통은 '길 없음'
        walk_detour : 걷는 길이 직선거리의 몇 배인지(크게 주면 멀리 돌아가는 길)
        """
        self._places = list(ATTRACTIONS if places is None else places)
        self._by_keyword = dict(by_keyword or {})
        self._region = region
        self._search_error = search_error
        self._break_error = break_error
        self._route_error = route_error
        self._breaks = breaks
        self._breaks_from_m = breaks_from_m
        self._page_size = page_size
        self._page_error = page_error
        self._errors = dict(errors or {})
        self._off_road = set(off_road)
        self._no_transit_under_m = no_transit_under_m
        self._walk_detour = walk_detour
        self._made = 0
        self.calls = 0
        self.requests: list[dict] = []

    # ── 테스트에서 들여다보는 것 ──
    def of(self, kind: str) -> list[dict]:
        return [request for request in self.requests if request["kind"] == kind]

    @property
    def queries(self) -> list[str]:
        return [request["query"] for request in self.of("search")]

    def _note(self, kind: str, **details) -> None:
        self.calls += 1
        self.requests.append({"kind": kind, **details})

    # ── 카카오 흉내 ──
    def search_keyword(
        self, query, *, category_group_code=None, x=None, y=None, radius=None, size=15, sort=None, page=1
    ) -> SearchResult:
        # 첫 쪽을 묻는 요청은 예전과 똑같이 적어 둡니다(쪽 번호는 둘째 쪽부터 적습니다).
        paging = {"page": page} if page > 1 else {}
        self._note("search", query=query, group=category_group_code, x=x, y=y, radius=radius, **paging)
        if x is not None:  # 좌표 근처에서 식사·카페 자리 찾기
            if self._break_error is not None:
                raise self._break_error
            if not self._breaks or (radius or 0) < self._breaks_from_m:
                return SearchResult(places=[])
            self._made += 1
            label, category = (
                ("연습식당", "음식점 > 한식")
                if category_group_code == "FD6"
                else ("연습카페", "음식점 > 카페")
            )
            return SearchResult(
                places=[
                    spot(
                        f"7{self._made:02d}{n}",
                        f"{label}{self._made}-{n}",
                        x + 0.001 * n,
                        y + 0.001,
                        category,
                        category_group_code,
                    )
                    for n in range(1, 4)
                ]
            )
        if self._search_error is not None:
            raise self._search_error
        keyword = query.split()[-1]
        places = list(self._by_keyword.get(keyword, self._places))
        if self._page_size is None:
            return SearchResult(places=places if page == 1 else [], region=self._region)
        if page > 1 and self._page_error is not None:
            raise self._page_error
        start = (page - 1) * self._page_size
        return SearchResult(
            places=places[start : start + self._page_size],
            region=self._region,
            is_end=start + self._page_size >= len(places),
        )

    def _legs(
        self, kind: str, points: Sequence[Point], speed: float, detour: float = 1.2, **extra
    ) -> list[Leg]:
        self._note(kind, points=list(points))
        error = self._route_error or self._errors.get(kind)
        if error is not None:
            raise error
        if kind != "transit" and any(point in self._off_road for point in points):
            raise KakaoError("no_route")
        legs = []
        for a, b in zip(points, points[1:], strict=False):
            meters = round(distance_m(a, b) * detour)
            middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.001)
            legs.append(
                Leg(distance_m=meters, duration_s=round(meters / speed), path=[a, middle, b], **extra)
            )
        return legs

    def route_car(self, points):
        return self._legs("car", points, speed=10.0)

    def route_walk(self, points):
        return self._legs("walk", points, speed=1.2, detour=self._walk_detour)

    def route_transit(self, start, end):
        if distance_m(start, end) < self._no_transit_under_m:
            self._note("transit", points=[start, end])
            raise self._route_error or self._errors.get("transit") or KakaoError("no_route")
        return self._legs("transit", [start, end], speed=5.0, detail="버스, 환승 1회", fare=1550)[0]


class StubKakaoServer:
    """가짜 카카오 '서버'. 진짜 `HttpKakaoClient` 의 통신 자리(opener)에 끼워 씁니다.

    FakeKakao 와 달리 진짜 클라이언트가 만든 요청(주소·머리말)을 그대로 받아 적어 두므로,
    실제로 인터넷으로 나갔을 글자를 하나하나 확인할 수 있습니다.
    """

    def __init__(self) -> None:
        self.requests = []  # urllib.request.Request 들

    @property
    def urls(self) -> list[str]:
        return [urllib.parse.unquote(request.full_url) for request in self.requests]

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        url = urllib.parse.urlsplit(request.full_url)
        params = dict(urllib.parse.parse_qsl(url.query))
        if url.path == KEYWORD_PATH:
            if "x" in params:
                number = len(self.requests)
                places = [
                    spot(
                        f"6{number:03d}",
                        f"연습식당{number}",
                        float(params["x"]),
                        float(params["y"]),
                        "음식점 > 한식",
                        params["category_group_code"],
                    )
                ]
            else:
                places = ATTRACTIONS
            body = {
                "documents": [
                    {
                        "id": place.id,
                        "place_name": place.name,
                        "category_name": place.category,
                        "category_group_code": place.group_code,
                        "phone": place.phone,
                        "address_name": place.address,
                        "road_address_name": place.road_address,
                        "x": str(place.x),
                        "y": str(place.y),
                        "place_url": f"http://place.map.kakao.com/{place.id}",
                    }
                    for place in places
                ],
                "meta": {"same_name": {"selected_region": "부산광역시"}},
            }
        elif url.path == CAR_PATH:
            legs = 1 + (len(params["waypoints"].split("|")) if "waypoints" in params else 0)
            section = {"distance": 4000, "duration": 600, "roads": [{"vertexes": [129.0, 35.0, 129.1, 35.1]}]}
            body = {"routes": [{"result_code": 0, "sections": [section] * legs}]}
        elif url.path == WALK_PATH:
            legs = 1 + (len(params["via_x"].split(",")) if "via_x" in params else 0)
            leg = {
                "properties": {"distance": 900, "time": 800},
                "steps": [{"path": {"points": [[129.0, 35.0], [129.1, 35.1]]}}],
            }
            body = {"status": "OK", "route": {"legs": [leg] * legs}}
        elif url.path == TRANSIT_PATH:
            route = {
                "properties": {
                    "type": "BUS",
                    "totalDistance": 5000,
                    "totalTime": 1200,
                    "transfers": 0,
                    "fare": {"value": 1550},
                },
                "steps": [{"path": {"points": [[129.0, 35.0], [129.1, 35.1]]}}],
            }
            body = {"status": "OK", "routes": [route]}
        else:
            raise AssertionError(f"예상하지 못한 주소로 요청했습니다: {url.netloc}{url.path}")
        return _StubResponse(json.dumps(body).encode("utf-8"))


class _StubResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def read(self, limit: int = -1) -> bytes:
        return self._body if limit < 0 else self._body[:limit]
