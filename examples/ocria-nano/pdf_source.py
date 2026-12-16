"""Open a local PDF or stage an HTTP(S) PDF for the duration of a run."""

import argparse
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen


def status(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


@contextmanager
def open_pdf(source: str | Path) -> Iterator[Path]:
    location = str(source)
    if not location.lower().startswith(("http://", "https://")):
        pdf = Path(source)
        if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
            raise argparse.ArgumentTypeError(f"expected an existing PDF file, got {pdf}")
        yield pdf
        return

    url_path = unquote(urlsplit(location).path).replace("\\", "/")
    stem = Path(url_path.rsplit("/", 1)[-1]).stem.strip(". ") or "document"
    filename = f"{stem}.pdf"
    status(f"Downloading PDF {filename}")
    with TemporaryDirectory(prefix="snapdoc-ocr-") as directory:
        pdf = Path(directory) / filename
        with urlopen(location, timeout=30) as response, pdf.open("wb") as target:
            header = response.read(1024)
            if b"%PDF-" not in header:
                raise ValueError("URL did not return a PDF")
            target.write(header)
            copyfileobj(response, target)
            size = target.tell()
            length = response.headers.get("Content-Length", "")
            if length.isascii() and length.isdecimal() and size != int(length):
                raise OSError("incomplete PDF download")
        status(f"Downloaded PDF {filename} ({size:,} bytes)")
        yield pdf
