from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Any

BACKUP_VERSION = 1


def build_backup_zip(products: list[dict[str, Any]]) -> bytes:
    """Create a portable backup of each product's original media associations.

    Original WordPress media items are not deleted during replacement, so restoring
    the old attachment IDs reattaches the existing original files without reuploading.
    """
    payload = {
        "format": "change_bg_wp_kharidit_backup",
        "version": BACKUP_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "products": [
            {
                "id": int(product["id"]),
                "name": str(product.get("name", "")),
                "images": [
                    {
                        "id": image.get("id"),
                        "src": image.get("src", ""),
                        "name": image.get("name", ""),
                        "alt": image.get("alt", ""),
                        "position": image.get("position", index),
                    }
                    for index, image in enumerate(product.get("images", []))
                ],
            }
            for product in products
        ],
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("backup.json", json.dumps(payload, ensure_ascii=False, indent=2))
    return stream.getvalue()


def read_backup_zip(data: bytes) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if "backup.json" not in archive.namelist():
                raise ValueError("فایل پشتیبان معتبر نیست؛ backup.json پیدا نشد.")
            payload = json.loads(archive.read("backup.json").decode("utf-8"))
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("فایل پشتیبان خراب یا نامعتبر است.") from exc

    if payload.get("format") != "change_bg_wp_kharidit_backup":
        raise ValueError("فرمت فایل پشتیبان متعلق به این برنامه نیست.")
    if payload.get("version") != BACKUP_VERSION:
        raise ValueError("نسخه فایل پشتیبان با این نسخه برنامه سازگار نیست.")

    products = payload.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("هیچ محصولی در فایل پشتیبان وجود ندارد.")
    for product in products:
        if not isinstance(product, dict) or not isinstance(product.get("id"), int):
            raise ValueError("اطلاعات یکی از محصولات در فایل پشتیبان معتبر نیست.")
        if not isinstance(product.get("images"), list):
            raise ValueError(f"فهرست تصاویر محصول {product.get('id')} معتبر نیست.")
    return products


def to_woocommerce_images(images: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the WooCommerce product images payload using original attachment IDs."""
    payload: list[dict[str, Any]] = []
    for image in sorted(images, key=lambda item: int(item.get("position", 0))):
        image_id = image.get("id")
        if not image_id:
            raise ValueError("یکی از تصاویر اولیه شناسه رسانه ندارد و قابل بازگردانی خودکار نیست.")
        item = {"id": int(image_id)}
        if image.get("name"):
            item["name"] = image["name"]
        if image.get("alt"):
            item["alt"] = image["alt"]
        payload.append(item)
    return payload
