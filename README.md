# SnapDoc

SnapDoc is a one-shot, strictly local tool that parses a Source — a photo, an image file (`.png`, `.jpg`, `.webp`, and more), or a PDF — into clean Markdown or plain text. Humans get a small web UI; agents get a plain CLI. All parsing runs on your machine through the LiteParse Engine (Rust core with bundled Tesseract OCR), so no API keys, no accounts, and no network: your documents never leave the machine. The decision to keep parsing strictly local is recorded in [ADR 0001](docs/adr/0001-strictly-local-liteparse.md).

## Requirements

- macOS or Linux
- Python 3.10 or newer
- `uv` only if your system Python is older than 3.10 (setup builds a Python 3.12 venv with it)
- No Tesseract install: Tesseract OCR ships bundled inside the LiteParse package

## Setup

From the repo root:

```sh
./setup.sh
```

This creates `.venv`, installs the dependencies, and installs the `snapdoc` CLI wrapper. It is safe to run again at any time.

## CLI usage

Parse a Source into Markdown (printed to stdout):

```sh
.venv/bin/snapdoc receipt.jpg
```

Parse into plain text:

```sh
.venv/bin/snapdoc receipt.jpg --format text
```

Write output to a file instead of stdout:

```sh
.venv/bin/snapdoc scan.pdf -o scan.md
```

Parse a non-English Source:

```sh
.venv/bin/snapdoc lettre.png --lang fra
```

### Flags

| Flag | Description | Default |
| --- | --- | --- |
| `source` (positional) | Path to the image or PDF to parse | required |
| `--format {markdown,text}` | Output Format | `markdown` |
| `-o`, `--out PATH` | Write output to this file instead of stdout | stdout |
| `--lang CODE` | OCR language (Tesseract language code, e.g. `eng`, `fra`, `deu`, `spa`) | `eng` |

### Output and exit codes

- Success: exit code `0`. Output goes to stdout, or to the file given with `-o` (stdout stays empty).
- Runtime failure (missing file, unreadable Source, parse error): exit code `1`, one error line on stderr (starting with `snapdoc:`), and empty stdout.
- Invalid usage (missing `source` argument, bad `--format` value): exit code `2` with usage text on stderr.

All failures are non-zero, so checking the exit code is enough to detect failure.

## For agents

Extract Markdown from a local file:

```sh
.venv/bin/snapdoc path/to/image.jpg
```

The Markdown text is written to stdout. Detect failure by exit code, not by parsing stdout: `0` is success, `1` is a runtime failure (the reason is the single line on stderr), `2` is invalid usage (bad arguments, usage text on stderr). On failure stdout is empty. Note that the underlying LiteParse engine prints timing lines to stderr even on success, so stderr content is not a success/failure signal — rely on the exit code.

Request plain text instead of Markdown:

```sh
.venv/bin/snapdoc path/to/image.jpg --format text
```

SnapDoc is strictly local and parses only local files. If your Source is a remote URL, fetch it to a local file first:

```sh
curl -L -o page.pdf https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf
.venv/bin/snapdoc page.pdf
```

## OCRia Nano on Linux over SSH

Run a local OCR smoke test, parse a PDF, or compare OCRia Nano and Tesseract using the bundled benchmark PDFs. Follow the [OCRia Nano walkthrough](examples/ocria-nano/README.md).

## Web UI

From the repo root:

```sh
.venv/bin/streamlit run app.py
```

Then open the printed local URL (default `http://localhost:8501`). The page offers:

- Drag-and-drop upload of a Source: `png`, `jpg`, `jpeg`, `webp`, `gif`, `bmp`, `tiff`, or `pdf`
- Output Format selector: Markdown or Plain text
- OCR language input (default `eng`)
- Rendered Markdown preview and a copyable code block with the raw text
- A download button for the result (`source-name.md` or `source-name.txt`)

If nothing is found in the Source, the page shows a warning suggesting better light/resolution or a different OCR language; parse errors are shown as error messages.

## Troubleshooting

- **Empty output but exit code 0** — OCR found nothing readable (with the default Markdown format you still get an empty code fence on stdout — a few bytes — rather than byte-empty output). Common causes: glare, blur, out-of-focus photos, handwriting, or text that is too small. Retake the photo with even light and a steady camera, or try a higher-resolution Source.
- **Wrong characters for non-English text** — set the OCR language with `--lang` (CLI) or the language input (web UI), using a Tesseract language code: `fra` (French), `deu` (German), `spa` (Spanish), etc. The default is `eng`.
- **Large images parse slowly** — high-resolution photos and multi-page PDFs take noticeably longer. Downscale the image before parsing if speed matters more than fidelity.
- **Garbled text from photos of screens** — the moiré effect from photographing a display degrades recognition. Parse the original file or a screenshot instead of a photo of a screen.

## License

MIT — see [LICENSE](LICENSE).
