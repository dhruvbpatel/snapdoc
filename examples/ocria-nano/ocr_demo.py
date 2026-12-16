#!/usr/bin/env python3
"""Run an OCR smoke test or convert a PDF to Markdown with LiteParse."""

import argparse
from pathlib import Path

from liteparse import LiteParse, ParseError
from PIL import Image, ImageDraw, ImageFont


SAMPLE_TITLE = "Warehouse Inventory Report"
SAMPLE_ROW = "| Shipping labels | Shelf C | 36 |"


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
    cli.add_argument("pdf", nargs="?", type=Path, help="PDF to parse. Omit for the smoke test.")
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output"), help="Default: output")
    args = cli.parse_args()

    smoke_test = args.pdf is None
    if smoke_test:
        pdf = args.output_dir / "sample-scan.pdf"
    else:
        pdf = args.pdf
        if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
            cli.error(f"expected an existing PDF file, got {pdf}")

    markdown_path = args.output_dir / f"{pdf.stem}.md"
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        if smoke_test:
            create_sample_scan(pdf)
            with LiteParse(ocr_enabled=False, output_format="text", quiet=True) as baseline:
                if baseline.parse(str(pdf)).text.strip():
                    raise RuntimeError("Expected the sample PDF to have an empty text layer")
            print("PASS: no text extracted with OCR disabled")

        with LiteParse(
            ocr_enabled=True,
            ocr_backend="ocria-nano",
            output_format="markdown",
            image_mode="off",
            num_workers=1,
            quiet=True,
        ) as parser:
            markdown = parser.parse(str(pdf)).text

        if smoke_test:
            words = " ".join(markdown.casefold().split())
            if SAMPLE_TITLE.casefold() not in words or SAMPLE_ROW.casefold() not in words:
                raise RuntimeError("OCR did not recover the expected sample title and table row")
            print("PASS: OCRia Nano recovered the sample title and Markdown table row")

        markdown_path.write_text(markdown, encoding="utf-8")
    except (OSError, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Error processing {pdf}: {error}\n")

    print(f"Wrote {markdown_path}")


if __name__ == "__main__":
    main()
