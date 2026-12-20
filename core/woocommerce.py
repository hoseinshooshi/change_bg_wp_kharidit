from __future__ import annotations

import ipaddress
import json
from urllib.parse import urlparse

import requests
from requests.auth import HTTPBasicAuth


class WooCommerceError(RuntimeError):
    """Raised when WooCommerce or WordPress API requests fail."""


def _validate_store_url(value: str) -> str:
    value = value.strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("آدرس فروشگاه باید کامل و با https شروع شود.")
    if parsed.username or parsed.password:
        raise ValueError("نام کاربری و رمز را داخل URL وارد نکن.")
    host = parsed.hostname or ""
    if host.lower() in {"localhost", "localhost.localdomain"}:
        raise ValueError("آدرس localhost مجاز نیست.")
    try:
        if ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback:
            raise ValueError("آدرس IP خصوصی یا محلی مجاز نیست.")
    except ValueError as exc:
        if "مجاز نیست" in str(exc):
            raise
    return value


class WooCommerceClient:
    def __init__(
        self,
        store_url: str,
        consumer_key: str,
        consumer_secret: str,
        wp_username: str = "",
        wp_application_password: str = "",
        timeout: tuple[int, int] = (20, 90),
    ) -> None:
        self.store_url = _validate_store_url(store_url)
        if not consumer_key.strip() or not consumer_secret.strip():
            raise ValueError("کلید و رمز WooCommerce الزامی است.")
        self.consumer_key = consumer_key.strip()
        self.consumer_secret = consumer_secret.strip()
        self.wp_username = wp_username.strip()
        self.wp_application_password = wp_application_password.strip().replace(" ", "")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Kharidit-Change-BG/1.0"})

    @property
    def wc_api(self) -> str:
        return f"{self.store_url}/wp-json/wc/v3"

    @property
    def wp_api(self) -> str:
        return f"{self.store_url}/wp-json/wp/v2"

    def _wc_request(self, method: str, endpoint: str, **kwargs):
        url = f"{self.wc_api}/{endpoint.lstrip('/')}"
        try:
            response = self.session.request(
                method,
                url,
                auth=HTTPBasicAuth(self.consumer_key, self.consumer_secret),
                timeout=self.timeout,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise WooCommerceError(f"ارتباط با WooCommerce برقرار نشد: {exc}") from exc
        if not response.ok:
            detail = _response_detail(response)
            raise WooCommerceError(f"خطای WooCommerce ({response.status_code}): {detail}")
        return response

    def test_connection(self) -> dict:
        response = self._wc_request("GET", "system_status", params={"_fields": "environment"})
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"connected": True}

    def get_products(self, search: str = "", max_products: int = 2000) -> list[dict]:
        products: list[dict] = []
        page = 1
        per_page = 100
        while len(products) < max_products:
            params = {"per_page": min(per_page, max_products - len(products)), "page": page}
            if search.strip():
                params["search"] = search.strip()
            response = self._wc_request("GET", "products", params=params)
            try:
                batch = response.json()
            except json.JSONDecodeError as exc:
                raise WooCommerceError("پاسخ فهرست محصولات معتبر نیست.") from exc
            if not isinstance(batch, list):
                raise WooCommerceError("ساختار پاسخ محصولات WooCommerce معتبر نیست.")
            products.extend(p for p in batch if isinstance(p, dict) and p.get("images"))
            total_pages = response.headers.get("X-WP-TotalPages")
            if total_pages and page >= int(total_pages):
                break
            if len(batch) < params["per_page"]:
                break
            page += 1
        return products

    def download_image(self, image_url: str, max_bytes: int = 35 * 1024 * 1024) -> bytes:
        parsed = urlparse(image_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise WooCommerceError("آدرس تصویر محصول باید HTTPS باشد.")
        try:
            response = self.session.get(image_url, timeout=self.timeout, stream=True)
            response.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                size += len(chunk)
                if size > max_bytes:
                    raise WooCommerceError("حجم تصویر محصول از 35 مگابایت بیشتر است.")
                chunks.append(chunk)
            return b"".join(chunks)
        except requests.RequestException as exc:
            raise WooCommerceError(f"دریافت تصویر محصول ناموفق بود: {exc}") from exc

    def upload_media(self, image_bytes: bytes, filename: str, alt_text: str = "") -> int:
        if not self.wp_username or not self.wp_application_password:
            raise WooCommerceError("برای آپلود تصویر، نام کاربری وردپرس و Application Password لازم است.")
        url = f"{self.wp_api}/media"
        extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        content_type = {
            "webp": "image/webp",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
        }.get(extension)
        if content_type is None:
            raise ValueError("فرمت فایل رسانه باید WebP، PNG یا JPEG باشد.")
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": content_type,
        }
        try:
            response = self.session.post(
                url,
                data=image_bytes,
                headers=headers,
                auth=HTTPBasicAuth(self.wp_username, self.wp_application_password),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise WooCommerceError(f"آپلود تصویر در رسانه وردپرس ناموفق بود: {exc}") from exc
        if not response.ok:
            raise WooCommerceError(f"خطای آپلود رسانه ({response.status_code}): {_response_detail(response)}")
        try:
            media = response.json()
            media_id = int(media["id"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise WooCommerceError("پاسخ آپلود رسانه، شناسه معتبر ندارد.") from exc

        if alt_text:
            try:
                self.session.post(
                    f"{self.wp_api}/media/{media_id}",
                    json={"alt_text": alt_text[:500]},
                    auth=HTTPBasicAuth(self.wp_username, self.wp_application_password),
                    timeout=self.timeout,
                )
            except requests.RequestException:
                pass
        return media_id

    def update_product_images(self, product_id: int, images: list[dict]) -> dict:
        response = self._wc_request("PUT", f"products/{int(product_id)}", json={"images": images})
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise WooCommerceError("پاسخ به‌روزرسانی محصول معتبر نیست.") from exc


def _response_detail(response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            return str(data.get("message") or data.get("code") or data)[:700]
    except (ValueError, json.JSONDecodeError):
        pass
    return (response.text or "پاسخ خالی")[:700]
