#!/usr/bin/env python3
"""Read saved benchmark or timing JSON as terminal-width tables."""

import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path


def terminal_width(stream):
    columns = os.environ.get("COLUMNS", "")
    if columns.isascii() and columns.isdecimal() and int(columns) > 0:
        return int(columns)
    for candidate in (stream, sys.stderr):
        try:
            if width := os.get_terminal_size(candidate.fileno()).columns:
                return width
        except (AttributeError, OSError, ValueError):
            pass
    return 80


def character_width(character):
    if unicodedata.category(character) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(character) in ("F", "W") else 1


def cell_width(cell):
    return sum(map(character_width, cell))


def wrap_cell(cell, width):
    lines = []
    line = ""
    columns = 0
    for character in cell:
        size = character_width(character)
        if line and columns + size > width:
            # Prefer a word boundary. Wrap long filenames at a character.
            split = line.rfind(" ") if character != " " else -1
            if split > 0:
                lines.append(line[:split])
                line = line[split + 1:]
                columns = cell_width(line)
            else:
                lines.append(line.rstrip())
                line, columns = "", 0
        if line or character != " ":
            line += character
            columns += size
    return lines + [line.rstrip()]


def print_table(headers, rows, *, right=(), file=None):
    stream = sys.stdout if file is None else file
    width = terminal_width(stream)
    rows = [tuple(" ".join(str(cell).split()) for cell in row) for row in rows]
    sizes = []
    limits = []
    for index, (header, *values) in enumerate(zip(headers, *rows, strict=True)):
        value_width = max(map(cell_width, values), default=1)
        heading_word = max(map(cell_width, header.split()), default=1)
        sizes.append(max(cell_width(header), value_width))
        value_limit = value_width if index in right else min(12, value_width)
        limits.append(max(min(12, heading_word), value_limit))
    available = width - 2 * (len(headers) - 1)

    if sum(limits) > available:
        for index, row in enumerate(rows):
            if index:
                print(file=stream)
            for heading, cell in zip(headers, row, strict=True):
                print("\n".join(wrap_cell(f"{heading}: {cell}", width)), file=stream)
        return

    while sum(sizes) > available:
        column = max(range(len(sizes)), key=lambda index: sizes[index] - limits[index])
        sizes[column] -= 1

    for index, row in enumerate([headers, *rows]):
        wrapped = [wrap_cell(cell, size) for cell, size in zip(row, sizes, strict=True)]
        for line in range(max(map(len, wrapped))):
            cells = []
            for column, (cell_lines, size) in enumerate(zip(wrapped, sizes, strict=True)):
                cell = cell_lines[line] if line < len(cell_lines) else ""
                padding = " " * (size - cell_width(cell))
                cells.append(padding + cell if column in right else cell + padding)
            print("  ".join(cells).rstrip(), file=stream)
        if index == 0:
            print("  ".join("-" * size for size in sizes), file=stream)


def print_heading(text, *, file=None):
    stream = sys.stdout if file is None else file
    print("\n".join(wrap_cell(text, terminal_width(stream))), file=stream)


def percentage(counts, f1=False):
    if not counts:
        return "—"
    numerator = counts[0] * (2 if f1 else 1)
    denominator = sum(counts[1:])
    return f"{100 * numerator / denominator:.1f}%" if denominator else "—"


def benchmark_summary_rows(report):
    for backend, summary in report["summary"].items():
        peak = summary.get("peak_rss_mib")
        yield (backend, percentage(summary["characters"]), percentage(summary["words"]),
               percentage(summary["grid"], f1=True), percentage(summary["cells"], f1=True),
               f"{summary['pages_per_second']:.2f}", f"{peak:.1f}" if peak is not None else "—")


def timing_table(ocria_files, tesseract_files, *, key, file=None):
    rows = ((key(ocria), f"{ocria['median_seconds']:.3f}", f"{tesseract['median_seconds']:.3f}")
            for ocria, tesseract in zip(ocria_files, tesseract_files, strict=True))
    print_table(("PDF", "OCRia Nano (s)", "Tesseract (s)"), rows, right=(1, 2), file=file)


def print_profile_report(profiles, *, file=None):
    print_heading("Median parse time", file=file)
    if "ocria-nano" in profiles and "tesseract" in profiles:
        timing_table(profiles["ocria-nano"]["files"], profiles["tesseract"]["files"],
                     key=lambda row: Path(row["pdf"]).name, file=file)
    else:
        rows = ((Path(row["pdf"]).name, backend, f"{row['median_seconds']:.3f}")
                for backend, profile in profiles.items() for row in profile["files"])
        print_table(("PDF", "Backend", "Median (s)"), rows, right=(2,), file=file)

    rows = [(backend, f"{profile['peak_rss_mib']:.1f}") for backend, profile in profiles.items()
            if profile["peak_rss_mib"] is not None]
    if rows:
        print(file=file)
        print_table(("Backend", "Peak RSS (MiB)"), rows, right=(1,), file=file)


def print_benchmark_report(report, *, detailed=False):
    print_heading("LiteParse OCR benchmark")
    print_table(("Backend", "CER", "WER", "Grid F1", "Cell F1", "Pages/s", "Peak MiB"),
                benchmark_summary_rows(report), right=(1, 2, 3, 4, 5, 6))
    if detailed:
        print()
        print_heading("Median parse time by PDF")
        pages = report["pages"]
        timing_table((row for row in pages if row["backend"] == "ocria-nano"),
                     (row for row in pages if row["backend"] == "tesseract"), key=lambda row: row["id"])
        print()
        print_heading("Per-page accuracy and output size")
        rows = ((row["id"], row["backend"], percentage(row.get("characters")), percentage(row.get("words")),
                 percentage(row.get("grid"), f1=True), percentage(row.get("cells"), f1=True),
                 row.get("markdown_characters", "—"))
                for row in pages)
        print_table(("PDF", "Backend", "CER", "WER", "Grid F1", "Cell F1", "MD chars"),
                    rows, right=(2, 3, 4, 5, 6))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path, help="Path to results.json, timings.json, or a saved profile")
    args = cli.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        if "summary" in report:
            print_benchmark_report(report, detailed=True)
        elif "backends" in report:
            print_profile_report(report["backends"])
        else:
            print_profile_report({report["backend"]: report})
    except (OSError, KeyError, TypeError, ValueError) as error:
        cli.exit(1, f"Could not display report: {error}\n")


if __name__ == "__main__":
    main()
