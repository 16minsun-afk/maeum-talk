"""브라우저가 보내는 여행 요청의 모양과 검사.

지역 이름은 카카오 검색어에 들어가므로 짧고 단순한 글자만 받습니다.
'메모'는 노트북 안의 모델만 읽고, 카카오로는 보내지 않습니다.
"""

import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .planner import DEFAULT_THEME, MAX_STOPS_PER_DAY, THEME_BY_ID

# 지역 이름: 한글·영문·숫자·띄어쓰기만(예: "부산", "제주 서귀포", "강릉")
_REGION = re.compile(r"[가-힣A-Za-z0-9]+(?: [가-힣A-Za-z0-9]+)*")
_CLOCK = re.compile(r"(\d{2}):(\d{2})")
MAX_REGION_CHARS = 20

# 우리나라 둘레를 넉넉히 감싼 범위. 이 밖의 좌표는 받지 않습니다.
_LON = (124.0, 132.0)
_LAT = (33.0, 39.0)

EARLIEST_START = 5 * 60
LATEST_START = 15 * 60


def _clock_to_minutes(value: str) -> int:
    match = _CLOCK.fullmatch(value)
    if not match:
        raise ValueError("시각은 HH:MM 모양으로 적습니다.")
    minutes = int(match.group(1)) * 60 + int(match.group(2))
    if int(match.group(2)) > 59 or not EARLIEST_START <= minutes <= LATEST_START:
        raise ValueError("출발 시각은 05:00부터 15:00 사이로 정합니다.")
    return minutes


class _WithStart(BaseModel):
    mode: Literal["car", "transit", "walk"] = "car"
    start_time: str = "10:00"

    @field_validator("start_time")
    @classmethod
    def _check_start(cls, value: str) -> str:
        _clock_to_minutes(value)
        return value

    @property
    def start_minutes(self) -> int:
        return _clock_to_minutes(self.start_time)


class TravelPlanRequest(_WithStart):
    region: str = Field(max_length=MAX_REGION_CHARS * 2)
    start_date: dt.date
    days: int = Field(default=1, ge=1, le=7)
    themes: list[str] = Field(default_factory=lambda: [DEFAULT_THEME], max_length=len(THEME_BY_ID))
    pace: Literal["relaxed", "normal", "packed"] = "normal"
    note: str = Field(default="", max_length=1000)

    @field_validator("region")
    @classmethod
    def _check_region(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value or len(value) > MAX_REGION_CHARS or not _REGION.fullmatch(value):
            raise ValueError("지역 이름은 한글·영문·숫자로 20자 안에서 적습니다.")
        return value

    @field_validator("start_date")
    @classmethod
    def _check_date(cls, value: dt.date) -> dt.date:
        if not 2000 <= value.year <= 2100:
            raise ValueError("날짜가 올바르지 않습니다.")
        return value

    @field_validator("themes")
    @classmethod
    def _check_themes(cls, value: list[str]) -> list[str]:
        unique = list(dict.fromkeys(value))
        if any(theme not in THEME_BY_ID for theme in unique):
            raise ValueError("알 수 없는 관심사입니다.")
        return unique or [DEFAULT_THEME]

    @field_validator("note")
    @classmethod
    def _tidy_note(cls, value: str) -> str:
        return " ".join(value.split())


class DayStop(BaseModel):
    x: float = Field(ge=_LON[0], le=_LON[1])
    y: float = Field(ge=_LAT[0], le=_LAT[1])
    stay_minutes: int = Field(ge=0, le=600)


class TravelDayRequest(_WithStart):
    """하루 코스를 고친 뒤(장소를 빼거나 순서를 바꾼 뒤) 길과 시간표를 다시 계산해 달라는 요청.

    장소 이름은 받지 않습니다. 길찾기에는 좌표만 있으면 됩니다.
    """

    stops: list[DayStop] = Field(min_length=1, max_length=MAX_STOPS_PER_DAY)
