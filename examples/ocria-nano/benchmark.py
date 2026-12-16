#!/usr/bin/env python3
"""Compare OCRia Nano and Tesseract on the included PDFs or your own PDFs."""

import argparse
import json
import re
from pathlib import Path
from statistics import median
from time import perf_counter

from liteparse import LiteParse, ParseError


FIXTURES = Path(__file__).resolve().parent / "fixtures"
BACKENDS = ("ocria-nano", "tesseract")


def normalize(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdfs", nargs="*", type=Path, help="Default: the bundled benchmark PDFs")
    cli.add_argument("--runs", type=int, default=3, help="Timed runs per PDF and backend (default: 3)")
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output/benchmark"))
    args = cli.parse_args()
    if args.runs < 1:
        cli.error("--runs must be at least 1")

    try:
        references = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
        fixtures = {FIXTURES / name: reference for name, reference in references.items()}
        inputs = [pdf.resolve() for pdf in args.pdfs] if args.pdfs else list(fixtures)
        if len({pdf.stem for pdf in inputs}) != len(inputs):
            cli.error("use distinct PDF filenames so their outputs can be compared")
        for pdf in inputs:
            if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
                cli.error(f"expected an existing PDF file, got {pdf}")

        print(f"{'Backend':<12}  {'Median (s)':>10}  {'Phrases':>7}  {'Table row':>9}  PDF")
        for backend in BACKENDS:
            output_dir = args.output_dir / backend
            output_dir.mkdir(parents=True, exist_ok=True)
            with LiteParse(
                ocr_enabled=True, ocr_backend=backend, output_format="markdown",
                image_mode="off", dpi=250, num_workers=1, quiet=True,
            ) as parser:
                for pdf in inputs:
                    parser.parse(str(pdf))  # Warm the backend and this document before timing.
                    timings = []
                    for _ in range(args.runs):
                        started = perf_counter()
                        result = parser.parse(str(pdf))
                        timings.append(perf_counter() - started)

                    reference = fixtures.get(pdf, {})
                    phrases = reference.get("phrases", [])
                    words = f" {normalize(result.text)} "
                    hits = sum(f" {normalize(phrase)} " in words for phrase in phrases)
                    phrase_score = f"{hits}/{len(phrases)}" if phrases else "—"
                    row = reference.get("markdown_row")
                    table_score = "—"
                    if row:
                        lines = {" ".join(line.casefold().split()) for line in result.text.splitlines()}
                        table_score = "yes" if row.casefold() in lines else "no"

                    (output_dir / f"{pdf.stem}.md").write_text(result.text, encoding="utf-8")
                    print(f"{backend:<12}  {median(timings):>10.3f}  {phrase_score:>7}  {table_score:>9}  {pdf.name}")
    except (OSError, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Benchmark failed: {error}\n")

    print(f"Wrote Markdown to {args.output_dir}")


if __name__ == "__main__":
    main()
