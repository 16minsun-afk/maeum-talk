"""찾은 장소를 날짜별 코스와 시간표로 엮는 계산.

여기에는 모델(AI)이 없습니다. 같은 입력이면 늘 같은 결과가 나오는 계산만 있습니다.

하는 일
1. gather_candidates : 카카오에서 '실제로 있는' 명소 후보를 모읍니다.
2. order_tour        : 고른 장소들을 가까운 곳끼리 이어지게 줄 세웁니다.
3. split_days        : 그 줄을 날짜 수만큼 나눕니다(가까운 곳끼리 같은 날이 됩니다). 자동차 여행에 씁니다.
   pick_nearby_days  : 도보·대중교통 여행에서는 2·3 대신 이것을 씁니다. 하루에 들르는 곳이
                       서로 가까운 묶음이 되도록 후보 가운데에서 다시 고릅니다.
4. add_breaks        : 날마다 식사·카페 자리를 근처에서 찾아 끼워 넣습니다.
5. route_stops       : 장소 사이의 길과 걸리는 시간을 카카오에 묻습니다(안 되는 구간만 직선거리로 어림).
6. schedule          : 머무는 시간과 이동 시간을 더해 시간표를 만듭니다.

시간표의 모든 시각은 '예상'입니다. 영업시간·휴무일·요금은 카카오가 알려 주지 않으므로 다루지 않습니다.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from .kakao import MAX_POINTS_PER_ROUTE, KakaoClient, KakaoError, Leg, Place, Point

Mode = Literal["car", "transit", "walk"]
Kind = Literal["attraction", "meal", "cafe"]

MODES: dict[str, str] = {"car": "자동차", "transit": "대중교통", "walk": "도보"}
# 하루에 들르는 명소 수
PACES: dict[str, tuple[str, int]] = {
    "relaxed": ("여유롭게", 2),
    "normal": ("보통", 3),
    "packed": ("알차게", 4),
}
# 명소에 머무는 시간(분)
_STAY_ATTRACTION = {"relaxed": 100, "normal": 90, "packed": 70}
_STAY = {"meal": 60, "cafe": 40}

# 모델에게 보여 주고 고르게 할 후보의 최대 개수
MAX_CANDIDATES = 36
# 하루에 넣을 수 있는 장소 수(식사·카페 포함). 길찾기 요청 수를 묶어 두는 역할도 합니다.
MAX_STOPS_PER_DAY = 8


@dataclass(frozen=True)
class Search:
    keyword: str  # 지역 이름 뒤에 붙일 낱말(우리가 정해 둔 것만 씁니다)
    group_code: str | None = None  # 카카오의 분류 코드(AT4 관광명소, CT1 문화시설 등)


@dataclass(frozen=True)
class Theme:
    id: str
    label: str
    searches: tuple[Search, ...]


# 화면에서 고르는 '관심사'. 사용자가 쓴 글이 아니라 여기 적힌 낱말만 카카오 검색어에 들어갑니다.
THEMES: tuple[Theme, ...] = (
    Theme("sights", "명소·볼거리", (Search("관광명소", "AT4"), Search("가볼만한곳", "AT4"))),
    Theme("nature", "자연·풍경", (Search("공원", "AT4"), Search("전망대", "AT4"))),
    Theme("culture", "역사·문화", (Search("박물관", "CT1"), Search("유적지", "AT4"))),
    Theme("market", "시장·거리", (Search("전통시장"), Search("테마거리", "AT4"))),
    Theme("activity", "체험·놀거리", (Search("테마파크", "AT4"), Search("체험", "AT4"))),
    # 아래 둘은 명소를 찾는 데 쓰지 않고, 코스에 저녁 식사·카페 자리를 넣을지 정합니다.
    Theme("food", "맛집", ()),
    Theme("cafe", "카페", ()),
)
THEME_BY_ID = {theme.id: theme for theme in THEMES}
DEFAULT_THEME = "sights"

# 명소 후보로 받아들이는 분류. 그 밖의 것(음식점, 숙박, 주차장, 학원 등)은 뺍니다.
_ATTRACTION_GROUPS = {"AT4", "CT1"}
_ATTRACTION_CATEGORY_PREFIXES = ("여행", "문화,예술", "가정,생활 > 시장", "스포츠,레저")
# 식사 자리로 쓰지 않는 분류(카카오 분류 이름에 이 말이 들어 있으면 뺍니다)
_NOT_FOR_MEAL = ("술집", "호프", "주점", "유흥", "나이트", "포장마차", "간식", "패스트푸드")

_BREAK_SEARCH: dict[str, tuple[str, str]] = {"meal": ("맛집", "FD6"), "cafe": ("카페", "CE7")}
# 식사·카페 자리를 찾는 반경(미터). 앞의 값으로 못 찾으면 다음 값으로 넓힙니다.
_BREAK_RADII = (1500, 5000)
# 걸어서 다니는 날에는 코스에서 멀리 벗어나지 않게 더 좁게 찾습니다. 그 안에 없으면 그 자리는 비워 둡니다.
BREAK_RADII_BY_MODE: dict[str, tuple[int, ...]] = {"walk": (500, 1000, 2000), "transit": (1000, 3000)}

# 도보·대중교통 여행에서는 하루에 들르는 명소들이 서로 이 거리(직선, 미터) 안에 모여 있도록 고릅니다.
# 앞의 값으로 그런 묶음을 찾지 못하면 다음 값으로 넓혀 다시 찾습니다(끝까지 없으면 거리를 따지지 않습니다).
# 자동차 여행에는 쓰지 않습니다.
# 2026-12-20 실제 카카오로 만든 강릉 당일치기 도보 계획에서 구간이 11.3km·7.4km·15.5km로 나온 것을 보고 넣었습니다.
NEARBY_LIMITS: dict[str, tuple[int, ...]] = {
    "walk": (1500, 2500, 4000, 7000, 12000),
    "transit": (5000, 8000, 12000, 20000),
}
# 도보·대중교통 여행에서 후보를 모을 때, 검색어마다 결과를 몇 쪽까지 받을지(한 쪽에 15곳).
# 카카오는 검색어 하나에 45곳까지만 보여 주므로(pageable_count) 3쪽이 끝입니다.
# 2026-12-20 실제 카카오로 세어 보니 '명소·볼거리'만 고르면 첫 쪽의 후보가 15곳뿐이라,
# 이틀·사흘짜리 도보 여행에서는 가까이 모인 곳이 모자랐습니다(부산 이틀째 5.9km, 강릉 사흘째 6.1km).
SEARCH_PAGES: dict[str, int] = {"walk": 3, "transit": 3}

# '가까운 거리'로 치는 끝(미터). 이 안에서는 먼저 고른 곳이 하나라도 든 묶음을 먼저 찾습니다.
# 또 모든 날의 명소가 이 거리 안에 모였을 때만 화면에 '가까운 곳끼리 골랐다'고 알립니다.
# (후보가 서로 멀어서 더 넓혀 고른 날이 있으면 그렇게 말하지 않습니다.)
NEAR_ENOUGH_M: dict[str, int] = {"walk": 2500, "transit": 8000}

# 카카오 길찾기를 쓸 수 없을 때 직선거리로 어림하는 값(실제 길은 직선보다 깁니다)
_DETOUR = 1.35
_SPEED_KMH = {"car": 30.0, "transit": 18.0, "walk": 4.2}
_OVERHEAD_S = {"car": 240, "transit": 480, "walk": 0}
# 대중교통을 골라도 이보다 가까우면(직선거리) 걸어갑니다.
# 2026-12-20 실제 카카오 응답: 300m쯤 떨어진 두 곳은 대중교통 길이 '결과 없음'이었고,
# 600m쯤 떨어진 두 곳은 버스(14분)보다 걷는 길(12분)이 빨랐습니다.
_WALKABLE_M = 800
# 가까운데도 걸어서 이 시간을 넘으면(길이 멀리 돌아가는 곳) 버스·지하철도 알아보고 빠른 쪽을 씁니다.
_WALK_OK_S = 20 * 60
# 카카오가 버스·지하철 길을 찾지 못한 구간은, 이보다 가까우면(직선거리) 걷는 길로 안내합니다.
_WALK_INSTEAD_M = 2000
# 대중교통 계획 안에서 걸어가는 구간에 붙이는 말
WALK_LABEL = "도보"
# 사실상 같은 자리
_SAME_SPOT_M = 30
# 이 오류가 한 번 나면 같은 계획 안에서는 길찾기를 더 묻지 않습니다(계속 물어도 같은 결과).
_STOP_ASKING = {"auth", "forbidden", "quota", "network"}


@dataclass
class Stop:
    place: Place
    kind: Kind
    stay_minutes: int
    # 자정부터 센 분. schedule() 이 채웁니다.
    arrive: int = 0
    leave: int = 0


@dataclass
class Candidates:
    places: list[Place]
    # 카카오가 검색어에서 알아본 지역 이름(예: "부산광역시"). 못 알아봤으면 None
    region: str | None = None


@dataclass
class RouteLog:
    """길찾기를 하다가 생긴 일을 적어 둡니다(화면 안내용)."""

    # 카카오 길찾기를 더 묻지 않기로 한 이유(오류 종류). 없으면 None
    stopped: str | None = None
    # 직선거리로 어림한 구간이 있는지
    estimated: bool = False
    problems: set[str] = field(default_factory=set)

    def note(self, code: str) -> None:
        """길을 찾지 못해 직선거리로 어림한 구간이 생겼다고 적습니다."""
        self.estimated = True
        self.problems.add(code)
        self.halt(code)

    def halt(self, code: str) -> None:
        """다시 물어도 같은 결과일 오류(키·한도·연결)면, 이 계획에서는 길찾기를 더 묻지 않습니다."""
        if code in _STOP_ASKING:
            self.stopped = code


# ── 거리 ──────────────────────────────────────────────────────


def distance_m(a: Point, b: Point) -> float:
    """두 좌표 사이의 직선거리(미터)."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000.0 * math.asin(min(1.0, math.sqrt(h)))


def _length(points: Sequence[Point], order: Sequence[int]) -> float:
    return sum(distance_m(points[a], points[b]) for a, b in zip(order, order[1:], strict=False))


# ── 후보 모으기 ───────────────────────────────────────────────


def is_attraction(place: Place) -> bool:
    if place.group_code in _ATTRACTION_GROUPS:
        return True
    return not place.group_code and place.category.startswith(_ATTRACTION_CATEGORY_PREFIXES)


def attraction_themes(theme_ids: Sequence[str]) -> list[Theme]:
    """명소를 찾을 때 쓸 주제. 하나도 없으면 기본 주제(명소·볼거리)를 씁니다."""
    themes = [THEME_BY_ID[theme_id] for theme_id in theme_ids if THEME_BY_ID[theme_id].searches]
    return themes or [THEME_BY_ID[DEFAULT_THEME]]


def gather_candidates(
    client: KakaoClient, region: str, theme_ids: Sequence[str], *, pages: int = 1
) -> Candidates:
    """지역 이름과 고른 주제로 카카오에서 명소 후보를 모읍니다.

    카카오로 나가는 검색어는 "지역 이름 + 정해 둔 낱말" 뿐입니다(예: "부산 관광명소").
    주제마다 번갈아 가며 섞어서, 한 주제의 장소만 앞에 몰리지 않게 합니다.

    pages: 검색어마다 결과를 몇 쪽까지 받을지(한 쪽에 15곳). 첫 쪽만으로 후보가 `MAX_CANDIDATES` 보다 적을 때만
           다음 쪽을 더 받습니다. 도보·대중교통 여행은 가까이 모인 곳을 찾아야 해서 후보가 넉넉해야 합니다.
    """
    searches = [search for theme in attraction_themes(theme_ids) for search in theme.searches]
    lists: list[list[Place]] = [[] for _ in searches]
    more = [True] * len(searches)  # 검색어마다, 받을 쪽이 더 남았는지
    recognized: str | None = None
    last_error: KakaoError | None = None

    def merged() -> list[Place]:
        """검색어마다 번갈아 가며 한 줄로 섞습니다(같은 장소는 한 번만)."""
        seen: set[str] = set()
        places: list[Place] = []
        for rank in range(max((len(items) for items in lists), default=0)):
            for items in lists:
                if rank < len(items) and items[rank].id not in seen:
                    seen.add(items[rank].id)
                    places.append(items[rank])
        return places

    for page in range(1, max(1, pages) + 1):
        for index, search in enumerate(searches):
            if not more[index]:
                continue
            try:
                result = client.search_keyword(
                    f"{region} {search.keyword}", category_group_code=search.group_code, page=page
                )
            except KakaoError as exc:
                more[index] = False
                if page > 1:
                    # 더 받으려던 쪽이 안 되면, 이미 받은 것으로 계속합니다.
                    # 키·한도·연결 문제는 다시 물어도 같으므로 다른 검색어의 다음 쪽도 묻지 않습니다.
                    if exc.code in _STOP_ASKING:
                        more = [False] * len(searches)
                    continue
                if exc.code in _STOP_ASKING:
                    raise  # 키·한도·연결 문제는 다시 물어도 같으므로 바로 알립니다.
                last_error = exc
                continue
            recognized = recognized or result.region
            lists[index].extend(place for place in result.places if is_attraction(place))
            more[index] = not result.is_end
        if len(merged()) >= MAX_CANDIDATES or not any(more):
            break

    places = merged()
    if not places and last_error is not None:
        raise last_error
    return Candidates(places=places[:MAX_CANDIDATES], region=recognized)


# ── 줄 세우기와 날짜 나누기 ───────────────────────────────────


def order_tour(points: Sequence[Point]) -> list[int]:
    """가까운 곳끼리 이어지도록 방문 순서를 정합니다(돌려주는 값: 원래 목록의 번호들).

    ① 가장 바깥쪽 장소에서 시작해 '가장 가까운 다음 장소'를 따라가고,
    ② 순서의 일부를 뒤집었을 때 전체 거리가 줄면 뒤집기를 되풀이합니다(2-opt).
    """
    count = len(points)
    if count <= 2:
        return list(range(count))
    center = (sum(p[0] for p in points) / count, sum(p[1] for p in points) / count)
    start = max(range(count), key=lambda i: (distance_m(points[i], center), -i))
    order = [start]
    left = set(range(count)) - {start}
    while left:
        here = points[order[-1]]
        nearest = min(left, key=lambda i: (distance_m(here, points[i]), i))
        order.append(nearest)
        left.remove(nearest)

    improved = True
    while improved:
        improved = False
        for i in range(count - 1):
            for j in range(i + 1, count):
                candidate = order[:i] + order[i : j + 1][::-1] + order[j + 1 :]
                if _length(points, candidate) + 1e-6 < _length(points, order):
                    order, improved = candidate, True
    return order


def split_days(items: Sequence, days: int) -> list[list]:
    """줄 세운 장소를 날짜 수만큼 고르게 나눕니다. 장소가 날짜 수보다 적으면 날짜를 줄입니다."""
    days = max(1, min(days, len(items)))
    base, extra = divmod(len(items), days)
    out, at = [], 0
    for day in range(days):
        size = base + (1 if day < extra else 0)
        out.append(list(items[at : at + size]))
        at += size
    return out


# ── 가까운 곳끼리 고르기(도보·대중교통) ───────────────────────


def spread_m(places: Sequence[Place]) -> float:
    """장소들 가운데 가장 먼 두 곳 사이의 직선거리(미터). 한 곳뿐이면 0"""
    return max((distance_m(a.point, b.point) for a in places for b in places), default=0.0)


def _best_group(
    pool: Sequence[int], size: int, limit: float, apart: Sequence[Sequence[float]], preferred: int
) -> list[int] | None:
    """`pool` 가운데 서로 `limit` 미터 안에 있는 `size` 곳을 고릅니다. 그런 묶음이 없으면 None.

    pool 의 번호는 '넣고 싶은 순서'입니다(작을수록 먼저). `preferred` 보다 작은 번호가 먼저 고른 곳입니다.
    ① 먼저 고른 곳이 가장 많이 든 묶음을, ② 그런 묶음이 여럿이면 앞 번호가 든 묶음을 고릅니다.
    """
    best: list[int] | None = None
    best_score = -1

    def grow(group: list[int], score: int, rest: list[int]) -> None:
        nonlocal best, best_score
        if len(group) == size:
            if score > best_score:  # 같은 점수면 먼저 찾은(앞 번호가 든) 묶음을 그대로 둡니다.
                best, best_score = group, score
            return
        need = size - len(group)
        for at in range(len(rest) - need + 1):
            # rest 는 번호 순이라 '먼저 고른 곳'은 앞쪽에 몰려 있습니다. 여기서부터 골라도
            # 지금까지 찾은 것보다 나아질 수 없으면, 뒤쪽은 더 볼 필요가 없습니다.
            reachable = score + min(need, sum(1 for other in rest[at:] if other < preferred))
            if reachable <= best_score:
                return
            here = rest[at]
            near = [other for other in rest[at + 1 :] if apart[here][other] <= limit]
            grow([*group, here], score + (here < preferred), near)

    grow([], 0, list(pool))
    return best


def pick_nearby_days(
    candidates: Sequence[Place],
    preferred: Sequence[Place],
    *,
    count: int,
    days: int,
    limits: Sequence[int],
    near_m: int,
) -> list[list[Place]]:
    """하루에 들르는 명소가 서로 가깝도록, 후보 가운데에서 날짜별 묶음을 고릅니다(도보·대중교통).

    candidates : 카카오가 찾은 후보 전체(검색 순서)
    preferred  : 그 가운데 먼저 넣고 싶은 곳(모델이 고른 순서). 가까운 묶음을 만들 수 있으면 이곳들을 먼저 씁니다.
    count      : 코스에 넣을 명소의 수(모든 날을 합친 수)
    limits     : 하루 안의 장소들이 서로 떨어져 있어도 되는 거리(직선, 미터). 앞의 값부터 차례로 넓혀 봅니다.
    near_m     : '가까운 거리'로 치는 끝(미터). limits 가운데 이 값까지가 가까운 거리입니다.

    하루치 묶음을 찾는 순서
    ① 가까운 거리 안에서, 먼저 고른 곳이 하나라도 든 묶음(좁은 거리부터, 먼저 고른 곳이 많이 든 것부터)
    ② 가까운 거리 안의 아무 묶음(먼저 고른 곳들 둘레에 다른 후보가 없을 때)
    ③ 거리를 차례로 넓혀서 찾은 묶음. 끝까지 없으면 거리를 따지지 않고 먼저 고른 순서대로 넣습니다.

    돌려주는 값: 날짜별 장소 목록. 날짜도, 하루 안의 순서도 가까운 곳끼리 이어지게 줄 세웁니다.
    먼저 고른 곳들이 서로 멀면, 그 가운데 일부만 쓰고 나머지 자리는 가까이 있는 다른 후보로 채웁니다.
    """
    ranked: list[Place] = []
    seen: set[str] = set()
    for place in [*preferred, *candidates]:
        if place.id not in seen:
            seen.add(place.id)
            ranked.append(place)
    favourites = len({place.id for place in preferred})
    count = max(0, min(count, len(ranked)))
    if count == 0:
        return []
    apart = [[distance_m(a.point, b.point) for b in ranked] for a in ranked]
    sizes = [len(part) for part in split_days(range(count), days)]

    near = [limit for limit in limits if limit <= near_m]
    wider = [limit for limit in limits if limit > near_m]

    def find(left: list[int], size: int) -> list[int]:
        if size > 1:
            for limit in near:  # ①
                group = _best_group(left, size, limit, apart, favourites)
                if group is not None and any(index < favourites for index in group):
                    return group
            for limit in (*near, *wider, math.inf):  # ②, ③
                group = _best_group(left, size, limit, apart, favourites)
                if group is not None:
                    return group
        return left[:size]

    left = list(range(len(ranked)))
    groups: list[list[int]] = []
    for size in sizes:
        group = find(left, size)
        groups.append(group)
        left = [index for index in left if index not in group]

    def centre(group: list[int]) -> Point:
        return (
            sum(ranked[index].x for index in group) / len(group),
            sum(ranked[index].y for index in group) / len(group),
        )

    # 이웃한 동네가 이어진 날이 되도록 날짜를 줄 세우고, 하루 안에서도 가까운 곳끼리 잇습니다.
    out: list[list[Place]] = []
    for at in order_tour([centre(group) for group in groups]):
        places = [ranked[index] for index in groups[at]]
        out.append([places[index] for index in order_tour([place.point for place in places])])
    return out


# ── 식사·카페 끼워 넣기 ───────────────────────────────────────


def _midpoint(a: Point, b: Point) -> Point:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def find_break(
    client: KakaoClient, kind: Kind, around: Point, used: set[str], radii: Sequence[int] = _BREAK_RADII
) -> Place | None:
    """좌표 근처에서 식사·카페 자리를 한 곳 찾습니다. 못 찾으면 None(그 자리는 비워 둡니다).

    카카오로 나가는 것: 정해 둔 낱말("맛집" 또는 "카페")과 좌표.
    """
    keyword, group_code = _BREAK_SEARCH[kind]
    for radius in radii:
        try:
            result = client.search_keyword(
                keyword, category_group_code=group_code, x=around[0], y=around[1], radius=radius
            )
        except KakaoError:
            return None
        for place in result.places:
            if place.id in used or place.group_code != group_code:
                continue
            if kind == "meal" and any(word in place.category for word in _NOT_FOR_MEAL):
                continue
            return place
    return None


def add_breaks(
    client: KakaoClient,
    attractions: Sequence[Place],
    *,
    pace: str,
    theme_ids: Sequence[str],
    used: set[str],
    mode: str = "car",
) -> list[Stop]:
    """하루치 명소 사이에 점심(항상), 카페(카페를 골랐을 때), 저녁(맛집을 골랐을 때)을 끼워 넣습니다.

    mode: 이동 수단. 걸어서 다니는 날에는 코스 가까이에서만 찾습니다.
    """
    radii = BREAK_RADII_BY_MODE.get(mode, _BREAK_RADII)
    stay = _STAY_ATTRACTION[pace]
    stops = [Stop(place, "attraction", stay) for place in attractions]
    if not stops:
        return stops

    def insert(after: int, kind: Kind) -> None:
        """명소 `after` 번째 뒤(다음 명소와의 중간쯤)에 넣습니다."""
        here = attractions[after].point
        around = _midpoint(here, attractions[after + 1].point) if after + 1 < len(attractions) else here
        place = find_break(client, kind, around, used, radii)
        if place is None:
            return
        used.add(place.id)
        position = next(i for i, stop in enumerate(stops) if stop.place.id == attractions[after].id) + 1
        stops.insert(position, Stop(place, kind, _STAY[kind]))

    insert(0, "meal")
    if "cafe" in theme_ids and len(attractions) >= 2:
        insert(1, "cafe")
    if "food" in theme_ids and len(attractions) >= 3:
        insert(len(attractions) - 1, "meal")
    return stops[:MAX_STOPS_PER_DAY]


# ── 길과 이동 시간 ────────────────────────────────────────────


def estimate_leg(a: Point, b: Point, mode: str) -> Leg:
    """카카오 길찾기를 쓸 수 없을 때 직선거리로 어림합니다(지도에는 곧은 선으로 그려집니다)."""
    road = distance_m(a, b) * _DETOUR
    if mode == "transit" and road < _WALKABLE_M:
        mode = "walk"
    seconds = road / 1000.0 / _SPEED_KMH[mode] * 3600.0 + _OVERHEAD_S[mode]
    return Leg(distance_m=round(road), duration_s=round(seconds), path=[a, b], estimated=True)


def _with_ends(leg: Leg, a: Point, b: Point) -> Leg:
    """선이 비어 있으면 두 장소를 잇는 곧은 선이라도 그릴 수 있게 합니다."""
    return leg if len(leg.path) >= 2 else replace(leg, path=[a, b])


Ask = Callable[[Sequence[Point]], list[Leg]]


def _one_leg(ask: Ask, mode: str, a: Point, b: Point, log: RouteLog) -> Leg:
    """두 곳 사이의 길 하나를 묻습니다(자동차·도보). 안 되면 직선거리로 어림하고 `log` 에 적습니다."""
    if distance_m(a, b) < _SAME_SPOT_M:
        return Leg(0, 0, [a, b])
    if log.stopped:
        return estimate_leg(a, b, mode)
    try:
        found = ask([a, b])
        if len(found) != 1:
            raise KakaoError("bad_response")
    except KakaoError as exc:
        log.note(exc.code)
        return estimate_leg(a, b, mode)
    return _with_ends(found[0], a, b)


def _route_chunk(ask: Ask, mode: str, chunk: Sequence[Point], log: RouteLog) -> list[Leg]:
    """한 번에 물을 수 있는 만큼(최대 7곳)의 길을 구합니다(자동차·도보)."""
    pairs = list(zip(chunk, chunk[1:], strict=False))
    if len(pairs) == 1:
        return [_one_leg(ask, mode, *pairs[0], log)]
    if log.stopped:
        return [estimate_leg(a, b, mode) for a, b in pairs]
    try:
        found = ask(chunk)
        if len(found) != len(pairs):
            raise KakaoError("bad_response")
    except KakaoError as exc:
        if exc.code == "no_route":
            # 한 곳이라도 찻길·보행로에서 멀면(산 위 전망대 등) 카카오는 묶음 전체에 '길 없음'이라고 답합니다
            # (2026-12-20 실제 응답에서 확인). 구간마다 따로 다시 물어, 길을 못 찾는 구간만 어림합니다.
            return [_one_leg(ask, mode, a, b, log) for a, b in pairs]
        log.note(exc.code)
        return [estimate_leg(a, b, mode) for a, b in pairs]
    return [_with_ends(leg, a, b) for leg, (a, b) in zip(found, pairs, strict=True)]


def _transit_leg(client: KakaoClient, a: Point, b: Point, log: RouteLog) -> Leg:
    """대중교통 한 구간. 가까운 곳은 걷는 길로, 먼 곳은 버스·지하철 길로 안내합니다."""
    straight = distance_m(a, b)
    if straight < _SAME_SPOT_M:
        return Leg(0, 0, [a, b])
    if log.stopped:
        return estimate_leg(a, b, "transit")

    def estimate(code: str) -> Leg:
        log.note(code)
        return estimate_leg(a, b, "transit")

    def on_foot() -> Leg:
        found = client.route_walk([a, b])
        if len(found) != 1:
            raise KakaoError("bad_response")
        return replace(_with_ends(found[0], a, b), detail=WALK_LABEL)

    walk: Leg | None = None
    if straight < _WALKABLE_M:
        try:
            walk = on_foot()
        except KakaoError as exc:
            if exc.code in _STOP_ASKING:
                return estimate(exc.code)
        if walk is not None and walk.duration_s <= _WALK_OK_S:
            return walk
    try:
        ride = _with_ends(client.route_transit(a, b), a, b)
    except KakaoError as exc:
        if walk is not None:
            # 걷는 길은 이미 찾았으므로 그것으로 안내합니다(어림값이 아닙니다).
            log.halt(exc.code)
            return walk
        if exc.code == "no_route" and _WALKABLE_M <= straight < _WALK_INSTEAD_M:
            # 카카오가 버스·지하철 길을 찾지 못한 구간: 걸을 만한 거리면 걷는 길로 안내합니다.
            try:
                return on_foot()
            except KakaoError as walk_exc:
                return estimate(walk_exc.code)
        return estimate(exc.code)
    return walk if walk is not None and walk.duration_s <= ride.duration_s else ride


def route_stops(client: KakaoClient, mode: str, points: Sequence[Point], log: RouteLog) -> list[Leg]:
    """장소들을 차례로 잇는 길을 구합니다. 점이 n개면 구간 n-1개를 돌려줍니다.

    카카오로 나가는 것은 좌표뿐입니다. 길찾기가 안 되는 구간은 직선거리로 어림하고 `log` 에 적습니다.
    """
    if len(points) < 2:
        return []
    legs: list[Leg] = []
    if mode == "transit":
        legs = [_transit_leg(client, a, b, log) for a, b in zip(points, points[1:], strict=False)]
    else:
        ask = client.route_car if mode == "car" else client.route_walk
        step = MAX_POINTS_PER_ROUTE - 1
        for at in range(0, len(points) - 1, step):
            legs.extend(_route_chunk(ask, mode, list(points[at : at + step + 1]), log))
    if any(leg.estimated for leg in legs):
        log.estimated = True
    return legs


# ── 시간표 ────────────────────────────────────────────────────


def travel_minutes(leg: Leg) -> int:
    """이동 시간을 5분 단위로 올림합니다(시간표를 읽기 쉽게, 조금 넉넉하게)."""
    return math.ceil(leg.duration_s / 300) * 5 if leg.duration_s > 0 else 0


def schedule(stays: Sequence[int], legs: Sequence[Leg], start_minutes: int) -> list[tuple[int, int]]:
    """머무는 시간과 이동 시간을 더해 (도착, 출발) 시각을 만듭니다. 시각은 자정부터 센 분입니다."""
    times: list[tuple[int, int]] = []
    clock = start_minutes
    for index, stay in enumerate(stays):
        if index > 0:
            clock += travel_minutes(legs[index - 1])
        times.append((clock, clock + stay))
        clock += stay
    return times


def apply_schedule(stops: Sequence[Stop], legs: Sequence[Leg], start_minutes: int) -> None:
    for stop, (arrive, leave) in zip(
        stops, schedule([stop.stay_minutes for stop in stops], legs, start_minutes), strict=True
    ):
        stop.arrive, stop.leave = arrive, leave


# ── 화면으로 보낼 모양 ────────────────────────────────────────


def clock_text(minutes: int) -> str:
    """자정부터 센 분을 "HH:MM" 으로 바꿉니다. 자정을 넘기면 24시를 넘는 숫자로 적습니다(예: "24:30")."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def place_json(place: Place) -> dict:
    return {
        "id": place.id,
        "name": place.name,
        "category": place.category,
        "address": place.road_address or place.address,
        "phone": place.phone,
        "x": place.x,
        "y": place.y,
        "url": place.url,
    }


def leg_json(leg: Leg) -> dict:
    return {
        "distance_m": leg.distance_m,
        "duration_s": leg.duration_s,
        "minutes": travel_minutes(leg),
        "estimated": leg.estimated,
        "detail": leg.detail,
        "fare": leg.fare,
        "fare_max": leg.fare_max,
        "path": [[round(x, 6), round(y, 6)] for x, y in leg.path],
    }


def stop_json(stop: Stop) -> dict:
    return {
        **place_json(stop.place),
        "kind": stop.kind,
        "stay_minutes": stop.stay_minutes,
        "arrive": clock_text(stop.arrive),
        "leave": clock_text(stop.leave),
    }
