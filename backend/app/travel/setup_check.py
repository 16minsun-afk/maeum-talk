"""여행 기능이 왜 꺼져 있는지 알려 주기 위한 확인.

카카오 키를 넣었는데도 여행 탭이 꺼져 있으면 까닭을 찾기 어렵습니다. 자주 생기는 실수를 찾아
화면과 서버 창에 알려 줍니다.

키 값은 어디에도 내보내지 않습니다. 설정 파일(.env)에서는 '줄의 모양'만 봅니다.
"""

import re
from pathlib import Path

from ..config import Settings

# "# MAEUM_KAKAO_JS_KEY=값" 처럼, 값까지 적혀 있는데 맨 앞의 # 때문에 메모로 취급되어 무시되는 줄
_COMMENTED_KEY_LINE = re.compile(r"^\s*#+\s*MAEUM_KAKAO_(?:JS|REST_API)_KEY\s*=\s*\S")

# 화면에 보내는 까닭의 종류
COMMENTED = "commented"  # 키를 넣은 줄 맨 앞에 # 이 남아 있음
BAD_SHAPE = "bad_shape"  # 키에 띄어쓰기·따옴표 등이 섞여 모양이 다름
MISSING_ONE = "missing_one"  # 두 키 가운데 하나만 넣음

MESSAGES = {
    COMMENTED: (
        "backend 폴더의 .env 파일에 카카오 키가 적혀 있지만, 그 줄 맨 앞에 # 이 있어서 읽지 않았습니다. "
        "# 과 띄어쓰기를 지우고 저장한 뒤 서버를 다시 켜 주세요."
    ),
    BAD_SHAPE: (
        "카카오 키의 모양이 올바르지 않습니다. = 뒤에 띄어쓰기나 따옴표 없이 키만 붙여 넣었는지 확인해 주세요."
    ),
    MISSING_ONE: "카카오 키가 하나만 들어 있습니다. JavaScript 키와 REST API 키가 모두 필요합니다.",
}


def has_commented_key_line(env_file: Path | str | None) -> bool:
    """.env 에 '값은 있는데 맨 앞에 # 이 붙은' 카카오 키 줄이 있는지 봅니다. 파일이 없으면 False."""
    if env_file is None:
        return False
    try:
        text = Path(env_file).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return any(_COMMENTED_KEY_LINE.match(line) for line in text.splitlines())


def _given(secret) -> bool:
    return secret is not None and bool(secret.get_secret_value().strip())


def setup_problem(settings: Settings, env_file: Path | str | None = None) -> str | None:
    """여행 기능이 꺼져 있는 까닭. 켜져 있거나, 아직 아무 키도 넣지 않았으면 None 입니다."""
    if settings.travel_enabled:
        return None
    given = (_given(settings.kakao_js_key), _given(settings.kakao_rest_api_key))
    usable = (settings.kakao_js_key_value is not None, settings.kakao_rest_api_key_value is not None)
    if any(has and not ok for has, ok in zip(given, usable, strict=True)):
        return BAD_SHAPE
    if has_commented_key_line(env_file):
        return COMMENTED
    return MISSING_ONE if any(given) else None
