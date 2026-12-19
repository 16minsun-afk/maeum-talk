"""모델이 답변에 쓸 수 있는 글자를 정하는 규칙.

언어 모델은 글을 '토큰'(글자 조각) 단위로 하나씩 골라 가며 씁니다. 실제 모델로 시험해 보니
두 가지 문제가 있었습니다.

1. 화면에 보이지 않는 특수 토큰(예: `<audio|>`)을 문장 중간에 고른 뒤, 이어지는 글자가
   엉키는 일이 있었습니다(예: "연락을nbsp;취하는", "조금 더 \\n말씀해").
2. 한국어 문장 중간에 한자를 섞는 일이 있었습니다(예: "사람과離別하고").

그래서 답변을 쓸 때는 아래 글자로만 이루어진 토큰만 고를 수 있게 막아 둡니다.
(이 규칙을 엔진에 적용하는 코드는 `llama_cpp_engine.py` 에 있습니다.)

- 한글 음절(가~힣)
- 영문자와 숫자 (AI, ADHD, 109 같은 표기에 필요)
- 띄어쓰기, 줄바꿈, 자주 쓰는 문장부호

마크다운 기호(`*`, `#`, `_` 등)와 이모지도 여기에 없으므로 함께 막힙니다.
"""

# 답변에 쓸 수 있는 문장부호
ALLOWED_PUNCTUATION = frozenset(" \n.,!?'\"()-:;~%/&+=·…“”‘’–—")


def is_allowed_char(ch: str) -> bool:
    """답변에 써도 되는 글자인지."""
    return "가" <= ch <= "힣" or (ch.isascii() and ch.isalnum()) or ch in ALLOWED_PUNCTUATION


def is_allowed_piece(text: str) -> bool:
    """토큰 하나(글자 조각)가 허용된 글자로만 이루어졌는지."""
    return all(is_allowed_char(ch) for ch in text)
