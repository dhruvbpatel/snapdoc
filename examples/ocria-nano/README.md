# OCRia Nano on a headless Linux host

Run this example over SSH with Python and LiteParse. The setup downloads the OCRia Nano weights and ONNX Runtime once. After setup, parsing runs on the host CPU using local files and needs no API key, GPU, desktop, or server process. [LiteParse getting started](https://developers.llamaindex.ai/liteparse/getting_started/) · [OCRia Nano guide](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/)

## 1. Connect and clone SnapDoc

Run this on your computer, replacing `USER@HOST` with your usual SSH login.

```sh
ssh USER@HOST
```

Run the remaining setup commands on the Linux host. On Ubuntu 22.04 or newer and Debian 12 or newer, install these packages if they are missing. On a managed host, use its existing Git and Python 3.10+ with `venv` support, or ask the administrator to install them. The pinned LiteParse release has wheels for glibc 2.28+ on x86-64 and ARM64. [LiteParse wheel list](https://pypi.org/project/liteparse/2.25.0/#files)

```sh
sudo apt-get update
sudo apt-get install -y git python3 python3-venv ca-certificates curl less
```

Clone the branch that contains the demo. `git rev-parse --short HEAD` prints the revision to record with benchmark results.

```sh
cd ~
git clone --branch ocria-nano-ssh-demo --single-branch https://github.com/dhruvbpatel/snapdoc.git
cd snapdoc/examples/ocria-nano
git rev-parse --short HEAD
```

For an existing clone, run `git fetch origin` from its root, then `git switch ocria-nano-ssh-demo` and `cd examples/ocria-nano`. If your clone tracks only `main`, use `git fetch origin ocria-nano-ssh-demo:refs/remotes/origin/ocria-nano-ssh-demo` before switching.

## 2. Install LiteParse and cache the models

The Python package installs both the SDK and the `lit` command. The model cache lives in this example's `.models` directory. The weights come under their own license, linked in the model card. [Model card and license](https://huggingface.co/llamaindex/OCRia-nano)

```sh
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
export LITEPARSE_MODEL_DIR="$PWD/.models"
lit --version
lit models pull ocria-nano
lit models list
```

When reconnecting, `cd ~/snapdoc/examples/ocria-nano`, activate `.venv`, and export `LITEPARSE_MODEL_DIR` again. If you prepare the demo for an offline machine, download the wheels with `python -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse` and pull the models on an online Linux host with matching CPU architecture and Python version. Copy `wheelhouse/` and the complete `.models/` directory to the offline host. In its virtual environment, install with `python -m pip install --no-index --find-links wheelhouse -r requirements.txt`, then set `LITEPARSE_MODEL_DIR` as above. [Model cache configuration](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/#install)

## 3. Run the smoke test

```sh
python ocr_demo.py
less -N output/sample-scan.md
```

The script creates `output/sample-scan.pdf` with one image-only page. It checks that the page yields no text with OCR disabled, then explicitly enables OCRia Nano and checks for the report title and the Markdown row `| Shipping labels | Shelf C | 36 |`. It exits nonzero if either check fails.

## 4. Parse your own PDF

If the file is on your computer, copy it from a local terminal. Use a filepath that exists on your computer.

```sh
scp "$HOME/Downloads/my-scan.pdf" USER@HOST:~/snapdoc/examples/ocria-nano/my-scan.pdf
```

Run these commands on the Linux host. The JSON output includes page text and text coordinates. [LiteParse CLI options](https://developers.llamaindex.ai/liteparse/cli-reference/)

```sh
python ocr_demo.py my-scan.pdf
less -N output/my-scan.md
lit parse my-scan.pdf --ocr-backend ocria-nano --num-workers 1 --format json -o output/my-scan.json
python -m json.tool output/my-scan.json | less -N
```

You can also pass a direct HTTP or HTTPS URL. The script downloads the PDF to a temporary file, parses it locally, and writes the Markdown under `-o`. The output filename uses the last segment of the URL path and ignores query parameters.

```sh
python ocr_demo.py \
  'https://raw.githubusercontent.com/dhruvbpatel/snapdoc/refs/heads/ocria-nano-ssh-demo/examples/ocria-nano/fixtures/warehouse-scan.pdf' \
  -o ./results
less -N ./results/warehouse-scan.md
```

### Compare both backends on the same PDF

Use `--backend both` with a local path or a direct PDF URL. The demo downloads a URL once, reports when the PDF is ready, and shows when each LiteParse backend starts and finishes. Both runs use the same local PDF, 250 DPI, and one page worker. Download time and the warmup parse are outside the timings.

```sh
PDF_URL='https://raw.githubusercontent.com/dhruvbpatel/snapdoc/refs/heads/ocria-nano-ssh-demo/examples/ocria-nano/fixtures/warehouse-scan.pdf'
python ocr_demo.py "$PDF_URL" --backend both --runs 3 -o ./results
```

The comparison prints median parse times side by side and writes `results/timings.json` with every timing, page counts, output size, and peak parser memory. The Markdown files are under `results/ocria-nano/` and `results/tesseract/`. Use `--backend tesseract` for a single Tesseract run. The default is a single OCRia Nano run.

### Parse only selected pages

`--pages` accepts 1-based PDF page positions, inclusive ranges, or a comma-separated mix. It works with a local path or URL and with a single backend or `--backend both`. Omit it to process all pages up to LiteParse's configured limit. The comparison JSON lists the actual source page numbers processed. [LiteParse page selection](https://developers.llamaindex.ai/liteparse/cli-reference/#lit-parse)

```sh
# Page 1 from a local PDF
python ocr_demo.py my-scan.pdf --pages 1 -o output/page-1

# Pages 2 through 4 and page 7 from a multipage PDF
python ocr_demo.py my-scan.pdf --pages '2-4,7' -o output/selected-pages

# Page 1 using Tesseract only
python ocr_demo.py my-scan.pdf --pages 1 --backend tesseract -o output/tesseract-page-1

# Page 1 from a URL, with the same page timed on both backends
python ocr_demo.py "$PDF_URL" --pages 1 --backend both --runs 3 -o output/url-page-1
```

Use a separate output folder per page selection if you want to keep earlier results for that PDF. A selection that matches no pages exits with an error.

## 5. Read long output over SSH

Open the saved file in `less` to scroll and search without printing it all at once. `-N` displays line numbers. Add `-S` for wide tables and use the left and right arrows to scroll horizontally. [less manual](https://man7.org/linux/man-pages/man1/less.1.html)

```sh
less -N output/my-scan.md
less -NS results/ocria-nano/warehouse-scan.md results/tesseract/warehouse-scan.md
```

| Key in `less` | Action |
| --- | --- |
| `Space` / `b` | Move forward / back one screen |
| `j` / `k` | Move down / up one line |
| `g` / `G` | Jump to the start / end |
| `120g` | Jump to line 120 |
| `/invoice` then Enter | Search forward for `invoice` |
| `n` / `N` | Repeat the search in the same / opposite direction |
| `:n` / `:p` | Open the next / previous file when you passed both backend outputs |
| `h` | Show the built-in shortcuts |
| `q` | Quit and return to the shell |

`Space` moves by terminal screens. To jump by original PDF page number, send LiteParse's plain-text output to the pager. It includes headings such as `--- Page 7 ---`. Type `/^--- Page 7 ---$` and press Enter to jump to page 7. [LiteParse CLI formats](https://developers.llamaindex.ai/liteparse/cli-reference/#lit-parse)

```sh
# All page headings from a local PDF
lit parse my-scan.pdf --ocr-backend ocria-nano --format text --quiet | less -N

# The same view, limited to selected pages
lit parse my-scan.pdf --ocr-backend ocria-nano --format text --quiet \
  --target-pages '2-4,7' | less -N

# Page 1 from a URL
curl -fL "$PDF_URL" | lit parse --ocr-backend ocria-nano --format text --quiet \
  --target-pages 1 - | less -N
```

## 6. Benchmark OCRia Nano against Tesseract

### Real documents and accuracy report

From this directory, with the virtual environment and model cache from step 2, install the benchmark dependencies once and run the benchmark.

```sh
python -m pip install --only-binary=:all: -r requirements-benchmark.txt
python benchmark_real.py --runs 3
python terminal_report.py output/real-benchmark/results.json | less
```

The first run downloads about 49 MB of source images and annotations into `.benchmark-data/`. It uses eight annotated OmniDocBench pages, covering multi-column prose, a blurry scan, an illustrated page, ruled and borderless tables, merged cells, and pages with multiple tables. The runner converts the page images to PDFs and saves them in `output/real-benchmark/pdfs/`. Use `python benchmark_real.py --offline --runs 3` to rerun from the cache. [Dataset and scoring methodology](BENCHMARK.md)

The report gives character error rate (CER), word error rate (WER), table grid and cell F1, a side-by-side runtime for each PDF, pages per second, and peak resident memory for each backend. `results.json` contains every timing, the input and output sizes, and the underlying counts in metric order. Text counts are `[edits, reference length]`. Table counts are `[matches, reference cells, predicted cells]`. Both backends' Markdown files are linked from `report.md`.

### Fit the report to your terminal

The benchmark and comparison tables size their columns to the terminal. Long names wrap, and very narrow windows show each row as a list of fields. `terminal_report.py` formats saved JSON without running OCR again. Use `COLUMNS` to override the width if you are piping or redirecting output.

```sh
# Reopen the real benchmark in a 60-column view
COLUMNS=60 python terminal_report.py output/real-benchmark/results.json | less

# Reopen the timing report from ocr_demo.py --backend both
python terminal_report.py results/timings.json | less
```

The **median** is the middle time after sorting the measured runs. If the timed runs were `0.18`, `0.20`, and `0.62` seconds, the median is `0.20` seconds. With an even number of runs, it is the average of the two middle times. The warmed benchmark leaves the untimed warmup out of this calculation.

### Profile your own PDFs

Run both backends on your own PDF paths or URLs with the model cache from step 2. The terminal shows the runtime for each document and peak memory for each backend. The JSON adds source and parsed page counts, input bytes, output characters and UTF-8 bytes, and individual timings.

```sh
python ocr_profile.py --backend both --runs 3 --warmup -o ./results \
  '/path/to/first.pdf' "$PDF_URL" > profile.json

python ocr_profile.py "$PDF_URL" --pages 1 --backend both --runs 3 --warmup \
  -o output/profile-page-1 > profile-page-1.json
```

The default is one timed run per file without a warmup, so the first file includes model loading if it happens during parsing. `--pages` selects source page positions and `--max-pages` caps the number processed per file. `--num-workers` sets the number of page workers and `--dpi` controls rendering resolution. [Application sizing and parser limits](BENCHMARK.md#application-sizing-and-limits)

### Bundled smoke-test PDFs

Three original PDFs are checked into `fixtures/` with [expected phrases and table content](fixtures/expected.json).

| PDF | What it exercises |
| --- | --- |
| [Warehouse scan](fixtures/warehouse-scan.pdf) | Clean image-only page with a three-column table |
| [Faded receipt](fixtures/faded-receipt.pdf) | Low-resolution, slightly rotated scan with small text |
| [Shipping note](fixtures/shipping-note.pdf) | Selectable PDF text as a control |

```sh
python benchmark.py --runs 3
diff -u output/benchmark/tesseract/warehouse-scan.md output/benchmark/ocria-nano/warehouse-scan.md
```

The script prints median parse time in seconds after one untimed parse per file and backend. Both backends use 250 DPI and one page worker. Phrase counts are spot checks that ignore punctuation and case. The table check expects a specific row with its columns preserved. The Markdown files under `output/benchmark/` are available for a closer comparison. A `diff` exit code of `1` means the Markdown files differ.

To compare timings and Markdown on your own PDF, pass its path or URL to the same script. The bundled fixtures supply the reference phrases for scoring.

```sh
python benchmark.py --runs 3 "$PDF_URL" -o ./benchmark-results
python benchmark.py --runs 3 --pages 1 "$PDF_URL" -o ./benchmark-page-1
```

To keep the timing table and progress messages in separate files, redirect stdout and stderr and read either one in `less`.

```sh
python benchmark.py --runs 3 --pages 1 "$PDF_URL" -o ./benchmark-page-1 \
  > benchmark-summary.txt 2> benchmark-progress.txt
less -N benchmark-summary.txt
```

## Edit the scripts

Use `vi ocr_demo.py` or another terminal editor on the host. For a graphical IDE on your computer, install Microsoft's VS Code **Remote - SSH** extension, run **Remote-SSH: Connect to Host**, and open the remote `~/snapdoc/examples/ocria-nano` folder. Select `.venv/bin/python` as the interpreter and run the same commands in the integrated terminal. [VS Code Remote SSH documentation](https://code.visualstudio.com/docs/remote/ssh)

If `lit` is missing, activate `.venv` and run `python -m pip show liteparse`. If OCRia reports missing models, check `printf '%s\n' "$LITEPARSE_MODEL_DIR"` and `lit models list`, then pull the models with that directory selected.
