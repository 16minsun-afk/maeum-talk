"""실제 모델 테스트의 준비물: 모델을 한 번만 올려서 모든 테스트가 함께 씁니다."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from helpers import BASE_URL, make_settings
from PIL import Image, ImageDraw, ImageFont

from app.config import Settings
from app.main import create_app


@pytest.fixture(scope="session")
def real(tmp_path_factory):
    """실제 모델을 올린 서버에 접속하는 테스트용 브라우저와 엔진."""
    mine = Settings()  # backend/.env 에 적어 둔 모델 위치를 따릅니다.
    if not (mine.gguf_path.is_file() and mine.mmproj_path.is_file()):
        pytest.skip("모델 파일이 없습니다. `python scripts/download_model.py` 로 먼저 내려받으세요.")

    from app.engines.llama_cpp_engine import LlamaCppEngine

    settings = make_settings(
        tmp_path_factory.mktemp("gpu"),
        engine="llama_cpp",
        models_dir=mine.models_dir,
        gguf_file=mine.gguf_file,
        mmproj_file=mine.mmproj_file,
        n_ctx=mine.n_ctx,
        n_gpu_layers=mine.n_gpu_layers,
    )
    engine = LlamaCppEngine(settings)
    with TestClient(create_app(settings, engine), base_url=BASE_URL) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ready", health
        yield client, engine


@pytest.fixture(scope="session")
def client(real):
    return real[0]


@pytest.fixture(scope="session")
def engine(real):
    return real[1]


def events_from(response) -> list[dict]:
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


@pytest.fixture(scope="session")
def chat(client):
    """글을 보내고 이벤트 목록을 받습니다."""

    def _chat(message: str, history: list[dict] | None = None) -> list[dict]:
        return events_from(client.post("/api/chat", json={"message": message, "history": history or []}))

    return _chat


@pytest.fixture(scope="session")
def chat_image(client):
    """이미지(와 글)를 보내고 이벤트 목록을 받습니다."""

    def _chat(image: bytes, message: str = "") -> list[dict]:
        response = client.post(
            "/api/chat/image",
            files={"image": ("test.png", image, "image/png")},
            data={"message": message, "history": "[]"},
        )
        return events_from(response)

    return _chat


def picture(text: str | None = None, *, size=(640, 420)) -> bytes:
    """해와 집이 있는 간단한 그림. text 를 주면 그 글자를 그림 안에 써넣습니다."""
    image = Image.new("RGB", size, "#f3efe6")
    draw = ImageDraw.Draw(image)
    draw.ellipse((60, 60, 220, 220), fill="#f2c14e")
    draw.rectangle((0, 300, size[0], size[1]), fill="#7fb7a4")
    draw.polygon([(380, 300), (470, 180), (560, 300)], fill="#c8553d")
    draw.rectangle((410, 300, 530, 380), fill="#fffaf0")
    if text:
        try:
            font = ImageFont.truetype("malgun.ttf", 34)  # 윈도우의 '맑은 고딕'
        except OSError:
            pytest.skip("한글 글꼴(맑은 고딕)이 없어 글자가 든 그림을 만들 수 없습니다.")
        draw.text((250, 90), text, fill="#26302d", font=font)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
