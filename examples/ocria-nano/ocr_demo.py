#!/usr/bin/env python3
"""Run an OCR smoke test or convert a PDF to Markdown with LiteParse."""

import argparse
import json
from http.client import HTTPException
from pathlib import Path
from time import perf_counter

from liteparse import LiteParse, ParseError
from PIL import Image, ImageDraw, ImageFont

from ocr_profile import BACKENDS, BACKEND_NAMES, DPI, compare_pdfs
from pdf_source import add_pages_option, open_pdf, parse_pdf, status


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


def check_smoke_output(markdown: str, backend: str) -> None:
    words = " ".join(markdown.casefold().split())
    if SAMPLE_TITLE.casefold() not in words:
        raise RuntimeError("OCR did not recover the expected sample title")
    if backend == "ocria-nano":
        if SAMPLE_ROW.casefold() not in words:
            raise RuntimeError("OCR did not recover the expected Markdown table row")
        print("PASS: OCRia Nano recovered the sample title and Markdown table row")
    else:
        print("PASS: Tesseract recovered the sample title")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", nargs="?", help="Local PDF path or HTTP(S) URL. Omit for the smoke test.")
    cli.add_argument("--backend", choices=(*BACKENDS, "both"), default="ocria-nano")
    cli.add_argument("--runs", type=int, help="Timed runs per backend with --backend both (default: 3)")
    add_pages_option(cli)
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output"), help="Default: output")
    args = cli.parse_args()
    if args.runs is not None and (args.runs < 1 or args.backend != "both"):
        cli.error("--runs requires a positive integer and --backend both")

    smoke_test = args.pdf is None
    source = args.output_dir / "sample-scan.pdf" if smoke_test else args.pdf
    try:
        if smoke_test:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            create_sample_scan(source)
        with open_pdf(source) as pdf:
            status(f"PDF loaded {pdf.name} ({pdf.stat().st_size:,} bytes)")
            if smoke_test:
                with LiteParse(ocr_enabled=False, output_format="text", quiet=True) as baseline:
                    if baseline.parse(str(pdf)).text.strip():
                        raise RuntimeError("Expected the sample PDF to have an empty text layer")
                print("PASS: no text extracted with OCR disabled")

            if args.backend == "both":
                profile = compare_pdfs(
                    [pdf], runs=args.runs or 3, warmup=True, output_dir=args.output_dir,
                    keep_headers_footers=False, target_pages=args.target_pages,
                )
                for result in profile["backends"].values():
                    result["files"][0]["pdf"] = pdf.name
                timings_path = args.output_dir / "timings.json"
                timings_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
                if smoke_test:
                    markdown_path = args.output_dir / "ocria-nano" / f"{pdf.stem}.md"
                    check_smoke_output(markdown_path.read_text(encoding="utf-8"), "ocria-nano")
                print(f"Wrote both Markdown outputs under {args.output_dir} and timings to {timings_path}")
            else:
                status(f"Running {BACKEND_NAMES[args.backend]} on {pdf.name}")
                with LiteParse(
                    ocr_enabled=True, ocr_backend=args.backend, output_format="markdown",
                    image_mode="off", dpi=DPI, num_workers=1, target_pages=args.target_pages, quiet=True,
                ) as parser:
                    started = perf_counter()
                    result = parse_pdf(parser, pdf, args.target_pages)
                    elapsed = perf_counter() - started
                status(f"Parsed {len(result.pages)}/{result.total_pages} pages in {elapsed:.3f} s")
                if smoke_test:
                    check_smoke_output(result.text, args.backend)
                args.output_dir.mkdir(parents=True, exist_ok=True)
                markdown_path = args.output_dir / f"{pdf.stem}.md"
                markdown_path.write_text(result.text, encoding="utf-8")
                print(f"Wrote {markdown_path}")
    except argparse.ArgumentTypeError as error:
        cli.error(str(error))
    except (OSError, HTTPException, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Error processing PDF: {error}\n")


if __name__ == "__main__":
    main()
