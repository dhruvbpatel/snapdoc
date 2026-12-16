#!/usr/bin/env python3
"""Measure LiteParse runtime, memory and output size on one or more PDFs."""

import argparse
import json
import subprocess
import sys
from contextlib import ExitStack
from http.client import HTTPException
from pathlib import Path
from statistics import median
from time import perf_counter

from liteparse import LiteParse, ParseError

from pdf_source import add_pages_option, open_pdf, parse_pdf, status


DPI = 250
PAGE_WORKERS = 1
MAX_PAGES = 1000
BACKENDS = ("ocria-nano", "tesseract")
BACKEND_NAMES = {"ocria-nano": "LiteParse + OCRia Nano", "tesseract": "LiteParse + Tesseract"}


def peak_rss_mib():
    if sys.platform.startswith("linux"):
        # VmHWM belongs to this executable, even when its parent used more memory.
        try:
            with open("/proc/self/status", encoding="utf-8") as status:
                for line in status:
                    if line.startswith("VmHWM:"):
                        return int(line.split()[1]) / 1024
        except OSError:
            pass

    if sys.platform.startswith("linux") or sys.platform == "darwin":
        from resource import RUSAGE_SELF, getrusage

        divisor = 1024**2 if sys.platform == "darwin" else 1024
        return getrusage(RUSAGE_SELF).ru_maxrss / divisor

    return None


def profile(args):
    rows = []
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)

    with LiteParse(
        ocr_enabled=True, ocr_backend=args.backend, ocr_language="eng",
        output_format="markdown", image_mode="off", keep_headers_footers=not args.strip_headers_footers,
        dpi=args.dpi, num_workers=args.num_workers, max_pages=args.max_pages,
        target_pages=args.target_pages, quiet=True,
    ) as parser:
        for pdf in args.pdfs:
            status(f"Running {BACKEND_NAMES[args.backend]} on {pdf.name}")
            if args.warmup:
                parse_pdf(parser, pdf, args.target_pages)

            timings = []
            for _ in range(args.runs):
                result = None
                started = perf_counter()
                result = parse_pdf(parser, pdf, args.target_pages)
                timings.append(perf_counter() - started)

            markdown_bytes = result.text.encode("utf-8")
            if args.output_dir:
                (args.output_dir / f"{pdf.stem}.md").write_bytes(markdown_bytes)
            median_seconds = median(timings)
            status(
                f"Finished {pdf.name} with {BACKEND_NAMES[args.backend]} in {median_seconds:.3f} s median "
                f"({len(result.pages)}/{result.total_pages} pages)"
            )
            rows.append({
                "pdf": str(pdf), "pdf_bytes": pdf.stat().st_size,
                "source_pages": result.total_pages, "parsed_pages": len(result.pages),
                "parsed_page_numbers": [page.page_num for page in result.pages],
                "markdown_characters": len(result.text), "markdown_utf8_bytes": len(markdown_bytes),
                "timings_seconds": timings, "median_seconds": median_seconds,
                "process_peak_rss_mib": peak_rss_mib(),
            })
            del result, markdown_bytes

    return {
        "backend": args.backend, "dpi": args.dpi, "page_workers": args.num_workers,
        "target_pages": args.target_pages,
        "max_pages_per_file": args.max_pages, "warmup_per_file": args.warmup, "runs_per_file": args.runs,
        "files_processed": len(rows), "peak_rss_mib": peak_rss_mib(), "files": rows,
    }


def profile_subprocess(
    backend, pdfs, *, runs, dpi=DPI, num_workers=PAGE_WORKERS,
    max_pages=MAX_PAGES, warmup=False, output_dir=None, keep_headers_footers=True, target_pages=None,
):
    command = [
        sys.executable, str(Path(__file__).resolve()), "--backend", backend,
        "--runs", str(runs), "--dpi", str(dpi), "--num-workers", str(num_workers),
        "--max-pages", str(max_pages),
    ]
    if warmup:
        command.append("--warmup")
    if not keep_headers_footers:
        command.append("--strip-headers-footers")
    if output_dir is not None:
        command.extend(("--output-dir", str(output_dir)))
    if target_pages is not None:
        command.extend(("--pages", target_pages))
    command.append("--")
    command.extend(str(pdf) for pdf in pdfs)
    process = subprocess.run(command, stdout=subprocess.PIPE, text=True)
    if process.returncode:
        raise RuntimeError(f"{backend} profiler exited with status {process.returncode}")
    return json.loads(process.stdout)


def compare_pdfs(
    pdfs, *, runs, dpi=DPI, num_workers=PAGE_WORKERS,
    max_pages=MAX_PAGES, warmup=False, output_dir=None, keep_headers_footers=True, target_pages=None,
):
    profiles = {
        backend: profile_subprocess(
            backend, pdfs, runs=runs, dpi=dpi, num_workers=num_workers,
            max_pages=max_pages, warmup=warmup,
            output_dir=output_dir / backend if output_dir is not None else None,
            keep_headers_footers=keep_headers_footers, target_pages=target_pages,
        )
        for backend in BACKENDS
    }
    print(f"\n{'OCRia Nano (s)':>15}  {'Tesseract (s)':>15}  PDF", file=sys.stderr)
    for ocria, tesseract in zip(*(profiles[backend]["files"] for backend in BACKENDS), strict=True):
        print(f"{ocria['median_seconds']:>15.3f}  {tesseract['median_seconds']:>15.3f}  {Path(ocria['pdf']).name}", file=sys.stderr)
    for backend, result in profiles.items():
        peak = result["peak_rss_mib"]
        if peak is not None:
            print(f"{backend} peak RSS: {peak:.1f} MiB", file=sys.stderr)
    return {"backends": profiles}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdfs", nargs="+", help="Local PDF paths or HTTP(S) URLs")
    cli.add_argument("--backend", choices=(*BACKENDS, "both"), default="ocria-nano")
    cli.add_argument("--runs", type=int, default=1)
    cli.add_argument("--warmup", action="store_true", help="Run one untimed parse per file")
    cli.add_argument("--strip-headers-footers", action="store_true", help="Strip running headers and footers from Markdown")
    cli.add_argument("--dpi", type=int, default=DPI)
    cli.add_argument("--num-workers", type=int, default=PAGE_WORKERS)
    cli.add_argument("--max-pages", type=int, default=MAX_PAGES, help="Limit processed pages per PDF (default: 1000)")
    add_pages_option(cli)
    cli.add_argument("-o", "--output-dir", type=Path, help="Also write the parsed Markdown to this folder")
    args = cli.parse_args()
    if min(args.runs, args.dpi, args.num_workers, args.max_pages) < 1:
        cli.error("--runs, --dpi, --num-workers and --max-pages must be positive")
    try:
        with ExitStack() as sources:
            locations = args.pdfs
            args.pdfs = [sources.enter_context(open_pdf(source)) for source in locations]
            if args.output_dir and len({pdf.stem for pdf in args.pdfs}) != len(args.pdfs):
                cli.error("use distinct PDF filenames when writing Markdown")
            if args.backend == "both":
                result = compare_pdfs(
                    args.pdfs, runs=args.runs, dpi=args.dpi, num_workers=args.num_workers,
                    max_pages=args.max_pages, warmup=args.warmup, output_dir=args.output_dir,
                    keep_headers_footers=not args.strip_headers_footers, target_pages=args.target_pages,
                )
                profiles = result["backends"].values()
            else:
                result = profile(args)
                profiles = (result,)
            for backend_profile in profiles:
                for row, location in zip(backend_profile["files"], locations, strict=True):
                    if location.lower().startswith(("http://", "https://")):
                        row["pdf"] = Path(row["pdf"]).name
            print(json.dumps(result, indent=2))
    except argparse.ArgumentTypeError as error:
        cli.error(str(error))
    except (OSError, HTTPException, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Profile failed: {error}\n")


if __name__ == "__main__":
    main()
