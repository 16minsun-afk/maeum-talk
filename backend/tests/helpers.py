"""테스트에서 자주 쓰는 작은 도구들."""

import io
import json

from PIL import Image

from app.config import Settings

# 테스트용 브라우저가 접속하는 주소(실제로 네트워크를 쓰지는 않습니다)
BASE_URL = "http://127.0.0.1:8000"


def make_settings(tmp_path, **overrides) -> Settings:
    """테스트용 설정. 실제 `.env` 파일이나 모델 폴더의 영향을 받지 않게 합니다."""
    values = {
        "engine": "fake",
        "load_in_background": False,
        "static_dir": tmp_path / "no-frontend",
        "models_dir": tmp_path / "models",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def events_of(response) -> list[dict]:
    """NDJSON 응답(한 줄에 JSON 하나)을 이벤트 목록으로 바꿉니다."""
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def types_of(events: list[dict]) -> list[str]:
    return [event["type"] for event in events]


def reply_of(events: list[dict]) -> str:
    done = [event for event in events if event["type"] == "done"]
    assert len(done) == 1, f"done 이벤트가 1개여야 합니다: {types_of(events)}"
    return done[0]["reply"]


def image_bytes(size=(64, 48), color=(200, 30, 30), fmt="PNG", mode="RGB", **save_kwargs) -> bytes:
    """테스트용 이미지를 메모리에서 만듭니다."""
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt, **save_kwargs)
    return buffer.getvalue()
