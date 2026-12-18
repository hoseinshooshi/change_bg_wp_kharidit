from __future__ import annotations

import pytest

from core.woocommerce import WooCommerceClient


def test_store_url_requires_https() -> None:
    with pytest.raises(ValueError):
        WooCommerceClient("http://example.com", "ck", "cs")


def test_client_builds_api_urls() -> None:
    client = WooCommerceClient("https://example.com/", "ck", "cs")
    assert client.wc_api == "https://example.com/wp-json/wc/v3"
    assert client.wp_api == "https://example.com/wp-json/wp/v2"
