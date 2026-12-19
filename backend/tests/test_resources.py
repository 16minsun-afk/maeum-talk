"""화면에 보여 주는 안내 문구와 상담 전화 목록(app/safety/resources.py) 테스트."""

from app.safety.resources import DISCLAIMER, HOTLINES, VERIFIED_ON, public_resources


def test_disclaimer_says_it_does_not_replace_professional_help():
    assert "전문 상담이나 진료를 대신하지 않습니다" in DISCLAIMER
    assert "109" in DISCLAIMER and "119" in DISCLAIMER


def test_hotline_list_is_well_formed():
    ids = [hotline.id for hotline in HOTLINES]
    assert len(ids) == len(set(ids)), "상담 전화의 id가 겹치면 안 됩니다"
    # 가장 먼저 안내하는 번호는 자살예방상담전화 109 입니다.
    assert HOTLINES[0].phone == "109"
    for hotline in HOTLINES:
        assert hotline.name and hotline.hours and hotline.description
        assert hotline.tel.isdigit(), f"전화 걸기 번호는 숫자만: {hotline.tel}"
        assert hotline.tel in hotline.phone.replace("-", ""), "화면의 번호와 전화 걸기 번호가 달라요"
        assert hotline.source_url.startswith("https://"), "번호를 확인한 공식 출처가 있어야 합니다"
    # 번호를 확인한 날짜는 YYYY-MM-DD 모양
    year, month, day = VERIFIED_ON.split("-")
    assert len(year) == 4 and len(month) == 2 and len(day) == 2


def test_public_resources_has_everything_the_screen_needs():
    resources = public_resources()
    assert resources["disclaimer"] == DISCLAIMER
    assert "저장" in resources["privacy"]
    assert resources["crisis"]["headline"] and resources["crisis"]["body"]
    assert [hotline["phone"] for hotline in resources["hotlines"]] == [hotline.phone for hotline in HOTLINES]
    assert resources["verified_on"] == VERIFIED_ON
