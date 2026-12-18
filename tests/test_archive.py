from __future__ import annotations

import io
import zipfile

from core.archive import build_output_zip, read_image_zip


def make_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_read_image_zip_filters_non_images_and_keeps_paths() -> None:
    payload = make_zip(
        {
            "products/router.png": b"image-data",
            "products/readme.txt": b"ignore",
        }
    )
    items = read_image_zip(payload)
    assert len(items) == 1
    assert items[0]["name"] == "products/router.png"
    assert items[0]["output_name"] == "router.jpg"
    assert items[0]["bytes"] == b"image-data"


def test_read_image_zip_deduplicates_output_names() -> None:
    payload = make_zip({"a/router.png": b"a", "b/router.png": b"b"})
    items = read_image_zip(payload)
    assert [item["output_name"] for item in items] == ["router.jpg", "router_2.jpg"]


def test_build_output_zip_contains_manifest() -> None:
    payload = build_output_zip(
        [{"source_name": "router.png", "output_name": "router.jpg", "bytes": b"jpg-data"}]
    )
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert "processed/router.jpg" in archive.namelist()
        assert "manifest.csv" in archive.namelist()
