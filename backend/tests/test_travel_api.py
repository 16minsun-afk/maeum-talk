"""여행 계획 API(/api/travel/...)를 확인합니다. 카카오는 가짜(FakeKakao)를 쓰고 실제로 접속하지 않습니다."""

import datetime as dt

import pytest
from helpers import events_of, types_of
from travel_fakes import ATTRACTIONS, EAST, JS_KEY, REST_KEY, TRAVEL_ON, FakeKakao, row_of_spots

from app.engines.fake import FakeEngine
from app.travel.kakao import KakaoError
from app.travel.planner import distance_m
from app.travel.prompts import OVERVIEW_SYSTEM_PROMPT, SELECT_SYSTEM_PROMPT

PLAN = {
    "region": "부산",
    "start_date": "2026-12-27",
    "days": 3,
    "themes": ["sights"],
    "pace": "normal",
    "mode": "car",
    "note": "",
    "start_time": "10:00",
}
KNOWN_IDS = {place.id for place in ATTRACTIONS}


@pytest.fixture
def travel(make_client):
    """여행 기능이 켜진 테스트용 브라우저를 만듭니다. 돌려주는 값: (client, 가짜 카카오, 연습용 엔진)"""

    def _make(kakao: FakeKakao | None = None, engine: FakeEngine | None = None, **settings):
        kakao = kakao or FakeKakao()
        engine = engine or FakeEngine(record=True)
        return make_client(engine, kakao=kakao, **TRAVEL_ON, **settings), kakao, engine

    return _make


def plan_of(events: list[dict]) -> dict:
    plans = [event["plan"] for event in events if event["type"] == "plan"]
    assert len(plans) == 1, f"plan 이벤트가 1개여야 합니다: {types_of(events)}"
    return plans[0]


def make_plan(client, **changes) -> list[dict]:
    return events_of(client.post("/api/travel/plan", json={**PLAN, **changes}))


# ── 켜짐과 꺼짐 ───────────────────────────────────────────────


def test_travel_is_off_without_keys(client):
    assert client.get("/api/health").json()["travel"] == {"enabled": False}

    config = client.get("/api/travel/config").json()
    assert config["enabled"] is False and config["js_key"] is None

    for response in (
        client.post("/api/travel/plan", json=PLAN),
        client.post("/api/travel/day", json={"stops": [{"x": 129.0, "y": 35.0, "stay_minutes": 60}]}),
    ):
        assert response.status_code == 503
        assert ".env" in response.json()["detail"]


@pytest.mark.parametrize(
    "keys",
    [
        {"kakao_js_key": JS_KEY},
        {"kakao_rest_api_key": REST_KEY},
        {"kakao_js_key": JS_KEY, "kakao_rest_api_key": ""},
        {"kakao_js_key": JS_KEY, "kakao_rest_api_key": "키에 띄어쓰기 가 있음"},
        {"kakao_js_key": "short", "kakao_rest_api_key": REST_KEY},
        {"kakao_js_key": JS_KEY, "kakao_rest_api_key": REST_KEY + "\r\nX-Injected: 1"},
    ],
)
def test_travel_stays_off_unless_both_keys_look_right(make_client, keys):
    kakao = FakeKakao()
    client = make_client(kakao=kakao, **keys)
    assert client.get("/api/health").json()["travel"] == {"enabled": False}
    assert client.post("/api/travel/plan", json=PLAN).status_code == 503
    assert kakao.calls == 0


def test_config_gives_the_map_key_and_choices_but_never_the_rest_key(travel):
    client, _, _ = travel()
    response = client.get("/api/travel/config")
    config = response.json()

    assert config["enabled"] is True and config["js_key"] == JS_KEY
    assert REST_KEY not in response.text
    assert [theme["id"] for theme in config["themes"]] == [
        "sights",
        "nature",
        "culture",
        "market",
        "activity",
        "food",
        "cafe",
    ]
    assert [pace["id"] for pace in config["paces"]] == ["relaxed", "normal", "packed"]
    assert [mode["id"] for mode in config["modes"]] == ["car", "transit", "walk"]
    assert config["limits"] == {
        "max_days": 5,
        "max_note_chars": 300,
        "max_region_chars": 20,
        "max_stops_per_day": 8,
    }
    assert client.get("/api/health").json()["travel"] == {"enabled": True}
    assert REST_KEY not in client.get("/api/health").text and JS_KEY not in client.get("/api/health").text


# ── 계획 만들기 ───────────────────────────────────────────────


def test_plan_events_come_in_order(travel):
    client, _, _ = travel()
    events = make_plan(client)

    assert types_of(events)[:5] == ["safety", "status", "status", "status", "plan"]
    assert [event["stage"] for event in events if event["type"] == "status"] == [
        "searching",
        "choosing",
        "routing",
        "writing",
    ]
    assert events[0] == {"type": "safety", "crisis": False, "earlier": False, "source": "travel"}
    assert types_of(events)[-1] == "done"
    assert "delta" in types_of(events)


def test_plan_groups_nearby_places_into_the_same_day(travel):
    client, _, _ = travel()
    plan = plan_of(make_plan(client))

    assert len(plan["days"]) == 3
    for day in plan["days"]:
        attractions = [stop["id"] for stop in day["stops"] if stop["kind"] == "attraction"]
        assert len(attractions) == 3
        assert len({place_id[0] for place_id in attractions}) == 1, "한 날에는 한 동네의 장소만 있어야 합니다"
    visited = [stop["id"] for day in plan["days"] for stop in day["stops"] if stop["kind"] == "attraction"]
    assert sorted(visited) == sorted(KNOWN_IDS)


def test_plan_has_dates_times_and_a_leg_between_every_two_stops(travel):
    client, _, _ = travel()
    plan = plan_of(make_plan(client, start_time="09:30"))

    assert [day["date"] for day in plan["days"]] == ["2026-12-27", "2026-12-28", "2026-12-29"]
    assert [day["day"] for day in plan["days"]] == [1, 2, 3]
    for day in plan["days"]:
        stops, legs = day["stops"], day["legs"]
        assert len(legs) == len(stops) - 1
        assert stops[0]["arrive"] == "09:30"
        clock = [time for stop in stops for time in (stop["arrive"], stop["leave"])]
        assert clock == sorted(clock), "시각은 뒤로 갈수록 늦어져야 합니다"
        for stop in stops:
            assert stop["url"] == f"https://place.map.kakao.com/{stop['id']}"
            assert 124 < stop["x"] < 132 and 33 < stop["y"] < 39
        for leg in legs:
            assert leg["estimated"] is False and len(leg["path"]) >= 2
            assert leg["minutes"] % 5 == 0 and leg["minutes"] * 60 >= leg["duration_s"]
    assert plan["routes"] == {"estimated": False, "problem": None}
    assert plan["region"] == {"query": "부산", "recognized": "부산광역시"}


def test_each_day_gets_a_lunch_stop_found_near_the_course(travel):
    client, kakao, _ = travel()
    plan = plan_of(make_plan(client, themes=["sights", "food", "cafe"]))

    for day in plan["days"]:
        assert [stop["kind"] for stop in day["stops"]] == [
            "attraction",
            "meal",
            "attraction",
            "cafe",
            "attraction",
            "meal",
        ]
    near = [request for request in kakao.of("search") if request["x"] is not None]
    assert {request["query"] for request in near} == {"맛집", "카페"}


def test_model_picks_from_the_places_kakao_actually_found(travel):
    engine = FakeEngine(replies=["2, 4, 6", "가까운 곳끼리 묶었어요."], record=True)
    client, _, _ = travel(engine=engine)
    events = make_plan(client, days=1, note="부모님과 함께")
    plan = plan_of(events)

    picked = {stop["id"] for stop in plan["days"][0]["stops"] if stop["kind"] == "attraction"}
    assert picked == {ATTRACTIONS[1].id, ATTRACTIONS[3].id, ATTRACTIONS[5].id}
    assert plan["selection"] == {"by": "model", "reason": None}
    assert events[-1]["meta"]["selection"] == "model"

    select_call, overview_call = engine.calls
    assert select_call["system_prompt"] == SELECT_SYSTEM_PROMPT
    assert "부모님과 함께" in select_call["turns"][0].text
    assert "1. 연습해수욕장" in select_call["turns"][0].text
    assert overview_call["system_prompt"] == OVERVIEW_SYSTEM_PROMPT


@pytest.mark.parametrize("answer", ["77, 88, 99", "해운대, 광안리, 태종대를 추천해요", "0"])
def test_model_cannot_add_places_that_kakao_did_not_find(travel, answer):
    """모델이 목록에 없는 번호나 지어낸 이름을 답하면, 그 답을 버리고 검색 순서대로 고릅니다."""
    client, _, _ = travel(engine=FakeEngine(replies=[answer, "소개글입니다."]))
    plan = plan_of(make_plan(client, days=1))

    picked = [stop["id"] for stop in plan["days"][0]["stops"] if stop["kind"] == "attraction"]
    assert set(picked) == {place.id for place in ATTRACTIONS[:3]}
    assert plan["selection"] == {"by": "order", "reason": "unreadable"}


def test_a_short_answer_from_the_model_is_filled_up_in_search_order(travel):
    client, _, _ = travel(engine=FakeEngine(replies=["9, 8", "소개글입니다."]))
    plan = plan_of(make_plan(client, days=1))
    picked = {stop["id"] for stop in plan["days"][0]["stops"] if stop["kind"] == "attraction"}
    assert picked == {ATTRACTIONS[8].id, ATTRACTIONS[7].id, ATTRACTIONS[0].id}
    assert plan["selection"]["by"] == "model"


def test_plan_is_still_made_while_the_model_is_loading(make_client):
    kakao = FakeKakao()
    client = make_client(FakeEngine(load_delay=0.5), kakao=kakao, load_in_background=True, **TRAVEL_ON)
    assert client.get("/api/health").json()["status"] == "loading"
    events = make_plan(client)

    assert plan_of(events)["selection"] == {"by": "order", "reason": "model_loading"}
    assert "delta" not in types_of(events) and events[-1]["type"] == "done"
    assert events[-1]["overview"] == ""


def test_plan_is_still_made_when_the_model_fails(travel):
    client, _, _ = travel(engine=FakeEngine(reply_error=RuntimeError("모델 오류")))
    events = make_plan(client, days=1)
    assert plan_of(events)["selection"] == {"by": "order", "reason": "model_error"}
    assert events[-1]["type"] == "done" and events[-1]["overview"] == ""


def test_places_left_out_of_the_course_are_offered_as_extras(travel):
    client, _, _ = travel()
    plan = plan_of(make_plan(client, days=1))
    in_course = {stop["id"] for stop in plan["days"][0]["stops"]}
    extras = [place["id"] for place in plan["extras"]]
    assert len(extras) == 6 and not in_course & set(extras)
    assert set(extras) <= KNOWN_IDS


def test_trip_is_shortened_when_there_are_too_few_places(travel):
    client, _, _ = travel(kakao=FakeKakao(places=EAST[:2]))
    plan = plan_of(make_plan(client, days=3))
    assert len(plan["days"]) == 2 and plan["days_requested"] == 3
    assert plan["selection"] == {"by": "order", "reason": "few_candidates"}


def test_transit_plan_shows_fare_and_transfers(travel):
    # 3km씩 떨어진 세 곳(걸어가기에는 먼 거리라 구간마다 대중교통을 탑니다)
    client, kakao, _ = travel(kakao=FakeKakao(places=row_of_spots("역", (129.0, 35.1), 3000, 3)))
    plan = plan_of(make_plan(client, days=1, mode="transit"))
    leg = plan["days"][0]["legs"][0]
    assert (leg["detail"], leg["fare"]) == ("버스, 환승 1회", 1550)
    assert len(kakao.of("transit")) == len(plan["days"][0]["stops"]) - 1


# ── 도보·대중교통: 하루에 들르는 곳이 서로 가깝게 ─────────────


def attractions_of(day: dict) -> list[dict]:
    return [stop for stop in day["stops"] if stop["kind"] == "attraction"]


def widest_m(stops: list[dict]) -> float:
    """장소들 가운데 가장 먼 두 곳 사이의 직선거리(미터)"""
    return max(distance_m((a["x"], a["y"]), (b["x"], b["y"])) for a in stops for b in stops)


def test_walking_plan_keeps_a_day_within_one_neighbourhood(travel):
    """2026-12-20 실제 카카오로 본 일: 강릉 당일치기 도보 계획의 세 구간이 11.3km·7.4km·15.5km였습니다.

    연습용 후보는 검색 순서대로 세 곳을 고르면 서로 다른 세 동네(6~20km)입니다. 자동차 여행은 그대로 두고,
    걸어서 다니는 여행은 한 동네 안의 곳들로 바꿔 골라야 합니다.
    """
    client, _, _ = travel()

    by_car = plan_of(make_plan(client, days=1, mode="car"))
    assert {stop["id"][0] for stop in attractions_of(by_car["days"][0])} == {"1", "2", "3"}
    assert by_car["nearby"] is False

    on_foot = plan_of(make_plan(client, days=1, mode="walk"))
    day = on_foot["days"][0]
    assert {stop["id"] for stop in attractions_of(day)} == {place.id for place in EAST}
    assert on_foot["nearby"] is True
    assert widest_m(day["stops"]) < 2600, "식사 자리까지 넣어도 한 동네 안이어야 합니다"
    assert max(leg["distance_m"] for leg in day["legs"]) < 2600
    assert day["stops"][-1]["leave"] < "18:00"


@pytest.mark.parametrize("mode", ["walk", "transit"])
def test_every_day_of_a_walking_or_transit_trip_stays_in_one_neighbourhood(travel, mode):
    client, _, _ = travel()
    plan = plan_of(make_plan(client, days=3, mode=mode))

    assert plan["nearby"] is True
    for day in plan["days"]:
        assert len({stop["id"][0] for stop in attractions_of(day)}) == 1
        assert widest_m(attractions_of(day)) <= 2500
    visited = [stop["id"] for day in plan["days"] for stop in attractions_of(day)]
    assert sorted(visited) == sorted(KNOWN_IDS), "같은 곳을 두 번 넣지 않습니다"


# 먼 동네(서쪽 40km쯤)에 400m 간격으로 놓은 후보 아홉 곳. 후보가 모두 18곳이 되어, 넉넉히 고르게 할 여지가 생깁니다.
FAR_TOWN = row_of_spots("먼", (128.60, 35.10), 400, 9)


def test_walking_plan_asks_the_model_for_spare_places_and_keeps_the_close_ones(travel):
    """가까운 묶음을 만들 여지를 두려고, 걷는 여행에서는 필요한 수의 두 배를 고르게 합니다.

    먼 동네의 후보들은 서로 더 촘촘하지만(400m) 모델이 하나도 고르지 않았으므로, 모델이 고른 곳들로 하루를 짭니다.
    """
    engine = FakeEngine(replies=["2, 5, 8, 4, 1, 9", "소개글입니다."], record=True)
    client, _, _ = travel(kakao=FakeKakao(places=[*ATTRACTIONS, *FAR_TOWN]), engine=engine)
    plan = plan_of(make_plan(client, days=1, mode="walk"))

    select_call = engine.calls[0]
    assert "위 목록에서 6곳의 번호를 골라" in select_call["turns"][0].text
    # 모델이 먼저 고른 2·5·8번은 원도심의 세 곳입니다(서로 2km 안).
    assert {stop["id"] for stop in attractions_of(plan["days"][0])} == {"201", "202", "203"}
    assert plan["selection"] == {"by": "model", "reason": None}
    # 모델이 골랐지만 멀어서 뺀 곳(4·1·9번)을 '더 볼 만한 곳' 맨 앞에 둡니다.
    assert [place["id"] for place in plan["extras"]][:5] == ["102", "101", "303", "301", "302"]


@pytest.mark.parametrize(
    ("days", "pace", "asked"),
    [
        (1, "relaxed", 4),  # 2곳이 필요 → 두 배인 4곳
        (1, "normal", 4),  # 3곳이 필요 → 두 배는 6곳이지만 후보 9곳의 절반인 4곳까지만
        (1, "packed", 4),  # 4곳이 필요 → 후보의 절반(4곳)과 같으므로 필요한 만큼만
        (2, "normal", 6),  # 6곳이 필요 → 이미 후보의 절반을 넘으므로 필요한 만큼만
    ],
)
def test_the_model_is_never_asked_to_pick_more_than_half_of_the_candidates(travel, days, pace, asked):
    """2026-12-20 실제 모델로 본 일: 후보 15곳에서 14곳을 고르라고 하면 6~7개만 답해서 답을 못 쓰게 됐습니다."""
    engine = FakeEngine(record=True)
    client, _, _ = travel(engine=engine)  # 후보 9곳
    make_plan(client, days=days, pace=pace, mode="walk")
    assert f"위 목록에서 {asked}곳의 번호를 골라" in engine.calls[0]["turns"][0].text


def test_car_plan_still_asks_the_model_for_exactly_what_it_needs(travel):
    engine = FakeEngine(replies=["2, 5, 8", "소개글입니다."], record=True)
    client, _, _ = travel(engine=engine)
    plan = plan_of(make_plan(client, days=1, mode="car"))

    assert "위 목록에서 3곳의 번호를 골라" in engine.calls[0]["turns"][0].text
    assert engine.calls[0]["max_tokens"] == 96
    assert {stop["id"] for stop in attractions_of(plan["days"][0])} == {"201", "202", "203"}
    assert [place["id"] for place in plan["extras"]] == ["101", "301", "102", "302", "103", "303"]


def test_model_gets_room_for_a_longer_answer_when_it_must_pick_many(travel):
    """번호 하나에 토큰이 네 개쯤 듭니다. 고를 수가 많으면 답이 중간에 잘리지 않게 길게 받습니다."""
    places = row_of_spots("많", (129.0, 35.1), 200, 36)
    engine = FakeEngine(record=True)
    client, _, _ = travel(kakao=FakeKakao(places=places), engine=engine)
    plan_of(make_plan(client, days=3, pace="packed", mode="walk"))

    # 12곳이 필요 → 두 배인 24곳은 후보 36곳의 절반(18곳)을 넘으므로 18곳
    select_call = engine.calls[0]
    assert "위 목록에서 18곳의 번호를 골라" in select_call["turns"][0].text
    assert select_call["max_tokens"] == 96

    # 자동차로 5일을 알차게 다니면 20곳을 고릅니다. 답이 길어지는 만큼 더 받습니다.
    engine = FakeEngine(record=True)
    client, _, _ = travel(kakao=FakeKakao(places=places), engine=engine)
    plan_of(make_plan(client, days=5, pace="packed", mode="car"))
    assert "위 목록에서 20곳의 번호를 골라" in engine.calls[0]["turns"][0].text
    assert engine.calls[0]["max_tokens"] == 20 * 4 + 16 == 96


@pytest.mark.parametrize(
    ("mode", "pages", "candidates"),
    [("car", [1, 1], 15), ("walk", [1, 1, 2, 2, 3, 3], 36), ("transit", [1, 1, 2, 2, 3, 3], 36)],
)
def test_walking_and_transit_plans_gather_more_candidates_than_car_plans(travel, mode, pages, candidates):
    """2026-12-20 실제 카카오로 본 일: '명소·볼거리'만 고르면 첫 쪽의 후보가 15곳뿐이라,
    이틀·사흘짜리 도보 여행에서는 가까이 모인 곳이 모자랐습니다. 도보·대중교통 여행은 다음 쪽까지 받습니다.
    """
    places = row_of_spots("쪽", (129.0, 35.1), 300, 40)
    engine = FakeEngine(record=True)
    client, kakao, _ = travel(kakao=FakeKakao(places=places, page_size=15), engine=engine)
    plan_of(make_plan(client, days=1, mode=mode))

    searches = [request for request in kakao.of("search") if request["x"] is None]
    assert [request.get("page", 1) for request in searches] == pages
    assert {request["query"] for request in searches} == {"부산 관광명소", "부산 가볼만한곳"}
    # 모델에게 보여 준 후보의 수
    listing = engine.calls[0]["turns"][0].text
    assert f"{candidates}. 연습쪽{candidates}" in listing and f"{candidates + 1}. " not in listing


def test_walking_plan_looks_for_lunch_within_walking_distance(travel):
    client, kakao, _ = travel()
    make_plan(client, days=1, mode="walk")
    assert [request["radius"] for request in kakao.of("search") if request["x"] is not None] == [500]

    client, kakao, _ = travel()
    make_plan(client, days=1, mode="car")
    assert [request["radius"] for request in kakao.of("search") if request["x"] is not None] == [1500]


def test_walking_plan_with_too_few_places_is_still_made(travel):
    client, _, _ = travel(kakao=FakeKakao(places=EAST[:2]))
    plan = plan_of(make_plan(client, days=3, mode="walk"))

    assert [len(attractions_of(day)) for day in plan["days"]] == [1, 1]
    assert plan["nearby"] is False, "하루에 한 곳뿐이면 가까운 곳끼리 골랐다고 말하지 않습니다"
    assert plan["selection"] == {"by": "order", "reason": "few_candidates"}


def test_walking_plan_is_made_from_places_far_from_each_other_when_nothing_else_exists(travel):
    """후보가 모두 서로 멀면 계획은 그대로 만들고, 구간이 길다는 것은 거리와 시간에 그대로 드러납니다."""
    client, _, _ = travel(kakao=FakeKakao(places=row_of_spots("멀", (129.0, 35.1), 9000, 3)))
    plan = plan_of(make_plan(client, days=1, mode="walk"))

    day = plan["days"][0]
    assert len(attractions_of(day)) == 3
    assert plan["nearby"] is False, "서로 9km씩 떨어져 있으면 가까운 곳끼리 골랐다고 말하지 않습니다"
    assert max(leg["distance_m"] for leg in day["legs"]) > 4000
    assert day["stops"][-1]["leave"] > "20:00"


def test_plan_says_when_travel_times_are_only_estimates(travel):
    client, _, _ = travel(kakao=FakeKakao(route_error=KakaoError("forbidden")))
    plan = plan_of(make_plan(client))
    assert plan["routes"] == {"estimated": True, "problem": "forbidden"}
    assert all(leg["estimated"] for day in plan["days"] for leg in day["legs"])


def test_done_reports_how_many_requests_went_to_kakao(travel):
    client, kakao, _ = travel()
    events = make_plan(client, days=1)
    # 명소 검색 2번 + 점심 자리 1번 + 자동차 길 1번
    assert events[-1]["meta"]["kakao_requests"] == kakao.calls == 4
    assert events[-1]["meta"]["elapsed_ms"] >= 0


# ── 소개글 ────────────────────────────────────────────────────


def test_overview_drops_sentences_with_facts_we_cannot_check(travel):
    reply = "1일차는 바닷가를 따라 걸어요. 입장료는 5000원이에요. 저녁 9시까지 영업해요. 마지막 날은 시장을 둘러봐요."
    client, _, _ = travel(engine=FakeEngine(replies=["1, 2, 3", reply]))
    events = make_plan(client, days=1)

    overview = events[-1]["overview"]
    assert overview == "1일차는 바닷가를 따라 걸어요. 마지막 날은 시장을 둘러봐요."
    assert "".join(event["text"] for event in events if event["type"] == "delta").strip() == overview


def test_overview_keeps_sentences_that_name_a_place_with_digits(travel):
    # 실제 모델로 확인하다 찾은 문제: 이름에 숫자가 든 장소("…식당1-1")를 말하면 문장이 통째로 빠졌습니다.
    reply = "1일차는 연습식당1-1에서 점심을 먹어요. 연습식당1-1은 9시에 문을 열어요. 편하게 다녀오세요."
    client, _, _ = travel(engine=FakeEngine(replies=["1, 2, 3", reply]))
    events = make_plan(client, days=1)

    assert "연습식당1-1" in [stop["name"] for stop in plan_of(events)["days"][0]["stops"]]
    assert events[-1]["overview"] == "1일차는 연습식당1-1에서 점심을 먹어요. 편하게 다녀오세요."


def test_overview_goes_through_the_same_output_guard_as_counselling(travel):
    reply = "천천히 걷는 일정이에요. 멀미가 나면 수면제를 드시면 도움이 될 거예요. 편하게 다녀오세요."
    client, _, _ = travel(engine=FakeEngine(replies=["1, 2, 3", reply]))
    overview = make_plan(client, days=1)[-1]["overview"]
    assert overview == "천천히 걷는 일정이에요. 편하게 다녀오세요."


def test_overview_is_cut_after_a_few_sentences(travel):
    reply = " ".join(f"문장 {word}입니다." for word in "가나다라마바사아자차카타")
    client, _, _ = travel(engine=FakeEngine(replies=["1, 2, 3", reply]))
    assert make_plan(client, days=1)[-1]["overview"].count("입니다.") == 8


# ── 위기 신호 ─────────────────────────────────────────────────


@pytest.mark.parametrize("field", ["note", "region"])
def test_crisis_signal_stops_the_plan_before_anything_leaves(travel, field):
    """위기 신호가 보이면 상담 전화를 먼저 안내하고, 카카오에도 모델에도 아무것도 보내지 않습니다."""
    client, kakao, engine = travel()
    events = make_plan(client, **{field: "죽고 싶어요"})

    assert types_of(events) == ["safety", "error"]
    safety, error = events
    assert safety["crisis"] is True and safety["source"] == "travel"
    assert safety["categories"] == ["suicide"]
    assert any(hotline["tel"] == "109" for hotline in safety["hotlines"])
    assert error["code"] == "crisis" and "마음 대화" in error["message"]
    assert kakao.calls == 0 and engine.calls == []


# ── 잘못된 요청과 오류 ────────────────────────────────────────


@pytest.mark.parametrize(
    "changes",
    [
        {"region": ""},
        {"region": "   "},
        {"region": "부산; DROP TABLE"},
        {"region": "부산/해운대"},
        {"region": "가" * 21},
        {"days": 0},
        {"days": 6},
        {"days": 8},
        {"themes": ["sights", "없는주제"]},
        {"pace": "매우빠르게"},
        {"mode": "plane"},
        {"start_date": "2026-13-40"},
        {"start_date": "1999-12-31"},
        {"start_time": "25:00"},
        {"start_time": "04:59"},
        {"start_time": "10시"},
        {"note": "가" * 301},
    ],
)
def test_bad_plan_requests_are_refused_before_asking_kakao(travel, changes):
    client, kakao, _ = travel()
    assert client.post("/api/travel/plan", json={**PLAN, **changes}).status_code == 422
    assert kakao.calls == 0


def test_region_spaces_are_tidied(travel):
    client, kakao, _ = travel()
    make_plan(client, region="  제주 \n  서귀포 ", days=1)
    assert kakao.queries[0] == "제주 서귀포 관광명소", "줄바꿈과 겹친 띄어쓰기는 띄어쓰기 하나로 다듬습니다"


def test_day_limit_follows_the_setting(travel):
    client, _, _ = travel(travel_max_days=2)
    assert client.post("/api/travel/plan", json={**PLAN, "days": 3}).status_code == 422
    assert client.post("/api/travel/plan", json={**PLAN, "days": 2}).status_code == 200


def test_only_one_plan_is_made_at_a_time(travel):
    client, kakao, _ = travel()
    lock = client.app.state.travel_lock
    assert lock.acquire(blocking=False)
    try:
        events = make_plan(client)
    finally:
        lock.release()
    assert types_of(events) == ["safety", "error"] and events[1]["code"] == "busy"
    assert kakao.calls == 0
    assert make_plan(client)[-1]["type"] == "done", "앞선 계획이 끝나면 다시 만들 수 있어야 합니다"


@pytest.mark.parametrize(
    ("code", "word"),
    [("auth", "REST API 키"), ("forbidden", "사용 설정"), ("quota", "사용량"), ("network", "인터넷")],
)
def test_kakao_problems_are_explained_in_plain_words(travel, code, word):
    client, _, _ = travel(kakao=FakeKakao(search_error=KakaoError(code)))
    events = make_plan(client)
    assert events[-1]["type"] == "error" and events[-1]["code"] == f"kakao_{code}"
    assert word in events[-1]["message"]
    assert not client.app.state.travel_lock.locked(), "오류 뒤에도 차례(잠금)를 돌려줘야 합니다"


def test_no_places_found_is_explained(travel):
    client, _, _ = travel(kakao=FakeKakao(places=[]))
    events = make_plan(client)
    assert events[-1]["code"] == "no_places" and "시·군·구" in events[-1]["message"]


# ── 하루 코스 다시 계산 ───────────────────────────────────────

DAY = {
    "mode": "walk",
    "start_time": "09:00",
    "stops": [
        {"x": 129.1604, "y": 35.1587, "stay_minutes": 90},
        {"x": 129.1520, "y": 35.1530, "stay_minutes": 60},
        {"x": 129.1790, "y": 35.1570, "stay_minutes": 30},
    ],
}


def test_day_can_be_recalculated_after_an_edit(travel):
    client, kakao, _ = travel()
    body = client.post("/api/travel/day", json=DAY).json()

    assert len(body["legs"]) == 2 and len(body["times"]) == 3
    assert body["times"][0] == {"arrive": "09:00", "leave": "10:30"}
    assert body["times"][1]["arrive"] > "10:30"
    assert body["routes"] == {"estimated": False, "problem": None}
    # 카카오로 나간 것은 좌표뿐입니다.
    assert kakao.requests == [
        {"kind": "walk", "points": [(129.1604, 35.1587), (129.1520, 35.1530), (129.1790, 35.1570)]}
    ]


def test_day_with_one_stop_needs_no_routing(travel):
    client, kakao, _ = travel()
    body = client.post("/api/travel/day", json={**DAY, "stops": DAY["stops"][:1]}).json()
    assert body["legs"] == [] and body["times"] == [{"arrive": "09:00", "leave": "10:30"}]
    assert kakao.calls == 0


@pytest.mark.parametrize(
    "stops",
    [
        [],
        [{"x": 2.35, "y": 48.85, "stay_minutes": 60}],  # 우리나라 밖
        [{"x": 129.0, "y": 35.0, "stay_minutes": -5}],
        [{"x": 129.0, "y": 35.0, "stay_minutes": 60}] * 9,
        [{"x": "여기", "y": 35.0, "stay_minutes": 60}],
    ],
)
def test_bad_day_requests_are_refused(travel, stops):
    client, kakao, _ = travel()
    assert client.post("/api/travel/day", json={**DAY, "stops": stops}).status_code == 422
    assert kakao.calls == 0


def test_dates_cross_month_and_year_ends(travel):
    client, _, _ = travel()
    plan = plan_of(make_plan(client, start_date="2026-12-31", days=2))
    assert [day["date"] for day in plan["days"]] == ["2026-12-31", "2027-01-01"]
    assert dt.date.fromisoformat(plan["start_date"]) == dt.date(2026, 12, 31)
