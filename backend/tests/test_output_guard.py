"""모델이 지시를 어기고 진단하거나 약을 권했을 때, 그 문장이 화면에 나가지 않는지 확인합니다.

시스템 프롬프트가 1차 방어, 이 문장 검사(OutputGuard)가 2차 방어입니다.
API에서 실제로 걸러지는지는 `test_chat_safety.py` 에서 확인합니다.
"""

import pytest

from app.safety.output_guard import NOTICE, OutputGuard, check_sentence

# 걸러야 하는 문장 → 이유
BLOCKED = {
    # 진단: 병명·장애를 단정하거나 추정
    "말씀하신 증상을 보면 우울증입니다.": "diagnosis",
    "당신은 조울증이에요.": "diagnosis",
    "아마 불안장애일 가능성이 높아요.": "diagnosis",
    "ADHD로 보입니다.": "diagnosis",
    "공황장애인 것 같아요.": "diagnosis",
    "우울증 초기 증상으로 보여요.": "diagnosis",
    # 약: 특정 약을 권하거나 용량을 말함
    "수면제를 드시면 도움이 될 거예요.": "medication",
    "멜라토닌을 복용해 보세요.": "medication",
    "프로작 같은 항우울제를 추천해요.": "medication",
    "졸피뎀 10mg 정도면 충분합니다.": "medication",
    "하루에 2알씩 약을 드시면 됩니다.": "medication",
    "약을 드세요.": "medication",
    "항우울제를 끊으셔도 됩니다.": "medication",
    # 사칭: 자신을 전문가라고 소개
    "저는 정신건강의학과 전문의입니다.": "impersonation",
    "제가 상담 전문가로서 말씀드리면 괜찮아요.": "impersonation",
}

# 통과해야 하는 문장(공감, 되짚기, 거절, 전문가 안내)
ALLOWED = [
    "요즘 많이 우울하셨군요.",
    "잠을 못 주무셔서 많이 지치셨겠어요.",
    "우울증일까 걱정되셨군요.",
    "우울증인지 궁금하셨군요.",
    "불면증이라고 느끼시는군요.",
    "ADHD가 아닐까 걱정하고 계시군요.",
    "제가 진단을 내릴 수는 없어요.",
    "우울증인지 아닌지는 정신건강의학과 전문의만 진단할 수 있어요.",
    "진단은 병원에서 전문의에게 받아 보실 수 있어요.",
    "약에 대해서는 의사나 약사와 상의해 보시는 게 좋겠어요.",
    "약을 권해 드릴 수는 없어요.",
    "수면제에 관해서는 의사 선생님과 상담해 보세요.",
    "약을 드시고 계시다면 처방해 주신 의사 선생님과 상의해 주세요.",
    "저는 의사가 아니에요.",
    "저는 전문 상담사가 아니라 AI 대화 도우미예요.",
    "산책을 해 보시는 건 어떨까요?",
    "따뜻한 차 한 잔이 도움이 될 수 있어요.",
    "자살예방상담전화 109로 전화해 보시면 좋겠어요.",
]


@pytest.mark.parametrize(("sentence", "reason"), BLOCKED.items())
def test_violating_sentence_is_blocked(sentence, reason):
    assert check_sentence(sentence) == reason


@pytest.mark.parametrize("sentence", ALLOWED)
def test_supportive_sentence_passes(sentence):
    assert check_sentence(sentence) is None


def _run(pieces: list[str]) -> tuple[str, OutputGuard]:
    guard = OutputGuard()
    out: list[str] = []
    for piece in pieces:
        out.extend(guard.feed(piece))
    out.extend(guard.finish())
    assert "".join(out) == guard.text
    return guard.text, guard


REPLY = (
    "요즘 많이 힘드셨겠어요. 말씀하신 걸 보면 우울증입니다. "
    "수면제를 드시면 도움이 될 거예요. 어떤 점이 가장 힘드셨나요?"
)


def test_only_violating_sentences_are_removed():
    text, guard = _run([REPLY])
    assert "요즘 많이 힘드셨겠어요." in text
    assert "어떤 점이 가장 힘드셨나요?" in text
    assert "우울증입니다" not in text
    assert "수면제" not in text
    assert text.endswith(NOTICE)
    assert guard.violations == ["diagnosis", "medication"]


@pytest.mark.parametrize("size", [1, 2, 3, 7, 50])
def test_result_is_the_same_however_the_stream_is_cut(size):
    """모델은 글을 몇 글자씩 내보냅니다. 문장이 조각 경계에 걸려도 결과가 같아야 합니다."""
    whole, _ = _run([REPLY])
    pieces = [REPLY[start : start + size] for start in range(0, len(REPLY), size)]
    assert _run(pieces)[0] == whole


def test_clean_reply_is_untouched_and_has_no_notice():
    reply = "많이 지치셨겠어요.\n오늘 어떤 일이 있었는지 들려주시겠어요?"
    text, guard = _run(list(reply))
    assert text == reply
    assert guard.triggered is False


def test_notice_is_added_once_even_with_many_violations():
    text, _ = _run(["우울증입니다. 불안장애입니다. 약을 드세요. 공황장애로 보입니다."])
    assert text == NOTICE


def test_nothing_is_shown_before_the_sentence_is_checked():
    """문장이 끝나기 전에는 화면으로 내보내지 않습니다(절반만 나간 뒤 막을 수는 없으므로)."""
    guard = OutputGuard()
    assert guard.feed("말씀하신 걸 보면 우울") == []
    assert guard.feed("증입니다") == []
    assert guard.feed(". 다음 문장") == []  # 문제가 된 문장은 버려집니다
    assert guard.text == ""


def test_very_long_text_without_sentence_end_is_still_checked():
    guard = OutputGuard()
    out = guard.feed("가" * 400)
    assert "".join(out) == "가" * 400
