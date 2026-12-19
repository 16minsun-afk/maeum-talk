"""요청으로 받는 자료의 모양과 입력 검사."""

from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter

from .config import Settings


class HistoryMessage(BaseModel):
    """지난 대화 한 마디. 브라우저가 기억하고 있다가 매 요청에 함께 보냅니다."""

    # "system" 은 받지 않습니다. 사용자가 상담 원칙(시스템 프롬프트)을 바꿔치기하지 못하게 하기 위해서입니다.
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[HistoryMessage] = Field(default_factory=list)


HISTORY_ADAPTER = TypeAdapter(list[HistoryMessage])


class InputError(ValueError):
    """입력이 조건에 맞지 않을 때. `message` 는 사용자에게 그대로 보여 줍니다(입력 내용은 담지 않습니다)."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def check_chat_input(
    settings: Settings,
    message: str,
    history: list[HistoryMessage],
    *,
    allow_empty_message: bool = False,
) -> str:
    """입력을 검사하고, 앞뒤 공백을 뗀 메시지를 돌려줍니다."""
    message = message.strip()
    if not message and not allow_empty_message:
        raise InputError("메시지를 입력해 주세요.")
    if len(message) > settings.max_message_chars:
        raise InputError(f"메시지가 너무 길어요. {settings.max_message_chars}자 이하로 나눠서 보내 주세요.")
    if len(history) > settings.max_history_messages:
        raise InputError("대화가 너무 길어졌어요. '새 대화'를 눌러 다시 시작해 주세요.")
    # 지난 대화의 한 마디는 조금 더 넉넉하게 받습니다(AI 답변이 사용자 글보다 길 수 있어서).
    per_item_limit = max(settings.max_message_chars, 8000)
    if any(len(item.content) > per_item_limit for item in history):
        raise InputError("지난 대화 가운데 너무 긴 글이 있어요. '새 대화'를 눌러 다시 시작해 주세요.")
    return message
