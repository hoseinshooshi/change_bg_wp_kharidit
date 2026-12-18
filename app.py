from __future__ import annotations

import hashlib
import io
from typing import Any

import streamlit as st
from PIL import Image

from core.archive import build_output_zip, read_image_zip
from core.processor import create_rembg_session, process_image

st.set_page_config(
    page_title="Change BG | Kharidit IT",
    page_icon="🖼️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def get_rembg_session(model_name: str) -> Any:
    return create_rembg_session(model_name)


def make_fingerprint(
    zip_bytes: bytes,
    background_bytes: bytes,
    model_name: str,
    output_size: int,
    object_scale: float,
    quality: int,
    add_shadow: bool,
) -> str:
    settings = repr((model_name, output_size, object_scale, quality, add_shadow)).encode("utf-8")
    return hashlib.sha256(zip_bytes + background_bytes + settings).hexdigest()


def process_uploaded_zip(
    zip_bytes: bytes,
    background_bytes: bytes,
    model_name: str,
    output_size: int,
    object_scale: float,
    quality: int,
    add_shadow: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    items = read_image_zip(zip_bytes)
    if not items:
        raise ValueError("هیچ تصویر پشتیبانی‌شده‌ای داخل فایل ZIP پیدا نشد.")

    session = get_rembg_session(model_name)
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    progress = st.progress(0.0, text="شروع پردازش تصاویر...")

    for index, item in enumerate(items, start=1):
        try:
            output_bytes = process_image(
                image_bytes=item["bytes"],
                background_bytes=background_bytes,
                session=session,
                output_size=output_size,
                object_scale=object_scale,
                quality=quality,
                add_shadow=add_shadow,
            )
            results.append(
                {
                    "source_name": item["name"],
                    "output_name": item["output_name"],
                    "bytes": output_bytes,
                }
            )
        except Exception as exc:  # noqa: BLE001 - continue processing the remaining images
            errors.append(f'{item["name"]}: {exc}')

        progress.progress(index / len(items), text=f"پردازش {index} از {len(items)}")

    progress.empty()
    return results, errors


def main() -> None:
    st.title("تغییر پس‌زمینه تصاویر محصولات خرید آی‌تی")
    st.caption("تصاویر محصولات را در قالب ZIP بارگذاری کن، پس‌زمینه دلخواهت را انتخاب کن و خروجی را به‌صورت ZIP دریافت کن.")

    with st.sidebar:
        st.header("تنظیمات خروجی")
        background_file = st.file_uploader(
            "تصویر پس‌زمینه آماده",
            type=["png", "jpg", "jpeg", "webp"],
            key="shared_background",
        )
        output_size = st.number_input(
            "اندازه خروجی (پیکسل)", min_value=512, max_value=2400, value=1200, step=100
        )
        object_scale = st.slider(
            "اندازه محصول داخل کادر", min_value=0.55, max_value=0.95, value=0.82, step=0.01
        )
        quality = st.slider("کیفیت JPEG", min_value=80, max_value=100, value=92)
        add_shadow = st.checkbox("سایه ملایم زیر محصول", value=True)
        model_name = st.selectbox("مدل حذف پس‌زمینه", options=["u2netp", "u2net"], index=0)

        background_bytes = background_file.getvalue() if background_file else None
        if background_bytes:
            try:
                with Image.open(io.BytesIO(background_bytes)) as background:
                    background.verify()
                with Image.open(io.BytesIO(background_bytes)) as background:
                    st.image(background, caption="پس‌زمینه انتخاب‌شده", use_container_width=True)
            except Exception as exc:  # noqa: BLE001
                st.error(f"فایل پس‌زمینه معتبر نیست: {exc}")
                background_bytes = None

    zip_file = st.file_uploader(
        "فایل ZIP تصاویر محصولات",
        type=["zip"],
        help="می‌توانی تصاویر را داخل پوشه‌های جداگانه قرار بدهی؛ ساختار پوشه‌ها در فایل ورودی مشکلی ایجاد نمی‌کند.",
        key="zip_input",
    )

    if not background_bytes:
        st.info("ابتدا تصویر پس‌زمینه را از پنل تنظیمات انتخاب کن.")
    if not zip_file:
        st.info("فایل ZIP حاوی تصاویر محصولات را بارگذاری کن.")

    if st.button(
        "پردازش تصاویر",
        type="primary",
        disabled=(background_bytes is None or zip_file is None),
        use_container_width=True,
    ):
        try:
            zip_bytes = zip_file.getvalue()
            fingerprint = make_fingerprint(
                zip_bytes, background_bytes or b"", model_name, int(output_size),
                float(object_scale), int(quality), add_shadow,
            )
            with st.spinner("در حال آماده‌سازی تصاویر..."):
                results, errors = process_uploaded_zip(
                    zip_bytes=zip_bytes,
                    background_bytes=background_bytes or b"",
                    model_name=model_name,
                    output_size=int(output_size),
                    object_scale=float(object_scale),
                    quality=int(quality),
                    add_shadow=add_shadow,
                )
            st.session_state["processing_result"] = {
                "fingerprint": fingerprint,
                "results": results,
                "errors": errors,
            }
        except Exception as exc:  # noqa: BLE001
            st.error(f"پردازش ZIP ناموفق بود: {exc}")

    result_data = st.session_state.get("processing_result")
    if not result_data:
        return

    current_fingerprint = None
    if zip_file is not None and background_bytes is not None:
        current_fingerprint = make_fingerprint(
            zip_file.getvalue(), background_bytes, model_name, int(output_size),
            float(object_scale), int(quality), add_shadow,
        )
    if current_fingerprint != result_data["fingerprint"]:
        st.warning("فایل ZIP یا پس‌زمینه تغییر کرده است. برای دریافت خروجی جدید، تصاویر را دوباره پردازش کن.")
        return

    results = result_data["results"]
    errors = result_data["errors"]
    st.divider()
    st.subheader("نتیجه پردازش")
    st.write(f"{len(results)} تصویر با موفقیت پردازش شد.")

    if results:
        with st.expander("پیش‌نمایش تصاویر خروجی", expanded=True):
            for start in range(0, min(len(results), 12), 4):
                columns = st.columns(4)
                for column, result in zip(columns, results[start : start + 4]):
                    with column:
                        st.image(
                            result["bytes"],
                            caption=result["source_name"],
                            use_container_width=True,
                        )

        st.download_button(
            "دانلود ZIP تصاویر پردازش‌شده",
            data=build_output_zip(results),
            file_name="kharidit_processed_images.zip",
            mime="application/zip",
            type="primary",
            use_container_width=True,
        )

    if errors:
        st.warning(f"{len(errors)} تصویر پردازش نشد.")
        with st.expander("مشاهده خطاها"):
            st.code("\n".join(errors), language="text")


if __name__ == "__main__":
    main()
