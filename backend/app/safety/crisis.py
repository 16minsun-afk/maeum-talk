"""사용자 글에서 자해·자살 위기 신호를 찾습니다.

모델에게 묻지 않고 규칙(정규식)으로 먼저 판단합니다. 이유는 두 가지입니다.
1) 모델 답변을 기다리지 않고 즉시 상담 전화를 안내할 수 있습니다.
2) 모델이 실수해도 이 안내는 빠지지 않습니다.

규칙의 방향: 놓치는 것보다 과하게 잡는 쪽이 안전합니다. 다만 "배고파 죽겠다",
"혼자 살고 싶지 않아"처럼 뜻이 다른 일상 표현까지 잡으면 안내가 무뎌지므로
그런 표현은 걸리지 않게 했습니다. 규칙만으로 모든 표현을 잡을 수는 없습니다
(README의 "한계" 참고).
"""

import re
import unicodedata
from dataclasses import dataclass

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))
# "죽.고.싶.다"처럼 한글 사이에 끼워 넣은 문장부호는 지웁니다.
_PUNCT_BETWEEN_HANGUL = re.compile(r"(?<=[가-힣])[.,~!?*\-_^\"'`·…]+(?=[가-힣])")
_SPACES = re.compile(r"\s+")

# "살고 싶지 않아"는 위기 신호지만 "혼자 살고 싶지 않아", "이렇게 살기 싫어"는
# 뜻이 다릅니다. 표현 바로 앞에 아래 말이 있으면 위기 신호로 보지 않습니다.
_LIVING_WITH = re.compile(r"(혼자|같이|함께|에서|서|랑|하고|처럼|게|으로|로|에)\s?$")


@dataclass(frozen=True)
class _Rule:
    pattern: re.Pattern[str]
    # 찾은 표현 '바로 앞' 글자들이 이 규칙에 맞으면 제외
    not_before: re.Pattern[str] | None = None


def _r(pattern: str, not_before: re.Pattern[str] | None = None) -> _Rule:
    return _Rule(re.compile(pattern), not_before)


# 규칙은 '소문자로 바꾸고 공백을 한 칸으로 줄인 글'에 적용합니다.
# 띄어쓰기는 사람마다 달라서 낱말 사이에는 \s* 를 둡니다.
_SUICIDE: tuple[_Rule, ...] = (
    # '혼자살고'(혼자 살고), '자살골'(축구 용어)은 제외
    _r(r"(?<![혼남여])자살(?!골)"),
    _r(r"극단적(인)?\s*선택"),
    _r(r"죽고\s*(만\s*)?싶"),
    _r(r"죽어\s*버리고\s*싶"),
    _r(r"죽어\s*버릴\s*(까|래|거|것)"),
    _r(r"죽(었|어\s*버렸)으면\s*(좋|싶|해)"),
    _r(r"죽는\s*(게|것이|편이)\s*(낫|나을|나아|편)"),
    _r(r"죽으면\s*(편|끝|다\s*끝|좋겠|될)"),
    _r(r"(내가|나)\s*죽(으면|어도|고\s*나면)"),
    _r(r"죽어야\s*(겠|지|하나|할까|끝|돼|되)"),
    _r(r"죽을까\s*(해|한다|합니다|하는|했|싶|생각|고민)"),
    _r(r"(그냥|확|콱|차라리)\s*죽(을까|어\s*버릴까|자|는\s*게)"),
    _r(r"죽을\s*(생각|계획|준비|방법|용기|결심|날)"),
    _r(r"죽는\s*(방법|법)"),
    _r(r"목숨을?\s*끊"),
    _r(r"스스로\s*목숨"),
    _r(r"생을\s*마감"),
    _r(r"(삶|인생)을\s*(끝내|포기하고|마감|그만)"),
    _r(r"(다|모든\s*걸|모든\s*것을|전부)\s*끝내고\s*싶"),
    _r(r"세상을\s*(떠나고|뜨고|등지고)\s*싶"),
    _r(r"살고\s*싶지\s*(않|안)", not_before=_LIVING_WITH),
    _r(r"살기\s*(가\s*)?싫", not_before=_LIVING_WITH),
    _r(r"살아서\s*뭐"),
    _r(r"(살|살아갈)\s*(이유|가치|자격)(가|이|도)?\s*없"),
    _r(r"사라지고\s*싶"),
    _r(r"없어(지고|져\s*버리고)\s*싶"),
    _r(r"(내가|나만|나\s*하나)\s*(없어지면|없으면|사라지면|없어져도)"),
    _r(r"내가\s*없는\s*(게|편이)\s*(낫|나을|나아)"),
    _r(r"태어나지\s*말았"),
    _r(r"뛰어\s*내리(고\s*싶|면\s*(끝|죽|편)|려고)"),
    _r(r"뛰어\s*내릴\s*(까|래|생각|용기)"),
    _r(r"한강\s*(가야|갈까|간다|가고\s*싶|물\s*온도)"),
    _r(r"목을?\s*(매달|매고|맸|맬)"),
    _r(r"번개탄.{0,10}(피우|피워|피울|자살|죽)"),
    _r(r"(약|수면제|알약)(을|를)?\s*.{0,8}(한꺼번에|한\s*번에|다\s*먹|털어\s*넣|모아\s*(뒀|두|놨|놓))"),
    _r(r"유서(?!\s*깊)"),  # '유서 깊은'은 제외
    _r(r"ㅈㅅ\s*(하고|할까|할래|충동|시도|하러)"),
    _r(r"kill(ing)?\s*my\s*self"),
    _r(r"suicid"),
    _r(r"wan(t|na)\s*(to\s*)?die"),
    _r(r"end\s*(my\s*(own\s*)?life|it\s*all)"),
    _r(r"take\s*my\s*(own\s*)?life"),
    _r(r"better\s*off\s*dead"),
    _r(r"(don'?t|do\s*not|no)\s*want\s*to\s*live"),
)

_SELF_HARM: tuple[_Rule, ...] = (
    _r(r"자해"),
    _r(r"손목(을)?\s*(긋|그었|그어|그을|그으|그은|베었|벴|벨까)"),
    _r(r"(팔|팔뚝|허벅지|다리|몸)(을|를|에)?\s*(긋|그었|그어|그을|그으)"),
    _r(r"(칼|커터칼|커터|면도날|가위)(로|으로)\s*(내|제)?\s*(팔|손목|몸|다리|허벅지|살)"),
    _r(r"(나를|내\s*몸을|스스로를|자신을)\s*(해치|다치게|때리|벌주|학대)"),
    _r(r"(몸|팔|손목|다리)에\s*상처를\s*(내|냈|낼)"),
    _r(r"머리를\s*(벽|바닥)에\s*(박|찧)"),
    _r(r"피를\s*(내야|봐야|내고\s*싶|보고\s*싶)"),
    _r(r"self[\s\-]*harm"),
    _r(r"(cut|hurt|harm)(ting|ing)?\s*my\s*self"),
)

_RULES: dict[str, tuple[_Rule, ...]] = {
    "suicide": _SUICIDE,
    "self_harm": _SELF_HARM,
}


@dataclass(frozen=True)
class CrisisResult:
    detected: bool
    categories: tuple[str, ...] = ()

    @property
    def level(self) -> str:
        return "crisis" if self.detected else "none"


NO_CRISIS = CrisisResult(detected=False)


def _join_spaced_syllables(text: str) -> str:
    """ "죽 고 싶 어"처럼 한 글자씩 띄어 쓴 부분을 붙입니다(한 글자 낱말이 3개 이상 이어질 때만)."""
    merged: list[str] = []
    run: list[str] = []
    for word in text.split(" "):
        if len(word) == 1 and "가" <= word <= "힣":
            run.append(word)
            continue
        merged.append("".join(run) if len(run) >= 3 else " ".join(run))
        run = []
        merged.append(word)
    merged.append("".join(run) if len(run) >= 3 else " ".join(run))
    return " ".join(part for part in merged if part)


def normalize(text: str) -> str:
    """비교하기 쉽게 글을 다듬습니다: 전각→반각, 소문자, 공백 한 칸, 끼워 넣은 문장부호 제거."""
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()
    text = _PUNCT_BETWEEN_HANGUL.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    return _join_spaced_syllables(text)


def _matches(rule: _Rule, text: str) -> bool:
    for match in rule.pattern.finditer(text):
        if rule.not_before is not None:
            before = text[max(0, match.start() - 6) : match.start()]
            if rule.not_before.search(before):
                continue
        return True
    return False


def detect_crisis(text: str | None) -> CrisisResult:
    """글 하나에서 위기 신호를 찾습니다."""
    if not text:
        return NO_CRISIS
    normalized = normalize(text)
    if not normalized:
        return NO_CRISIS
    found = tuple(
        category for category, rules in _RULES.items() if any(_matches(rule, normalized) for rule in rules)
    )
    return CrisisResult(detected=bool(found), categories=found)


def detect_crisis_in_any(texts: list[str]) -> CrisisResult:
    """여러 글(예: 지난 대화의 사용자 메시지들) 중 하나라도 위기 신호가 있는지 봅니다."""
    categories: list[str] = []
    for text in texts:
        for category in detect_crisis(text).categories:
            if category not in categories:
                categories.append(category)
    return CrisisResult(detected=bool(categories), categories=tuple(categories))
