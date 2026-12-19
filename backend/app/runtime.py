"""서버가 켜져 있는 동안 모델(엔진)과 그 상태를 들고 있는 곳.

모델은 서버가 시작될 때 한 번만 불러와 여기 보관합니다. 요청이 올 때마다 다시
불러오지 않습니다.
"""

import logging
import threading
import time
from typing import Literal

from .engines.base import ChatEngine, EngineError

logger = logging.getLogger("maeum")


class ModelRuntime:
    def __init__(self, engine: ChatEngine) -> None:
        self.engine = engine
        # loading: 불러오는 중 / ready: 준비됨 / error: 불러오지 못함
        self.status: Literal["loading", "ready", "error"] = "loading"
        self.error: str | None = None
        # GPU는 하나라서 답변은 한 번에 하나만 만듭니다. 이 잠금이 순서를 지킵니다.
        self.lock = threading.Lock()

    def load(self) -> None:
        started = time.perf_counter()
        try:
            self.engine.load()
        except EngineError as exc:
            self.error = str(exc)
            self.status = "error"
            logger.error("모델을 불러오지 못했습니다: %s", exc)
        except Exception as exc:
            self.error = f"모델을 불러오는 중 예상하지 못한 오류가 났습니다({type(exc).__name__})."
            self.status = "error"
            logger.exception("모델을 불러오지 못했습니다")
        else:
            self.status = "ready"
            info = self.engine.describe()
            logger.info(
                "모델 준비 완료: %s / %s (%.1f초)",
                info.get("model"),
                info.get("device_label"),
                time.perf_counter() - started,
            )

    def load_in_background(self, delay: float = 1.0) -> None:
        """서버를 먼저 띄우고 모델은 뒤에서 불러옵니다(그동안 /api/health 는 "loading").

        delay: 모델을 불러오는 동안 라이브러리가 터미널 출력을 잠시 막기 때문에,
               서버의 시작 안내가 먼저 찍히도록 조금 기다렸다가 시작합니다.
        """

        def run() -> None:
            time.sleep(delay)
            logger.info("모델을 불러오는 중입니다. 처음에는 20초쯤 걸릴 수 있어요...")
            self.load()

        threading.Thread(target=run, name="model-loader", daemon=True).start()

    def close(self) -> None:
        if self.status != "ready":
            return
        self.status = "loading"
        try:
            self.engine.close()
        except Exception:
            logger.warning("모델을 내리는 중 문제가 있었지만 종료를 계속합니다.")
