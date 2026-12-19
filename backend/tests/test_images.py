"""올라온 이미지를 다듬는 부분(app/images.py)."""

import io

import pytest
from helpers import image_bytes
from PIL import Image

from app.images import ImageError, prepare_image

LIMITS = {"max_bytes": 10 * 1024 * 1024, "max_side": 1536}


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP", "GIF", "BMP"])
def test_common_formats_become_rgb_png(fmt):
    prepared = prepare_image(image_bytes(size=(120, 80), fmt=fmt), **LIMITS)
    assert prepared.mime == "image/png"
    assert prepared.original_format == fmt
    assert (prepared.width, prepared.height) == (120, 80)
    with _open(prepared.data) as out:
        assert out.format == "PNG" and out.mode == "RGB" and out.size == (120, 80)


def test_large_image_is_scaled_down_keeping_ratio():
    prepared = prepare_image(image_bytes(size=(3000, 1500), fmt="JPEG"), **LIMITS)
    assert (prepared.width, prepared.height) == (1536, 768)


def test_small_image_is_not_enlarged():
    prepared = prepare_image(image_bytes(size=(200, 100)), **LIMITS)
    assert (prepared.width, prepared.height) == (200, 100)


def test_location_and_device_info_are_removed():
    """휴대전화 사진에 숨어 있는 위치(GPS)·기기 정보(EXIF)가 모델에 넘어가지 않아야 합니다."""
    source = Image.new("RGB", (100, 100), "blue")
    exif = Image.Exif()
    exif[0x010F] = "SECRET-CAMERA-MAKER"  # 제조사
    exif[0x0110] = "SECRET-MODEL-123"  # 기종
    exif[0x8825] = {1: "N", 2: (37.0, 33.0, 59.0), 3: "E", 4: (126.0, 58.0, 41.0)}  # 위치(GPS)
    buffer = io.BytesIO()
    source.save(buffer, "JPEG", exif=exif)
    raw = buffer.getvalue()
    assert b"SECRET-MODEL-123" in raw, "원본에는 EXIF가 들어 있어야 합니다"
    with _open(raw) as original:
        assert original.getexif().get_ifd(0x8825), "원본에는 위치 정보가 들어 있어야 합니다"

    prepared = prepare_image(raw, **LIMITS)

    with _open(prepared.data) as out:
        assert not out.getexif(), "다듬은 이미지에는 EXIF가 없어야 합니다"
        assert "exif" not in out.info
    assert b"SECRET-MODEL-123" not in prepared.data
    assert b"SECRET-CAMERA-MAKER" not in prepared.data


def test_phone_photo_rotation_is_applied():
    """세로로 찍은 사진이 옆으로 누워 보이지 않게, 회전 정보를 반영합니다."""
    source = Image.new("RGB", (200, 100), "green")
    exif = Image.Exif()
    exif[0x0112] = 6  # "시계 방향으로 90도 돌려서 보세요"
    buffer = io.BytesIO()
    source.save(buffer, "JPEG", exif=exif)

    prepared = prepare_image(buffer.getvalue(), **LIMITS)
    assert (prepared.width, prepared.height) == (100, 200)


def test_transparent_background_becomes_white():
    prepared = prepare_image(image_bytes(size=(50, 50), color=(255, 0, 0, 0), mode="RGBA"), **LIMITS)
    with _open(prepared.data) as out:
        assert out.mode == "RGB"
        assert out.getpixel((10, 10)) == (255, 255, 255)


def test_animated_image_uses_first_frame():
    frames = [Image.new("RGB", (60, 40), color) for color in ("red", "blue", "green")]
    buffer = io.BytesIO()
    frames[0].save(buffer, "GIF", save_all=True, append_images=frames[1:], duration=100)

    prepared = prepare_image(buffer.getvalue(), **LIMITS)
    with _open(prepared.data) as out:
        assert getattr(out, "n_frames", 1) == 1
        red, green, blue = out.getpixel((5, 5))
        assert red > 200 and green < 60 and blue < 60


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"this is not an image",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"%PDF-1.7 fake pdf",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 50,  # PNG인 척하는 깨진 파일
    ],
    ids=["빈 파일", "그냥 글자", "SVG(스크립트 포함)", "PDF", "PNG인 척하는 깨진 파일"],
)
def test_non_images_are_rejected(raw):
    with pytest.raises(ImageError) as error:
        prepare_image(raw, **LIMITS)
    assert error.value.status_code in (415, 422)
    assert error.value.message


def test_truncated_image_is_rejected():
    raw = image_bytes(size=(400, 400), fmt="JPEG")
    with pytest.raises(ImageError):
        prepare_image(raw[: len(raw) // 2], **LIMITS)


def test_file_over_size_limit_is_rejected():
    raw = image_bytes(size=(64, 64))
    with pytest.raises(ImageError) as error:
        prepare_image(raw, max_bytes=len(raw) - 1, max_side=1536)
    assert error.value.status_code == 413


def test_decompression_bomb_is_rejected_before_decoding():
    """파일은 작지만 펼치면 엄청나게 큰 이미지(압축 폭탄)는 열지 않습니다."""
    raw = image_bytes(size=(9000, 9000), color=(0, 0, 0), fmt="PNG")  # 8,100만 화소, 파일은 수백 KB
    assert len(raw) < LIMITS["max_bytes"]
    with pytest.raises(ImageError) as error:
        prepare_image(raw, **LIMITS)
    assert error.value.status_code == 413


def test_extremely_thin_image_is_rejected():
    with pytest.raises(ImageError) as error:
        prepare_image(image_bytes(size=(4000, 20)), **LIMITS)
    assert error.value.status_code == 422


def test_error_message_does_not_leak_file_content():
    with pytest.raises(ImageError) as error:
        prepare_image(b"my-secret-diary-text", **LIMITS)
    assert "my-secret" not in error.value.message
