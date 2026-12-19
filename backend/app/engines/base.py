"""엔진이 갖춰야 할 공통 모양.

대화 서비스(`chat_service.py`)는 여기 적힌 것만 알고 엔진을 씁니다. 그래서 실제
모델(GPU)과 연습용 가짜 모델을 같은 코드로 갈아 끼울 수 있습니다.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Turn:
    """대화 한 마디."""

    role: Literal["user", "assistant"]
    text: str
    # 이미지(PNG 바이트). 지금 보낸 사용자 메시지에만 붙습니다.
    image: bytes | None = None
    image_mime: str = "image/png"


@dataclass
class GenerationStats:
    """답변을 다 만든 뒤 엔진이 채워 주는 정보."""

    # "stop": 모델이 스스로 끝냄 / "length": 최대 길이에 걸려 잘림
    finish_reason: str | None = None


class EngineError(RuntimeError):
    """사용자 화면에 그대로 보여 줘도 되는 설명을 담은 오류.

    대화 내용을 담지 않습니다(설치 문제, 파일 없음 같은 원인만 적습니다).
    """


class ChatEngine(Protocol):
    name: str
    # 모델이 한 번에 볼 수 있는 토큰 수
    context_size: int

    def load(self) -> None:
        """모델을 메모리(GPU)에 올립니다. 서버가 켜질 때 한 번만 부릅니다."""

    def close(self) -> None:
        """모델을 내립니다."""

    def describe(self) -> dict:
        """화면과 /api/health 에 보여 줄 모델·장치 정보."""

    def count_tokens(self, text: str) -> int:
        """글이 토큰 몇 개인지 셉니다(지난 대화를 얼마나 넣을지 정할 때 씁니다)."""

    def image_token_cost(self) -> int:
        """이미지 한 장이 차지하는 토큰 수(넉넉하게 잡은 값)."""

    def stream_reply(
        self,
        system_prompt: str,
        turns: list[Turn],
        *,
        max_tokens: int,
        stats: GenerationStats | None = None,
    ) -> Iterator[str]:
        """답변을 조각조각 내놓습니다."""

    def screen_image(self, image: bytes, mime: str) -> dict | None:
        """이미지를 미리 살펴봅니다.

        돌려주는 값: {"text_in_image": 이미지 속 글자, "risk": "none" 또는
        "self_harm_or_suicide"}. 살펴보지 못했으면 None.
        """
