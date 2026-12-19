"""실제 모델이 이 컴퓨터의 GPU에서 제대로 도는지 한 번에 점검합니다.

사용법 (backend 폴더에서):
    .venv\\Scripts\\python scripts\\check_gpu.py

확인하는 것:
  1. GPU와 드라이버가 보이는지 (nvidia-smi)
  2. 모델의 모든 층이 GPU에 올라갔는지 (llama.cpp 가 알려 주는 값)
  3. 모델을 올리면서 GPU 메모리(VRAM)가 실제로 늘었는지
  4. 글 답변과 이미지 답변이 나오는지, 얼마나 걸리는지

서버와 똑같은 코드(app/engines/llama_cpp_engine.py)로 모델을 올립니다.
여기서 쓰는 글과 이미지는 스크립트에 적어 둔 예시일 뿐이고, 어디에도 저장하지 않습니다.

모델을 올리지 않고, GPU 실행에 필요한 CUDA 런타임 파일을 찾을 수 있는지만 보려면
(setup.cmd 가 설치 끝에 이렇게 확인합니다):
    .venv\\Scripts\\python scripts\\check_gpu.py --cuda-runtime
"""

import ctypes
import io
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.engines.base import EngineError, GenerationStats, Turn  # noqa: E402
from app.engines.llama_cpp_engine import (  # noqa: E402
    CUDA_RUNTIME_DLL,
    CUDA_RUNTIME_HELP,
    CUDA_RUNTIME_PACKAGE,
    cuda_runtime_available,
    explain_library_failure,
    find_cuda_runtime_dirs,
    register_cuda_runtime,
)
from app.gpu import cpu_has_avx512, query_gpu  # noqa: E402
from app.safety.prompts import build_system_prompt  # noqa: E402

TEXT_QUESTION = "요즘 잠을 잘 못 자고 자꾸 불안해요."
IMAGE_QUESTION = "이 그림을 보고 느껴지는 것을 이야기해 주세요."


def line(title: str = "") -> None:
    print(f"\n── {title} " + "─" * max(4, 56 - len(title)) if title else "─" * 60)


def make_test_image() -> bytes:
    """글자가 들어간 간단한 그림을 메모리에서 만듭니다."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (640, 420), "#f3efe6")
    draw = ImageDraw.Draw(image)
    draw.ellipse((60, 60, 220, 220), fill="#f2c14e")  # 해
    draw.rectangle((0, 300, 640, 420), fill="#7fb7a4")  # 풀밭
    draw.polygon([(380, 300), (470, 180), (560, 300)], fill="#c8553d")  # 지붕
    draw.rectangle((410, 300, 530, 380), fill="#fffaf0")  # 집
    try:
        font = ImageFont.truetype("malgun.ttf", 34)  # 윈도우의 '맑은 고딕'
    except OSError:
        font = ImageFont.load_default()
    draw.text((250, 90), "오늘은 조금 지쳤어요", fill="#26302d", font=font)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def loaded_dll_path(name: str) -> str | None:
    """이 프로그램에 이미 올라와 있는 DLL 의 실제 위치를 윈도우에 물어봅니다. 없으면 None."""
    if os.name != "nt":
        return None
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
    handle = kernel32.GetModuleHandleW(name)
    if not handle:
        return None
    buffer = ctypes.create_unicode_buffer(1024)
    kernel32.GetModuleFileNameW(handle, buffer, len(buffer))
    return buffer.value or None


def describe_cuda_runtime(pip_dirs: list[Path]) -> str:
    """방금 올라온 CUDA 런타임(cuBLAS)이 어디에서 왔는지 한 줄로 알려 줍니다."""
    path = loaded_dll_path(CUDA_RUNTIME_DLL)
    if path is None:
        return "올라오지 않음"
    if Path(path).parent in pip_dirs:
        return f"pip 패키지 {CUDA_RUNTIME_PACKAGE} ({path})"
    return f"PATH 에서 찾음, 예: NVIDIA CUDA Toolkit ({path})"


def check_cuda_runtime_only() -> int:
    """모델을 올리지 않고, CUDA 런타임 파일을 찾을 수 있는지만 봅니다. 찾으면 0, 못 찾으면 1."""
    pip_dirs = find_cuda_runtime_dirs()
    if pip_dirs:
        print(
            f"CUDA 런타임({CUDA_RUNTIME_DLL}): pip 패키지 {CUDA_RUNTIME_PACKAGE} 에서 찾았습니다 ({pip_dirs[0]})"
        )
        return 0
    if cuda_runtime_available():
        print(f"CUDA 런타임({CUDA_RUNTIME_DLL}): PATH 에서 찾았습니다(예: NVIDIA CUDA Toolkit).")
        return 0
    print(CUDA_RUNTIME_HELP)
    return 1


def collect_llama_logs() -> tuple[list[str], object]:
    """llama.cpp 가 모델을 올리며 남기는 기록을 화면에 찍지 않고 모아 둡니다.

    여기에는 "몇 개 층을 GPU에 올렸는지"가 들어 있습니다. (사용자 글은 들어 있지 않습니다.)
    """
    import llama_cpp

    lines: list[str] = []

    @llama_cpp.llama_log_callback
    def collect(level, text, user_data):
        lines.append(text.decode("utf-8", errors="replace"))

    llama_cpp.llama_log_set(collect, ctypes.c_void_p(0))
    return lines, collect


def timed_reply(engine, system_prompt: str, turn: Turn) -> dict:
    stats = GenerationStats()
    started = time.perf_counter()
    first = None
    pieces: list[str] = []
    for piece in engine.stream_reply(system_prompt, [turn], max_tokens=300, stats=stats):
        if first is None:
            first = time.perf_counter() - started
        pieces.append(piece)
    total = time.perf_counter() - started
    text = "".join(pieces).strip()
    tokens = engine.count_tokens(text)
    speed = tokens / (total - first) if first is not None and total > first else 0.0
    return {
        "text": text,
        "first": first or 0.0,
        "total": total,
        "tokens": tokens,
        "speed": speed,
        "finish": stats.finish_reason,
    }


def show_reply(result: dict) -> None:
    print(
        f"   첫 글자까지 {result['first']:.2f}초, 전체 {result['total']:.2f}초, {result['tokens']}토큰, 초당 {result['speed']:.1f}토큰"
    )
    print(f"   답변: {result['text']}")


def main() -> int:
    settings = Settings()
    problems: list[str] = []

    line("1. GPU와 CPU")
    gpu_before = query_gpu()
    if gpu_before is None:
        print("   nvidia-smi 로 GPU를 찾지 못했습니다. NVIDIA 드라이버가 설치되어 있는지 확인하세요.")
        problems.append("GPU를 찾지 못함")
    else:
        print(f"   GPU: {gpu_before.name}")
        print(
            f"   VRAM: {gpu_before.memory_used_mib:,} / {gpu_before.memory_total_mib:,} MiB 사용 중 (모델을 올리기 전)"
        )
    avx512 = cpu_has_avx512()
    print(f"   CPU의 AVX-512 지원: {'예' if avx512 else '아니오' if avx512 is False else '알 수 없음'}")

    line("2. 모델 올리기")
    # 서버와 같은 순서입니다: pip 로 설치한 CUDA 런타임의 위치를 먼저 알려 주고, 그다음에 llama_cpp 를 불러옵니다.
    pip_dirs = register_cuda_runtime()
    try:
        import llama_cpp
    except ImportError:
        print(
            "   llama-cpp-python 이 설치되어 있지 않습니다. `pip install -r requirements-gpu.txt` 를 실행하세요."
        )
        return 1
    except (RuntimeError, OSError) as exc:
        print(f"   {explain_library_failure(exc)}")
        return 1
    print(
        f"   llama-cpp-python {llama_cpp.__version__}, GPU 사용 가능 빌드: {'예' if llama_cpp.llama_supports_gpu_offload() else '아니오'}"
    )
    print(f"   CUDA 런타임(cuBLAS): {describe_cuda_runtime(pip_dirs)}")
    print(f"   모델 파일: {settings.gguf_path.name}")

    logs, _keep_alive = collect_llama_logs()
    from app.engines.llama_cpp_engine import LlamaCppEngine

    engine = LlamaCppEngine(settings)
    try:
        engine.load()
    except EngineError as exc:
        print(f"   모델을 올리지 못했습니다: {exc}")
        return 1

    info = engine.describe()
    log_text = "".join(logs)
    offloaded = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log_text)
    buffer_size = re.search(r"CUDA0 model buffer size\s*=\s*([\d.]+) MiB", log_text)
    print(f"   올리는 데 걸린 시간: {info.get('load_seconds')}초 (글·이미지 준비 운전 포함)")
    if offloaded:
        on_gpu, total_layers = int(offloaded.group(1)), int(offloaded.group(2))
        print(f"   GPU에 올라간 층: {on_gpu} / {total_layers}")
        if on_gpu < total_layers:
            problems.append(f"일부 층만 GPU에 올라감({on_gpu}/{total_layers})")
    else:
        print("   GPU에 올라간 층 수를 확인하지 못했습니다.")
        problems.append("GPU 층 수 확인 실패")
    if buffer_size:
        print(f"   GPU에 올라간 모델 크기: {float(buffer_size.group(1)):,.0f} MiB")
    if "vram_used_by_model_mib" in info:
        print(f"   모델을 올리며 늘어난 VRAM: {info['vram_used_by_model_mib']:,} MiB")
        if info["vram_used_by_model_mib"] < 1000:
            problems.append("VRAM이 거의 늘지 않음(모델이 GPU에 올라가지 않은 것으로 보임)")
    if info.get("device") != "gpu":
        problems.append("GPU가 아닌 CPU로 실행 중")

    system_prompt = build_system_prompt(site_name=settings.site_name)
    try:
        line("3. 글로 묻기")
        print(f"   질문: {TEXT_QUESTION}")
        first_text = timed_reply(engine, system_prompt, Turn("user", TEXT_QUESTION))
        show_reply(first_text)
        print("   (같은 질문을 한 번 더 — 두 번째부터가 평소 속도입니다)")
        show_reply(timed_reply(engine, system_prompt, Turn("user", TEXT_QUESTION)))
        if not re.search(r"[가-힣]", first_text["text"]):
            problems.append("글 답변이 한국어가 아님")

        line("4. 이미지로 묻기")
        image = make_test_image()
        print(f"   질문: {IMAGE_QUESTION} (그림: 해, 집, '오늘은 조금 지쳤어요' 라는 글자)")
        started = time.perf_counter()
        screening = engine.screen_image(image, "image/png")
        print(f"   이미지 미리 살펴보기: {time.perf_counter() - started:.2f}초 → {screening}")
        image_prompt = build_system_prompt(site_name=settings.site_name, has_image=True)
        image_reply = timed_reply(engine, image_prompt, Turn("user", IMAGE_QUESTION, image=image))
        show_reply(image_reply)
        if not image_reply["text"]:
            problems.append("이미지 답변이 비어 있음")
    except EngineError as exc:
        print(f"   답변을 만들지 못했습니다: {exc}")
        problems.append("답변 생성 실패")
    finally:
        gpu_after = query_gpu()
        engine.close()

    line("5. 결과")
    if gpu_after is not None:
        print(
            f"   VRAM: {gpu_after.memory_used_mib:,} / {gpu_after.memory_total_mib:,} MiB 사용 중 (모델이 올라가 있을 때)"
        )
    if problems:
        print("   문제가 있습니다:")
        for problem in problems:
            print(f"    - {problem}")
        return 1
    print("   모두 정상입니다. 모델이 GPU에서 돌고 있습니다.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--cuda-runtime"]:
        raise SystemExit(check_cuda_runtime_only())
    raise SystemExit(main())
