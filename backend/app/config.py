"""설정값 모음.

값을 바꾸고 싶으면 `backend/.env` 파일을 만들어 `MAEUM_` 로 시작하는 이름으로 적습니다.
예) `MAEUM_N_CTX=4096`  (자세한 예시는 `backend/.env.example`)
"""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MAEUM_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    site_name: str = "마음톡"

    # ── 모델 ────────────────────────────────────────────────
    # "llama_cpp": 실제 모델을 GPU에서 실행 / "fake": 모델 없이 정해진 답만 하는 테스트용
    engine: Literal["llama_cpp", "fake"] = "llama_cpp"
    models_dir: Path = REPO_DIR / "models"
    gguf_repo: str = "google/gemma-4-12B-it-qat-q4_0-gguf"
    gguf_file: str = "gemma-4-12b-it-qat-q4_0.gguf"
    mmproj_file: str = "mmproj-gemma-4-12b-it-qat-q4_0.gguf"
    # 한 번에 모델이 볼 수 있는 토큰 수. 크게 잡을수록 VRAM을 더 씁니다.
    n_ctx: int = Field(default=8192, ge=1024)
    # GPU에 올릴 층 수. -1이면 전부 GPU에 올립니다. 0이면 CPU만 씁니다.
    n_gpu_layers: int = -1
    # 모델을 서버 시작과 동시에 뒤에서 불러옵니다(그동안 /api/health 는 "loading").
    load_in_background: bool = True

    # ── 답변 생성 ───────────────────────────────────────────
    max_new_tokens: int = Field(default=512, ge=16, le=4096)
    temperature: float = Field(default=1.0, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, gt=0.0, le=1.0)
    top_k: int = Field(default=64, ge=1)
    # 답변의 난수 시드. 비워 두면 답변마다 새로 뽑습니다. 숫자를 넣으면 같은 질문에 늘 같은 답이 나옵니다(실험용).
    seed: int | None = None
    # 같은 시각에 답변은 하나만 만듭니다. 앞선 답변을 기다리는 최대 시간(초).
    busy_timeout_seconds: float = 120.0

    # ── 입력 제한 ───────────────────────────────────────────
    max_message_chars: int = 4000
    max_history_messages: int = 40
    max_image_bytes: int = 10 * 1024 * 1024
    # 이미지의 긴 변을 이 크기(픽셀)까지 줄여서 모델에 넘깁니다.
    max_image_side: int = 1536

    # ── 서버 ────────────────────────────────────────────────
    # 빌드된 프론트엔드(frontend/dist)가 있으면 백엔드가 화면도 함께 내보냅니다.
    static_dir: Path = REPO_DIR / "frontend" / "dist"
    # 이 컴퓨터에서 온 요청만 받습니다.
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "[::1]"]
    allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    # True로 켜면 http://127.0.0.1:8000/api/docs 에서 API 설명 화면을 볼 수 있습니다.
    # 그 화면은 인터넷(CDN)에서 스크립트를 받아 오므로 기본값은 꺼짐입니다.
    enable_docs: bool = False

    @property
    def gguf_path(self) -> Path:
        return self.models_dir / self.gguf_file

    @property
    def mmproj_path(self) -> Path:
        return self.models_dir / self.mmproj_file
