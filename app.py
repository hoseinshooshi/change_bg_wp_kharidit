from __future__ import annotations

import hashlib
import io
import re
from typing import Any

import streamlit as st
from PIL import Image

from core.archive import build_output_zip, read_image_zip
from core.backup import build_backup_zip, read_backup_zip, to_woocommerce_images
from core.processor import create_rembg_session, process_image
from core.woocommerce import WooCommerceClient

st.set_page_config(
    page_title="Change BG | Kharidit IT",
    page_icon="🖼️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def get_rembg_session(model_name: str) -> Any:
    return create_rembg_session(model_name)


def process_batch(
    items: list[dict[str, Any]],
    background_bytes: bytes,
    model_name: str,
    output_size: int,
    object_scale: float,
    quality: int,
    add_shadow: bool,
    output_format: str = "webp",
    progress_label: str = "تصویر",
) -> tuple[list[dict[str, Any]], list[str]]:
    session = get_rembg_session(model_name)
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    progress = st.progress(0.0, text="شروع پردازش تصاویر...")
    for index, item in enumerate(items, start=1):
        try:
            processed = process_image(
                image_bytes=item["bytes"],
                background_bytes=background_bytes,
                session=session,
                output_size=output_size,
                object_scale=object_scale,
                quality=quality,
                add_shadow=add_shadow,
                output_format=output_format,
            )
            results.append({**item, "processed_bytes": processed})
        except Exception as exc:  # noqa: BLE001
            errors.append(f'{item.get("name", item.get("source_name", "image"))}: {exc}')
        progress.progress(index / max(1, len(items)), text=f"{progress_label} {index} از {len(items)}")
    progress.empty()
    return results, errors


def render_preview(results: list[dict[str, Any]], limit: int = 20) -> None:
    with st.expander("پیش‌نمایش قبل از جایگزینی", expanded=True):
        st.caption(f"نمایش حداکثر {min(limit, len(results))} مورد اول از {len(results)} تصویر پردازش‌شده")
        for start in range(0, min(len(results), limit), 2):
            columns = st.columns(2)
            for column, item in zip(columns, results[start : start + 2]):
                with column:
                    st.markdown(f"**{item.get('product_name', item.get('source_name', item.get('name', 'تصویر')))}**")
                    old_image = item.get("original_bytes")
                    if old_image:
                        st.image(old_image, caption="تصویر فعلی", use_container_width=True)
                    st.image(item["processed_bytes"], caption="پس‌زمینه جدید", use_container_width=True)


def build_client(prefix: str = "wc") -> WooCommerceClient:
    return WooCommerceClient(
        store_url=st.session_state.get(f"{prefix}_store_url", ""),
        consumer_key=st.session_state.get(f"{prefix}_consumer_key", ""),
        consumer_secret=st.session_state.get(f"{prefix}_consumer_secret", ""),
        wp_username=st.session_state.get(f"{prefix}_wp_username", ""),
        wp_application_password=st.session_state.get(f"{prefix}_wp_app_password", ""),
    )


def credentials_form(prefix: str, need_wp_upload: bool = True) -> None:
    st.text_input("آدرس فروشگاه (HTTPS)", key=f"{prefix}_store_url", placeholder="https://example.com")
    st.text_input("WooCommerce Consumer Key", key=f"{prefix}_consumer_key", type="password")
    st.text_input("WooCommerce Consumer Secret", key=f"{prefix}_consumer_secret", type="password")
    if need_wp_upload:
        st.text_input("نام کاربری وردپرس", key=f"{prefix}_wp_username")
        st.text_input("WordPress Application Password", key=f"{prefix}_wp_app_password", type="password")
        st.caption("کلیدهای WooCommerce باید دسترسی Read/Write داشته باشند؛ Application Password برای آپلود رسانه استفاده می‌شود.")


def process_zip_tab(background_bytes: bytes | None, settings: tuple[Any, ...]) -> None:
    st.subheader("پردازش گروهی ZIP")
    zip_file = st.file_uploader("فایل ZIP تصاویر محصولات", type=["zip"], key="zip_input")
    if st.button("پردازش ZIP", key="process_zip", type="primary", disabled=not (zip_file and background_bytes)):
        try:
            items = read_image_zip(zip_file.getvalue(), output_format=settings[-1])
            if not items:
                raise ValueError("هیچ تصویر پشتیبانی‌شده‌ای داخل فایل ZIP پیدا نشد.")
            results, errors = process_batch(items, background_bytes or b"", *settings)
            st.session_state["zip_results"] = results
            st.session_state["zip_errors"] = errors
        except Exception as exc:  # noqa: BLE001
            st.error(f"پردازش ZIP ناموفق بود: {exc}")

    results = st.session_state.get("zip_results", [])
    errors = st.session_state.get("zip_errors", [])
    if results:
        st.success(f"{len(results)} تصویر با موفقیت پردازش شد.")
        render_preview(results)
        download_items = [
            {"source_name": item["name"], "output_name": item["output_name"], "bytes": item["processed_bytes"]}
            for item in results
        ]
        st.download_button(
            "دانلود ZIP تصاویر پردازش‌شده",
            data=build_output_zip(download_items),
            file_name="kharidit_processed_images.zip",
            mime="application/zip",
            type="primary",
        )
    if errors:
        st.warning(f"{len(errors)} تصویر پردازش نشد.")
        with st.expander("مشاهده خطاها"):
            st.code("\n".join(errors))


def process_woocommerce_tab(background_bytes: bytes | None, settings: tuple[Any, ...]) -> None:
    st.subheader("اتصال مستقیم به WooCommerce")
    credentials_form("wc", need_wp_upload=True)
    search = st.text_input("جست‌وجوی محصول (اختیاری)", key="wc_search")
    max_products = st.number_input("حداکثر تعداد محصولات", min_value=1, max_value=5000, value=1000, step=100)

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("اتصال و دریافت محصولات", key="wc_fetch", use_container_width=True):
            try:
                client = build_client("wc")
                with st.spinner("در حال دریافت محصولات از WooCommerce..."):
                    products = client.get_products(search=search, max_products=int(max_products))
                products = [p for p in products if p.get("images")]
                st.session_state["wc_products"] = products
                st.session_state.pop("wc_processed", None)
                st.session_state.pop("wc_apply_result", None)
                st.session_state.pop("wc_selected_ids", None)
                st.session_state["wc_backup_confirm"] = False
                st.success(f"اتصال موفق؛ {len(products)} محصول دارای تصویر پیدا شد.")
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
    with col_b:
        if st.button("پاک کردن فهرست دریافت‌شده", key="wc_clear", use_container_width=True):
            st.session_state.pop("wc_products", None)
            st.session_state.pop("wc_processed", None)
            st.session_state.pop("wc_apply_result", None)
            st.session_state.pop("wc_selected_ids", None)
            st.session_state["wc_backup_confirm"] = False
            st.rerun()

    products = st.session_state.get("wc_products", [])
    if not products:
        st.info("ابتدا به فروشگاه متصل شو و فهرست محصولات را دریافت کن.")
        return

    st.write(f"**{len(products)} محصول** دارای تصویر دریافت شده است.")
    labels = {str(p["id"]): f'{p.get("name", "بدون نام")} — ID: {p["id"]}' for p in products}
    selected_ids = st.multiselect(
        "محصولاتی که باید پردازش شوند",
        options=list(labels),
        default=list(labels),
        format_func=lambda value: labels[value],
        key="wc_selected_ids",
    )

    if st.button(
        "دریافت تصاویر و پردازش",
        key="wc_process",
        type="primary",
        disabled=(not background_bytes or not selected_ids),
    ):
        st.session_state.pop("wc_apply_result", None)
        st.session_state["wc_backup_confirm"] = False
        client = build_client("wc")
        selected = [p for p in products if str(p["id"]) in selected_ids]
        work_items: list[dict[str, Any]] = []
        product_backup: list[dict[str, Any]] = []
        download_errors: list[str] = []
        progress = st.progress(0.0, text="دریافت تصاویر محصولات...")
        image_total = sum(len(p.get("images", [])) for p in selected)
        done = 0
        for product in selected:
            old_images = []
            for position, image in enumerate(product.get("images", [])):
                old_images.append(
                    {
                        "id": image.get("id"),
                        "src": image.get("src", ""),
                        "name": image.get("name", ""),
                        "alt": image.get("alt", ""),
                        "position": image.get("position", position),
                    }
                )
                try:
                    original = client.download_image(image.get("src", ""))
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", image.get("name") or f"product-{product['id']}-{position}")
                    work_items.append(
                        {
                            "name": safe_name,
                            "product_id": int(product["id"]),
                            "product_name": product.get("name", ""),
                            "position": int(image.get("position", position)),
                            "source_image_id": image.get("id"),
                            "source_url": image.get("src", ""),
                            "alt": image.get("alt", ""),
                            "original_bytes": original,
                            "bytes": original,
                            "output_name": f"product-{product['id']}-image-{position + 1}.{settings[-1]}",
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    download_errors.append(f"{product.get('name')} / image {position + 1}: {exc}")
                done += 1
                progress.progress(done / max(1, image_total), text=f"دریافت تصویر {done} از {image_total}")
            product_backup.append({"id": int(product["id"]), "name": product.get("name", ""), "images": old_images})
        progress.empty()

        if work_items:
            processed, processing_errors = process_batch(work_items, background_bytes or b"", *settings, progress_label="تصویر")
        else:
            processed, processing_errors = [], ["هیچ تصویری برای پردازش دریافت نشد."]
        grouped = {int(p["id"]): p for p in product_backup}
        expected_counts = {int(p["id"]): len(p.get("images", [])) for p in selected}
        processed_counts: dict[int, int] = {}
        for item in processed:
            pid = int(item["product_id"])
            processed_counts[pid] = processed_counts.get(pid, 0) + 1

        # Never replace a product gallery partially: every source image must be ready.
        ready_ids = {
            pid for pid, expected in expected_counts.items()
            if expected > 0 and processed_counts.get(pid, 0) == expected
        }
        skipped_ids = set(expected_counts) - ready_ids
        for pid in sorted(skipped_ids):
            processing_errors.append(
                f"Product ID {pid}: جایگزینی رد شد؛ همه تصاویر این محصول با موفقیت پردازش نشدند."
            )
        processed = [item for item in processed if int(item["product_id"]) in ready_ids]
        backup_products = [grouped[pid] for pid in sorted(ready_ids) if pid in grouped]
        st.session_state["wc_processed"] = {
            "results": processed,
            "errors": download_errors + processing_errors,
            "backup_products": backup_products,
            "selected_ids": sorted(ready_ids),
            "skipped_ids": sorted(skipped_ids),
        }

    result = st.session_state.get("wc_processed")
    if not result:
        return

    results = result["results"]
    errors = result["errors"]
    backup_data = build_backup_zip(result["backup_products"]) if result["backup_products"] else None
    if results:
        st.success(f"{len(results)} تصویر آماده جایگزینی است.")
        st.download_button(
            "دانلود فایل پشتیبان تصاویر فعلی",
            data=backup_data,
            file_name="kharidit_woocommerce_backup.zip",
            mime="application/zip",
            key="wc_download_backup",
        )
        render_preview(results, limit=24)
        st.warning("تا پیش از تأیید نهایی، هیچ تصویری در فروشگاه تغییر نمی‌کند. فایل پشتیبان را دانلود و نگهداری کن.")
        backup_confirmed = st.checkbox("فایل پشتیبان را دانلود کرده‌ام و نگهداری می‌کنم.", key="wc_backup_confirm")
        apply = st.button(
            "تأیید و جایگزینی تصاویر در WooCommerce",
            type="primary",
            key="wc_apply",
            disabled=(not backup_confirmed or bool(st.session_state.get("wc_apply_result"))),
        )
        if apply:
            try:
                client = build_client("wc")
                by_product: dict[int, list[dict[str, Any]]] = {}
                for item in results:
                    by_product.setdefault(int(item["product_id"]), []).append(item)
                success_count = 0
                failures: list[str] = []
                progress = st.progress(0.0, text="آپلود و جایگزینی تصاویر...")
                for index, (product_id, image_items) in enumerate(by_product.items(), start=1):
                    try:
                        image_payload = []
                        for item in sorted(image_items, key=lambda x: int(x["position"])):
                            media_id = client.upload_media(
                                item["processed_bytes"],
                                item["output_name"],
                                item.get("alt", ""),
                            )
                            image_payload.append({"id": media_id, "position": int(item["position"])})
                        client.update_product_images(product_id, image_payload)
                        success_count += 1
                    except Exception as exc:  # noqa: BLE001
                        failures.append(f"Product ID {product_id}: {exc}")
                    progress.progress(index / len(by_product), text=f"محصول {index} از {len(by_product)}")
                progress.empty()
                st.session_state["wc_apply_result"] = {"success": success_count, "failures": failures}
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))

    apply_result = st.session_state.get("wc_apply_result")
    if apply_result:
        st.success(f"تصاویر {apply_result['success']} محصول با موفقیت جایگزین شدند.")
        if apply_result["failures"]:
            st.error("برخی محصولات به‌روزرسانی نشدند:")
            st.code("\n".join(apply_result["failures"]))
        st.info("برای بازگردانی، فایل پشتیبان را در زبانه «بازگردانی» بارگذاری کن.")
    if errors:
        with st.expander(f"خطاهای دریافت یا پردازش ({len(errors)})"):
            st.code("\n".join(errors))


def restore_tab() -> None:
    st.subheader("بازگردانی تصاویر قبلی")
    credentials_form("restore", need_wp_upload=False)
    backup_file = st.file_uploader("فایل پشتیبان ZIP", type=["zip"], key="restore_backup")
    if backup_file:
        try:
            backup_products = read_backup_zip(backup_file.getvalue())
            st.success(f"{len(backup_products)} محصول در فایل پشتیبان شناسایی شد.")
            st.caption("تصاویر قبلی در رسانه وردپرس حذف نمی‌شوند؛ بازگردانی، شناسه فایل‌های اصلی را دوباره به محصولات متصل می‌کند.")
            if st.button("بازگردانی تصاویر در WooCommerce", type="primary", key="restore_apply"):
                client = build_client("restore")
                success = 0
                failures: list[str] = []
                progress = st.progress(0.0, text="در حال بازگردانی تصاویر...")
                for index, product in enumerate(backup_products, start=1):
                    try:
                        payload = to_woocommerce_images(product["images"])
                        client.update_product_images(int(product["id"]), payload)
                        success += 1
                    except Exception as exc:  # noqa: BLE001
                        failures.append(f"{product.get('name')} (ID {product['id']}): {exc}")
                    progress.progress(index / len(backup_products), text=f"محصول {index} از {len(backup_products)}")
                progress.empty()
                st.session_state["restore_result"] = {"success": success, "failures": failures}
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))

    result = st.session_state.get("restore_result")
    if result:
        st.success(f"تصاویر اصلی {result['success']} محصول بازگردانی شدند.")
        if result["failures"]:
            st.error("برخی محصولات بازگردانی نشدند:")
            st.code("\n".join(result["failures"]))


def main() -> None:
    st.title("تغییر پس‌زمینه تصاویر محصولات خرید آی‌تی")
    st.caption("پردازش گروهی تصاویر، اتصال مستقیم WooCommerce، پیش‌نمایش، پشتیبان‌گیری و بازگردانی")

    with st.sidebar:
        st.header("پس‌زمینه و تنظیمات مشترک")
        background_file = st.file_uploader(
            "تصویر پس‌زمینه دلخواه",
            type=["png", "jpg", "jpeg", "webp"],
            key="shared_background",
        )
        output_size = st.number_input("اندازه خروجی (پیکسل)", min_value=512, max_value=2400, value=1200, step=100)
        object_scale = st.slider("اندازه محصول داخل کادر", min_value=0.55, max_value=0.95, value=0.82, step=0.01)
        quality = st.slider(
            "کیفیت فشرده‌سازی WebP",
            min_value=80,
            max_value=100,
            value=92,
            help="این مقدار فقط برای WebP استفاده می‌شود؛ خروجی PNG بدون افت کیفیت ذخیره می‌شود.",
        )
        output_format = st.selectbox(
            "فرمت خروجی",
            options=["webp", "png"],
            index=0,
            format_func=lambda value: "WebP (پیش‌فرض)" if value == "webp" else "PNG",
        )
        add_shadow = st.checkbox("سایه ملایم زیر محصول", value=True)
        model_name = st.selectbox("مدل حذف پس‌زمینه", options=["u2netp", "u2net"], index=0)

        background_bytes = background_file.getvalue() if background_file else None
        if background_bytes:
            try:
                with Image.open(io.BytesIO(background_bytes)) as image:
                    image.verify()
                with Image.open(io.BytesIO(background_bytes)) as image:
                    st.image(image, caption="پس‌زمینه انتخاب‌شده", use_container_width=True)
            except Exception as exc:  # noqa: BLE001
                st.error(f"فایل پس‌زمینه معتبر نیست: {exc}")
                background_bytes = None

    settings = (model_name, int(output_size), float(object_scale), int(quality), bool(add_shadow), output_format)
    if not background_bytes:
        st.info("برای شروع، تصویر پس‌زمینه را از پنل سمت راست انتخاب کن.")

    zip_tab, wc_tab, restore_tab_panel = st.tabs(
        ["پردازش ZIP", "اتصال WooCommerce", "بازگردانی پشتیبان"]
    )
    with zip_tab:
        process_zip_tab(background_bytes, settings)
    with wc_tab:
        process_woocommerce_tab(background_bytes, settings)
    with restore_tab_panel:
        restore_tab()


if __name__ == "__main__":
    main()
