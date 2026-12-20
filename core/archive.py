from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import PurePosixPath
from typing import Any

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 700 * 1024 * 1024
MAX_IMAGE_BYTES = 35 * 1024 * 1024


def _safe_stem(filename: str) -> str:
    stem = PurePosixPath(filename).stem
    stem = re.sub(r"[^\w.-]+", "_", stem, flags=re.UNICODE).strip("._")
    return stem[:100] or "product-image"


def read_image_zip(zip_bytes: bytes, output_format: str = "webp") -> list[dict[str, Any]]:
    output_format = output_format.lower().lstrip(".")
    if output_format not in {"webp", "png"}:
        raise ValueError("فرمت خروجی باید webp یا png باشد.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("فایل ZIP خراب یا نامعتبر است.") from exc

    items: list[dict[str, Any]] = []
    total_size = 0
    used_names: dict[str, int] = {}

    with archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            path = PurePosixPath(entry.filename)
            if path.name.startswith(".") or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if path.is_absolute() or ".." in path.parts:
                continue

            total_size += entry.file_size
            if total_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise ValueError("حجم تصاویر فشرده‌شده بیش از حد مجاز است.")
            if entry.file_size == 0:
                continue
            if entry.file_size > MAX_IMAGE_BYTES:
                raise ValueError(f"حجم تصویر {entry.filename} از 35 مگابایت بیشتر است.")

            raw = archive.read(entry)
            stem = _safe_stem(entry.filename)
            key = stem.casefold()
            used_names[key] = used_names.get(key, 0) + 1
            suffix = f"_{used_names[key]}" if used_names[key] > 1 else ""
            items.append(
                {
                    "name": entry.filename,
                    "output_name": f"{stem}{suffix}.{output_format}",
                    "bytes": raw,
                }
            )
    return items


def build_output_zip(results: list[dict[str, Any]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        manifest = io.StringIO(newline="")
        writer = csv.writer(manifest)
        writer.writerow(["source_name", "output_name"])
        for result in results:
            archive.writestr(f"processed/{result['output_name']}", result["bytes"])
            writer.writerow([result["source_name"], result["output_name"]])
        archive.writestr("manifest.csv", manifest.getvalue().encode("utf-8-sig"))
    return buffer.getvalue()
