#!/usr/bin/env python3
"""Compare LiteParse's OCR backends on eight real OmniDocBench pages."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import tempfile
import unicodedata
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import quote
from urllib.request import urlopen

from liteparse import LiteParse, ParseError, models
from lxml import html
from markdown_it import MarkdownIt
from PIL import Image
from rapidfuzz.distance import Levenshtein

from benchmark import BACKENDS


HERE = Path(__file__).resolve().parent
DPI = 250
PAGE_WORKERS = 1
LONG_EDGE_INCHES = 11.7
MARKDOWN = MarkdownIt("commonmark").enable("table")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cache_file(url, destination, checksum, offline):
    if destination.is_file() and sha256(destination) == checksum:
        return destination
    if offline:
        raise ValueError(f"missing or invalid cached file {destination}. Run once without --offline")
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {destination.name}", flush=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as target:
        temporary = Path(target.name)
    try:
        with urlopen(url, timeout=60) as source, temporary.open("wb") as target:
            shutil.copyfileobj(source, target)
        if sha256(temporary) != checksum:
            raise ValueError(f"SHA-256 mismatch for {destination.name}")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def get_documents(manifest, cache, pdf_dir, offline):
    base = f"https://huggingface.co/datasets/{manifest['repository']}/resolve/{manifest['revision']}"
    annotations = cache_file(
        f"{base}/OmniDocBench.json", cache / "OmniDocBench.json",
        manifest["annotations_sha256"], offline,
    )
    entries = json.loads(annotations.read_text(encoding="utf-8"))
    references = {entry["page_info"]["image_path"]: entry["layout_dets"] for entry in entries}

    pdf_dir.mkdir(parents=True, exist_ok=True)
    for case in manifest["pages"]:
        filename = case["image"]
        image_url = f"{base}/images/{quote(filename)}"
        image_path = cache_file(image_url, cache / "images" / filename, case["sha256"], offline)
        pdf = pdf_dir / f"{case['id']}.pdf"
        with Image.open(image_path) as image:
            limit = round(DPI * LONG_EDGE_INCHES)
            image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            resolution = max(image.size) / LONG_EDGE_INCHES
            image.convert("RGB").save(pdf, format="PDF", resolution=resolution)

        blocks = [block for block in references[filename] if not block.get("ignore")]
        blocks.sort(key=lambda block: block["order"] if block.get("order") is not None else float("inf"))
        if case["kind"] == "text":
            source = "\n\n".join(block["text"] for block in blocks if block.get("text"))
            reference = plain_text(markup(MARKDOWN.render(source)))
        else:
            source = "\n".join(block["html"] for block in blocks if block["category_type"] == "table")
            reference = table_grid(markup(source))
        if not reference:
            raise ValueError(f"empty {case['kind']} ground truth for {case['id']}")
        yield case, pdf, image_url, reference


def markup(source):
    document = html.fragment_fromstring(source, create_parent="div")
    for node in document.iter("br", "p", "li", "td", "th", "div", "h1", "h2", "h3", "h4", "h5", "h6"):
        node.tail = " " + (node.tail or "")
    return document


def plain_text(node):
    return " ".join(unicodedata.normalize("NFC", node.text_content()).split())


def table_grid(document):
    cells = {}
    for table_index, table in enumerate(document.xpath(".//table[not(ancestor::table)]")):
        occupied_until = {}
        rows = table.xpath("./tr | ./thead/tr | ./tbody/tr | ./tfoot/tr")
        for row_index, row in enumerate(rows):
            column = 0
            for cell in row.xpath("./td | ./th"):
                while occupied_until.get(column, 0) > row_index:
                    column += 1
                row_span = max(1, int(cell.get("rowspan", "1")))
                col_span = max(1, int(cell.get("colspan", "1")))
                key = (table_index, row_index, column, row_span, col_span)
                cells[key] = plain_text(cell)
                for occupied in range(column, column + col_span):
                    occupied_until[occupied] = row_index + row_span
                column += col_span
    return cells


def score(kind, reference, document):
    if kind == "text":
        prediction = plain_text(document)
        reference_words = reference.split()
        return {
            "characters": [Levenshtein.distance(reference, prediction), len(reference)],
            "words": [Levenshtein.distance(reference_words, prediction.split()), len(reference_words)],
        }

    prediction = table_grid(document)
    reference_text = {(key, value) for key, value in reference.items() if value}
    prediction_text = {(key, value) for key, value in prediction.items() if value}
    return {
        "grid": [len(reference.keys() & prediction.keys()), len(reference), len(prediction)],
        "cells": [len(reference_text & prediction_text), len(reference_text), len(prediction_text)],
    }


def percentage(counts, f1=False):
    if not counts:
        return "—"
    numerator = counts[0] * (2 if f1 else 1)
    denominator = sum(counts[1:])
    return f"{100 * numerator / denominator:.1f}%" if denominator else "—"


def combine(results, metric):
    counts = [row[metric] for row in results if metric in row]
    return [sum(values) for values in zip(*counts)]


def write_report(report_dir, report):
    lines = [
        "# LiteParse OCR benchmark", "",
        f"{report['host']} · LiteParse {report['liteparse_version']} · OCRia Nano {report['ocria_version']}",
        "",
        f"{DPI} DPI, {PAGE_WORKERS} page worker, one warmup and {report['runs']} timed runs per page and backend.",
        f"[OmniDocBench dataset revision](https://huggingface.co/datasets/{report['dataset']}/tree/{report['revision']})",
        "",
        "| Backend | CER ↓ | WER ↓ | Grid F1 ↑ | Cell F1 ↑ | Pages/s ↑ |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for backend in BACKENDS:
        summary = report["summary"][backend]
        cer = percentage(summary["characters"])
        wer = percentage(summary["words"])
        grid = percentage(summary["grid"], f1=True)
        cells = percentage(summary["cells"], f1=True)
        lines.append(f"| {backend} | {cer} | {wer} | {grid} | {cells} | {summary['pages_per_second']:.2f} |")

    lines += [
        "", "CER/WER cover the prose pages in the benchmark. Grid and cell F1 cover the table pages.",
        "F1 credits exact cell positions and spans. Cell F1 also requires exact nonblank text.",
        "Pages/s uses the sum of per-page parse medians. These are local subset scores.", "",
        "## Per-page results", "",
        "| Page | Backend output | Median s | CER | WER | Grid F1 | Cell F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report["pages"]:
        cer = percentage(row.get("characters"))
        wer = percentage(row.get("words"))
        grid = percentage(row.get("grid"), f1=True)
        cells = percentage(row.get("cells"), f1=True)
        lines.append(
            f"| [{row['id']}]({row['pdf']}) | [{row['backend']}]({row['markdown']}) | "
            f"{row['median_seconds']:.3f} | {cer} | {wer} | {grid} | {cells} |"
        )

    (report_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (report_dir / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines[:11]))
    print(f"\nFull report: {report_dir / 'report.md'}")


def run(args):
    installed = next((model for model in models.list() if model.name == "ocria-nano" and model.complete), None)
    if installed is None:
        raise ValueError("OCRia Nano is missing. Set LITEPARSE_MODEL_DIR and run lit models pull ocria-nano")

    manifest = json.loads((HERE / "fixtures/omnidocbench.json").read_text(encoding="utf-8"))
    cache = args.cache_dir / manifest["revision"]
    documents = list(get_documents(manifest, cache, args.output_dir / "pdfs", args.offline))
    rows = []
    summary = {}
    for backend in BACKENDS:
        output = args.output_dir / backend
        output.mkdir(parents=True, exist_ok=True)
        results = []
        with LiteParse(
            ocr_enabled=True, ocr_backend=backend, ocr_language="eng",
            output_format="markdown", image_mode="off", keep_headers_footers=True,
            dpi=DPI, num_workers=PAGE_WORKERS, quiet=True,
        ) as parser:
            for case, pdf, source, reference in documents:
                print(f"Running {backend} on {case['id']}", flush=True)
                parser.parse(str(pdf))
                timings = []
                for _ in range(args.runs):
                    started = perf_counter()
                    markdown = parser.parse(str(pdf)).text
                    timings.append(perf_counter() - started)

                markdown_path = output / f"{case['id']}.md"
                markdown_path.write_text(markdown, encoding="utf-8")
                metrics = score(case["kind"], reference, markup(MARKDOWN.render(markdown)))
                results.append({
                    "id": case["id"], "backend": backend, "kind": case["kind"], "source": source,
                    "pdf": pdf.relative_to(args.output_dir).as_posix(),
                    "markdown": markdown_path.relative_to(args.output_dir).as_posix(),
                    "timings_seconds": timings, "median_seconds": median(timings), **metrics,
                })

        summary[backend] = {key: combine(results, key) for key in ("characters", "words", "grid", "cells")}
        summary[backend]["pages_per_second"] = len(results) / sum(row["median_seconds"] for row in results)
        rows.extend(results)

    write_report(args.output_dir, {
        "host": f"{platform.system()} {platform.release()} {platform.machine()} ({os.cpu_count()} logical CPUs)",
        "liteparse_version": version("liteparse"), "ocria_version": installed.version,
        "dataset": manifest["repository"], "revision": manifest["revision"], "dpi": DPI,
        "page_workers": PAGE_WORKERS, "warmups": 1, "runs": args.runs, "summary": summary, "pages": rows,
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs", type=int, default=3, help="Timed runs per page and backend (default: 3)")
    cli.add_argument("-o", "--output-dir", type=Path, default=Path("output/real-benchmark"))
    cli.add_argument("--cache-dir", type=Path, default=HERE / ".benchmark-data")
    cli.add_argument("--offline", action="store_true", help="Use the verified dataset cache without downloads")
    args = cli.parse_args()
    if args.runs < 1:
        cli.error("--runs must be at least 1")
    try:
        run(args)
    except (OSError, ParseError, RuntimeError, ValueError) as error:
        cli.exit(1, f"Benchmark failed: {error}\n")


if __name__ == "__main__":
    main()
