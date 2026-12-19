"""위기 때 안내하는 한국의 상담 전화 목록.

번호가 바뀌면 사람의 안전과 직결되므로, 아래 번호는 모두 공식 누리집에서
직접 확인한 뒤 넣었습니다. 주기적으로 `source_url` 을 열어 다시 확인하고
`VERIFIED_ON` 날짜를 고쳐 주세요.
"""

from dataclasses import asdict, dataclass

# 아래 번호들을 공식 출처에서 마지막으로 확인한 날짜
VERIFIED_ON = "2026-12-19"


@dataclass(frozen=True)
class Hotline:
    id: str
    name: str
    phone: str  # 화면에 보여 줄 번호
    tel: str  # 전화 걸기 링크(tel:)에 쓸 번호
    hours: str
    description: str
    source_name: str
    source_url: str

    def to_dict(self) -> dict:
        return asdict(self)


HOTLINES: tuple[Hotline, ...] = (
    Hotline(
        id="suicide-109",
        name="자살예방상담전화",
        phone="109",
        tel="109",
        hours="24시간",
        description="죽고 싶은 생각이 들거나 마음이 너무 힘들 때 전문 상담원과 통화할 수 있어요. 비밀이 보장됩니다.",
        source_name="대한민국 정책브리핑(보건복지부)",
        source_url="https://www.korea.kr/news/policyNewsView.do?newsId=148954797",
    ),
    Hotline(
        id="mental-1577-0199",
        name="정신건강위기상담전화",
        phone="1577-0199",
        tel="15770199",
        hours="야간·공휴일에도 연결",
        description="가까운 정신건강복지센터의 전문요원에게 연결되어 상담과 기관 안내를 받을 수 있어요.",
        source_name="보건복지부",
        source_url="https://www.mohw.go.kr/menu.es?mid=a10706040100",
    ),
    Hotline(
        id="youth-1388",
        name="청소년상담전화",
        phone="1388",
        tel="1388",
        hours="365일 24시간 · 무료",
        description="9~24세 청소년과 보호자를 위한 상담이에요. 휴대전화는 지역번호+1388, 문자(1388)와 카카오톡 ‘청소년상담1388’로도 상담할 수 있어요.",
        source_name="성평등가족부",
        source_url="https://www.mogef.go.kr/cc/ccy/cc_ccy_f001.do",
    ),
    Hotline(
        id="lifeline-1588-9191",
        name="한국생명의전화",
        phone="1588-9191",
        tel="15889191",
        hours="상담 무료(통신비는 발생할 수 있음)",
        description="전국 공통 상담 전화예요. 109 연결이 늦어질 때 함께 이용할 수 있어요.",
        source_name="한국생명의전화",
        source_url="https://www.lifeline.or.kr/",
    ),
    Hotline(
        id="emergency-119",
        name="생명이 위급할 때",
        phone="119 · 112",
        tel="119",
        hours="24시간",
        description="지금 다쳤거나 당장 위험한 상황이라면 기다리지 말고 119(구급)나 112(경찰)에 신고하세요.",
        source_name="긴급 신고 전화",
        source_url="https://www.119.go.kr/",
    ),
)

# 위기 안내 카드 맨 위에 쓰는 문구
CRISIS_HEADLINE = "지금 많이 힘드신 것 같아요. 혼자 견디지 않아도 괜찮아요."
CRISIS_BODY = (
    "아래 전화는 전문 상담원이 받는 곳이에요. 지금 바로 이야기를 나눌 수 있습니다. "
    "당장 위험하다면 119나 112에 연락해 주세요."
)

# 화면에 항상 보여 주는 안내 문구
DISCLAIMER = (
    "마음톡은 AI가 답하는 대화 도구이며, 전문 상담이나 진료를 대신하지 않습니다. "
    "위급할 때는 자살예방상담전화 109(24시간)나 119로 연락하세요."
)


# 화면 아래쪽에 보여 주는 개인정보 안내
PRIVACY_NOTE = (
    "대화와 이미지는 이 컴퓨터 안에서만 처리됩니다. 외부 서버로 보내지 않고, "
    "서버에 저장하거나 로그에 남기지 않습니다. 화면을 새로 고치거나 '새 대화'를 누르면 대화가 지워집니다."
)


def hotlines_as_dicts() -> list[dict]:
    return [h.to_dict() for h in HOTLINES]


def public_resources() -> dict:
    """화면에 보여 줄 안내 자료 전체.

    `/api/resources` 가 이 값을 내보내고, `scripts/export_resources.py` 가 같은 값을
    프론트엔드(frontend/src/data/resources.json)에 적어 둡니다. 그래서 백엔드가 꺼져 있어도
    화면에는 안내 문구와 상담 전화가 보입니다.
    """
    return {
        "disclaimer": DISCLAIMER,
        "privacy": PRIVACY_NOTE,
        "crisis": {"headline": CRISIS_HEADLINE, "body": CRISIS_BODY},
        "hotlines": hotlines_as_dicts(),
        "verified_on": VERIFIED_ON,
    }


def hotline_summary_for_prompt() -> str:
    """시스템 프롬프트에 넣을 한 줄 요약. 화면 안내와 같은 번호를 쓰게 하기 위함."""
    return (
        "자살예방상담전화 109(24시간), 정신건강위기상담전화 1577-0199, "
        "청소년상담전화 1388, 한국생명의전화 1588-9191, 생명이 위급하면 119 또는 112"
    )
