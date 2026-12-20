"""장소를 날짜별 코스와 시간표로 엮는 계산(`travel/planner.py`)과 모델 지시문(`travel/prompts.py`)을 확인합니다."""

import pytest
from travel_fakes import (
    ATTRACTIONS,
    EAST,
    NORTH_EAST,
    NOT_ATTRACTIONS,
    OLD_TOWN,
    FakeKakao,
    east_of,
    row_of_spots,
    spot,
)

from app.engines.token_filter import is_allowed_char
from app.travel.kakao import KakaoError, Leg
from app.travel.planner import (
    BREAK_RADII_BY_MODE,
    MAX_CANDIDATES,
    MAX_STOPS_PER_DAY,
    NEAR_ENOUGH_M,
    NEARBY_LIMITS,
    RouteLog,
    Stop,
    add_breaks,
    apply_schedule,
    clock_text,
    distance_m,
    estimate_leg,
    gather_candidates,
    leg_json,
    order_tour,
    pick_nearby_days,
    route_stops,
    schedule,
    split_days,
    spread_m,
    travel_minutes,
)
from app.travel.prompts import (
    build_overview_message,
    build_select_message,
    is_unverified_claim,
    parse_selection,
)

# ── 거리와 순서 ───────────────────────────────────────────────


def test_distance_between_two_points_is_about_right():
    # 위도 1도는 약 111km
    assert distance_m((127.0, 37.0), (127.0, 38.0)) == pytest.approx(111_195, rel=0.001)
    assert distance_m((127.0, 37.0), (127.0, 37.0)) == 0


def test_tour_visits_places_on_a_line_in_order():
    """한 줄로 늘어선 장소를 뒤섞어 줘도, 한쪽 끝에서 다른 끝으로 차례로 지나가야 합니다."""
    positions = [3, 0, 4, 1, 5, 2]
    points = [(129.0 + position * 0.01, 35.0) for position in positions]
    visited = [positions[index] for index in order_tour(points)]
    assert visited in ([0, 1, 2, 3, 4, 5], [5, 4, 3, 2, 1, 0])


def test_tour_keeps_neighbourhoods_together():
    order = order_tour([place.point for place in ATTRACTIONS])
    names = [ATTRACTIONS[index].id[0] for index in order]  # id 첫 글자 = 동네
    # 같은 동네 3곳이 연달아 나와야 합니다(예: 222 111 333).
    assert ["".join(names[i : i + 3]) for i in (0, 3, 6)] in (
        ["222", "111", "333"],
        ["333", "111", "222"],
    )
    assert sorted(order) == list(range(len(ATTRACTIONS)))


def test_tour_of_few_places_is_left_as_is():
    assert order_tour([]) == []
    assert order_tour([(1.0, 1.0)]) == [0]
    assert order_tour([(1.0, 1.0), (2.0, 2.0)]) == [0, 1]


@pytest.mark.parametrize(
    ("count", "days", "sizes"),
    [(9, 3, [3, 3, 3]), (7, 3, [3, 2, 2]), (2, 5, [1, 1]), (4, 1, [4]), (0, 2, [[]])],
)
def test_split_days_is_even_and_never_leaves_an_empty_day(count, days, sizes):
    parts = split_days(list(range(count)), days)
    assert [len(part) for part in parts] == ([0] if sizes == [[]] else sizes)
    assert [item for part in parts for item in part] == list(range(count))


# ── 후보 모으기 ───────────────────────────────────────────────


def test_candidates_are_searched_with_region_plus_fixed_words_only():
    kakao = FakeKakao()
    gather_candidates(kakao, "부산", ["nature", "culture"])
    assert kakao.queries == ["부산 공원", "부산 전망대", "부산 박물관", "부산 유적지"]
    assert all(request["x"] is None for request in kakao.of("search"))


def test_food_and_cafe_alone_fall_back_to_the_default_theme():
    kakao = FakeKakao()
    gather_candidates(kakao, "강릉", ["food", "cafe"])
    assert kakao.queries == ["강릉 관광명소", "강릉 가볼만한곳"]


def test_candidates_are_mixed_across_searches_without_repeats():
    kakao = FakeKakao(by_keyword={"관광명소": EAST, "가볼만한곳": [OLD_TOWN[0], EAST[0], OLD_TOWN[1]]})
    found = gather_candidates(kakao, "부산", ["sights"])
    # 두 검색 결과를 한 곳씩 번갈아 넣고, 이미 넣은 곳(101)은 다시 넣지 않습니다.
    assert [place.id for place in found.places] == ["101", "201", "102", "103", "202"]
    assert found.region == "부산광역시"


def test_places_that_are_not_attractions_are_left_out():
    kakao = FakeKakao(places=[*NOT_ATTRACTIONS, EAST[0], OLD_TOWN[0], NORTH_EAST[1]])
    found = gather_candidates(kakao, "부산", ["sights"])
    assert [place.id for place in found.places] == ["101", "201", "302"]


def test_candidates_are_capped():
    many = [spot(str(1000 + n), f"연습장소{n}", 129.0 + n * 0.001, 35.0) for n in range(60)]
    kakao = FakeKakao(by_keyword={"관광명소": many[:30], "가볼만한곳": many[30:]})
    assert len(gather_candidates(kakao, "부산", ["sights"]).places) == MAX_CANDIDATES


def _pages(kakao: FakeKakao) -> list[tuple[str, int]]:
    """명소 검색 요청을 (검색어, 쪽 번호)로 적은 것"""
    return [(request["query"], request.get("page", 1)) for request in kakao.of("search")]


def test_more_result_pages_are_asked_only_when_allowed_and_needed():
    """한 쪽에 15곳씩 주는 카카오에서, 후보가 모자라면 다음 쪽을 더 받습니다(도보·대중교통 여행)."""
    many = [spot(str(1000 + n), f"연습장소{n}", 129.0 + n * 0.001, 35.0) for n in range(45)]

    # 자동차 여행(pages=1): 예전처럼 첫 쪽만 묻습니다.
    kakao = FakeKakao(places=many, page_size=15)
    found = gather_candidates(kakao, "강릉", ["sights"])
    assert _pages(kakao) == [("강릉 관광명소", 1), ("강릉 가볼만한곳", 1)]
    assert len(found.places) == 15

    # 세 쪽까지 받아도 되면: 두 검색어의 결과가 같아서 첫 쪽은 15곳, 둘째 쪽까지 30곳, 셋째 쪽에서 36곳을 채웁니다.
    kakao = FakeKakao(places=many, page_size=15)
    found = gather_candidates(kakao, "강릉", ["sights"], pages=3)
    assert _pages(kakao) == [
        ("강릉 관광명소", 1),
        ("강릉 가볼만한곳", 1),
        ("강릉 관광명소", 2),
        ("강릉 가볼만한곳", 2),
        ("강릉 관광명소", 3),
        ("강릉 가볼만한곳", 3),
    ]
    assert [place.id for place in found.places] == [place.id for place in many[:MAX_CANDIDATES]]
    assert found.region == "부산광역시"


def test_no_more_pages_are_asked_once_there_are_enough_candidates():
    many = [spot(str(1000 + n), f"연습장소{n}", 129.0 + n * 0.001, 35.0) for n in range(90)]
    kakao = FakeKakao(by_keyword={"관광명소": many[:45], "가볼만한곳": many[45:]}, page_size=15)
    found = gather_candidates(kakao, "부산", ["sights"], pages=3)
    # 첫 쪽에서 30곳, 둘째 쪽까지 60곳 → 36곳을 넘었으므로 셋째 쪽은 묻지 않습니다.
    assert _pages(kakao) == [
        ("부산 관광명소", 1),
        ("부산 가볼만한곳", 1),
        ("부산 관광명소", 2),
        ("부산 가볼만한곳", 2),
    ]
    assert len(found.places) == MAX_CANDIDATES


def test_no_more_pages_are_asked_when_kakao_has_no_more():
    kakao = FakeKakao(page_size=15)  # 후보 9곳: 첫 쪽이 마지막 쪽
    found = gather_candidates(kakao, "부산", ["sights"], pages=3)
    assert _pages(kakao) == [("부산 관광명소", 1), ("부산 가볼만한곳", 1)]
    assert len(found.places) == 9


def test_only_the_search_that_has_more_is_asked_again():
    many = [spot(str(1000 + n), f"연습장소{n}", 129.0 + n * 0.001, 35.0) for n in range(20)]
    kakao = FakeKakao(by_keyword={"관광명소": many, "가볼만한곳": EAST}, page_size=15)
    found = gather_candidates(kakao, "부산", ["sights"], pages=3)
    assert _pages(kakao) == [("부산 관광명소", 1), ("부산 가볼만한곳", 1), ("부산 관광명소", 2)]
    assert len(found.places) == 23


@pytest.mark.parametrize(
    ("code", "asked_again"),
    [
        # 키·한도·연결 문제: 다시 물어도 같으므로 한 번만 물어 보고 그만둡니다.
        ("auth", [("부산 관광명소", 2)]),
        ("quota", [("부산 관광명소", 2)]),
        ("network", [("부산 관광명소", 2)]),
        # 그 밖의 문제: 검색어마다 둘째 쪽을 한 번씩 물어 봅니다. 셋째 쪽은 묻지 않습니다.
        ("server", [("부산 관광명소", 2), ("부산 가볼만한곳", 2)]),
    ],
)
def test_a_problem_on_a_later_page_keeps_what_was_already_found(code, asked_again):
    """더 받으려던 쪽에서 문제가 나면, 첫 쪽에서 받은 후보로 계획을 계속 만듭니다."""
    many = [spot(str(1000 + n), f"연습장소{n}", 129.0 + n * 0.001, 35.0) for n in range(45)]
    kakao = FakeKakao(places=many, page_size=15, page_error=KakaoError(code))
    found = gather_candidates(kakao, "부산", ["sights"], pages=3)
    assert len(found.places) == 15
    assert _pages(kakao)[2:] == asked_again


@pytest.mark.parametrize("code", ["auth", "forbidden", "quota", "network"])
def test_key_quota_and_network_problems_stop_the_search_at_once(code):
    kakao = FakeKakao(search_error=KakaoError(code))
    with pytest.raises(KakaoError) as caught:
        gather_candidates(kakao, "부산", ["sights", "nature", "culture"])
    assert caught.value.code == code
    assert kakao.calls == 1, "같은 오류가 날 요청을 되풀이하지 않습니다"


def test_other_search_problems_are_reported_only_when_nothing_was_found():
    kakao = FakeKakao(search_error=KakaoError("server"))
    with pytest.raises(KakaoError) as caught:
        gather_candidates(kakao, "부산", ["sights"])
    assert caught.value.code == "server"


# ── 가까운 곳끼리 고르기(도보·대중교통) ───────────────────────

WALK_LIMITS = NEARBY_LIMITS["walk"]
WALK = {"limits": WALK_LIMITS, "near_m": NEAR_ENOUGH_M["walk"]}
GANGNEUNG = (128.90, 37.75)


def ids(days) -> list[list[str]]:
    return [[place.id for place in places] for places in days]


def test_spread_is_the_distance_between_the_two_farthest_places():
    row = row_of_spots("폭", GANGNEUNG, 700, 3)
    assert spread_m(row) == pytest.approx(1400, rel=0.01)
    assert spread_m(row[:1]) == 0 and spread_m([]) == 0


def test_walking_day_is_built_around_one_chosen_place_when_the_chosen_ones_are_far_apart():
    """2026-12-20 실제 카카오로 본 일: 강릉 당일치기 도보 계획에서 고른 세 곳이 서로 4~11km 떨어져 있었습니다.

    먼저 고른 곳들이 서로 멀면 그 가운데 한 곳만 쓰고, 나머지 자리는 그 둘레의 다른 후보로 채워야 합니다.
    """
    far = [
        spot("901", "연습먼곳1", *GANGNEUNG),
        spot("902", "연습먼곳2", *east_of(GANGNEUNG, 8000)),
        spot("903", "연습먼곳3", *east_of(GANGNEUNG, 15000)),
    ]
    around = row_of_spots("가", east_of(GANGNEUNG, 300), 300, 3)  # 먼곳1 에서 300m·600m·900m
    days = pick_nearby_days([*far, *around], far, count=3, days=1, **WALK)

    assert ids(days) == [["901", "가1", "가2"]]
    assert spread_m(days[0]) <= WALK_LIMITS[0]


def test_chosen_places_that_are_already_close_are_all_kept():
    """먼저 고른 곳들이 서로 가까우면, 더 촘촘한 다른 묶음이 있어도 고른 곳을 그대로 씁니다."""
    tight = row_of_spots("촘", GANGNEUNG, 100, 3)  # 검색 순서로는 앞, 서로 100m
    chosen = row_of_spots("고", east_of(GANGNEUNG, 9000), 600, 3)  # 서로 600m·1200m
    days = pick_nearby_days([*tight, *chosen], chosen, count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["고1", "고2", "고3"]


def test_the_group_with_more_chosen_places_wins():
    first = row_of_spots("앞", GANGNEUNG, 400, 3)
    second = row_of_spots("뒤", east_of(GANGNEUNG, 9000), 400, 3)
    # 고른 곳: 앞 동네 1곳, 뒤 동네 2곳 → 뒤 동네로 하루를 짭니다.
    chosen = [first[0], second[0], second[2]]
    days = pick_nearby_days([*first, *second], chosen, count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["뒤1", "뒤2", "뒤3"]


def test_a_tight_group_nobody_chose_does_not_beat_a_walkable_group_of_chosen_places():
    """고른 곳들이 걸을 만한 거리(2.5km) 안에 모여 있으면, 더 촘촘해도 아무도 고르지 않은 묶음으로 바꾸지 않습니다."""
    tight = row_of_spots("촘", GANGNEUNG, 100, 3)  # 검색 순서로는 앞, 서로 100m, 아무도 고르지 않음
    chosen = row_of_spots(
        "고", east_of(GANGNEUNG, 9000), 1000, 3
    )  # 서로 1km·2km (1.5km 안에는 세 곳이 안 모임)
    days = pick_nearby_days([*tight, *chosen], chosen, count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["고1", "고2", "고3"]


def test_a_closer_filler_is_preferred_to_a_chosen_place_that_is_a_long_walk_away():
    """고른 세 곳 가운데 하나가 조금 멀면(2km), 그 자리는 바로 옆(300m)의 다른 후보로 채웁니다."""
    chosen = [
        spot("ㄱ", "연습고른곳1", *GANGNEUNG),
        spot("ㄴ", "연습고른곳2", *east_of(GANGNEUNG, 400)),
        spot("ㄷ", "연습고른곳3", *east_of(GANGNEUNG, 2000)),
    ]
    filler = spot("ㅁ", "연습옆후보", *east_of(GANGNEUNG, 700))
    days = pick_nearby_days([*chosen, filler], chosen, count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["ㄱ", "ㄴ", "ㅁ"]
    assert spread_m(days[0]) <= WALK_LIMITS[0]


def test_a_walkable_group_is_used_when_the_chosen_places_have_no_neighbours():
    """고른 곳들이 모두 외딴곳(둘레 2.5km 안에 다른 후보가 없음)이면, 걸을 수 있는 다른 묶음으로 하루를 짭니다."""
    lonely = row_of_spots("외", GANGNEUNG, 9000, 3)
    walkable = row_of_spots("걷", (128.60, 37.60), 500, 3)
    days = pick_nearby_days([*lonely, *walkable], lonely, count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["걷1", "걷2", "걷3"]


@pytest.mark.parametrize("mode", ["walk", "transit"])
def test_each_day_gets_its_own_neighbourhood(mode):
    """세 동네의 장소가 뒤섞여 있어도, 하루에는 한 동네만 다닙니다. 같은 곳을 두 번 넣지 않습니다."""
    days = pick_nearby_days(
        ATTRACTIONS, ATTRACTIONS, count=9, days=3, limits=NEARBY_LIMITS[mode], near_m=NEAR_ENOUGH_M[mode]
    )

    assert ["".join(sorted({place.id[0] for place in places})) for places in days] in (
        ["2", "1", "3"],
        ["3", "1", "2"],
    ), "이웃한 동네가 이어진 날이 되어야 합니다"
    assert sorted(place.id for places in days for place in places) == sorted(
        place.id for place in ATTRACTIONS
    )
    for places in days:
        assert spread_m(places) <= 2500


def test_places_within_a_day_are_visited_in_a_line():
    row = row_of_spots("줄", GANGNEUNG, 400, 4)
    shuffled = [row[2], row[0], row[3], row[1]]
    days = pick_nearby_days(shuffled, shuffled, count=4, days=1, **WALK)
    assert ids(days)[0] in (["줄1", "줄2", "줄3", "줄4"], ["줄4", "줄3", "줄2", "줄1"])


def test_the_distance_is_widened_step_by_step_when_no_tight_group_exists():
    """1.9km씩 떨어진 네 곳: 1.5km·2.5km 안에는 세 곳 묶음이 없고, 4km 안에서 처음 생깁니다."""
    row = row_of_spots("띄", GANGNEUNG, 1900, 4)
    assert WALK_LIMITS[1] < 3800 <= WALK_LIMITS[2]

    days = pick_nearby_days(row, [row[3]], count=3, days=1, **WALK)
    assert ids(days)[0] in (["띄2", "띄3", "띄4"], ["띄4", "띄3", "띄2"])
    assert spread_m(days[0]) == pytest.approx(3800, rel=0.01)


def test_places_far_from_everything_still_make_a_day():
    """어떤 거리 안에도 묶음이 없으면(서로 30km), 거리를 따지지 않고 먼저 고른 순서대로 넣습니다."""
    lonely = row_of_spots("외", GANGNEUNG, 30_000, 4)
    days = pick_nearby_days(lonely, [lonely[2], lonely[0]], count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["외1", "외2", "외3"]


def test_nearby_days_shrink_when_there_are_few_places():
    two = EAST[:2]
    assert ids(pick_nearby_days(two, two, count=2, days=3, **WALK)) == [["101"], ["102"]]
    assert pick_nearby_days(two, two, count=0, days=3, **WALK) == []
    assert pick_nearby_days([], [], count=3, days=2, **WALK) == []
    # 필요한 수가 후보보다 많으면 있는 만큼만 씁니다.
    assert sorted(ids(pick_nearby_days(two, [], count=5, days=1, **WALK))[0]) == ["101", "102"]


def test_a_chosen_place_missing_from_the_search_results_is_still_used():
    """고른 곳이 후보 목록에 다시 나오지 않아도(같은 장소가 두 번 들어와도) 한 번만 씁니다."""
    row = row_of_spots("겹", GANGNEUNG, 300, 3)
    days = pick_nearby_days(row[:2], [row[2], row[0], row[0]], count=3, days=1, **WALK)
    assert sorted(ids(days)[0]) == ["겹1", "겹2", "겹3"]


# ── 식사·카페 ─────────────────────────────────────────────────


def _kinds(stops: list[Stop]) -> list[str]:
    return [stop.kind for stop in stops]


def test_lunch_is_always_added_after_the_first_attraction():
    kakao = FakeKakao()
    stops = add_breaks(kakao, EAST, pace="normal", theme_ids=["sights"], used=set())
    assert _kinds(stops) == ["attraction", "meal", "attraction", "attraction"]
    request = kakao.of("search")[0]
    assert (request["query"], request["group"]) == ("맛집", "FD6"), "정해 둔 낱말과 좌표만 보냅니다"
    assert request["x"] == pytest.approx((EAST[0].x + EAST[1].x) / 2)


def test_cafe_and_dinner_follow_the_chosen_interests():
    stops = add_breaks(FakeKakao(), EAST, pace="normal", theme_ids=["sights", "food", "cafe"], used=set())
    assert _kinds(stops) == ["attraction", "meal", "attraction", "cafe", "attraction", "meal"]
    assert [stop.stay_minutes for stop in stops] == [90, 60, 90, 40, 90, 60]


def test_two_attractions_get_no_dinner():
    stops = add_breaks(FakeKakao(), EAST[:2], pace="relaxed", theme_ids=["food", "cafe"], used=set())
    assert _kinds(stops) == ["attraction", "meal", "attraction", "cafe"]
    assert stops[0].stay_minutes == 100


def test_the_same_restaurant_is_not_used_twice():
    kakao, used = FakeKakao(), set()
    first = add_breaks(kakao, EAST, pace="normal", theme_ids=["food"], used=used)
    second = add_breaks(kakao, OLD_TOWN, pace="normal", theme_ids=["food"], used=used)
    meals = [stop.place.id for stop in first + second if stop.kind == "meal"]
    assert len(meals) == 4 and len(set(meals)) == 4
    assert used == set(meals)


def test_bars_are_not_offered_for_meals():
    class BarsFirst(FakeKakao):
        def search_keyword(self, query, **options):
            result = super().search_keyword(query, **options)
            bar = spot("888", "연습호프", 129.16, 35.15, "음식점 > 술집 > 호프,요리주점", "FD6")
            return type(result)(places=[bar, *result.places])

    stops = add_breaks(BarsFirst(), EAST, pace="normal", theme_ids=[], used=set())
    assert stops[1].kind == "meal" and stops[1].place.id != "888"


def test_day_goes_on_without_breaks_when_none_can_be_found():
    for kakao in (FakeKakao(breaks=False), FakeKakao(break_error=KakaoError("server"))):
        stops = add_breaks(kakao, EAST, pace="normal", theme_ids=["food", "cafe"], used=set())
        assert _kinds(stops) == ["attraction"] * 3


def test_walking_days_look_for_meals_close_to_the_course():
    """걸어서 다니는 날에는 밥 먹을 곳도 가까이에서 찾습니다. 좁게 찾고, 없을 때만 조금씩 넓힙니다."""
    kakao = FakeKakao()
    stops = add_breaks(kakao, EAST, pace="normal", theme_ids=["sights"], used=set(), mode="walk")
    assert _kinds(stops) == ["attraction", "meal", "attraction", "attraction"]
    assert [request["radius"] for request in kakao.of("search")] == [BREAK_RADII_BY_MODE["walk"][0]] == [500]

    kakao = FakeKakao(breaks_from_m=1800)  # 1.8km 안에는 식당이 없는 곳
    stops = add_breaks(kakao, EAST, pace="normal", theme_ids=["sights"], used=set(), mode="walk")
    assert _kinds(stops)[1] == "meal"
    assert [request["radius"] for request in kakao.of("search")] == [500, 1000, 2000]


@pytest.mark.parametrize(
    ("mode", "radii", "found"),
    [
        ("walk", [500, 1000, 2000], False),
        ("transit", [1000, 3000], True),
        ("car", [1500, 5000], True),
    ],
)
def test_how_far_a_meal_may_be_depends_on_how_you_travel(mode, radii, found):
    """식당이 2.5km 밖에만 있을 때: 걷는 날에는 식사 자리를 비워 두고, 차나 대중교통이면 찾아갑니다."""
    kakao = FakeKakao(breaks_from_m=2500)
    stops = add_breaks(kakao, EAST, pace="normal", theme_ids=["sights"], used=set(), mode=mode)
    assert ("meal" in _kinds(stops)) is found
    assert [request["radius"] for request in kakao.of("search")] == radii


def test_a_day_never_holds_more_stops_than_the_limit():
    many = [spot(str(500 + n), f"연습장소{n}", 129.0 + n * 0.01, 35.0) for n in range(MAX_STOPS_PER_DAY + 3)]
    stops = add_breaks(FakeKakao(), many, pace="packed", theme_ids=["food", "cafe"], used=set())
    assert len(stops) == MAX_STOPS_PER_DAY


# ── 길과 이동 시간 ────────────────────────────────────────────

POINTS = [place.point for place in ATTRACTIONS]


def test_car_route_is_asked_once_for_a_whole_day():
    kakao, log = FakeKakao(), RouteLog()
    legs = route_stops(kakao, "car", POINTS[:5], log)
    assert len(legs) == 4 and len(kakao.of("car")) == 1
    assert not log.estimated and log.stopped is None
    assert all(not leg.estimated and len(leg.path) >= 2 for leg in legs)


def test_long_days_are_asked_in_pieces_of_seven_points():
    kakao = FakeKakao()
    legs = route_stops(kakao, "walk", POINTS[:8], RouteLog())
    asked = [len(request["points"]) for request in kakao.of("walk")]
    assert asked == [7, 2] and len(legs) == 7
    # 두 번째 요청은 첫 요청이 끝난 자리에서 시작합니다.
    assert kakao.of("walk")[1]["points"][0] == POINTS[6]


def test_transit_is_asked_leg_by_leg():
    kakao = FakeKakao()
    legs = route_stops(kakao, "transit", POINTS[:4], RouteLog())
    assert len(kakao.of("transit")) == 3
    assert legs[0].detail == "버스, 환승 1회" and legs[0].fare == 1550


def test_routing_sends_coordinates_and_nothing_else():
    kakao = FakeKakao()
    route_stops(kakao, "car", POINTS[:3], RouteLog())
    assert kakao.requests == [{"kind": "car", "points": POINTS[:3]}]


def test_failed_routing_falls_back_to_a_straight_line_estimate():
    kakao, log = FakeKakao(route_error=KakaoError("no_route")), RouteLog()
    legs = route_stops(kakao, "car", POINTS[:3], log)
    assert [leg.estimated for leg in legs] == [True, True]
    assert legs[0].path == [POINTS[0], POINTS[1]]
    assert legs[0].distance_m > distance_m(POINTS[0], POINTS[1]), "실제 길은 직선보다 깁니다"
    assert log.estimated and log.problems == {"no_route"} and log.stopped is None


def test_routing_stops_asking_after_a_key_or_quota_problem():
    kakao, log = FakeKakao(route_error=KakaoError("quota")), RouteLog()
    route_stops(kakao, "transit", POINTS[:5], log)
    route_stops(kakao, "transit", POINTS[4:8], log)
    assert kakao.calls == 1 and log.stopped == "quota"


def test_same_spot_needs_no_routing_in_transit():
    kakao = FakeKakao()
    legs = route_stops(kakao, "transit", [POINTS[0], POINTS[0], POINTS[1]], RouteLog())
    assert len(kakao.of("transit")) == 1
    assert (legs[0].distance_m, legs[0].duration_s, legs[0].estimated) == (0, 0, False)


def test_one_stop_has_no_legs():
    kakao = FakeKakao()
    assert route_stops(kakao, "car", POINTS[:1], RouteLog()) == []
    assert kakao.calls == 0


def test_estimate_uses_walking_for_short_transit_hops():
    near = ((129.0, 35.0), (129.004, 35.0))  # 약 365m
    assert estimate_leg(*near, "transit").duration_s == estimate_leg(*near, "walk").duration_s
    far = ((129.0, 35.0), (129.1, 35.0))
    assert estimate_leg(*far, "car").duration_s < estimate_leg(*far, "transit").duration_s
    assert estimate_leg(*far, "transit").duration_s < estimate_leg(*far, "walk").duration_s


# ── 실제 카카오에서 본 일들(2026-12-20) ───────────────────────

START = (129.0, 35.0)


@pytest.mark.parametrize("mode", ["car", "walk"])
def test_a_place_far_from_any_road_spoils_only_its_own_legs(mode):
    """산 위 전망대처럼 길에서 먼 곳이 하나 끼면 카카오는 묶음 전체에 '길 없음'이라고 답합니다.

    그날 전체를 어림하지 않고, 그 곳에 닿는 구간만 어림해야 합니다.
    """
    kakao, log = FakeKakao(off_road=[POINTS[2]]), RouteLog()
    legs = route_stops(kakao, mode, POINTS[:5], log)
    assert [leg.estimated for leg in legs] == [False, True, True, False]
    # 묶음으로 한 번 묻고, 안 되면 구간마다 한 번씩 다시 묻습니다.
    assert [len(request["points"]) for request in kakao.of(mode)] == [5, 2, 2, 2, 2]
    assert log.estimated and log.problems == {"no_route"} and log.stopped is None
    assert all(len(leg.path) >= 2 for leg in legs)


def test_asking_leg_by_leg_stops_at_a_key_or_quota_problem():
    class Fussy(FakeKakao):
        """여러 곳을 한꺼번에 물으면 '길 없음', 두 곳만 물으면 '한도 넘음'"""

        def route_car(self, points):
            if len(points) == 2:
                self._note("car", points=list(points))
                raise KakaoError("quota")
            return super().route_car(points)

    kakao, log = Fussy(off_road=[POINTS[1]]), RouteLog()
    legs = route_stops(kakao, "car", POINTS[:4], log)
    assert all(leg.estimated for leg in legs)
    assert len(kakao.of("car")) == 2, "묶음 1번 + 구간 1번. 그 뒤로는 묻지 않습니다"
    assert log.stopped == "quota"


@pytest.mark.parametrize("mode", ["car", "walk"])
def test_two_stops_at_the_same_spot_need_no_routing(mode):
    kakao = FakeKakao()
    (leg,) = route_stops(kakao, mode, [START, east_of(START, 10)], RouteLog())
    assert (leg.distance_m, leg.duration_s, leg.estimated) == (0, 0, False)
    assert kakao.calls == 0


def test_short_transit_hops_are_walked():
    """대중교통을 골라도 가까운 곳은 걷는 길로 안내합니다(버스·지하철 길은 묻지 않습니다)."""
    kakao, log = FakeKakao(), RouteLog()
    (leg,) = route_stops(kakao, "transit", [START, east_of(START, 400)], log)
    assert [request["kind"] for request in kakao.requests] == ["walk"]
    assert leg.detail == "도보" and leg.fare is None and not leg.estimated
    assert len(leg.path) >= 2
    assert not log.estimated and not log.problems


def test_short_hop_with_a_long_walk_takes_the_quicker_of_walk_and_ride():
    hop = [START, east_of(START, 700)]
    # 걷는 길이 멀리 돌아가서 20분을 넘는 곳: 700m × 3 ÷ 초속 1.2m = 약 1750초
    kakao = FakeKakao(walk_detour=3.0)
    (leg,) = route_stops(kakao, "transit", hop, RouteLog())
    assert [request["kind"] for request in kakao.requests] == ["walk", "transit"]
    assert leg.detail == "버스, 환승 1회"

    class SlowBus(FakeKakao):
        def route_transit(self, start, end):
            self._note("transit", points=[start, end])
            return Leg(2000, 3000, [start, end], detail="버스")

    (leg,) = route_stops(SlowBus(walk_detour=3.0), "transit", hop, RouteLog())
    assert leg.detail == "도보"


@pytest.mark.parametrize(("code", "stopped"), [("no_route", None), ("quota", "quota")])
def test_a_long_walk_is_still_used_when_there_is_no_ride(code, stopped):
    kakao, log = FakeKakao(walk_detour=3.0, errors={"transit": KakaoError(code)}), RouteLog()
    (leg,) = route_stops(kakao, "transit", [START, east_of(START, 700)], log)
    assert leg.detail == "도보" and not leg.estimated
    # 실제 걷는 길로 안내했으므로 '어림값' 안내는 내지 않습니다.
    assert not log.estimated and not log.problems and log.stopped == stopped


def test_transit_without_a_ride_is_walked_when_it_is_near_enough():
    """카카오가 버스·지하철 길을 찾지 못한 구간: 2km 안쪽이면 걷는 길로, 더 멀면 어림값으로."""
    kakao, log = FakeKakao(no_transit_under_m=5000), RouteLog()
    legs = route_stops(kakao, "transit", [START, east_of(START, 1500), east_of(START, 4500)], log)
    assert [request["kind"] for request in kakao.requests] == ["transit", "walk", "transit"]
    assert (legs[0].detail, legs[0].estimated) == ("도보", False)
    assert (legs[1].detail, legs[1].estimated) == ("", True)
    assert log.estimated and log.problems == {"no_route"} and log.stopped is None


def test_short_hop_without_a_walk_asks_for_a_ride_then_estimates():
    hop = [START, east_of(START, 400)]
    kakao, log = FakeKakao(errors={"walk": KakaoError("no_route")}), RouteLog()
    (leg,) = route_stops(kakao, "transit", hop, log)
    assert [request["kind"] for request in kakao.requests] == ["walk", "transit"]
    assert leg.detail == "버스, 환승 1회" and not log.estimated

    kakao, log = FakeKakao(route_error=KakaoError("no_route")), RouteLog()
    (leg,) = route_stops(kakao, "transit", hop, log)
    assert leg.estimated and log.problems == {"no_route"}


def test_transit_without_a_ride_and_without_a_walk_is_estimated():
    kakao, log = FakeKakao(no_transit_under_m=5000, errors={"walk": KakaoError("no_route")}), RouteLog()
    (leg,) = route_stops(kakao, "transit", [START, east_of(START, 1500)], log)
    assert [request["kind"] for request in kakao.requests] == ["transit", "walk"]
    assert leg.estimated and log.problems == {"no_route"}


def test_key_or_quota_problem_on_a_walked_hop_stops_asking():
    kakao, log = FakeKakao(errors={"walk": KakaoError("quota")}), RouteLog()
    legs = route_stops(kakao, "transit", [START, east_of(START, 400), east_of(START, 5000)], log)
    assert kakao.calls == 1 and log.stopped == "quota"
    assert all(leg.estimated for leg in legs)


def test_leg_json_carries_the_fare_range():
    ride = Leg(1000, 600, [], detail="버스", fare=1550, fare_max=2100)
    assert (leg_json(ride)["fare"], leg_json(ride)["fare_max"]) == (1550, 2100)
    assert leg_json(Leg(1000, 600, []))["fare_max"] is None


# ── 시간표 ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("seconds", "minutes"), [(0, 0), (1, 5), (300, 5), (301, 10), (1500, 25), (3599, 60)]
)
def test_travel_time_is_rounded_up_to_five_minutes(seconds, minutes):
    assert travel_minutes(Leg(1000, seconds, [])) == minutes


def test_schedule_adds_stays_and_travel():
    legs = [Leg(5000, 1100, []), Leg(2000, 600, [])]  # 20분, 10분
    assert schedule([90, 60, 90], legs, 10 * 60) == [(600, 690), (710, 770), (780, 870)]


def test_schedule_is_written_onto_the_stops():
    stops = [Stop(EAST[0], "attraction", 90), Stop(EAST[1], "meal", 60)]
    apply_schedule(stops, [Leg(5000, 1100, [])], 9 * 60 + 30)
    assert [(clock_text(stop.arrive), clock_text(stop.leave)) for stop in stops] == [
        ("09:30", "11:00"),
        ("11:20", "12:20"),
    ]


def test_clock_text():
    assert [clock_text(minutes) for minutes in (0, 605, 23 * 60 + 59, 24 * 60 + 30)] == [
        "00:00",
        "10:05",
        "23:59",
        "24:30",
    ]


# ── 모델 지시문과 답 읽기 ─────────────────────────────────────

SELECT_OPTIONS = {"region": "부산", "days": 2, "pace": "normal", "theme_ids": ["nature", "food"]}


def test_select_message_lists_numbered_real_places_and_the_users_conditions():
    message = build_select_message(
        ATTRACTIONS, count=6, note="부모님과 함께, 많이 걷지 않게", **SELECT_OPTIONS
    )
    assert "1. 연습해수욕장 (관광,명소 / 부산 연습구)" in message
    assert "9. 연습해안공원" in message
    assert "- 관심: 자연·풍경, 맛집" in message
    assert "- 메모: 부모님과 함께, 많이 걷지 않게" in message
    assert "6곳" in message
    # 모델에게는 고르는 데 필요한 것만 보여 줍니다(전화번호·좌표는 필요 없습니다).
    assert "051-000-0000" not in message and "129.16" not in message


def test_select_message_has_no_memo_line_when_the_memo_is_empty():
    assert "메모" not in build_select_message(ATTRACTIONS, count=3, note="", **SELECT_OPTIONS)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("3, 12, 7", [2, 6]),  # 12는 목록(9곳)에 없어서 버립니다
        ("1,2,3", [0, 1, 2]),
        ("고른 곳: 5번, 5번, 2번", [4, 1]),  # 되풀이는 한 번만
        ("9 8 7 6 5 4", [8, 7, 6, 5]),  # 네 곳까지만
        ("0, -1, 100", [0]),  # '-1' 에서 읽히는 1만 유효
        ("잘 모르겠어요", []),
        ("", []),
    ],
)
def test_selection_answer_is_read_strictly(answer, expected):
    assert parse_selection(answer, total=9, count=4) == expected


def test_selection_format_can_be_written_with_the_allowed_characters():
    """모델의 답은 한글·숫자·일부 문장부호로 제한됩니다. 번호 답이 그 안에서 쓸 수 있는 모양이어야 합니다."""
    assert all(is_allowed_char(char) for char in "3, 12, 7\n")


def test_overview_message_shows_the_schedule_without_addresses():
    stops = [Stop(EAST[0], "attraction", 90, arrive=600), Stop(OLD_TOWN[0], "meal", 60, arrive=710)]
    message = build_overview_message([stops], region="부산", pace="normal", theme_ids=["nature"], note="")
    assert "1일차\n- 10:00 연습해수욕장 (명소)\n- 11:50 연습시장 (식사)" in message
    assert "연습로" not in message


@pytest.mark.parametrize(
    "sentence",
    [
        "입장료는 무료예요.",
        "영업시간은 저녁까지예요.",
        "매주 월요일은 휴무입니다.",
        "미리 예약하면 좋아요.",
        "걸어서 20분이면 도착해요.",
        "가격은 5,000원 정도예요.",
        "오전 9시에 문을 열어요.",
    ],
)
def test_sentences_with_facts_we_cannot_check_are_caught(sentence):
    assert is_unverified_claim(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "1일차에는 연습해수욕장에서 바다를 보며 걸어요.",
        "2일차는 연습시장을 둘러본 뒤 연습문화마을로 이어집니다.",
        "1박 2일 동안 가까운 곳끼리 묶었어요.",
        "첫 번째 날은 천천히 걸어요.",
    ],
)
def test_plain_sentences_about_the_course_pass(sentence):
    assert not is_unverified_claim(sentence)


@pytest.mark.parametrize(
    ("sentence", "names"),
    [
        ("1일차는 연습식당7-1에서 점심을 먹어요.", ["연습식당7-1"]),
        ("연습빌딩63을 보고 연습거리 1930으로 걸어가요.", ["연습빌딩63", "연습거리 1930"]),
        # 띄어쓰기가 달라도 같은 이름으로 봅니다.
        ("더베이101에서 바다를 봐요.", ["더베이 101"]),
        ("더베이 101에서 바다를 봐요.", ["더베이101"]),
        # 이름에 '무료', '오픈' 같은 낱말이 들어 있는 가게
        ("무료슈퍼에 들렀다가 오픈키친에서 저녁을 먹어요.", ["무료슈퍼", "오픈키친"]),
        # 긴 이름이 짧은 이름에 잘리지 않습니다.
        ("연습식당 2호점에서 먹어요.", ["연습식당", "연습식당 2호점"]),
    ],
)
def test_numbers_and_words_inside_place_names_are_not_facts(sentence, names):
    assert not is_unverified_claim(sentence, names)
    # 이름을 알려 주지 않으면 예전처럼 걸러 냅니다(숫자나 낱말이 정보인지 이름인지 알 수 없으므로).
    assert is_unverified_claim(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "연습식당7-1은 9시에 문을 열어요.",
        "연습식당7-1의 입장료는 무료예요.",
        "무료슈퍼는 주차가 무료예요.",
        "연습식당7-1에서 30분쯤 기다려요.",
        "연습식당7-10000원이면 충분해요.",
    ],
)
def test_facts_next_to_a_place_name_are_still_caught(sentence):
    assert is_unverified_claim(sentence, ["연습식당7-1", "무료슈퍼"])


def test_empty_or_one_letter_names_do_not_hide_anything():
    assert is_unverified_claim("9시에 문을 열어요.", ["", " ", "9"])
