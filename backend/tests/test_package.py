"""가장 기본적인 확인: 백엔드 패키지가 불러와지고 버전이 올바른 모양인지 봅니다."""

import re

import app


def test_version_looks_like_a_version_number():
    # 예: 0.1.0
    assert re.fullmatch(r"\d+\.\d+\.\d+", app.__version__)
