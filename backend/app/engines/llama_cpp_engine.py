"""GGUF 모델을 llama.cpp(llama-cpp-python)로 GPU에서 돌리는 실제 엔진.

개인정보와 관련해 이 파일에서 지키는 것:
- `verbose=False` 로만 모델을 엽니다. True로 열면 llama-cpp-python이 사용자 글이 담긴
  프롬프트 전체를 터미널에 출력합니다.
- 이미지는 메모리 안에서 `data:` 주소(base64)로만 넘깁니다. http 주소를 넘기면
  라이브러리가 인터넷에서 내려받으려 하므로 절대 넘기지 않습니다.

답변 품질과 관련해 이 파일에서 하는 것:
- 모델이 특수 토큰이나 한글·영문 밖의 글자를 고르지 못하게 막습니다(`token_filter.py` 참고).
"""

import base64
import contextlib
import ctypes
import importlib.util
import io
import logging
import os
import secrets
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

from ..config import Settings
from ..gpu import cpu_has_avx512, query_gpu
from ..safety.prompts import IMAGE_SCREENING_PROMPT, parse_image_screening
from .base import EngineError, GenerationStats, Turn
from .token_filter import is_allowed_piece

logger = logging.getLogger("maeum")

# 윈도우 오류 0xC000001D(STATUS_ILLEGAL_INSTRUCTION)를 파이썬이 보여 주는 값
_ILLEGAL_INSTRUCTION = -1073741795

AVX512_HELP = (
    "설치된 llama-cpp-python이 이 CPU가 지원하지 않는 AVX-512 명령어로 빌드되어 있습니다"
    "(윈도우 오류 0xc000001d의 원인). backend 폴더에서 "
    "`pip install --force-reinstall -r requirements-gpu.txt` 로 확인된 버전(0.3.36)을 다시 설치하세요."
)

TOO_LONG_HELP = "대화가 너무 길어져서 답변을 만들 수 없어요. '새 대화'를 눌러 다시 시작해 주세요."

# requirements-gpu.txt 가 설치하는 GPU용 llama-cpp-python(cu130)은 NVIDIA CUDA 13 의 계산 라이브러리
# cuBLAS 가 있어야 불러올 수 있습니다. DLL 이 서로를 부르는 순서는 이렇습니다(가져오기 표로 확인).
#   llama.dll → ggml.dll → ggml-cuda.dll → cublas64_13.dll → cublasLt64_13.dll
# 뒤의 두 파일은 llama-cpp-python 안에 들어 있지 않습니다. 대신 requirements-gpu.txt 가 NVIDIA 의
# pip 패키지 `nvidia-cublas` 를 함께 설치하고, 아래 register_cuda_runtime() 이 그 위치를 윈도우에 알려 줍니다.
# 그래서 NVIDIA CUDA Toolkit 을 따로 설치하지 않아도 됩니다(그래픽 드라이버는 필요합니다).
CUDA_RUNTIME_DLL = "cublas64_13.dll"
CUDA_RUNTIME_PACKAGE = "nvidia-cublas"

CUDA_RUNTIME_HELP = (
    f"GPU 실행에 필요한 NVIDIA CUDA 13 런타임({CUDA_RUNTIME_DLL})을 찾지 못했습니다. "
    f"프로젝트 폴더의 setup.cmd 를 다시 실행하거나, backend 폴더에서 `pip install -r requirements-gpu.txt` 로 "
    f"필요한 패키지({CUDA_RUNTIME_PACKAGE})를 설치한 뒤 다시 시작해 주세요."
)

# llama.cpp 가 붙여 둔 토큰 종류 표시
_ATTR_CONTROL = 1 << 3
_ATTR_USER_DEFINED = 1 << 4
_ATTR_BYTE = 1 << 5

# 이미지 미리 보기 답변의 최대 길이(토큰)
_SCREENING_MAX_TOKENS = 300
# Gemma 4가 이미지 한 장에 쓰는 토큰은 해상도에 따라 70~1120개입니다. 넉넉하게 잡습니다.
_IMAGE_TOKEN_COST = 1200


def _data_uri(image: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(image).decode('ascii')}"


def _nvidia_package_dirs() -> list[Path]:
    """pip 가 NVIDIA 패키지를 풀어 두는 `nvidia` 폴더들(보통 .venv\\Lib\\site-packages\\nvidia)."""
    try:
        spec = importlib.util.find_spec("nvidia")
    except (ImportError, ValueError):
        return []
    if spec is None or not spec.submodule_search_locations:
        return []
    return [Path(folder) for folder in spec.submodule_search_locations]


def find_cuda_runtime_dirs(nvidia_dirs: Iterable[Path] | None = None) -> list[Path]:
    """pip 로 설치한 NVIDIA 패키지 안에서 CUDA 런타임 DLL 이 들어 있는 폴더를 찾습니다. 없으면 빈 목록.

    패키지 버전에 따라 DLL 이 놓이는 하위 폴더가 다를 수 있어서, 폴더 이름을 정해 두지 않고
    `nvidia` 폴더 아래에서 파일 이름(cublas64_13.dll)으로 찾습니다.
    """
    if nvidia_dirs is None:
        nvidia_dirs = _nvidia_package_dirs()
    found: list[Path] = []
    for root in nvidia_dirs:
        for dll in sorted(Path(root).rglob(CUDA_RUNTIME_DLL)):
            folder = dll.parent.resolve()
            if folder not in found:
                found.append(folder)
    return found


def register_cuda_runtime(
    nvidia_dirs: Iterable[Path] | None = None, *, windows: bool | None = None
) -> list[Path]:
    """llama_cpp 를 불러오기 전에 부릅니다. CUDA 런타임 DLL 이 든 폴더를 윈도우가 DLL 을 찾는 곳에 더합니다.

    돌려주는 값: 더한(또는 이미 더해 둔) 폴더 목록. 패키지가 없거나 윈도우가 아니면 아무것도 하지 않습니다.
    그때는 예전처럼 PATH 에 있는 파일(NVIDIA CUDA Toolkit 을 설치한 경우)을 윈도우가 찾아 씁니다.
    """
    if windows is None:
        windows = os.name == "nt"
    if not windows:
        return []
    folders = find_cuda_runtime_dirs(nvidia_dirs)
    for folder in folders:
        text = str(folder)
        if text in os.environ.get("PATH", "").split(os.pathsep):
            continue  # 이미 더해 두었습니다.
        # 윈도우가 DLL 을 찾는 방식은 두 가지이고, 불러오는 쪽이 어느 방식을 쓰느냐에 따라 보는 곳이 다릅니다.
        #  ① os.add_dll_directory 로 알려 준 폴더: 파이썬의 기본 방식에서 봅니다.
        #  ② PATH 환경 변수: 옛 방식에서 봅니다. llama-cpp-python 0.3.36 은 이 방식으로 DLL 을 불러옵니다.
        #     (실험으로 확인: ①만 하면 llama.dll 을 불러오지 못하고, ②를 하면 불러옵니다.)
        # 그래서 둘 다 합니다. PATH 는 이 프로그램(프로세스) 안에서만 바뀌고, 윈도우 설정은 건드리지 않습니다.
        # 맨 앞에 넣기 때문에 CUDA Toolkit 이 설치된 컴퓨터에서도 버전을 맞춰 둔 pip 패키지의 파일을 씁니다.
        with contextlib.suppress(OSError):
            os.add_dll_directory(text)
        os.environ["PATH"] = text + os.pathsep + os.environ.get("PATH", "")
    return folders


def cuda_runtime_on_path() -> bool:
    """CUDA 13 런타임 파일이 PATH 에 있는지 봅니다(윈도우가 실행 파일을 찾는 곳)."""
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if folder and (Path(folder) / CUDA_RUNTIME_DLL).is_file():
            return True
    return False


def cuda_runtime_available() -> bool:
    """CUDA 13 런타임을 찾을 수 있는지 봅니다. pip 패키지 안이나 PATH(CUDA Toolkit) 어느 쪽이든 됩니다."""
    return bool(find_cuda_runtime_dirs()) or cuda_runtime_on_path()


def explain_library_failure(exc: BaseException, *, windows: bool | None = None) -> str:
    """llama-cpp-python 의 실행 파일을 불러오지 못했을 때, 무엇을 해야 하는지 알려 주는 문구."""
    if windows is None:
        windows = os.name == "nt"
    if windows and not cuda_runtime_available():
        return CUDA_RUNTIME_HELP
    return (
        f"GPU 실행 패키지(llama-cpp-python)를 불러오지 못했습니다({type(exc).__name__}). backend 폴더에서 "
        "`pip install --force-reinstall -r requirements-gpu.txt` 로 다시 설치해 보세요."
    )


class LlamaCppEngine:
    name = "llama_cpp"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.context_size = settings.n_ctx
        self._llm = None
        self._handler = None
        # 모델이 고르지 못하게 막는 토큰 목록(load() 에서 만듭니다)
        self._only_text = None  # 특수 토큰만 막기: 이미지 속 글자를 읽을 때
        self._only_korean = None  # 특수 토큰 + 한글·영문 밖의 글자 막기: 답변을 쓸 때
        self._info: dict = {
            "engine": self.name,
            "model": settings.gguf_repo,
            "file": settings.gguf_file,
            "device": "unknown",
            "device_label": "확인 중",
        }

    # ── 불러오기 ────────────────────────────────────────────
    def load(self) -> None:
        settings = self._settings
        missing = [path.name for path in (settings.gguf_path, settings.mmproj_path) if not path.is_file()]
        if missing:
            raise EngineError(
                f"모델 파일이 없습니다({', '.join(missing)}). backend 폴더에서 "
                "`python scripts/download_model.py` 를 실행해 내려받으세요."
            )

        # pip 로 설치한 CUDA 런타임(cuBLAS)의 위치를 먼저 알려 줘야 llama_cpp 의 DLL 을 불러올 수 있습니다.
        register_cuda_runtime()
        try:
            import llama_cpp
            from llama_cpp.llama_chat_format import Gemma4ChatHandler
        except ImportError as exc:
            raise EngineError(
                "GPU 실행 패키지(llama-cpp-python)가 설치되어 있지 않습니다. backend 폴더에서 "
                "`pip install -r requirements-gpu.txt` 를 실행하세요."
            ) from exc
        except (RuntimeError, OSError) as exc:
            # 패키지는 있는데 그 안의 실행 파일(llama.dll)이 필요로 하는 다른 파일을 못 찾은 경우입니다.
            raise EngineError(explain_library_failure(exc)) from exc

        # 이 CPU에서 못 도는 빌드라면 모델을 올리기 전에 알려 줍니다.
        system_info = llama_cpp.llama_print_system_info().decode("utf-8", errors="replace")
        if "AVX512 = 1" in system_info and cpu_has_avx512() is False:
            raise EngineError(AVX512_HELP)

        self._silence_multimodal_logs(llama_cpp)

        gpu_offload = bool(llama_cpp.llama_supports_gpu_offload())
        use_gpu = gpu_offload and settings.n_gpu_layers != 0
        before = query_gpu() if use_gpu else None
        started = time.perf_counter()
        try:
            handler = Gemma4ChatHandler(clip_model_path=str(settings.mmproj_path), verbose=False)
            llm = llama_cpp.Llama(
                model_path=str(settings.gguf_path),
                chat_handler=handler,
                n_gpu_layers=settings.n_gpu_layers,
                n_ctx=settings.n_ctx,
                flash_attn=True,
                # Gemma의 '창 밀기 주의(SWA)' 캐시를 필요한 만큼만 잡아 VRAM을 약 2GB 아낍니다.
                swa_full=False,
                verbose=False,
            )
        except OSError as exc:
            if getattr(exc, "winerror", None) == _ILLEGAL_INSTRUCTION:
                raise EngineError(AVX512_HELP) from exc
            raise EngineError(f"모델을 불러오지 못했습니다({type(exc).__name__}).") from exc
        except ValueError as exc:
            raise EngineError(
                "모델을 불러오지 못했습니다. GPU 메모리(VRAM)가 부족하면 다른 프로그램을 닫거나 "
                "backend/.env 에서 MAEUM_N_CTX 값을 4096으로 줄여 보세요."
            ) from exc

        self._llm, self._handler = llm, handler
        blocked_special, blocked_for_reply = self._find_blocked_tokens(llama_cpp, llm)
        self._only_text = self._make_token_blocker(llama_cpp, blocked_special)
        self._only_korean = self._make_token_blocker(llama_cpp, blocked_for_reply)
        # 첫 요청이 느려지지 않도록 글과 이미지를 아주 짧게 한 번씩 돌려 둡니다.
        self._warm_up()
        load_seconds = time.perf_counter() - started
        after = query_gpu() if use_gpu else None

        self._info.update(
            {
                "device": "gpu" if use_gpu else "cpu",
                "device_label": (after.name if after else "GPU") if use_gpu else "CPU",
                "gpu_offload": gpu_offload,
                "gpu_layers": "all" if settings.n_gpu_layers < 0 else settings.n_gpu_layers,
                "n_ctx": settings.n_ctx,
                "load_seconds": round(load_seconds, 1),
                "library": f"llama-cpp-python {llama_cpp.__version__}",
                "blocked_tokens": len(blocked_for_reply),
            }
        )
        if before and after:
            # 모델을 올리면서 늘어난 VRAM. GPU에 실제로 올라갔다는 증거입니다.
            self._info["vram_used_by_model_mib"] = after.memory_used_mib - before.memory_used_mib

    @staticmethod
    def _find_blocked_tokens(llama_cpp, llm) -> tuple[list[int], list[int]]:
        """모델의 어휘(약 26만 개)를 훑어, 고르지 못하게 할 토큰 번호를 찾습니다.

        돌려주는 값: (특수 토큰만, 특수 토큰 + 한글·영문 밖의 글자가 든 토큰)
        """
        vocab = llm._model.vocab
        buffer = ctypes.create_string_buffer(256)

        def piece_of(token: int, special: bool) -> bytes:
            size = llama_cpp.llama_token_to_piece(vocab, token, buffer, len(buffer), 0, special)
            return buffer.raw[:size] if size > 0 else b""

        special_tokens: list[int] = []
        other_scripts: list[int] = []
        for token in range(llama_cpp.llama_vocab_n_tokens(vocab)):
            attr = llama_cpp.llama_vocab_get_attr(vocab, token)
            if attr & (_ATTR_CONTROL | _ATTR_USER_DEFINED):
                # 답변을 끝내는 토큰(<eos>, <turn|>)은 남겨 둡니다. 없으면 답변이 끝나지 않습니다.
                # 도구 호출용 끝 토큰은 이 서비스에서 쓰지 않으므로 막습니다.
                ends_reply = llama_cpp.llama_vocab_is_eog(vocab, token) and b"tool" not in piece_of(
                    token, True
                )
                if not ends_reply:
                    special_tokens.append(token)
                continue
            if attr & _ATTR_BYTE:
                # 드물게 쓰는 한글(예: '훑', '넋')은 바이트 토큰 3개로 만들어지므로 남겨 둡니다.
                continue
            try:
                text = piece_of(token, False).decode("utf-8")
            except UnicodeDecodeError:
                continue
            if not is_allowed_piece(text):
                other_scripts.append(token)
        return special_tokens, special_tokens + other_scripts

    @staticmethod
    def _make_token_blocker(llama_cpp, blocked: list[int]):
        """토큰을 고르기 직전에, 막아 둔 토큰의 점수를 '절대 고를 수 없음'으로 바꾸는 장치."""
        import numpy as np

        blocked_ids = np.asarray(blocked, dtype=np.int64)
        warned = False

        def block(input_ids, scores):
            nonlocal warned
            if len(blocked_ids) and blocked_ids[-1] < len(scores):
                scores[blocked_ids] = -np.inf
            elif not warned:
                warned = True
                logger.warning("토큰 막기를 적용하지 못했습니다(어휘 크기가 예상과 다릅니다).")
            return scores

        return llama_cpp.LogitsProcessorList([block])

    def _silence_multimodal_logs(self, llama_cpp) -> None:
        """이미지 처리 라이브러리(mtmd)가 프롬프트 글을 터미널에 찍지 못하게 합니다.

        이 설정이 없으면 mtmd가 "add_text: (사용자가 쓴 글)" 을 매번 터미널(stderr)에 출력합니다.
        """
        import llama_cpp.mtmd_cpp as mtmd_cpp

        @llama_cpp.llama_log_callback
        def discard(level, text, user_data):  # 아무것도 하지 않고 버립니다
            return None

        # 파이썬이 이 함수를 치워 버리면 프로그램이 죽으므로 엔진이 계속 들고 있습니다.
        self._discard_log = discard
        mtmd_cpp.mtmd_log_set(discard, ctypes.c_void_p(0))
        mtmd_cpp.mtmd_helper_log_set(discard, ctypes.c_void_p(0))

    def _warm_up(self) -> None:
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (64, 64), "white").save(buffer, "PNG")
        content = [
            {"type": "image_url", "image_url": {"url": _data_uri(buffer.getvalue(), "image/png")}},
            {"type": "text", "text": "안녕하세요"},
        ]
        self._handler(
            llama=self._llm,
            messages=[{"role": "user", "content": content}],
            max_tokens=4,
            temperature=0.0,
            min_p=0.0,
            repeat_penalty=1.0,
            enable_thinking=False,
            logits_processor=self._only_korean,
        )

    def close(self) -> None:
        llm, self._llm, self._handler = self._llm, None, None
        self._only_text = self._only_korean = None
        if llm is not None:
            llm.close()

    def describe(self) -> dict:
        return dict(self._info)

    # ── 도구 ────────────────────────────────────────────────
    def _require_loaded(self):
        if self._llm is None or self._handler is None:
            raise EngineError("모델이 아직 준비되지 않았습니다.")
        return self._llm, self._handler

    def count_tokens(self, text: str) -> int:
        llm, _ = self._require_loaded()
        return len(llm.tokenize(text.encode("utf-8"), add_bos=False, special=False))

    def image_token_cost(self) -> int:
        return _IMAGE_TOKEN_COST

    # ── 답변 만들기 ─────────────────────────────────────────
    def stream_reply(
        self,
        system_prompt: str,
        turns: list[Turn],
        *,
        max_tokens: int,
        stats: GenerationStats | None = None,
    ) -> Iterator[str]:
        llm, handler = self._require_loaded()
        settings = self._settings

        messages: list[dict] = [{"role": "system", "content": system_prompt}]
        for turn in turns:
            if turn.image is not None:
                # Gemma 4는 이미지를 글보다 앞에 두는 것을 권장합니다.
                content: str | list[dict] = [
                    {"type": "image_url", "image_url": {"url": _data_uri(turn.image, turn.image_mime)}},
                    {"type": "text", "text": turn.text},
                ]
            else:
                content = turn.text
            messages.append({"role": turn.role, "content": content})

        # 핸들러를 직접 부르는 이유: `enable_thinking=False` 를 채팅 템플릿에 넘기기 위해서입니다
        # (Llama.create_chat_completion 은 이런 추가 값을 넘겨주지 않습니다).
        chunks = None
        try:
            chunks = handler(
                llama=llm,
                messages=messages,
                stream=True,
                max_tokens=max_tokens,
                temperature=settings.temperature,
                top_p=settings.top_p,
                top_k=settings.top_k,
                min_p=0.0,
                repeat_penalty=1.0,
                seed=self._pick_seed(),
                enable_thinking=False,
                logits_processor=self._only_korean,
            )
            for chunk in chunks:
                choice = chunk["choices"][0]
                piece = choice.get("delta", {}).get("content")
                if piece:
                    yield piece
                if stats is not None and choice.get("finish_reason"):
                    stats.finish_reason = choice["finish_reason"]
        except ValueError as exc:
            # 프롬프트가 모델이 한 번에 볼 수 있는 길이(n_ctx)를 넘으면 라이브러리가
            # "... exceeds n_ctx ..." 같은 ValueError 를 냅니다. 알기 쉬운 안내로 바꿉니다.
            if "exceed" in str(exc):
                raise EngineError(TOO_LONG_HELP) from exc
            raise
        finally:
            # 중간에 멈추면(브라우저가 연결을 끊으면) 모델도 바로 멈춥니다.
            if chunks is not None:
                chunks.close()

    def _pick_seed(self) -> int:
        """답변 하나에 쓸 난수 시드. 설정(MAEUM_SEED)이 있으면 그 값을, 없으면 매번 새로 뽑습니다.

        시드를 넘기지 않으면 llama-cpp-python은 미리 정해진 순서의 시드를 씁니다. 그러면 서버를
        켠 뒤 n번째 답변이 늘 같은 난수로 만들어져서, 서버를 켜고 같은 말을 하면 글자 하나
        다르지 않은 답이 나옵니다(실제로 확인한 현상).
        """
        seed = self._settings.seed
        return seed if seed is not None else secrets.randbits(31)

    def screen_image(self, image: bytes, mime: str) -> dict | None:
        llm, handler = self._require_loaded()
        result = handler(
            llama=llm,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": _data_uri(image, mime)}},
                        {"type": "text", "text": IMAGE_SCREENING_PROMPT},
                    ],
                }
            ],
            stream=False,
            max_tokens=_SCREENING_MAX_TOKENS,
            temperature=0.0,
            min_p=0.0,
            repeat_penalty=1.0,
            enable_thinking=False,
            # 이미지 속 글자는 어떤 문자든 읽어야 하므로, 여기서는 특수 토큰만 막습니다.
            logits_processor=self._only_text,
        )
        return parse_image_screening(result["choices"][0]["message"]["content"] or "")
