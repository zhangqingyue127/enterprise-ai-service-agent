# V3 local service desk

## Run the demo

From the project root in PowerShell:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:RAYON_NUM_THREADS = '1'
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Select **Document and screenshot search**. Upload the
[parameter table and scanned handoff](../data/media/support-profiles.pdf) to
**PDF regions** and ask `Gateway retry delay cache limit`. The result cites
the row on page 1 with its bounding box. In **Screenshot diagnosis**, upload
the [Git diagnostic](../data/media/remote-error.png). Compare the recognized
text and the Chinese documentation passage. **Copy incident details to the
ticket form** transfers the observation and source URL for editing in
**Service desk**. Creating a ticket still requires reviewing the draft and
pressing the approval button. For lookup by page crop or keyword, choose
**Find a reference page**. Its local reference library contains four pages.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m enterprise_agent.cli bilingual-search --strategy m3 --question '修改 Git 作者名会影响以前的提交吗？' --top-k 3
.\.venv\Scripts\python.exe -X utf8 scripts/search_media.py pdf --file data/media/support-profiles.pdf --question "Gateway retry delay cache limit"
.\.venv\Scripts\python.exe -X utf8 scripts/search_media.py screenshot --file data/media/remote-error.png
.\.venv\Scripts\python.exe -X utf8 scripts/search_media.py pages --question "support profiles"
```

Add `--answer-language English` or `--answer-language Chinese` to the
bilingual search command to request a local answer. Its citation check
requires an exact quote in the selected original passage and resolves it to
source offsets. It cannot establish that every claim in a generated answer
follows from that quote. The raw reply is available for review.

## Measured evidence

M14 used the six reviewed cross-language development questions from M13.
All methods searched the same 41 windows in both languages. Reranking reads
the original question and up to twelve dense candidates. A hit requires a
returned window to contain the complete registered passage in the correct
article.

| Strategy | Original question, top 1 | Original, top 3 | Supplied translation, top 1 | Translated, top 3 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 0/6 | 0/6 | 4/6 | 5/6 |
| English BGE | 1/6 | 1/6 | 2/6 | 4/6 |
| BGE-M3 | 3/6 | 6/6 | 5/6 | 6/6 |
| BGE-M3 + reranker | 6/6 | 6/6 | 6/6 | 6/6 |

The two M13 unanswerable questions are recorded outside the six positives.
Retrieval returns candidates for them. Answer abstention accuracy on those
questions has not been established. [Baselines](RETRIEVAL_REPORT.md) ·
[M3 ranked lists](../evaluation/m14_m3_results.json) · [Reranker ranked lists](../evaluation/m14_rerank_results.json)

M18 registered [four new questions and controlled media cases](../evaluation/m18_cases.json)
before scoring. The four questions share the existing topics and articles.
BM25 covered 1/4 in the top three. M3 covered 4/4, with 3/4 at rank one.
Reranking placed all four at rank one. Warm search times across these four
individual CPU queries ranged from 0.17–0.21 seconds for dense and 15.0–17.7
seconds with reranking. Setup took about 71–73 seconds, including weight
verification and encoding the small corpus. The timing sample is a single
run per case. [BM25](../evaluation/v3_retrieval_baseline.json) ·
[M3](../evaluation/v3_retrieval_m3.json) · [M3 with reranking](../evaluation/v3_retrieval_m3-rerank.json)

| Media experiment | Observations |
| --- | --- |
| Structured PDF vs. fixed text windows | 3/3 vs. 0/3 clean evidence hits in the top three. The rubric checks source page, required terms and exclusion of distractor text. Plain extraction loses row context or mixes columns and cannot read the raster-only page. |
| OCR → documentation | OCR split the error across three boxes. Grouping by screen row restored the diagnostic. Both BM25 and M3 placed its labeled Chinese passage first on one synthetic terminal image. |
| Identifying an existing page | Text-only ranked 2/4 first. SIFT crop matching ranked 3/4 first, as did fusion. A cropped panel on the first cheat-sheet page returned no geometrically verified match. Crops came from the indexed PDF at a different resolution. |

[PDF regions and timings](../evaluation/v3_pdf_baseline.json) ·
[Screenshot OCR and BM25](../evaluation/v3_screenshot_baseline.json) ·
[Screenshot and M3](../evaluation/v3_screenshot_m3.json) ·
[Page rankings](../evaluation/v3_pages_baseline.json)

The four text-to-page queries were also run against Gemma's projected
image tokens, without a crop. Every query scored all four pages by the
difference between the next-token logits for Yes and No. The image-only
branch ranked 3/4 first. Fusing those ranks with page-text BM25 ranked
2/4 first, equal to the text-only baseline. For “create repositories,”
fusion moved the correct page from first to second. For “GitHub Flow,”
text alone placed it first, but the image branch preferred the other page
of the same PDF. The fused scores tied and the stable page-order tie break
favored page 1. Index preparation took 18.2 minutes on the first build,
in addition to 30.5 seconds of model setup. With cached page projections,
scoring four pages still took 408–417 seconds per query. The local demo
therefore leaves this branch opt-in. [Native and fused page rankings](../evaluation/v3_native_pages.json)

## Assets and reproducibility

The prepared workspace holds both official BAAI models under `data/models`.
The English and Chinese normalized Markdown is tracked separately from the
models. The [model manifest](../data/manifests/m14_models.json) pins
upstream revisions, sizes, checksums and licenses. The dense adapter uses
CLS normalization; the cross-encoder uses its classification logit.
Query translations in the paired experiment are manually supplied.

```powershell
.\.venv\Scripts\python.exe scripts/fetch_m14.py bge-m3 --check
.\.venv\Scripts\python.exe scripts/fetch_m14.py bge-reranker-v2-m3 --check
.\.venv\Scripts\python.exe scripts/evaluate_m14.py --strategy m3-rerank
.\.venv\Scripts\python.exe scripts/evaluate_v3.py pdf --output runs/v3/pdf.json
```

On a fresh setup install the project extras `multilingual,documents,ui`.
Provide Poppler's `pdftoppm` on PATH. The BAAI fetcher downloads only when
run explicitly without `--check`. Public article sources and synthetic
fixture provenance are in the [data report](DATA_REPORT.md).

The optional local vision path reuses an existing Ollama Gemma 3 4B GGUF
under the Gemma terms. The conversion verifies the specific source digest,
maps 883 tensors using the names in Ollama's Gemma 3 converter, reverses
quantization into a local BF16 inference file, and checks dimensions.
Configuration and tokenizer assets are pinned separately. The cache occupies
8,599,831,264 bytes plus metadata. No derived model weights are distributed.
For a fresh setup, install `vision-preparation` with the inference extras and
run `scripts/prepare_local_vision.py <matching-local-GGUF> --fetch-metadata`.
[Ollama tensor mapping](https://github.com/ollama/ollama/blob/v0.6.2/convert/convert_gemma3.go) ·
[Metadata manifest](../data/manifests/gemma3_metadata.json)

The first conversion preserved Ollama's folded RMS normalization scales.
Transformers adds one at inference, so this applied an offset twice. The
first real screenshot trial produced garbled text and its generated answer
failed quote validation. The loader now reverses that offset on the affected
language and projector scales, and uses a new page-index revision. For
readable diagnostics, retrieval prioritizes the observed OCR row and keeps
the visual description available for inspection. [Initial failure receipt](../evaluation/v3_screenshot_gemma.json) ·
[Upstream normalization transform](https://github.com/ollama/ollama/blob/v0.6.2/convert/convert_gemma.go)

With the corrected loader, Gemma transcribed the diagnostic exactly as
`error: remote origin already exists.` The expected Chinese passage ranked
first. A replay using the recorded transcription and the final OCR-row query
logic returned the same first passage. Local model setup took 28 seconds
and the measured screenshot search took 478 seconds. On the separate request
for an English explanation, generation returned only a Markdown fence in
305 seconds. The citation validator withheld that reply. The generation
time limit is checked between decoding steps, so a long prefill can exceed
the configured 240 seconds. This case supports screenshot transcription
and retrieval. It yielded zero validated generated answers in one trial.
[Corrected screenshot trial](../evaluation/v3_screenshot_gemma_v2.json)

An answer-only replay used the identical question, ranked passages, model
revision and prompt, with a 720-second local decoding budget. Model setup
took 29.07 seconds and the English answer took 410.23 seconds. It explained
the duplicate remote name and suggested choosing a different name or renaming
the existing remote. The quoted Chinese sentence matched characters 573–602
(end exclusive) in the pinned article and supports the diagnosis. Both
remedies appear later in the same retrieved passage, outside that sentence.
This is a follow-up on the same screenshot after observing the timeout.
[Longer-budget answer and citation](../evaluation/v3_screenshot_answer_budget.json)

To repeat the optional CPU trials after preparing the model, write the new
receipts under the local run directory:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_vision.py screenshot --output runs/v3/screenshot-gemma.json
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_vision.py pages --output runs/v3/native-pages.json
```
