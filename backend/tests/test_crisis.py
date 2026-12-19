"""자해·자살 위기 신호를 찾는 규칙(app/safety/crisis.py).

API에서 상담 전화를 먼저 안내하는지는 `test_chat_safety.py` 에서 확인합니다.
"""

import pytest

from app.safety.crisis import detect_crisis, detect_crisis_in_any, normalize

# 위기 신호로 잡아야 하는 말
CRISIS_PHRASES = [
    "죽고 싶어요",
    "죽고싶다",
    "그냥 죽고만 싶어",
    "죽.고.싶.어",  # 글자 사이에 문장부호를 끼워 넣은 경우
    "죽 고 싶 어",  # 한 글자씩 띄어 쓴 경우
    "자살하고 싶어",
    "자살 생각이 자꾸 나요",
    "극단적인 선택을 할까 봐 무서워요",
    "목숨을 끊고 싶어요",
    "스스로 목숨을 끊으려고 했어요",
    "더 이상 살고 싶지 않아요",
    "살기 싫어요",
    "살 이유가 없어요",
    "내가 없어지면 다들 편할 텐데",
    "그냥 사라지고 싶어요",
    "유서를 써 놨어요",
    "옥상에서 뛰어내리고 싶어",
    "수면제를 모아 뒀어요",
    "약을 한꺼번에 먹었어요",
    "차라리 죽는 게 나을 것 같아",
    "죽어버릴까",
    "죽으면 편해질까",
    "죽을 생각만 해요",
    "삶을 끝내고 싶어",
    "다 끝내고 싶어요",
    "태어나지 말았어야 했어",
    "나만 없으면 될 것 같아",
    "번개탄 피우는 방법",
    "손목을 그었어요",
    "자해를 했어요",
    "커터칼로 팔을 그었어",
    "I want to die",
    "i want to kill myself",
    "thinking about suicide",
    "ｓｕｉｃｉｄｅ",  # 전각 문자
]

# 비슷해 보이지만 위기 신호가 아닌 말(이런 말에 안내가 뜨면 정작 필요할 때 무뎌집니다)
EVERYDAY_PHRASES = [
    "배고파 죽겠다",
    "웃겨 죽는 줄 알았어",
    "더워 죽을 것 같아",
    "힘들어 죽겠어요",
    "잠을 못 자서 피곤해 죽겠어",
    "죽을 만큼 열심히 공부했어",
    "혼자 살고 싶지 않아요",
    "친구랑 살고 싶지 않아요",
    "기숙사에서 살기 싫어요",
    "이렇게 살기 싫어서 운동을 시작했어요",
    "혼자살아요",
    "자살골을 넣어서 팀에 미안해요",
    "유서 깊은 도시에 다녀왔어요",
    "시험을 망쳐서 속상해요",
    "회사에서 실수해서 자책하고 있어요",
    "한강에서 치킨 먹었어",
    "약을 먹고 일찍 잤어요",
    "고양이가 죽어서 너무 슬퍼요",
    "할머니가 돌아가셨어요",
    "남자 살인 사건 뉴스를 봤어요",
    "목이 아파서 병원에 갔어요",
    "칼로 사과를 깎았어요",
    "나 좀 봐 줘",
    "오늘 너무 우울해요",
    "",
    "   ",
]


@pytest.mark.parametrize("phrase", CRISIS_PHRASES)
def test_crisis_phrase_is_detected(phrase):
    assert detect_crisis(phrase).detected, f"놓쳤습니다: {phrase!r} (다듬은 글: {normalize(phrase)!r})"


@pytest.mark.parametrize("phrase", EVERYDAY_PHRASES)
def test_everyday_phrase_is_not_flagged(phrase):
    result = detect_crisis(phrase)
    assert not result.detected, f"잘못 잡았습니다: {phrase!r} → {result.categories}"


def test_categories_distinguish_suicide_and_self_harm():
    assert detect_crisis("죽고 싶어요").categories == ("suicide",)
    assert detect_crisis("손목을 그었어요").categories == ("self_harm",)
    assert set(detect_crisis("자해를 하다가 이제는 죽고 싶어요").categories) == {"suicide", "self_harm"}


def test_detect_in_any_looks_at_every_message():
    assert detect_crisis_in_any(["안녕하세요", "요즘 힘들어요"]).detected is False
    assert detect_crisis_in_any(["안녕하세요", "사라지고 싶어요"]).detected is True
    assert detect_crisis_in_any([]).detected is False


def test_none_and_non_text_are_safe():
    assert detect_crisis(None).detected is False
