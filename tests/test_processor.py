from __future__ import annotations

import io
import sys
import types

from PIL import Image, ImageDraw

from core.processor import process_image


def to_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_process_image_composites_removed_subject_on_background(monkeypatch) -> None:
    cutout = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(cutout)
    draw.rounded_rectangle((25, 20, 75, 80), radius=8, fill=(30, 60, 90, 255))
    cutout_bytes = to_png(cutout)

    fake_rembg = types.ModuleType("rembg")
    fake_rembg.remove = lambda image_bytes, session, alpha_matting=False: cutout_bytes
    monkeypatch.setitem(sys.modules, "rembg", fake_rembg)

    product = Image.new("RGB", (100, 100), "white")
    background = Image.new("RGB", (300, 180), (220, 235, 250))
    output = process_image(
        image_bytes=to_png(product),
        background_bytes=to_png(background),
        session=object(),
        output_size=512,
        object_scale=0.8,
        add_shadow=True,
    )

    result = Image.open(io.BytesIO(output))
    assert result.format == "WEBP"
    assert result.size == (512, 512)



def test_process_image_can_explicitly_export_png(monkeypatch) -> None:
    cutout = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    ImageDraw.Draw(cutout).rectangle((20, 20, 80, 80), fill=(30, 60, 90, 255))
    cutout_bytes = to_png(cutout)

    fake_rembg = types.ModuleType("rembg")
    fake_rembg.remove = lambda image_bytes, session, alpha_matting=False: cutout_bytes
    monkeypatch.setitem(sys.modules, "rembg", fake_rembg)

    product = Image.new("RGB", (100, 100), "white")
    background = Image.new("RGB", (300, 180), (220, 235, 250))
    output = process_image(
        image_bytes=to_png(product),
        background_bytes=to_png(background),
        session=object(),
        output_size=512,
        object_scale=0.8,
        add_shadow=False,
        output_format="png",
    )

    result = Image.open(io.BytesIO(output))
    assert result.format == "PNG"
    assert result.size == (512, 512)
