"""설정값 모음.

값을 바꾸고 싶으면 `backend/.env` 파일을 만들어 `MAEUM_` 로 시작하는 이름으로 적습니다.
예) `MAEUM_N_CTX=4096`  (자세한 예시는 `backend/.env.example`)
"""

import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent

# 카카오 키는 영문·숫자로만 되어 있습니다. 그 밖의 글자(띄어쓰기, 줄바꿈, 따옴표 등)가 섞이면
# 잘못 붙여 넣은 것으로 보고 쓰지 않습니다. 키는 주소와 요청 머리말에 들어가므로 모양을 좁혀 둡니다.
_KEY_SHAPE = re.compile(r"[A-Za-z0-9]{16,128}")


def _usable_key(secret: SecretStr | None) -> str | None:
    if secret is None:
        return None
    value = secret.get_secret_value().strip()
    return value if _KEY_SHAPE.fullmatch(value) else None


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

    # ── 여행 계획(카카오맵) ──────────────────────────────────
    # 두 키가 모두 있어야 여행 기능이 켜집니다. 하나라도 없으면 꺼진 채로 있고, 외부로 아무것도 보내지 않습니다.
    # SecretStr: 설정을 통째로 출력하거나 로그에 찍어도 키 값이 '**********' 로만 보입니다.
    # 화면에 지도를 그릴 때 쓰는 키(브라우저의 지도 칸에만 전달합니다).
    kakao_js_key: SecretStr | None = None
    # 장소 검색·길찾기에 쓰는 키(서버만 씁니다. 브라우저로 내보내지 않습니다).
    kakao_rest_api_key: SecretStr | None = None
    # 카카오 서버의 응답을 기다리는 최대 시간(초)
    kakao_timeout_seconds: float = Field(default=6.0, gt=0.0, le=30.0)
    # 한 번에 짤 수 있는 여행 일수
    travel_max_days: int = Field(default=5, ge=1, le=7)
    # 여행 칸에 적는 '취향 메모'의 최대 글자 수(이 글은 노트북 안의 모델만 읽습니다)
    travel_max_note_chars: int = Field(default=300, ge=0, le=1000)

    @property
    def gguf_path(self) -> Path:
        return self.models_dir / self.gguf_file

    @property
    def mmproj_path(self) -> Path:
        return self.models_dir / self.mmproj_file

    @property
    def kakao_js_key_value(self) -> str | None:
        return _usable_key(self.kakao_js_key)

    @property
    def kakao_rest_api_key_value(self) -> str | None:
        return _usable_key(self.kakao_rest_api_key)

    @property
    def travel_enabled(self) -> bool:
        """카카오 키 2개가 모두 쓸 수 있는 모양일 때만 여행 기능을 켭니다."""
        return self.kakao_js_key_value is not None and self.kakao_rest_api_key_value is not None
