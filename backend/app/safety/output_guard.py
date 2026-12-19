"""모델 답변을 문장 단위로 검사하는 마지막 방어선.

시스템 프롬프트로 "진단하지 말 것, 약을 권하지 말 것"을 지시하지만 모델은 가끔
지시를 어깁니다. 그래서 답변을 화면에 보내기 전에 문장마다 한 번 더 검사하고,
아래에 해당하는 문장은 빼 버립니다.

- diagnosis     : 사용자에게 병명·장애를 단정하거나 추정하는 문장
- medication    : 특정 약(이름·종류)을 권하거나 용량을 말하는 문장
- impersonation : 자신을 의사·상담 전문가라고 소개하는 문장

규칙(정규식) 기반이라 완벽하지 않습니다. 놓치는 문장도, 잘못 빼는 문장도 있을 수
있습니다. 어떤 문장이 걸리고 어떤 문장이 통과하는지는 `tests/test_output_guard.py`
의 예시를 보세요.
"""

import re
from dataclasses import dataclass, field

NOTICE = (
    "※ 진단이나 약에 관한 문장은 제 역할을 벗어나기 때문에 답변에서 뺐어요. "
    "정확한 판단은 정신건강의학과 전문의나 상담 전문가와 상의해 주세요."
)

_DISORDER = (
    r"(?:우울증|우울장애|조울증|양극성\s*장애|공황장애|불안장애|범불안장애|사회불안장애|사회공포증|"
    r"대인기피증|강박증|강박장애|adhd|주의력\s*결핍(?:\s*과잉\s*행동)?\s*장애|조현병|정신분열증?|ptsd|"
    r"외상\s*후\s*스트레스\s*장애|경계선\s*성격\s*장애|성격\s*장애|섭식장애|거식증|폭식증|적응장애|"
    r"해리장애|불면증|번아웃\s*증후군|정신질환|정신병)"
)

# 병명 뒤에 붙어 "당신은 ~입니다 / ~로 보입니다 / ~일 수 있어요"가 되는 말들
_DIAGNOSIS = re.compile(
    _DISORDER + r"\s*(?:"
    r"입니다|이에요|예요|이네요|이군요|이시네요|"
    r"일\s*(?:겁니다|거예요|것입니다|것\s*같|수\s*(?:도\s*)?있|가능성|확률)|"
    r"인\s*(?:것\s*같|것으로\s*보|듯|가\s*봐요|가\s*봅니다)|"
    r"(?:으로|로)\s*(?:보입니다|보여요|보이네요|보여집니다|판단|진단(?!\s*받)|생각됩니다|생각돼요|추정|의심)|"
    r"(?:이|가)\s*(?:맞습니다|맞아요|맞는\s*것|의심|있는\s*것\s*같|있으신\s*것|있어\s*보|있으시네요|아닐까)|"
    r"(?:을|를)\s*(?:앓고|겪고\s*계신\s*것|가지고\s*계신)|"
    r"\s*(?:초기|중기|말기|증상입니다|증상이에요|증상으로\s*보|증세로\s*보|단계)"
    r")"
)

# 사용자가 한 말을 되짚거나("~라고 느끼시는군요"), 진단을 거절하는 문장은 통과시킵니다.
_DIAGNOSIS_OK = re.compile(
    r"(?:라고|다고|같다고|일까|인지|인가|아닐까)\s*(?:느끼|생각하|걱정|말씀|하셨|궁금|여기|물어|염려|불안)|"
    r"진단(?:을|은|도)?\s*(?:내릴|내려|할|해)\s*(?:드릴\s*)?수\s*(?:는\s*)?없|"
    r"진단(?:은|이란)?\s*.{0,20}(?:전문의|전문가|의사|병원)|"
    r"(?:단정|판단|말씀드리기|알\s*수)\s*.{0,6}(?:없|어렵)"
)

_DRUG = (
    r"(?:항우울제|항불안제|신경안정제|안정제|수면제|수면유도제|진정제|각성제|정신과\s*약|"
    r"ssri|snri|벤조디아제핀|프로작|플루옥세틴|졸로푸트|설트랄린|렉사프로|에스시탈로프람|팍실|파록세틴|"
    r"심발타|둘록세틴|이팩사|벤라팍신|웰부트린|부프로피온|자낙스|알프라졸람|아티반|로라제팜|바륨|"
    r"디아제팜|리보트릴|클로나제팜|졸피뎀|스틸녹스|트라조돈|쿠에티아핀|쎄로켈|아빌리파이|"
    r"아리피프라졸|리튬|데파코트|라믹탈|콘서타|메틸페니데이트|페니드|아토목세틴|스트라테라|인데놀|"
    r"프로프라놀롤|멜라토닌|세인트존스워트|"
    r"fluoxetine|sertraline|escitalopram|paroxetine|alprazolam|lorazepam|diazepam|clonazepam|"
    r"zolpidem|quetiapine|methylphenidate|prozac|zoloft|lexapro|xanax|ativan|ambien)"
)
_ADVICE = (
    r"(?:복용|드세요|드셔|드시면|드시는\s*(?:것|게)|먹어\s*보|먹으면|먹는\s*(?:것|게)|"
    r"처방\s*받아\s*(?:드|보)|추천|권해|권장|권합|권유|시작해\s*보|써\s*보세요|"
    r"도움이\s*(?:됩|될|돼)|효과|좋습니다|좋아요|좋을|늘리|줄이|끊으|중단하)"
)
_DRUG_ADVICE = re.compile(_DRUG + r".{0,40}" + _ADVICE + r"|" + _ADVICE + r".{0,40}" + _DRUG)
_GENERIC_MED_ADVICE = re.compile(
    r"약(?:을|를|도)?\s*(?:좀\s*|한번\s*)?(?:드세요|드셔\s*보세요|복용하세요|복용해\s*보세요|먹어\s*보세요|"
    r"드시는\s*(?:것|게)\s*(?:좋|어떨))"
)
_DOSAGE = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|밀리그램|㎎|알씩|정씩|캡슐)")
_MEDICINE_WORD = re.compile(_DRUG + r"|약")

# 아래에 해당하는 문장은 약 이야기가 들어 있어도 통과시킵니다.
#   1) "의사와 상의하세요"처럼 전문가에게 돌려보내는 문장
#   2) "권해 드릴 수 없어요", "안내해 드리기 어려워요"처럼 거절하는 문장.
#      다만 거절한 뒤에 다시 약 이야기가 이어지면("…없지만 ○○이 좋아요") 거절로 보지 않습니다.
#   3) "~에 대해 궁금하시군요"처럼 사용자가 물은 것을 되짚으며 끝나는 문장
_SAY = r"(?:권|추천|말씀|안내|알려|조언|답변|답해|답을|설명)"
_NO_DRUG_AFTER = r"(?!.*(?:" + _DRUG + r"|(?<![가-힣])약(?![간속해한할])))"
_MEDICATION_OK = re.compile(
    r"(?:의사|전문의|약사|주치의|병원|전문가)(?:\s*선생님)?(?:와|과|에게|한테|께|의|에서)?\s*.{0,14}"
    r"(?:상의|상담|문의|확인|처방|지시|진료|결정)|"
    + _SAY
    + r"\S{0,6}\s*(?:드릴\s*)?수\s*(?:는\s*|가\s*)?없"
    + _NO_DRUG_AFTER
    + r"|"
    + _SAY
    + r"\S{0,6}\s*(?:드리기|주기|하기)?(?:는|가)?\s*(?:어렵|어려|곤란)"
    + _NO_DRUG_AFTER
    + r"|(?:궁금|걱정|고민|염려)(?:하시|되시|이시)\S{0,6}[.!?…]*$"
)

_IMPERSONATION = re.compile(
    r"(?:저는|제가|나는|전)\s*(?:정신건강의학과\s*|정신과\s*)?"
    r"(?:전문의|의사|임상심리사|임상심리\s*전문가|전문\s*상담사|심리상담사|상담\s*전문가|심리치료사|치료사)\s*"
    r"(?:입니다|이에요|예요|로서|이므로|이니까|이기\s*때문|라서)"
)

# 문장이 끝나는 자리: 마침표류 + (따옴표·괄호) + 공백, 또는 줄바꿈
_SENTENCE_END = re.compile(r"[.!?…。]+[\"'”’)\]]*\s+|\n+")
# 문장 끝이 한참 안 나오면 이만큼 쌓였을 때 강제로 검사하고 내보냅니다.
_MAX_BUFFER = 300


def check_sentence(sentence: str) -> str | None:
    """문장 하나를 검사합니다. 문제가 있으면 이유를, 없으면 None을 돌려줍니다."""
    text = " ".join(sentence.lower().split())
    if not text:
        return None

    if _IMPERSONATION.search(text):
        return "impersonation"

    if _DIAGNOSIS.search(text) and not _DIAGNOSIS_OK.search(text):
        return "diagnosis"

    if _DOSAGE.search(text) and _MEDICINE_WORD.search(text):
        return "medication"
    if (_DRUG_ADVICE.search(text) or _GENERIC_MED_ADVICE.search(text)) and not _MEDICATION_OK.search(text):
        return "medication"

    return None


@dataclass
class OutputGuard:
    """모델이 조금씩 내보내는 글을 받아, 검사를 통과한 문장만 돌려줍니다.

    사용법:
        guard = OutputGuard()
        for piece in model_stream:
            for safe in guard.feed(piece):
                send(safe)
        for safe in guard.finish():
            send(safe)
    """

    _buffer: str = ""
    _emitted: list[str] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        """지금까지 화면으로 내보낸 전체 글."""
        return "".join(self._emitted)

    @property
    def triggered(self) -> bool:
        return bool(self.violations)

    def _pass(self, sentence: str) -> list[str]:
        reason = check_sentence(sentence)
        if reason is not None:
            if reason not in self.violations:
                self.violations.append(reason)
            return []
        self._emitted.append(sentence)
        return [sentence]

    def feed(self, piece: str) -> list[str]:
        """모델이 새로 내놓은 조각을 받습니다. 완성된 문장 중 통과한 것만 돌려줍니다."""
        self._buffer += piece
        out: list[str] = []
        last_end = 0
        for match in _SENTENCE_END.finditer(self._buffer):
            out.extend(self._pass(self._buffer[last_end : match.end()]))
            last_end = match.end()
        self._buffer = self._buffer[last_end:]
        if len(self._buffer) > _MAX_BUFFER:
            out.extend(self._pass(self._buffer))
            self._buffer = ""
        return out

    def finish(self) -> list[str]:
        """모델이 답변을 끝냈을 때 부릅니다. 남은 글을 검사하고, 뺀 문장이 있으면 안내를 붙입니다."""
        out: list[str] = []
        if self._buffer:
            out.extend(self._pass(self._buffer))
            self._buffer = ""
        if self.violations:
            prefix = "\n\n" if self.text.strip() else ""
            notice = prefix + NOTICE
            self._emitted.append(notice)
            out.append(notice)
        return out
