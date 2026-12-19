"""화면(프론트엔드)에 들어 있는 안내 문구·상담 전화 목록이 백엔드와 같은지 확인합니다.

번호가 한쪽에서만 바뀌는 사고를 막기 위한 테스트입니다. 실패하면 backend 폴더에서
`python scripts/export_resources.py` 를 실행해 파일을 다시 만드세요.
"""

import json

from app.config import REPO_DIR
from app.safety.resources import public_resources

FRONTEND_COPY = REPO_DIR / "frontend" / "src" / "data" / "resources.json"


def test_frontend_copy_matches_backend():
    assert FRONTEND_COPY.is_file(), "frontend/src/data/resources.json 이 없습니다"
    assert json.loads(FRONTEND_COPY.read_text(encoding="utf-8")) == public_resources()
