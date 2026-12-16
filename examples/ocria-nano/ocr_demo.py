#!/usr/bin/env python3
"""Run an OCR smoke test or convert a PDF to Markdown with LiteParse."""

import argparse
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from http.client import HTTPException
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

from liteparse import LiteParse, ParseError
from PIL import Image, ImageDraw, ImageFont


SAMPLE_TITLE = "Warehouse Inventory Report"
SAMPLE_ROW = "| Shipping labels | Shelf C | 36 |"


@contextmanager
def download_pdf(url: str) -> Iterator[Path]:
    """Fetch an explicitly supplied URL into a disposable local file."""
    with TemporaryDirectory(prefix="snapdoc-ocr-") as directory:
        pdf = Path(directory) / "remote.pdf"
        with urlopen(url, timeout=30) as response, pdf.open("wb") as target:
            header = response.read(1024)
            if b"%PDF-" not in header:
                raise ValueError("URL did not return a PDF")
            target.write(header)
            copyfileobj(response, target)
            length = response.headers.get("Content-Length", "")
            if length.isascii() and length.isdecimal() and target.tell() != int(length):
                raise OSError("incomplete PDF download")
        yield pdf


def create_sample_scan(path: Path) -> None:
    """Draw the entire page into a bitmap and embed it as a one-page PDF."""
    with Image.new("RGB", (1275, 1650), "white") as page:
        draw = ImageDraw.Draw(page)
        title_font = ImageFont.load_default(size=56)
        body_font = ImageFont.load_default(size=36)
        draw.text((120, 135), SAMPLE_TITLE, font=title_font, fill="black")
        draw.text((120, 245), "Stock count for the north warehouse.", font=body_font, fill="black")

        rows = [
            ("Item", "Storage area", "Count"),
            ("Blue notebooks", "Shelf A", "24"),
            ("Packing tape", "Shelf B", "12"),
            ("Shipping labels", "Shelf C", "36"),
        ]
        edges = (120, 540, 925, 1155)
        top = 385
        row_height = 100
        for index, row in enumerate(rows):
            y = top + index * row_height
            for column, value in enumerate(row):
                left, right = edges[column : column + 2]
                draw.rectangle((left, y, right, y + row_height), outline="black", width=3)
                draw.text((left + 22, y + 26), value, font=body_font, fill="black")

        draw.text((120, 890), "Total inventory count: 72 units.", font=body_font, fill="black")
        page.save(path, format="PDF", resolution=150)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", nargs="?", help="Local PDF path or HTTP(S) URL. Omit for the smoke test.")
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output"), help="Default: output")
    args = cli.parse_args()

    smoke_test = args.pdf is None
    source = args.pdf if args.pdf is not None else str(args.output_dir / "sample-scan.pdf")
    remote = source.lower().startswith(("http://", "https://"))

    try:
        if remote:
            url_path = unquote(urlsplit(source).path).replace("\\", "/")
            stem = Path(url_path.rsplit("/", 1)[-1]).stem.strip(". ") or "document"
            local_source = download_pdf(source)
        else:
            pdf = Path(source)
            if not smoke_test and (pdf.suffix.lower() != ".pdf" or not pdf.is_file()):
                cli.error(f"expected an existing PDF file, got {pdf}")
            stem = pdf.stem
            local_source = nullcontext(pdf)
        markdown_path = args.output_dir / f"{stem}.md"
        args.output_dir.mkdir(parents=True, exist_ok=True)
        if smoke_test:
            create_sample_scan(pdf)
            with LiteParse(ocr_enabled=False, output_format="text", quiet=True) as baseline:
                if baseline.parse(str(pdf)).text.strip():
                    raise RuntimeError("Expected the sample PDF to have an empty text layer")
            print("PASS: no text extracted with OCR disabled")

        with local_source as local_pdf, LiteParse(
            ocr_enabled=True,
            ocr_backend="ocria-nano",
            output_format="markdown",
            image_mode="off",
            num_workers=1,
            quiet=True,
        ) as parser:
            markdown = parser.parse(str(local_pdf)).text

        if smoke_test:
            words = " ".join(markdown.casefold().split())
            if SAMPLE_TITLE.casefold() not in words or SAMPLE_ROW.casefold() not in words:
                raise RuntimeError("OCR did not recover the expected sample title and table row")
            print("PASS: OCRia Nano recovered the sample title and Markdown table row")

        markdown_path.write_text(markdown, encoding="utf-8")
    except (OSError, HTTPException, ParseError, RuntimeError, ValueError) as error:
        label = "remote PDF" if remote else source
        cli.exit(1, f"Error processing {label}: {error}\n")

    print(f"Wrote {markdown_path}")


if __name__ == "__main__":
    main()
