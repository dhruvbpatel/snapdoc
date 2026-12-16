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
sudo apt-get install -y git python3 python3-venv ca-certificates curl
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
cat output/sample-scan.md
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
cat output/my-scan.md
lit parse my-scan.pdf --ocr-backend ocria-nano --num-workers 1 --format json -o output/my-scan.json
python -m json.tool output/my-scan.json | head -60
```

You can also pass a direct HTTP or HTTPS URL. The script downloads the PDF to a temporary file, parses it locally, and writes the Markdown under `-o`. The output filename uses the last segment of the URL path and ignores query parameters.

```sh
python ocr_demo.py \
  'https://raw.githubusercontent.com/dhruvbpatel/snapdoc/refs/heads/ocria-nano-ssh-demo/examples/ocria-nano/fixtures/warehouse-scan.pdf' \
  -o ./results
cat ./results/warehouse-scan.md
```

### Compare both backends on the same PDF

Use `--backend both` with a local path or a direct PDF URL. The demo downloads a URL once, reports when the PDF is ready, and shows when each LiteParse backend starts and finishes. Both runs use the same local PDF, 250 DPI, and one page worker. Download time and the warmup parse are outside the timings.

```sh
PDF_URL='https://raw.githubusercontent.com/dhruvbpatel/snapdoc/refs/heads/ocria-nano-ssh-demo/examples/ocria-nano/fixtures/warehouse-scan.pdf'
python ocr_demo.py "$PDF_URL" --backend both --runs 3 -o ./results
```

The comparison prints median parse times side by side and writes `results/timings.json` with every timing, page counts, output size, and peak parser memory. The Markdown files are under `results/ocria-nano/` and `results/tesseract/`. Use `--backend tesseract` for a single Tesseract run. The default is a single OCRia Nano run.

## 5. Benchmark OCRia Nano against Tesseract

### Real documents and accuracy report

From this directory, with the virtual environment and model cache from step 2, install the benchmark dependencies once and run the benchmark.

```sh
python -m pip install --only-binary=:all: -r requirements-benchmark.txt
python benchmark_real.py --runs 3
cat output/real-benchmark/report.md
```

The first run downloads about 49 MB of source images and annotations into `.benchmark-data/`. It uses eight annotated OmniDocBench pages, covering multi-column prose, a blurry scan, an illustrated page, ruled and borderless tables, merged cells, and pages with multiple tables. The runner converts the page images to PDFs and saves them in `output/real-benchmark/pdfs/`. Use `python benchmark_real.py --offline --runs 3` to rerun from the cache. [Dataset and scoring methodology](BENCHMARK.md)

The report gives character error rate (CER), word error rate (WER), table grid and cell F1, a side-by-side runtime for each PDF, pages per second, and peak resident memory for each backend. `results.json` contains every timing, the input and output sizes, and the underlying counts in metric order. Text counts are `[edits, reference length]`. Table counts are `[matches, reference cells, predicted cells]`. Both backends' Markdown files are linked from `report.md`.

### Profile your own PDFs

Run both backends on your own PDF paths or URLs with the model cache from step 2. The terminal shows the runtime for each document and peak memory for each backend. The JSON adds source and parsed page counts, input bytes, output characters and UTF-8 bytes, and individual timings.

```sh
python ocr_profile.py --backend both --runs 3 --warmup -o ./results \
  '/path/to/first.pdf' "$PDF_URL" > profile.json
```

The default is one timed run per file without a warmup, so the first file includes model loading if it happens during parsing. `--max-pages` sets the processed-page limit per file. `--num-workers` sets the number of page workers and `--dpi` controls rendering resolution. [Application sizing and parser limits](BENCHMARK.md#application-sizing-and-limits)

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
```

## Edit the scripts

Use `vi ocr_demo.py` or another terminal editor on the host. For a graphical IDE on your computer, install Microsoft's VS Code **Remote - SSH** extension, run **Remote-SSH: Connect to Host**, and open the remote `~/snapdoc/examples/ocria-nano` folder. Select `.venv/bin/python` as the interpreter and run the same commands in the integrated terminal. [VS Code Remote SSH documentation](https://code.visualstudio.com/docs/remote/ssh)

If `lit` is missing, activate `.venv` and run `python -m pip show liteparse`. If OCRia reports missing models, check `printf '%s\n' "$LITEPARSE_MODEL_DIR"` and `lit models list`, then pull the models with that directory selected.
