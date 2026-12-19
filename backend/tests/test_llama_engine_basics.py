"""실제 엔진(app/engines/llama_cpp_engine.py) 가운데 모델 없이 확인할 수 있는 부분.

모델을 GPU에 올려서 하는 테스트는 tests/gpu 에 있습니다.
"""

import builtins
import os

import pytest
from helpers import make_settings

from app.engines import llama_cpp_engine
from app.engines.base import EngineError
from app.engines.llama_cpp_engine import CUDA_RUNTIME_DLL, CUDA_RUNTIME_HELP, LlamaCppEngine


def test_each_reply_gets_a_new_random_seed(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path))
    seeds = {engine._pick_seed() for _ in range(20)}
    # 시드를 정해 두지 않으면 답변마다 새로 뽑습니다(서버를 켤 때마다 같은 답이 나오지 않게).
    assert len(seeds) > 15
    assert all(0 <= seed < 2**31 for seed in seeds)


def test_configured_seed_is_used_as_is(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path, seed=7))
    assert {engine._pick_seed() for _ in range(5)} == {7}


# ── GPU 실행 파일을 불러오지 못했을 때의 안내 ──────────────────
def test_cuda_runtime_is_looked_up_on_path(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    cuda = tmp_path / "cuda" / "bin"
    empty.mkdir()
    cuda.mkdir(parents=True)

    monkeypatch.setenv("PATH", str(empty))
    assert llama_cpp_engine.cuda_runtime_on_path() is False

    (cuda / CUDA_RUNTIME_DLL).write_bytes(b"")
    monkeypatch.setenv("PATH", os.pathsep.join([str(empty), str(cuda)]))
    assert llama_cpp_engine.cuda_runtime_on_path() is True


def test_missing_cuda_runtime_is_explained_in_plain_words(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    message = llama_cpp_engine.explain_library_failure(
        RuntimeError("Failed to load shared library"), windows=True
    )
    assert message == CUDA_RUNTIME_HELP
    # 무엇이 없는지, 무엇을 설치하면 되는지가 들어 있어야 합니다.
    assert CUDA_RUNTIME_DLL in message
    assert "CUDA Toolkit 13" in message


def test_other_library_failures_suggest_reinstalling(tmp_path, monkeypatch):
    (tmp_path / CUDA_RUNTIME_DLL).write_bytes(b"")
    monkeypatch.setenv("PATH", str(tmp_path))
    with_cuda = llama_cpp_engine.explain_library_failure(RuntimeError("boom"), windows=True)
    not_windows = llama_cpp_engine.explain_library_failure(OSError("boom"), windows=False)
    for message in (with_cuda, not_windows):
        assert message != CUDA_RUNTIME_HELP
        assert "requirements-gpu.txt" in message


def test_load_turns_a_library_failure_into_a_readable_error(tmp_path, monkeypatch):
    settings = make_settings(tmp_path)
    settings.models_dir.mkdir(parents=True)
    settings.gguf_path.write_bytes(b"not a real model")
    settings.mmproj_path.write_bytes(b"not a real model")

    real_import = builtins.__import__

    def failing_import(name, *args, **kwargs):
        # llama-cpp-python 은 필요한 파일(예: CUDA 런타임)을 못 찾으면 불러올 때 RuntimeError 를 냅니다.
        if name == "llama_cpp" or name.startswith("llama_cpp."):
            raise RuntimeError("Failed to load shared library 'llama.dll'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", failing_import)
    with pytest.raises(EngineError) as error:
        LlamaCppEngine(settings).load()
    # 알아보기 어려운 영어 오류 대신, 무엇을 하면 되는지 알려 주는 문구가 나갑니다.
    assert str(error.value).startswith("GPU 실행")
    assert "Failed to load" not in str(error.value)
