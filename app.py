import tempfile
from pathlib import Path

import streamlit as st

from snapdoc import parse


def parse_upload(data, suffix, fmt, lang):
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        return parse(tmp_path, fmt=fmt, lang=lang)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


st.title("SnapDoc")

source = st.file_uploader("Source", type=["png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff", "pdf"])
fmt_label = st.radio("Output format", ["Markdown", "Plain text"])
lang = st.text_input("OCR language", value="eng")
fmt = "markdown" if fmt_label == "Markdown" else "text"

if source is not None:
    try:
        text = parse_upload(source.getvalue(), Path(source.name).suffix, fmt, lang)
    except Exception as e:
        st.error(f"Parse failed: {e}")
    else:
        if text:
            ext = ".md" if fmt == "markdown" else ".txt"
            st.markdown(text)
            st.code(text)
            st.download_button("Download", text, file_name=Path(source.name).stem + ext)
        else:
            st.warning("No text found. Try a source with better light/resolution, or set the OCR language (CLI: --lang).")
