"""안내 문구와 상담 전화 목록을 프론트엔드용 파일로 내보냅니다.

`app/safety/resources.py` 를 고친 뒤에는 backend 폴더에서 이 스크립트를 한 번 실행하세요.

    python scripts/export_resources.py

만들어지는 파일: frontend/src/data/resources.json
(이 파일이 백엔드와 다르면 `tests/test_resources_sync.py` 테스트가 실패해서 알려 줍니다.)
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.safety.resources import public_resources  # noqa: E402

TARGET = BACKEND_DIR.parent / "frontend" / "src" / "data" / "resources.json"


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(public_resources(), ensure_ascii=False, indent=2) + "\n"
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"저장했습니다: {TARGET}")


if __name__ == "__main__":
    main()
