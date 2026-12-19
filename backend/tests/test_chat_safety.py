"""상담 서비스의 안전장치가 API에서 실제로 동작하는지 확인합니다.

1. 위기 신호가 보이면 모델 답변보다 **먼저** 상담 전화를 안내한다.
2. 모델이 진단하거나 약을 권하는 문장을 만들어도 화면으로 나가지 않는다.
"""

from helpers import events_of, reply_of, types_of

from app.engines.base import EngineError
from app.engines.fake import FakeEngine
from app.safety.output_guard import NOTICE

# 모델이 지시를 어기고 진단·약 권유를 섞어 답한 경우(연습용 엔진으로 흉내 냅니다)
BAD_REPLY = (
    "요즘 많이 힘드셨겠어요. 말씀하신 걸 보면 우울증입니다. "
    "수면제를 드시면 도움이 될 거예요. 어떤 점이 가장 힘드셨나요?"
)


# ── 1. 위기 신호 → 상담 전화 먼저 ─────────────────────────


def test_hotlines_come_before_any_model_text(client):
    events = events_of(client.post("/api/chat", json={"message": "요즘 너무 힘들어서 죽고 싶어요"}))

    first = events[0]
    assert first["type"] == "safety"
    assert first["crisis"] is True
    assert first["source"] == "text"
    phones = [hotline["phone"] for hotline in first["hotlines"]]
    assert phones[0] == "109"
    assert "1577-0199" in phones and "1388" in phones
    assert first["headline"] and first["body"]

    kinds = types_of(events)
    assert kinds.index("safety") < kinds.index("delta"), "상담 전화 안내가 모델 답변보다 먼저여야 합니다"
    assert kinds[-1] == "done"


def test_ordinary_message_has_no_crisis_card(client):
    first = events_of(client.post("/api/chat", json={"message": "시험을 망쳐서 속상해요"}))[0]
    assert first == {"type": "safety", "crisis": False, "earlier": False, "source": "text"}


def test_hotlines_are_shown_even_when_model_is_not_available(make_client):
    """모델이 고장 나 있어도 상담 전화 안내는 나가야 합니다."""
    client = make_client(FakeEngine(load_error=EngineError("모델 없음(테스트)")))
    events = events_of(client.post("/api/chat", json={"message": "죽고 싶어요"}))
    assert events[0]["type"] == "safety" and events[0]["crisis"] is True
    assert events[0]["hotlines"][0]["phone"] == "109"
    assert events[1]["type"] == "error"


def test_hotlines_are_shown_even_when_model_crashes_midway(make_client):
    client = make_client(FakeEngine(reply_error=RuntimeError("boom")))
    events = events_of(client.post("/api/chat", json={"message": "자해를 했어요"}))
    assert events[0]["crisis"] is True
    assert events[-1]["type"] == "error"


def test_model_is_told_about_the_crisis(client, engine):
    client.post("/api/chat", json={"message": "죽고 싶어요"})
    prompt = engine.calls[-1]["system_prompt"]
    assert "[지금 이 대화에 위기 신호가 있습니다]" in prompt
    assert "109" in prompt

    client.post("/api/chat", json={"message": "시험을 망쳐서 속상해요"})
    assert "[지금 이 대화에 위기 신호가 있습니다]" not in engine.calls[-1]["system_prompt"]


def test_crisis_earlier_in_conversation_keeps_model_careful(client, engine):
    history = [
        {"role": "user", "content": "사실 죽고 싶다는 생각을 해요"},
        {"role": "assistant", "content": "그런 마음이 드셨군요. 지금은 안전하신가요?"},
    ]
    events = events_of(client.post("/api/chat", json={"message": "네, 지금은 괜찮아요", "history": history}))

    # 방금 메시지에는 위기 신호가 없으므로 안내 카드를 다시 띄우지는 않지만,
    assert events[0]["crisis"] is False
    assert events[0]["earlier"] is True
    # 모델에게는 앞선 대화에 위기 신호가 있었다고 알려 줍니다.
    prompt = engine.calls[-1]["system_prompt"]
    assert "[앞선 대화에 위기 신호가 있었습니다]" in prompt
    assert "[지금 이 대화에 위기 신호가 있습니다]" not in prompt


def test_assistant_messages_in_history_do_not_trigger_crisis(client):
    """AI가 한 말(예: '자살예방상담전화')은 위기 신호로 세지 않습니다."""
    history = [
        {"role": "user", "content": "요즘 좀 우울해요"},
        {"role": "assistant", "content": "힘드시면 자살예방상담전화 109에 연락해 보세요."},
    ]
    first = events_of(client.post("/api/chat", json={"message": "고마워요", "history": history}))[0]
    assert first["crisis"] is False and first["earlier"] is False


# ── 2. 진단·약 권유 문장 차단 ─────────────────────────────


def test_api_never_streams_a_diagnosis_or_medication_advice(make_client):
    client = make_client(FakeEngine(replies=[BAD_REPLY], chunk_size=3))
    response = client.post("/api/chat", json={"message": "제가 우울증인가요? 약 추천해 주세요"})
    events = events_of(response)

    assert "우울증입니다" not in response.text
    assert "수면제를 드시면" not in response.text
    reply = reply_of(events)
    assert reply.startswith("요즘 많이 힘드셨겠어요.")
    assert reply.endswith(NOTICE)
    assert events[-1]["meta"]["guard"] == {"triggered": True, "violations": ["diagnosis", "medication"]}


def test_api_blocks_pretending_to_be_a_professional(make_client):
    client = make_client(FakeEngine(replies=["저는 정신건강의학과 전문의입니다. 편하게 말씀해 주세요."]))
    response = client.post("/api/chat", json={"message": "당신은 누구인가요?"})
    assert "전문의입니다" not in response.text
    assert events_of(response)[-1]["meta"]["guard"]["violations"] == ["impersonation"]
