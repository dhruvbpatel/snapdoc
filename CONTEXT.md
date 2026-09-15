# SnapDoc

One-shot, strictly local tool that turns a photo, image file, or PDF into clean Markdown or plain text — usable by humans (small web UI) and agents (plain CLI).

## Language

**Source**:
The input artifact handed to the tool — a photo, an image file (`.jpg`, `.png`, `.webp`, …), or a PDF.
_Avoid_: Input, upload, document

**Parse**:
Converting a Source into structured text, entirely on this machine.
_Avoid_: Extract, OCR — OCR is one step inside parsing, not the whole act

**Engine**:
The local parser doing the work: LiteParse (Rust core, bundled Tesseract OCR, native image→PDF conversion).
_Avoid_: Backend, service, provider

**Output Format**:
The rendering of a parsed Source: `markdown` (default) or `text`.
_Avoid_: Mode, export type
