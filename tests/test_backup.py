from __future__ import annotations

from core.backup import build_backup_zip, read_backup_zip, to_woocommerce_images


def test_backup_round_trip_and_restore_payload() -> None:
    original = [
        {
            "id": 12,
            "name": "Router",
            "images": [
                {"id": 101, "src": "https://shop.test/old.jpg", "name": "router", "alt": "Router", "position": 0}
            ],
        }
    ]
    restored = read_backup_zip(build_backup_zip(original))
    assert restored[0]["id"] == 12
    assert to_woocommerce_images(restored[0]["images"]) == [{"id": 101, "name": "router", "alt": "Router"}]
