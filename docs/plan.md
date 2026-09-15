# SnapDoc Implementation Plan

One-shot, strictly local tool: photo/image/PDF → clean Markdown or plain text. Human UI (Streamlit) and agent CLI (thin wrapper) share one core.

## Spec

Decisions and glossary live in `CONTEXT.md` and `docs/adr/0001-strictly-local-liteparse.md`. The spec is binding where this plan is silent.

## Global Constraints

- **Strictly local**: parsing via the `liteparse` pip package only. No network calls, no API keys, no Firecrawl, no LlamaParse, anywhere.
- **No URLs**: inputs are local file paths only. Agents fetch remote files themselves.
- **Embedded images stripped**: parse with `image_mode="off"`. No image extraction, no placeholders.
- **CLI contract** (exact): `snapdoc <source> [--format {markdown,text}] [-o OUT] [--lang ENG]`. Default format `markdown`. Default lang `eng`. With no `-o`, output goes to stdout. Exit 0 on success, 1 on any failure; all errors to stderr, nothing extra on stdout.
- **Output formats**: exactly `markdown` and `text` (LiteParse's `output_format` values). No others.
- **Files**: `snapdoc.py` (core + CLI, importable), `app.py` (Streamlit UI), `requirements.txt` (`liteparse`, `streamlit`), `setup.sh`, `README.md`. Nothing else (YAGNI: no pyproject, no batch mode, no settings persistence, no MCP).
- **Command name**: the CLI is invoked as `.venv/bin/snapdoc` (setup.sh symlinks it to `snapdoc.py`).
- **Python 3 stdlib-first**: beyond `liteparse` and `streamlit`, no runtime dependencies. Test-fixture generation may use `pillow` installed ad hoc in the venv (test-only, never a runtime dep).
- **Style**: no code comments unless strictly necessary; no emojis.
- **Verification bar**: every command documented in README must actually work as written; CLI exit codes verified; a real OCR round-trip (image containing text → non-empty markdown containing the expected phrase) must pass.

## Task 1: Core parse function, CLI, packaging, smoke test

Create `snapdoc.py` with two things:

1. `parse(source, fmt="markdown", lang="eng") -> str` — wraps the LiteParse Python bindings: `LiteParse(output_format=fmt, image_mode="off", ocr_language=lang)`, then `parser.parse(str(source))` and return `result.text`. Raise on failure; let the caller decide exit behavior.
2. `main()` + argparse: positional `source` (must exist — missing file is an error, not a crash); `--format` with choices `markdown|text`, default `markdown`; `-o/--out` optional output file; `--lang` default `eng`. On success write output to the file or stdout. On any failure print one error line to stderr and exit 1. Shebang `#!/usr/bin/env python3`, `if __name__ == "__main__": main()`.

Create `requirements.txt`: `liteparse`, `streamlit` (pinned to current stable at install time is fine, unpinned acceptable).

Create `setup.sh`: same venv pattern as the repo's predecessor project — create `.venv`, upgrade pip, `pip install -r requirements.txt`, then `ln -sf ../../snapdoc.py .venv/bin/snapdoc` (relative so the venv stays movable) or equivalent robust symlink, `chmod +x snapdoc.py`, and echo usage lines for both CLI and UI. Guard: rerunnable without error.

Verify (self-test, fixtures in a temp dir, never committed):
- Generate an image containing a known English phrase (e.g. "The quick brown fox jumps over the lazy dog") using Pillow installed ad hoc in the venv.
- `.venv/bin/snapdoc <fixture>.png` exits 0, stdout non-empty, contains the phrase case-insensitively.
- `--format text` runs and exits 0.
- `-o out.md` writes the file.
- Missing file path exits 1 with a stderr message and empty stdout.
- Optional best-effort: a text→PDF fixture via macOS `cupsfilter`; if unavailable, skip without failing the task.

Commit.

## Task 2: Streamlit UI

Create `app.py` importing `parse` from `snapdoc` (Task 1's interface; do not duplicate parsing logic):

- `st.file_uploader` accepting `.png,.jpg,.jpeg,.webp,.gif,.bmp,.tiff,.pdf`.
- Format selector (radio: Markdown default / Plain text) and an optional language text input defaulting to `eng`.
- On upload: write bytes to a temp file (LiteParse needs a path; `tempfile`), call `parse`, clean up the temp file.
- Non-empty result: render with `st.markdown` for preview, plus `st.code` block (built-in copy button) and `st.download_button` (filename = source stem + `.md` or `.txt` per format).
- Empty result: `st.warning` suggesting better light/resolution or the `--lang` flag.
- Runs via `.venv/bin/streamlit run app.py`. No other Streamlit features. Verify it boots and parses an uploaded fixture (Streamlit's headless smoke: run the parse path the app calls, e.g. import the module's helper directly if you structure one, or drive `parse` with the same temp-file flow the app uses).

Commit.

## Task 3: Documentation (README for humans and agents)

Create `README.md` containing, in order:

1. One-paragraph description: what SnapDoc is, one-shot local image/PDF → markdown/text. Link `docs/adr/0001` for the strictly-local decision.
2. Requirements: macOS/Linux, Python 3.10+. (Tesseract ships bundled with LiteParse v2; no brew install needed.)
3. Setup: `./setup.sh`.
4. CLI usage: exact commands with real examples, the full flag table (source, `--format`, `-o`, `--lang`), exit codes (0/1), and where output goes (stdout vs `-o`).
5. **For agents** section: the exact incantation to extract markdown from a file (`.venv/bin/snapdoc path/to/image.jpg`), how to detect failure (exit code, stderr), how to request plain text, and the note that remote URLs must be fetched first (curl → local file) since SnapDoc is strictly local.
6. Web UI usage: `.venv/bin/streamlit run app.py`, what the page offers.
7. Troubleshooting: blank/garbled output (photo quality, glare, handwriting), non-English text (`--lang`), large images slow.

Every command in the README must match reality exactly — Task 4 verifies this. Commit.

## Task 4: End-to-end simulation and doc-truth verification

Simulate real usage exactly as a fresh agent or human would, from a clean shell in the repo root:

- Run `./setup.sh` (must be rerunnable, exit 0).
- Execute every CLI command shown in README against a generated fixture; assert exit codes and output destinations match what README claims.
- Run the agent flow verbatim as documented (including the failure path: nonexistent file → exit 1).
- Boot-check the UI command as documented (`streamlit run app.py --server.headless true` briefly, or equivalent evidence the app imports and starts).
- If any README claim is false, fix README (or the code — whichever is wrong per the CLI contract) and note the drift in the report.

Commit any fixes. Report per-command results.
