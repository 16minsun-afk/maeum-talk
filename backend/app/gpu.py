"""이 컴퓨터의 GPU·CPU 정보를 읽습니다.

NVIDIA 드라이버와 함께 설치되는 `nvidia-smi` 프로그램에 물어보는 방식이라
추가 패키지가 필요 없습니다. NVIDIA GPU가 없으면 None을 돌려줍니다.
"""

import subprocess
import sys
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GpuStatus:
    name: str
    memory_used_mib: int
    memory_total_mib: int

    def to_dict(self) -> dict:
        return asdict(self)


def query_gpu(timeout: float = 3.0) -> GpuStatus | None:
    """첫 번째 NVIDIA GPU의 이름과 메모리(VRAM) 사용량을 읽습니다."""
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            # 윈도우에서 검은 창이 잠깐 뜨는 것을 막습니다.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None

    lines = completed.stdout.strip().splitlines()
    if not lines:
        return None
    try:
        name, used, total = (part.strip() for part in lines[0].rsplit(",", 2))
        return GpuStatus(name=name, memory_used_mib=int(used), memory_total_mib=int(total))
    except ValueError:
        return None


def cpu_has_avx512() -> bool | None:
    """CPU가 AVX-512 명령어를 지원하는지 봅니다. 알 수 없으면 None."""
    if sys.platform == "win32":
        import ctypes

        # 41 = PF_AVX512F_INSTRUCTIONS_AVAILABLE
        return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(41))
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as cpuinfo:
            return "avx512f" in cpuinfo.read()
    except OSError:
        return None
