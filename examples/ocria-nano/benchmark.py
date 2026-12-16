#!/usr/bin/env python3
"""Compare OCRia Nano and Tesseract on the included PDFs or your own PDFs."""

import argparse
import json
import re
from contextlib import ExitStack
from http.client import HTTPException
from pathlib import Path
from statistics import median
from time import perf_counter

from liteparse import LiteParse, ParseError

from ocr_profile import BACKENDS, BACKEND_NAMES, DPI, PAGE_WORKERS
from pdf_source import add_pages_option, open_pdf, parse_pdf, status
from terminal_report import print_table


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def normalize(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def benchmark(inputs, fixtures, runs, output_root, target_pages=None):
    rows = []
    for backend in BACKENDS:
        output_dir = output_root / backend
        output_dir.mkdir(parents=True, exist_ok=True)
        with LiteParse(
            ocr_enabled=True, ocr_backend=backend, output_format="markdown",
            image_mode="off", dpi=DPI, num_workers=PAGE_WORKERS, target_pages=target_pages, quiet=True,
        ) as parser:
            for pdf in inputs:
                status(f"Running {BACKEND_NAMES[backend]} on {pdf.name}")
                parse_pdf(parser, pdf, target_pages)  # Warm the backend and this document before timing.
                timings = []
                for _ in range(runs):
                    started = perf_counter()
                    result = parse_pdf(parser, pdf, target_pages)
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
                median_seconds = f"{median(timings):.3f}"
                status(f"Finished {pdf.name} with {BACKEND_NAMES[backend]} in {median_seconds} s median")
                rows.append((pdf.name, backend, median_seconds, phrase_score, table_score))

    print_table(("PDF", "Backend", "Median (s)", "Phrases", "Table row"), rows, right=(2, 3))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdfs", nargs="*", help="Local PDF paths or HTTP(S) URLs (default: bundled benchmark PDFs)")
    cli.add_argument("--runs", type=int, default=3, help="Timed runs per PDF and backend (default: 3)")
    add_pages_option(cli)
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output/benchmark"))
    args = cli.parse_args()
    if args.runs < 1:
        cli.error("--runs must be at least 1")

    try:
        references = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
        fixtures = {FIXTURES / name: reference for name, reference in references.items()}
        with ExitStack() as sources:
            inputs = [sources.enter_context(open_pdf(pdf)).resolve() for pdf in args.pdfs or fixtures]
            if len({pdf.stem for pdf in inputs}) != len(inputs):
                cli.error("use distinct PDF filenames so their outputs can be compared")
            for pdf in inputs:
                status(f"PDF loaded {pdf.name} ({pdf.stat().st_size:,} bytes)")
            benchmark(inputs, fixtures, args.runs, args.output_dir, target_pages=args.target_pages)
    except argparse.ArgumentTypeError as error:
        cli.error(str(error))
    except (OSError, HTTPException, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Benchmark failed: {error}\n")

    print(f"Wrote Markdown to {args.output_dir}")


if __name__ == "__main__":
    main()
