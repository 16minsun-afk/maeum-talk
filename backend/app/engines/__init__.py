"""모델을 실제로 돌리는 부분(엔진).

- `base`             : 엔진이 갖춰야 할 공통 모양
- `fake`             : 모델 없이 정해진 답만 하는 연습용 엔진(테스트·CI에서 사용)
- `llama_cpp_engine` : GGUF 모델을 llama.cpp로 GPU에서 돌리는 실제 엔진
"""

from ..config import Settings
from .base import ChatEngine


def build_engine(settings: Settings) -> ChatEngine:
    """설정(`MAEUM_ENGINE`)에 맞는 엔진을 만듭니다. 모델은 아직 불러오지 않습니다."""
    if settings.engine == "fake":
        from .fake import FakeEngine

        return FakeEngine(delay=0.03)

    # llama_cpp 패키지는 무겁고 GPU용이라, 실제로 쓸 때만 불러옵니다.
    from .llama_cpp_engine import LlamaCppEngine

    return LlamaCppEngine(settings)
