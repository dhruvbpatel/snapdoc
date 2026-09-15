#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

from liteparse import LiteParse


def parse(source, fmt="markdown", lang="eng") -> str:
    parser = LiteParse(output_format=fmt, image_mode="off", ocr_language=lang)
    return parser.parse(str(source)).text


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="snapdoc",
        description="Parse an image or PDF into markdown or text, entirely locally.",
    )
    ap.add_argument("source", type=Path, help="image or PDF to parse")
    ap.add_argument("--format", choices=("markdown", "text"), default="markdown",
                    help="output format (default: markdown)")
    ap.add_argument("-o", "--out", type=Path, help="write output to file instead of stdout")
    ap.add_argument("--lang", default="eng", help="OCR language (default: eng)")
    args = ap.parse_args(argv)
    try:
        if not args.source.is_file():
            raise FileNotFoundError(f"no such file: {args.source}")
        text = parse(args.source, fmt=args.format, lang=args.lang)
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    except Exception as e:
        print(f"snapdoc: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
