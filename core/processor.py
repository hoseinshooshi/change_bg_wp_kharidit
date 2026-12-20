from __future__ import annotations

import io
from typing import Any

from PIL import Image, ImageFilter, ImageOps


class ImageProcessingError(RuntimeError):
    """Raised when an image cannot be processed safely."""


def create_rembg_session(model_name: str = "u2netp") -> Any:
    try:
        from rembg import new_session
    except ImportError as exc:
        raise ImageProcessingError(
            "کتابخانه rembg نصب نیست. وابستگی‌های پروژه را با pip install -r requirements.txt نصب کن."
        ) from exc
    return new_session(model_name)


def _remove_background(image_bytes: bytes, session: Any) -> bytes:
    try:
        from rembg import remove
    except ImportError as exc:
        raise ImageProcessingError("کتابخانه rembg نصب نیست.") from exc
    try:
        result = remove(image_bytes, session=session, alpha_matting=False)
    except Exception as exc:  # noqa: BLE001
        raise ImageProcessingError(f"حذف پس‌زمینه ناموفق بود: {exc}") from exc
    if not isinstance(result, bytes):
        raise ImageProcessingError("خروجی مدل حذف پس‌زمینه معتبر نیست.")
    return result


def _open_image(image_bytes: bytes, label: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image = ImageOps.exif_transpose(image)
        image.load()
        return image
    except Exception as exc:  # noqa: BLE001
        raise ImageProcessingError(f"فایل {label} تصویر معتبر نیست: {exc}") from exc


def _cover_background(background: Image.Image, size: int) -> Image.Image:
    background = background.convert("RGB")
    return ImageOps.fit(
        background,
        (size, size),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    ).convert("RGBA")


def _trim_transparent_edges(image: Image.Image, threshold: int = 8) -> Image.Image:
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    mask = alpha.point(lambda value: 255 if value > threshold else 0)
    bbox = mask.getbbox()
    if bbox is None:
        raise ImageProcessingError("سوژه پس از حذف پس‌زمینه قابل تشخیص نیست.")
    return rgba.crop(bbox)


def _fit_foreground(image: Image.Image, canvas_size: int, object_scale: float) -> Image.Image:
    if not 0.2 <= object_scale <= 1.0:
        raise ValueError("object_scale باید بین 0.2 و 1 باشد.")
    max_side = max(1, int(canvas_size * object_scale))
    ratio = min(max_side / image.width, max_side / image.height)
    new_size = (max(1, round(image.width * ratio)), max(1, round(image.height * ratio)))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def _add_soft_shadow(canvas: Image.Image, foreground: Image.Image, position: tuple[int, int]) -> None:
    x, y = position
    alpha = foreground.getchannel("A")
    shadow_alpha = alpha.filter(ImageFilter.GaussianBlur(radius=max(4, round(canvas.width * 0.018))))
    shadow_alpha = shadow_alpha.point(lambda value: round(value * 0.18))

    shadow = Image.new("RGBA", foreground.size, (16, 33, 54, 0))
    shadow.putalpha(shadow_alpha)
    offset = max(4, round(canvas.width * 0.012))
    shadow_position = (x + offset, y + offset * 2)
    canvas.alpha_composite(shadow, dest=shadow_position)


def process_image(
    image_bytes: bytes,
    background_bytes: bytes,
    session: Any,
    output_size: int = 1200,
    object_scale: float = 0.82,
    quality: int = 92,
    add_shadow: bool = True,
    output_format: str = "webp",
) -> bytes:
    if output_size < 256 or output_size > 5000:
        raise ValueError("اندازه خروجی باید بین 256 تا 5000 پیکسل باشد.")
    if not 60 <= quality <= 100:
        raise ValueError("کیفیت خروجی باید بین 60 تا 100 باشد.")
    if output_format not in {"webp", "png"}:
        raise ValueError("فرمت خروجی باید webp یا png باشد.")

    background = _open_image(background_bytes, "پس‌زمینه")
    original = _open_image(image_bytes, "محصول")
    if original.width < 2 or original.height < 2:
        raise ImageProcessingError("ابعاد تصویر محصول معتبر نیست.")

    cutout_bytes = _remove_background(image_bytes, session)
    foreground = _open_image(cutout_bytes, "خروجی حذف پس‌زمینه")
    foreground = _trim_transparent_edges(foreground)
    foreground = _fit_foreground(foreground, output_size, object_scale)

    canvas = _cover_background(background, output_size)
    x = (output_size - foreground.width) // 2
    y = (output_size - foreground.height) // 2
    if add_shadow:
        _add_soft_shadow(canvas, foreground, (x, y))
    canvas.alpha_composite(foreground, dest=(x, y))

    output = io.BytesIO()
    final_image = canvas.convert("RGB")
    if output_format == "webp":
        final_image.save(
            output,
            format="WEBP",
            quality=quality,
            method=6,
        )
    else:
        final_image.save(
            output,
            format="PNG",
            optimize=True,
            compress_level=6,
        )
    return output.getvalue()
