# Real-document OCR benchmark methodology

The comparison runs the same LiteParse 2.25.0 parser with two backends. OCRia Nano uses the model package's text recognizers and LayoutNet for table and page structure. Tesseract is the Apache-2.0 OCR baseline. In this LiteParse release, explicitly selecting Tesseract and omitting the `table_model` override leaves LayoutNet inactive even when the OCRia Nano package is present locally. This measures the two complete LiteParse pipelines, including any differences in reading order and table reconstruction. [LiteParse backend and table selection](https://github.com/run-llama/liteparse/blob/python-v2.25.0/crates/liteparse/src/config.rs#L333-L344) · [OCRia Nano guide](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/) · [Tesseract license](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE)

LlamaIndex publishes OCRia Nano results from ParseBench-2, OmniParseBench, and olmOCR-Bench using their official adapters. Those suites and scoring methods differ from the selected OmniDocBench pages in this run. [LlamaIndex benchmarks](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/#benchmarks)

## Document set

The benchmark uses eight English pages from OmniDocBench, four complex prose pages and four table pages. The runner fetches the source page images and ground-truth annotations from a pinned dataset revision and puts each image into a one-page PDF. Both pipelines have to recognize the page pixels. OmniDocBench covers real-world documents and provides text, reading-order, and table annotations. Its dataset card limits the data to noncommercial research. [OmniDocBench paper](https://openaccess.thecvf.com/content/CVPR2025/papers/Ouyang_OmniDocBench_Benchmarking_Diverse_PDF_Document_Parsing_with_Comprehensive_Annotations_CVPR_2025_paper.pdf) · [Dataset card and copyright statement](https://huggingface.co/datasets/opendatalab/OmniDocBench#copyright-statement)

## Metrics

| Metric | Method |
| --- | --- |
| Character error rate (CER) | Character insertions, deletions, and substitutions divided by the reference character count. Lower is better. |
| Word error rate (WER) | The same edit-distance calculation over whitespace-separated words. Lower is better. |
| Table grid F1 | Matches exact row and column positions, row spans, and column spans, including empty cells. Higher is better. |
| Table cell F1 | Matches exact grid positions and spans plus normalized text for nonempty cells. Higher is better. |
| Median parse time | Median wall-clock seconds per page after one warmup for each backend and page. Both pipelines use 250 DPI and one page worker. |
| Pages per second | Number of pages divided by the sum of their median parse times. Higher is better. |

For the prose pages, the scorer flattens the predicted Markdown and compares it with the annotated text in reading order. The reference includes all nonempty text blocks that the annotators marked for evaluation. Blocks with no order come last, in source order. Both sides use Unicode NFC and collapsed whitespace, preserving case and punctuation. The combined scores divide summed edit counts by summed reference lengths. Reading-order errors affect these scores, and insertions can push either rate above 100%. [OCR-D metric definitions](https://ocr-d.de/en/spec/ocrd_eval.html)

For the table pages, the scorer pairs tables by their order on each page. Missing and extra tables contribute unmatched cells. F1 uses the total counts of matched, predicted, and reference cells, so large tables carry more weight. A missing table can shift later table pairings. The corpus is a small sample for local comparisons. The full OmniDocBench evaluator uses its own scoring and matching, including TEDS for tables. [Full OmniDocBench evaluation](https://github.com/opendatalab/OmniDocBench#end-to-end-evaluation)
