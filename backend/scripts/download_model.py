"""모델 파일을 허깅페이스에서 내려받아 `models/` 폴더에 둡니다.

사용법 (backend 폴더에서):
    .venv\\Scripts\\python scripts\\download_model.py

이미 받은 파일은 다시 받지 않습니다(받다가 끊긴 것 같으면 `--force` 를 붙여 다시 확인하세요).
받을 모델은 `app/config.py` 의 설정(`MAEUM_GGUF_REPO`, `MAEUM_GGUF_FILE`, `MAEUM_MMPROJ_FILE`)을 따릅니다.
인터넷을 쓰는 것은 이 스크립트뿐이고, 서버를 실행할 때는 인터넷이 필요 없습니다.
"""

import os
import sys
from pathlib import Path

# 허깅페이스 라이브러리의 사용 통계 전송을 끕니다.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402

# 이보다 작으면 받다가 끊긴 파일로 봅니다(모델 본체는 약 7GB, 이미지용 파일은 약 0.2GB).
MIN_BYTES = 50 * 1024 * 1024


def main() -> int:
    force = "--force" in sys.argv[1:]
    settings = Settings()
    wanted = [settings.gguf_path, settings.mmproj_path]

    if not force and all(path.is_file() and path.stat().st_size > MIN_BYTES for path in wanted):
        print("모델 파일이 이미 있습니다. 내려받지 않습니다.")
        for path in wanted:
            print(f"  {path} ({path.stat().st_size / 1e9:.2f} GB)")
        return 0

    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        print("huggingface-hub 패키지가 없습니다. 먼저 requirements-gpu.txt 를 설치하세요.")
        return 1

    settings.models_dir.mkdir(parents=True, exist_ok=True)
    print(f"저장소: {settings.gguf_repo}")
    print(f"저장 위치: {settings.models_dir}")
    for filename in (settings.gguf_file, settings.mmproj_file):
        print(f"\n내려받는 중: {filename} (이미 다 받은 파일은 건너뜁니다)")
        path = hf_hub_download(
            repo_id=settings.gguf_repo,
            filename=filename,
            local_dir=settings.models_dir,
        )
        size_gb = Path(path).stat().st_size / 1e9
        print(f"완료: {path} ({size_gb:.2f} GB)")
    print("\n모델 준비가 끝났습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
