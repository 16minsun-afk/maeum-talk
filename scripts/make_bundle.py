"""내려받아 바로 실행할 수 있는 묶음(zip)을 만듭니다.

먼저 화면을 빌드해 두어야 합니다(frontend 폴더에서 `npm run build`).

    python scripts/make_bundle.py --version v0.1.0

만들어지는 파일: release/maeum-talk-v0.1.0.zip
묶음에는 모델 파일(약 7GB)이 들어가지 않습니다. 묶음 안의 setup.cmd 가 내려받습니다.
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# 묶음에 넣을 것들
TOP_FILES = ["README.md", "setup.cmd", "start.cmd"]
BACKEND_FILES = ["requirements.txt", "requirements-gpu.txt", "requirements-dev.txt", "pyproject.toml", ".env.example"]
BACKEND_DIRS = ["app", "scripts", "tests"]
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "node_modules"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log", ".gguf"}


def files_under(folder: Path):
    for path in sorted(folder.rglob("*")):
        if path.is_dir():
            continue
        if SKIP_DIRS.intersection(path.relative_to(REPO).parts) or path.suffix in SKIP_SUFFIXES:
            continue
        yield path


def collect() -> list[Path]:
    dist = REPO / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        sys.exit("frontend/dist 가 없습니다. 먼저 frontend 폴더에서 `npm run build` 를 실행하세요.")

    files = [REPO / name for name in TOP_FILES]
    files += [REPO / "backend" / name for name in BACKEND_FILES]
    for name in BACKEND_DIRS:
        files += files_under(REPO / "backend" / name)
    files += files_under(dist)
    files.append(REPO / "models" / ".gitkeep")

    missing = [str(path.relative_to(REPO)) for path in files if not path.is_file()]
    if missing:
        sys.exit("묶음에 넣을 파일이 없습니다: " + ", ".join(missing))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="마음톡 실행 묶음(zip) 만들기")
    parser.add_argument("--version", default="dev", help="묶음 이름에 붙일 버전 (예: v0.1.0)")
    args = parser.parse_args()

    # 파일 이름에 쓸 수 없는 글자는 '-' 로 바꿉니다.
    version = re.sub(r"[^0-9A-Za-z._-]+", "-", args.version)[:40] or "dev"
    out_dir = REPO / "release"
    out_dir.mkdir(exist_ok=True)
    target = out_dir / f"maeum-talk-{version}.zip"
    root = f"maeum-talk-{version}"

    files = collect()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in files:
            bundle.write(path, f"{root}/{path.relative_to(REPO).as_posix()}")
        bundle.writestr(f"{root}/VERSION", version + "\n")

    size_mb = target.stat().st_size / (1024 * 1024)
    print(f"만들었습니다: {target.relative_to(REPO).as_posix()} (파일 {len(files) + 1}개, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
