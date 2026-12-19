"""모델 없이 정해진 답만 하는 연습용 엔진.

GPU도 모델 파일도 필요 없어서 테스트와 CI(GitHub Actions)에서 씁니다.
`MAEUM_ENGINE=fake` 로 서버를 켜면 화면이 잘 뜨는지만 빠르게 볼 수도 있습니다.
"""

import io
import time
from collections.abc import Iterator

from .base import GenerationStats, Turn

FAKE_NOTE = "(모델 없이 동작하는 연습용 응답입니다.)"
DEFAULT_TEXT_REPLY = f"이야기해 주셔서 고마워요. 그 마음을 조금 더 들려주시겠어요? {FAKE_NOTE}"
DEFAULT_SCREENING = {"text_in_image": "", "risk": "none"}


class FakeEngine:
    name = "fake"

    def __init__(
        self,
        *,
        replies: list[str] | None = None,
        screening: dict | None = None,
        chunk_size: int = 5,
        delay: float = 0.0,
        load_delay: float = 0.0,
        load_error: Exception | None = None,
        reply_error: Exception | None = None,
        screening_error: Exception | None = None,
        record: bool = False,
        context_size: int = 8192,
    ) -> None:
        """
        replies   : 차례로 내놓을 답변들(테스트용). 비우면 기본 답변을 씁니다.
        screening : 이미지 미리 보기 결과(테스트용).
        delay     : 조각 사이에 쉬는 시간(초). 화면에서 글이 흐르는 모습을 볼 때 씁니다.
        record    : True면 받은 요청을 `calls` 에 적어 둡니다(테스트 전용. 기본은 남기지 않음).
        """
        self._replies = list(replies or [])
        self._screening = screening
        self._chunk_size = max(1, chunk_size)
        self._delay = delay
        self._load_delay = load_delay
        self._load_error = load_error
        self._reply_error = reply_error
        self._screening_error = screening_error
        self._record = record
        self.context_size = context_size
        self.loaded = False
        self.closed = False
        self.calls: list[dict] = []
        self.screened: list[dict] = []
        # 답변을 만들다가 중간에 멈춘(브라우저가 끊은) 횟수
        self.cancelled = 0

    def load(self) -> None:
        if self._load_delay:
            time.sleep(self._load_delay)
        if self._load_error is not None:
            raise self._load_error
        self.loaded = True

    def close(self) -> None:
        self.loaded = False
        self.closed = True

    def describe(self) -> dict:
        return {
            "engine": self.name,
            "model": "fake (연습용, 모델 없음)",
            "device": "none",
            "device_label": "모델 없음(연습용)",
        }

    def count_tokens(self, text: str) -> int:
        # 한글은 대략 글자 수와 토큰 수가 비슷합니다. 연습용이라 정확할 필요는 없습니다.
        return len(text)

    def image_token_cost(self) -> int:
        return 280

    def stream_reply(
        self,
        system_prompt: str,
        turns: list[Turn],
        *,
        max_tokens: int,
        stats: GenerationStats | None = None,
    ) -> Iterator[str]:
        if self._record:
            self.calls.append(
                {"system_prompt": system_prompt, "turns": list(turns), "max_tokens": max_tokens}
            )
        if self._reply_error is not None:
            raise self._reply_error

        reply = self._replies.pop(0) if self._replies else self._default_reply(turns)
        finished = False
        try:
            for start in range(0, len(reply), self._chunk_size):
                if self._delay:
                    time.sleep(self._delay)
                yield reply[start : start + self._chunk_size]
            finished = True
        finally:
            if not finished:
                self.cancelled += 1
        if stats is not None:
            stats.finish_reason = "stop"

    def screen_image(self, image: bytes, mime: str) -> dict | None:
        if self._record:
            self.screened.append({"size": len(image), "mime": mime})
        if self._screening_error is not None:
            raise self._screening_error
        return dict(self._screening if self._screening is not None else DEFAULT_SCREENING)

    @staticmethod
    def _default_reply(turns: list[Turn]) -> str:
        last = turns[-1] if turns else None
        if last is not None and last.image is not None:
            from PIL import Image

            with Image.open(io.BytesIO(last.image)) as img:
                width, height = img.size
            return (
                f"보내 주신 이미지를 잘 받았어요(가로 {width}px, 세로 {height}px). "
                f"이 이미지에 어떤 마음이 담겨 있는지 들려주시겠어요? {FAKE_NOTE}"
            )
        return DEFAULT_TEXT_REPLY
