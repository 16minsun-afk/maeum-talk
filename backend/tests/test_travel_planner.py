"""장소를 날짜별 코스와 시간표로 엮는 계산(`travel/planner.py`)과 모델 지시문(`travel/prompts.py`)을 확인합니다."""

import pytest
from travel_fakes import ATTRACTIONS, EAST, NORTH_EAST, NOT_ATTRACTIONS, OLD_TOWN, FakeKakao, spot

from app.engines.token_filter import is_allowed_char
from app.travel.kakao import KakaoError, Leg
from app.travel.planner import (
    MAX_CANDIDATES,
    MAX_STOPS_PER_DAY,
    RouteLog,
    Stop,
    add_breaks,
    apply_schedule,
    clock_text,
    distance_m,
    estimate_leg,
    gather_candidates,
    order_tour,
    route_stops,
    schedule,
    split_days,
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
