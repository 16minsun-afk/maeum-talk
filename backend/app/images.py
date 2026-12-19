"""올라온 이미지를 모델에 넘기기 좋게 다듬습니다. 모든 처리는 메모리 안에서만 합니다.

하는 일
1. 진짜 이미지인지 확인합니다(파일 이름이나 확장자를 믿지 않고 내용을 직접 열어 봅니다).
2. 휴대전화 사진의 회전 정보를 반영해 똑바로 세웁니다.
3. 너무 크면 줄입니다(모델이 쓰는 토큰과 시간을 아끼기 위해).
4. PNG로 다시 저장합니다. 이때 사진에 숨어 있던 위치(GPS)·기기 정보(EXIF)가 사라집니다.

디스크에는 아무것도 쓰지 않습니다.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

# 받을 수 있는 형식. MPO는 일부 휴대전화가 JPG 대신 만드는 형식입니다.
ALLOWED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "GIF", "BMP"}
# 펼쳤을 때 메모리를 지나치게 쓰는 이미지(압축 폭탄)를 막는 한도: 6,400만 화소
MAX_PIXELS = 64_000_000
# 줄인 뒤에도 이보다 얇으면 내용을 알아볼 수 없습니다.
MIN_SIDE = 32


class ImageError(ValueError):
    """이미지를 받을 수 없는 이유. `message` 는 사용자에게 그대로 보여 줍니다."""

    def __init__(self, message: str, status_code: int = 415) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class PreparedImage:
    data: bytes  # PNG 바이트
    width: int
    height: int
    original_format: str
    mime: str = "image/png"


def prepare_image(raw: bytes, *, max_bytes: int, max_side: int) -> PreparedImage:
    if not raw:
        raise ImageError("이미지 파일이 비어 있어요.", 422)
    if len(raw) > max_bytes:
        raise ImageError(f"이미지가 너무 커요. {max_bytes // (1024 * 1024)}MB 이하로 올려 주세요.", 413)

    try:
        image = Image.open(io.BytesIO(raw))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageError("이미지 파일을 열 수 없어요. JPG, PNG, WEBP, GIF, BMP 파일을 올려 주세요.") from exc

    with image:
        original_format = image.format or "UNKNOWN"
        if original_format not in ALLOWED_FORMATS:
            raise ImageError("지원하지 않는 이미지 형식이에요. JPG, PNG, WEBP, GIF, BMP 파일을 올려 주세요.")
        if image.width * image.height > MAX_PIXELS:
            raise ImageError("이미지의 가로세로 크기가 너무 커요. 더 작은 이미지를 올려 주세요.", 413)

        try:
            # 큰 JPG는 처음부터 작게 풀어서 빠르게 읽습니다(JPG가 아니면 아무 일도 하지 않습니다).
            image.draft("RGB", (max_side * 2, max_side * 2))
            # 움직이는 이미지(GIF 등)는 첫 장면만 씁니다.
            image.seek(0)
            # 회전 정보를 반영해 똑바로 세웁니다.
            upright = ImageOps.exif_transpose(image)
            rgb = _to_rgb(upright)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ImageError("이미지 파일이 손상되었거나 읽을 수 없어요. 다른 파일로 시도해 주세요.") from exc

    rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    if min(rgb.size) < MIN_SIDE:
        raise ImageError(
            "이미지가 너무 작거나 길쭉해서 내용을 알아보기 어려워요. 필요한 부분만 잘라서 올려 주세요.", 422
        )

    buffer = io.BytesIO()
    # EXIF 같은 부가 정보는 넘기지 않으므로 새 파일에는 그림만 남습니다.
    rgb.save(buffer, format="PNG", compress_level=1)
    return PreparedImage(
        data=buffer.getvalue(),
        width=rgb.width,
        height=rgb.height,
        original_format=original_format,
    )


def _to_rgb(image: Image.Image) -> Image.Image:
    """투명한 부분은 흰 바탕으로 채우고 RGB로 바꿉니다."""
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")
