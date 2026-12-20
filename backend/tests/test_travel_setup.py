"""여행 기능이 꺼져 있는 까닭을 알려 주는 확인(app/travel/setup_check.py).

카카오 키를 넣었는데 줄 맨 앞의 # 을 지우지 않는 실수가 실제로 있었습니다. 그런 실수를 화면과
서버 창에 알려 주되, 키 값은 어디에도 내보내지 않는지 확인합니다.
"""

import logging

import pytest
from fastapi.testclient import TestClient
from helpers import BASE_URL, make_settings
from travel_fakes import JS_KEY, REST_KEY, TRAVEL_ON, FakeKakao

from app.config import BACKEND_DIR
from app.engines.fake import FakeEngine
from app.main import create_app
from app.travel.setup_check import (
    BAD_SHAPE,
    COMMENTED,
    MESSAGES,
    MISSING_ONE,
    has_commented_key_line,
    setup_problem,
)

BOTH_COMMENTED = f"# MAEUM_KAKAO_JS_KEY={JS_KEY}\n# MAEUM_KAKAO_REST_API_KEY={REST_KEY}\n"


def env_file(tmp_path, text: str):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (BOTH_COMMENTED, True),
        (f"#MAEUM_KAKAO_JS_KEY={JS_KEY}\n", True),
        (f"  ##  MAEUM_KAKAO_REST_API_KEY = {REST_KEY}\n", True),
        (f"MAEUM_ENGINE=fake\r\n# MAEUM_KAKAO_JS_KEY={JS_KEY}\r\n", True),
        # 예시 파일 그대로(값이 비어 있음)는 실수가 아닙니다.
        ("# MAEUM_KAKAO_JS_KEY=\n# MAEUM_KAKAO_REST_API_KEY=\n", False),
        ("# MAEUM_KAKAO_JS_KEY=   \n", False),
        # # 을 지운 줄은 설정으로 읽히므로 여기서 볼 일이 아닙니다.
        (f"MAEUM_KAKAO_JS_KEY={JS_KEY}\n", False),
        # 설명 글 속에 이름이 나오는 것은 키를 넣은 줄이 아닙니다.
        ("#   예) MAEUM_KAKAO_JS_KEY=0123456789abcdef0123456789abcdef\n", False),
        ("# 다른 설정\n# MAEUM_SEED=1234\n", False),
        ("", False),
    ],
)
def test_commented_key_lines_are_noticed(tmp_path, text, expected):
    assert has_commented_key_line(env_file(tmp_path, text)) is expected


def test_no_env_file_is_not_a_problem(tmp_path):
    assert has_commented_key_line(None) is False
    assert has_commented_key_line(tmp_path / "없는파일.env") is False
    assert has_commented_key_line(tmp_path) is False  # 폴더를 가리켜도 오류가 나지 않습니다.


def test_the_example_file_itself_does_not_look_like_a_mistake():
    """.env.example 을 그대로 복사해 쓰면 '실수'로 보이지 않아야 합니다."""
    assert has_commented_key_line(BACKEND_DIR / ".env.example") is False


def test_setup_problem_tells_the_common_mistakes_apart(tmp_path):
    commented = env_file(tmp_path, BOTH_COMMENTED)
    plain = make_settings(tmp_path)

    # 켜져 있으면 문제가 없습니다.
    assert setup_problem(make_settings(tmp_path, **TRAVEL_ON), commented) is None
    # 아직 아무것도 넣지 않았으면 그냥 꺼져 있는 것입니다.
    assert setup_problem(plain) is None
    assert setup_problem(plain, tmp_path / "없는파일.env") is None
    # 키를 넣은 줄 맨 앞에 # 이 남아 있음
    assert setup_problem(plain, commented) == COMMENTED
    # 한 줄만 # 을 지운 경우도 같은 실수입니다.
    assert setup_problem(make_settings(tmp_path, kakao_js_key=JS_KEY), commented) == COMMENTED
    # 하나만 넣음
    assert setup_problem(make_settings(tmp_path, kakao_js_key=JS_KEY)) == MISSING_ONE
    assert setup_problem(make_settings(tmp_path, kakao_js_key=JS_KEY, kakao_rest_api_key="  ")) == MISSING_ONE
    # 모양이 다름(띄어쓰기·따옴표). 이 실수를 가장 먼저 알립니다.
    assert (
        setup_problem(make_settings(tmp_path, kakao_js_key=f'"{JS_KEY}"', kakao_rest_api_key=REST_KEY))
        == BAD_SHAPE
    )
    assert setup_problem(make_settings(tmp_path, kakao_js_key="키 가운데 띄어쓰기"), commented) == BAD_SHAPE


def open_app(tmp_path, env=None, kakao=None, **settings):
    app = create_app(make_settings(tmp_path, **settings), FakeEngine(), kakao=kakao, env_file=env)
    return TestClient(app, base_url=BASE_URL)


def test_config_says_why_travel_is_off_without_showing_any_key(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    with open_app(tmp_path, env=env_file(tmp_path, BOTH_COMMENTED)) as client:
        response = client.get("/api/travel/config")

    config = response.json()
    assert config["enabled"] is False and config["js_key"] is None
    assert config["problem"] == COMMENTED
    # 서버 창에도 까닭을 적습니다. 키 값은 응답에도 로그에도 없습니다.
    assert MESSAGES[COMMENTED] in caplog.text
    for secret in (JS_KEY, REST_KEY):
        assert secret not in response.text
        assert secret not in caplog.text


@pytest.mark.parametrize(
    ("keys", "problem"),
    [
        ({}, None),
        ({"kakao_js_key": JS_KEY}, MISSING_ONE),
        ({"kakao_js_key": JS_KEY, "kakao_rest_api_key": "키에 띄어쓰기 가 있음"}, BAD_SHAPE),
    ],
)
def test_config_reports_other_mistakes(tmp_path, keys, problem):
    with open_app(tmp_path, **keys) as client:
        assert client.get("/api/travel/config").json()["problem"] == problem


def test_no_problem_is_reported_when_travel_is_on(tmp_path):
    with open_app(tmp_path, env=env_file(tmp_path, BOTH_COMMENTED), kakao=FakeKakao(), **TRAVEL_ON) as client:
        config = client.get("/api/travel/config").json()
    assert config["enabled"] is True and config["problem"] is None


def test_a_plain_test_app_never_reads_the_real_env_file(client):
    """설정을 직접 넘겨 만든 앱은 개발자 컴퓨터의 backend/.env 를 들여다보지 않습니다."""
    assert client.get("/api/travel/config").json()["problem"] is None
