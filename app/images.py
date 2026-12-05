"""Yazı görseli: doğrulama, küçültme ve meta verisiz JPEG'e dönüştürme."""

from io import BytesIO

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # Vercel istek sınırının (4,5 MB) altında
MAX_PIXELS = 40_000_000
MAX_SIDE = 1600


class ImageError(ValueError):
    pass


def to_jpeg(data: bytes, square: int | None = None) -> bytes:
    """Yeniden kodlama EXIF'i (konum bilgisi dahil) ve gömülü içeriği atar."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageError("Görsel en fazla 4 MB olabilir.")
    try:
        image = Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.width * image.height > MAX_PIXELS:
            raise ImageError("Görselin çözünürlüğü çok yüksek.")
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except ImageError:
        raise
    except Exception:
        raise ImageError("Görsel okunamadı. JPG, PNG veya WEBP yükle.") from None
    if square:  # ortadan kare kırp (avatar)
        image = ImageOps.fit(image, (square, square))
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    output = BytesIO()
    flat.save(output, "JPEG", quality=85, optimize=True)
    return output.getvalue()
