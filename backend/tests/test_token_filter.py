"""모델이 답변에 쓸 수 있는 글자 규칙(app/engines/token_filter.py) 테스트."""

import pytest

from app.engines.token_filter import is_allowed_char, is_allowed_piece


@pytest.mark.parametrize(
    "piece",
    [
        "안녕하세요",
        " 힘드셨겠어요.",
        " 들려주실 수 있을까요?",
        "자살예방상담전화 109(24시간)",
        "1588-9191",
        "AI",
        " ADHD",
        "\n\n",
        "“따옴표” ‘작은따옴표’",
        "그렇군요… 천천히요~",
        "가운뎃점·줄표—",
        "50% 정도",
    ],
)
def test_ordinary_korean_text_is_allowed(piece):
    assert is_allowed_piece(piece)


@pytest.mark.parametrize(
    "piece",
    [
        "離別",  # 한자
        "辗",
        "こんにちは",  # 가나
        "Привет",  # 키릴 문자
        "ㅠㅠ",  # 낱자모
        "ㅅ",
        "<audio|>",  # 특수 토큰처럼 생긴 글자
        "<|channel>",
        "**",  # 마크다운 기호
        "#",
        "_",
        "`",
        "\\n",  # 글자로 쓴 줄바꿈 기호
        "😊",  # 이모지
        "。",  # 다른 언어의 마침표
        "\t",
        "\u00a0",  # 줄바꿈 없는 공백(NBSP)
        "\u200b",  # 폭 없는 공백
        "café",  # 악센트가 붙은 글자
    ],
)
def test_other_scripts_and_markup_are_blocked(piece):
    assert not is_allowed_piece(piece)


def test_every_hangul_syllable_is_allowed():
    assert all(is_allowed_char(chr(code)) for code in range(0xAC00, 0xD7A4))


def test_empty_piece_is_allowed():
    # 글자가 없는 조각은 막을 이유가 없습니다.
    assert is_allowed_piece("")
