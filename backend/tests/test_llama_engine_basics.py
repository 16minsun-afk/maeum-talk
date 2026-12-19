"""실제 엔진(app/engines/llama_cpp_engine.py) 가운데 모델 없이 확인할 수 있는 부분.

모델을 GPU에 올려서 하는 테스트는 tests/gpu 에 있습니다.
"""

import builtins
import importlib
import os
import sys
from pathlib import Path

import pytest
from helpers import make_settings

from app.engines import llama_cpp_engine
from app.engines.base import EngineError
from app.engines.llama_cpp_engine import (
    CUDA_RUNTIME_DLL,
    CUDA_RUNTIME_HELP,
    CUDA_RUNTIME_PACKAGE,
    LlamaCppEngine,
)

# 아래 no_real_nvidia_package 가 바꿔치기하기 전의 진짜 함수(이 함수 자체를 확인하는 테스트에서 씁니다).
real_nvidia_package_dirs = llama_cpp_engine._nvidia_package_dirs


@pytest.fixture(autouse=True)
def no_real_nvidia_package(monkeypatch):
    """이 컴퓨터에 실제로 설치된 NVIDIA 패키지가 테스트 결과를 바꾸지 않게 합니다."""
    monkeypatch.setattr(llama_cpp_engine, "_nvidia_package_dirs", lambda: [])


def fake_nvidia_package(tmp_path, *subfolders: str) -> tuple[Path, Path]:
    """pip 가 풀어 둔 것처럼 `nvidia` 폴더와 그 안의 DLL(빈 파일)을 만듭니다.

    돌려주는 값: (nvidia 폴더, DLL 이 들어 있는 폴더)
    """
    nvidia = tmp_path / "site-packages" / "nvidia"
    dll_dir = nvidia.joinpath(*subfolders)
    dll_dir.mkdir(parents=True)
    (dll_dir / CUDA_RUNTIME_DLL).write_bytes(b"")
    (dll_dir / "cublasLt64_13.dll").write_bytes(b"")
    return nvidia, dll_dir.resolve()


def test_each_reply_gets_a_new_random_seed(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path))
    seeds = {engine._pick_seed() for _ in range(20)}
    # 시드를 정해 두지 않으면 답변마다 새로 뽑습니다(서버를 켤 때마다 같은 답이 나오지 않게).
    assert len(seeds) > 15
    assert all(0 <= seed < 2**31 for seed in seeds)


def test_configured_seed_is_used_as_is(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path, seed=7))
    assert {engine._pick_seed() for _ in range(5)} == {7}


# ── pip 로 설치한 CUDA 런타임(nvidia-cublas) 찾기 ────────────────
# 실제 패키지(13.1.0.3)의 배치와, 폴더 이름이 다른 배치. 어느 쪽이든 파일 이름으로 찾아야 합니다.
@pytest.mark.parametrize("subfolders", [("cu13", "bin", "x86_64"), ("cublas", "bin")])
def test_cuda_dlls_are_found_inside_the_pip_package(tmp_path, subfolders):
    nvidia, dll_dir = fake_nvidia_package(tmp_path, *subfolders)
    assert llama_cpp_engine.find_cuda_runtime_dirs([nvidia]) == [dll_dir]


def test_no_folder_is_found_when_the_pip_package_is_missing(tmp_path):
    other_package_only = tmp_path / "site-packages" / "nvidia"
    (other_package_only / "cudnn" / "bin").mkdir(parents=True)
    (other_package_only / "cudnn" / "bin" / "cudnn64_9.dll").write_bytes(b"")

    assert llama_cpp_engine.find_cuda_runtime_dirs([other_package_only]) == []
    assert llama_cpp_engine.find_cuda_runtime_dirs([tmp_path / "does-not-exist"]) == []
    # 아무것도 넘기지 않으면 파이썬이 패키지를 찾는 곳을 봅니다(이 테스트에서는 '없음'으로 바꿔 둠).
    assert llama_cpp_engine.find_cuda_runtime_dirs() == []


@pytest.mark.parametrize("has_init_file", [False, True])
def test_nvidia_folder_is_looked_up_where_python_finds_packages(tmp_path, monkeypatch, has_init_file):
    nvidia, dll_dir = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")
    # 실제 nvidia-cublas 에는 __init__.py 가 없습니다. 여러 NVIDIA 패키지가 `nvidia` 폴더를 함께 쓰기 때문입니다
    # (파이썬에서는 이런 폴더를 '네임스페이스 패키지'라고 부릅니다). 있는 경우와 없는 경우 모두 찾아야 합니다.
    if has_init_file:
        (nvidia / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.delitem(sys.modules, "nvidia", raising=False)
    # 이 컴퓨터에 실제로 설치된 `nvidia` 폴더가 섞이지 않게, 그 폴더가 있는 곳은 찾는 목록에서 뺍니다.
    without_real_package = [entry for entry in sys.path if not (Path(entry) / "nvidia").is_dir()]
    monkeypatch.setattr(sys, "path", [str(nvidia.parent), *without_real_package])
    importlib.invalidate_caches()

    assert [folder.resolve() for folder in real_nvidia_package_dirs()] == [nvidia.resolve()]
    assert llama_cpp_engine.find_cuda_runtime_dirs(real_nvidia_package_dirs()) == [dll_dir]
    # 찾기만 하고, 패키지를 불러오지는(import) 않습니다.
    assert "nvidia" not in sys.modules


def test_nvidia_folder_lookup_returns_nothing_when_not_installed(monkeypatch):
    monkeypatch.setattr(llama_cpp_engine.importlib.util, "find_spec", lambda name: None)
    assert real_nvidia_package_dirs() == []


def test_registering_puts_the_folder_where_windows_looks_for_dlls(tmp_path, monkeypatch):
    nvidia, dll_dir = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")
    toolkit = tmp_path / "toolkit"
    added: list[str] = []
    # os.add_dll_directory 는 윈도우에만 있어서, 다른 운영체제에서도 테스트가 돌게 바꿔 둡니다.
    monkeypatch.setattr(os, "add_dll_directory", added.append, raising=False)
    monkeypatch.setenv("PATH", str(toolkit))

    assert llama_cpp_engine.register_cuda_runtime([nvidia], windows=True) == [dll_dir]
    assert added == [str(dll_dir)]
    # PATH 의 맨 앞에 넣습니다. llama-cpp-python 은 PATH 로 DLL 을 찾고,
    # 맨 앞이어야 CUDA Toolkit 이 설치된 컴퓨터에서도 pip 패키지의 파일을 먼저 찾습니다.
    assert os.environ["PATH"].split(os.pathsep) == [str(dll_dir), str(toolkit)]

    # 여러 번 불러도 한 번만 더합니다.
    assert llama_cpp_engine.register_cuda_runtime([nvidia], windows=True) == [dll_dir]
    assert added == [str(dll_dir)]
    assert os.environ["PATH"].split(os.pathsep) == [str(dll_dir), str(toolkit)]


def test_path_is_set_even_if_add_dll_directory_fails(tmp_path, monkeypatch):
    nvidia, dll_dir = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")

    def refuse(folder):
        raise OSError("안 됩니다")

    monkeypatch.setattr(os, "add_dll_directory", refuse, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert llama_cpp_engine.register_cuda_runtime([nvidia], windows=True) == [dll_dir]
    assert os.environ["PATH"].split(os.pathsep)[0] == str(dll_dir)


def test_registering_without_the_pip_package_changes_nothing(tmp_path, monkeypatch):
    added: list[str] = []
    monkeypatch.setattr(os, "add_dll_directory", added.append, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))

    # 패키지가 없으면 아무것도 건드리지 않습니다. (CUDA Toolkit 이 있으면 예전처럼 PATH 에서 찾아 씁니다.)
    assert llama_cpp_engine.register_cuda_runtime(windows=True) == []
    assert added == []
    assert os.environ["PATH"] == str(tmp_path)


def test_registering_does_nothing_outside_windows(tmp_path, monkeypatch):
    nvidia, _ = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")
    monkeypatch.setenv("PATH", str(tmp_path))

    assert llama_cpp_engine.register_cuda_runtime([nvidia], windows=False) == []
    assert os.environ["PATH"] == str(tmp_path)


# ── GPU 실행 파일을 불러오지 못했을 때의 안내 ──────────────────
def test_cuda_runtime_is_looked_up_on_path(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    cuda = tmp_path / "cuda" / "bin"
    empty.mkdir()
    cuda.mkdir(parents=True)

    monkeypatch.setenv("PATH", str(empty))
    assert llama_cpp_engine.cuda_runtime_on_path() is False
    assert llama_cpp_engine.cuda_runtime_available() is False

    (cuda / CUDA_RUNTIME_DLL).write_bytes(b"")
    monkeypatch.setenv("PATH", os.pathsep.join([str(empty), str(cuda)]))
    assert llama_cpp_engine.cuda_runtime_on_path() is True
    assert llama_cpp_engine.cuda_runtime_available() is True


def test_cuda_runtime_in_the_pip_package_counts_as_available(tmp_path, monkeypatch):
    nvidia, _ = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(llama_cpp_engine, "_nvidia_package_dirs", lambda: [nvidia])

    assert llama_cpp_engine.cuda_runtime_on_path() is False
    assert llama_cpp_engine.cuda_runtime_available() is True


def test_missing_cuda_runtime_is_explained_in_plain_words(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    message = llama_cpp_engine.explain_library_failure(
        RuntimeError("Failed to load shared library"), windows=True
    )
    assert message == CUDA_RUNTIME_HELP
    # 무엇이 없는지, 무엇을 하면 되는지가 들어 있어야 합니다.
    assert CUDA_RUNTIME_DLL in message
    assert CUDA_RUNTIME_PACKAGE in message
    assert "setup.cmd" in message
    assert "requirements-gpu.txt" in message
    # 이제 CUDA Toolkit 을 따로 설치하라고 하지 않습니다.
    assert "Toolkit" not in message


def test_other_library_failures_suggest_reinstalling(tmp_path, monkeypatch):
    (tmp_path / CUDA_RUNTIME_DLL).write_bytes(b"")
    monkeypatch.setenv("PATH", str(tmp_path))
    with_cuda_on_path = llama_cpp_engine.explain_library_failure(RuntimeError("boom"), windows=True)
    not_windows = llama_cpp_engine.explain_library_failure(OSError("boom"), windows=False)

    nvidia, _ = fake_nvidia_package(tmp_path, "cu13", "bin", "x86_64")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(llama_cpp_engine, "_nvidia_package_dirs", lambda: [nvidia])
    with_pip_package = llama_cpp_engine.explain_library_failure(RuntimeError("boom"), windows=True)

    for message in (with_cuda_on_path, not_windows, with_pip_package):
        assert message != CUDA_RUNTIME_HELP
        assert "requirements-gpu.txt" in message


def fake_model_files(tmp_path):
    settings = make_settings(tmp_path)
    settings.models_dir.mkdir(parents=True)
    settings.gguf_path.write_bytes(b"not a real model")
    settings.mmproj_path.write_bytes(b"not a real model")
    return settings


def test_load_turns_a_library_failure_into_a_readable_error(tmp_path, monkeypatch):
    settings = fake_model_files(tmp_path)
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


def test_load_registers_the_cuda_runtime_before_loading_llama_cpp(tmp_path, monkeypatch):
    settings = fake_model_files(tmp_path)
    order: list[str] = []
    real_import = builtins.__import__

    def register():
        order.append("CUDA 런타임 등록")
        return []

    def recording_import(name, *args, **kwargs):
        if name == "llama_cpp" or name.startswith("llama_cpp."):
            order.append("llama_cpp 불러오기")
            raise ImportError("이 테스트에서는 여기서 멈춥니다")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(llama_cpp_engine, "register_cuda_runtime", register)
    monkeypatch.setattr(builtins, "__import__", recording_import)
    with pytest.raises(EngineError):
        LlamaCppEngine(settings).load()
    # 순서가 바뀌면 llama.dll 이 cublas64_13.dll 을 찾지 못해 불러오기에 실패합니다.
    assert order == ["CUDA 런타임 등록", "llama_cpp 불러오기"]
