# Retrieval results

## M14 cross-language development baselines

All four runs searched the same 41 overlapping passages from six pinned
articles. Windows are up to 600 Unicode characters, with 120 characters of
overlap. Each search scores the title and passage and returns at most three
original excerpts. A hit requires the entire registered quote in a returned
passage from the correct document. Returning a different section of that
article can still miss the evidence.

| Strategy and query input | First passage | Top three | Chinese question → English evidence, top three | English question → Chinese evidence, top three |
| --- | ---: | ---: | ---: | ---: |
| Bilingual BM25, original | 0/6 | 0/6 | 0/3 | 0/3 |
| Bilingual BM25, supplied translation | 4/6 | 5/6 | 3/3 | 2/3 |
| Existing English BGE, original | 1/6 | 1/6 | 0/3 | 1/3 |
| Existing English BGE, supplied translation | 2/6 | 4/6 | 2/3 | 2/3 |

The manually authored translations express the query in the other language.
They were prepared with the development questions available. No automatic
translator ran. The lexical tokenizer keeps technical terms and adds Han
character unigrams and bigrams. The dense baseline runs the pinned
`Xenova/bge-small-en-v1.5` INT8 CPU model already used in the project.
All methods searched both languages. Runtime loads the source manifest and
documents only. Reference answers, queries and comparison translations live
under `evaluation/` and are read by the evaluation script.

**Failure to inspect.** For M13-05, translated BM25 retrieved the Chinese
credentials article but its top three windows missed the macOS keychain
sentence. The original English question retrieved that sentence at rank one
with the English encoder. Translation also lost that dense hit. This matters
for any later design that discards the original query.

Both unanswerable cases produced three candidates in every run. These
searches return excerpts and do not decide answerability. The two cases
are recorded outside the six-question evidence denominator. Generation,
automatic translation, abstention accuracy, latency and billing savings
were not measured. These eight development cases are too few to select a
general production policy. The experiments used zero paid provider requests.

**Reproduce in the prepared Windows environment**

```powershell
.\.venv\Scripts\python.exe scripts/check_m13.py
.\.venv\Scripts\python.exe scripts/evaluate_m14.py
.\.venv\Scripts\python.exe scripts/evaluate_m14.py --strategy english-dense
```

The dense command requires the existing verified English model assets and
the retrieval dependencies. Each saved run records input digests, the exact
query sent to retrieval, scores, source offsets and first evidence rank.
[BM25 ranked lists](../evaluation/m14_lexical_results.json) ·
[English BGE ranked lists](../evaluation/m14_dense_results.json) ·
[Comparison translations](../evaluation/m14_translations.json)

## M4 development comparison, 2026-12-01

With five passages per question, hybrid RRF put all 14 reviewed evidence spans
into the final context for seven answerable questions. Dense missed one span
and BM25 missed two. Reducing the hybrid cutoff to three lost the username
evidence on D03 and part of the answer on D07. We selected hybrid at five for
the next comparison and kept dense at five as the default and control.
The questions were already known from development. Answer quality on new
questions and live generation were outside this experiment.

| Method and final cutoff | Macro document recall | Document MRR | Evidence spans in context | Questions with complete context |
| --- | ---: | ---: | ---: | ---: |
| Dense, 5 | 0.929 | 0.905 | 13/14 | 6/7 |
| BM25, 5 | 0.929 | 0.690 | 12/14 | 5/7 |
| Hybrid RRF, 5 | 1.000 | 0.857 | 14/14 | 7/7 |
| Hybrid RRF, 3 | 0.929 | 0.857 | 11/14 | 5/7 |

Document recall gives each question equal weight. Document MRR uses the rank
of the first chunk from an expected article. Each labeled span must be fully
contained in the right source at its reviewed offsets. The context check also
verifies the literal substring after adjacent chunks have been merged within
the 3,000-token budget. For all four configurations, the count in ranked hits
matched the count in final context. The two private questions have no positive
labels and are excluded from both document and evidence metrics.

### Which questions changed?

These are the ranks of the exact reviewed spans in label-file order. Several
spans can occur in one chunk. A dash marks a span outside the cutoff.

| Case | Dense at 5 | BM25 at 5 | Hybrid at 5 | Hybrid at 3 |
| --- | --- | --- | --- | --- |
| D01 · Existing key directory | 3, 2 | 1, 1 | 1, 1 | 1, 1 |
| D02 · Upload one key for two uses | 3 | 5 | 3 | 3 |
| D03 · Identify the account in the greeting | 3, 3 | 5, 5 | 4, 4 | —, — |
| D04 · Add a second remote | 2, 1 | 2, — | 1, 2 | 1, 2 |
| D05 · Resolve a complex merge conflict | 3, 3 | 1, 1 | 2, 2 | 2, 2 |
| D06 · Missing remote HEAD | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 |
| D07 · SSH username and SAML authorization | —, 3 | —, 2 | 5, 2 | —, 2 |

- **D03.** Hybrid rank 2 describes the SSH connection user `git`. The literal
  greeting `Hi USERNAME!` and the instruction to check the username both occur
  at rank 4. Returning only the first three would give the model the expected
  article title while withholding the evidence needed to identify the GitHub account.
- **D07.** The instruction to connect as the SSH user `git` ranked ninth in the
  dense branch and seventh in BM25. Their agreement moved it to fifth in RRF.
  The SAML key authorization evidence ranked second. This question explains the
  difference in complete contexts between dense and hybrid at five.
- **D08 and D09.** Each method returned five topical passages at the default cutoff.
  Hybrid D08 includes GitHub's treatment of inactive keys. Cedar's own rotation
  period for an active key remains unknown. D09 retrieves public default-branch
  troubleshooting, which cannot establish a private repository's current setting.
  The comparison made zero generation calls. Abstention accuracy and citation
  correctness are unmeasured in this run.

### Reproduction and timing

The single ablation changes the hybrid final cutoff from five to three using
the same ordered candidate pool. Each branch supplies up to 20 candidates.
RRF adds 1/(60 + one-based rank) per contributing branch. BM25 uses a smoothed
positive IDF, k1 = 1.2, b = 0.75, and distinct query terms with no stopword
removal. It searches the same section path and exact body text as the encoder.
The corpus, splitter, BGE revision and evidence budget are fixed. The runner
verifies reference quotes and passes only the question to the runtime search.
All 45 current dense top-five positions reproduced the saved M1.3 baseline.
[RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf) ·
[BM25 reference](https://doi.org/10.1561/1500000019)

| Method | Warm p50 | Warm p95 | Cold CLI median (3 processes) |
| --- | ---: | ---: | ---: |
| Dense | 400 ms | 524 ms | 17.71 s |
| BM25 | 4 ms | 10 ms | 3.05 s |
| Hybrid RRF | 380 ms | 441 ms | 17.11 s |

Timing used an Intel Core i5-13500H CPU, Python 3.14.4 on WSL2 and files
under the Windows-mounted project directory. Cold time includes starting
Python, loading each strategy, running D01 and printing CLI JSON. OS file
caches were allowed. Warm time covers the application's retrieval call after
one warm-up, including Chroma open and verification for dense and hybrid.
Each strategy had 27 warm observations across nine questions and three
rotated passes. Timing excludes context assembly and generation. All three
passes returned the same ordered top five per query. Strategy blocks ran
sequentially, so the small dense/hybrid timing difference may reflect caching
and scheduling. No cross-encoder was installed or measured.

The raw rows include every returned chunk, branch ranks for hybrid, source
text and offsets, reference ranks, final context chunk IDs and token counts.
The summary records all timing samples, corpus and label hashes, configuration
and the raw file checksum. The README gives the PowerShell commands.
[Raw results](../runs/m4_retrieval/20261201T083516032306Z/raw_results.jsonl) ·
[Run summary](../runs/m4_retrieval/20261201T083516032306Z/summary.json) ·
[Reproduction commands](../README.md#compare-local-retrieval-strategies)

## M1.3 dense retrieval results

On 29 November 2026 the local retriever returned all the reviewed evidence for
**6 of 7 answerable questions** in the first five passages. The exception was
D07. It retrieved the SAML authorization requirement and missed the SSH login
user requirement. The two questions about Cedar's private policies or settings
also returned related passages. Neither set of passages establishes the requested fact.

## What was measured

The run used the eight approved English GitHub Docs articles and the nine
development questions as written. Only the English question was sent to the
encoder. Scoring compared the ranked results with the approved source IDs and
character offsets afterward. Read the [bilingual cases](../evaluation/QUESTIONS_AND_ANSWERS.md)
or the [English labels](../evaluation/dev_smoke.jsonl).

| Measure at five passages | Result | Counting rule |
| --- | ---: | --- |
| At least one expected article retrieved | 7/7 | One vote per answerable question |
| All expected articles retrieved | 6/7 | D07 requires two distinct articles |
| Macro document Recall@5 | 0.9286 | Six questions scored 1 and D07 scored 0.5 |
| Document MRR@5 | 0.9048 | First expected article ranked first on six questions and third on D07 |
| Exact labeled passages covered | 13/14 | A hit must contain the entire labeled character interval in the correct document |
| Questions with all labeled passages covered | 6/7 | Every labeled interval must appear somewhere in the top five |

## Results by question

The source column uses the suffix of the stable `ghdocs-` document ID. Ranks
start at one. Evidence ranks follow the order in the English label file. A single
chunk can contain several labeled passages.

| Case | Expected source and its first rank | Evidence ranks | Finding |
| --- | --- | --- | --- |
| D01 · Existing keys | `checking-for-existing-ssh-keys` (1) | 3, 2 | The directory command and the meaning of a missing directory are in different chunks. |
| D02 · One key for two uses | `adding-a-new-ssh-key-to-your-github-account` (1) | 3 | The explicit instruction to upload the key twice appears at rank 3. |
| D03 · Which account authenticated? | `testing-your-ssh-connection` (1) | 3, 3 | Rank 1 introduces the connection test. Rank 3 contains the greeting and the instruction to verify the username. |
| D04 · Add a second remote | `managing-remote-repositories` (1) | 2, 1 | Together the first two hits give the command syntax and the unused-name requirement. |
| D05 · Complex merge conflict | `merge-conflicts` (1) | 3, 3 | Rank 3 covers local resolution, committing it and pushing to the pull request branch. |
| D06 · Missing remote HEAD | `troubleshooting-cloning-errors` (1) | 1, 1, 1 | The first hit covers the deleted default branch and the administrator's repair. |
| D07 · SSH with organizational SSO | `error-permission-denied-publickey` (miss), `about-ssh` (3) | miss, 3 | The first hit links to SSO guidance. Rank 3 states the key must be authorized. The passage specifying the SSH user `git` ranked ninth across the full index. |
| D08 · Cedar's active key rotation period | No expected source | — | Rank 1 discusses GitHub's treatment of inactive keys. Cedar's rotation period for active keys requires its current policy or confirmation from its security team. |
| D09 · Cedar/mobile's current default branch | No expected source | — | Rank 1 covers a deleted default branch and rank 3 contains example branch names. Only the current private repository setting can establish the answer. |

The D03 ranks apply to the full approved question, including the command and exit
code. A shorter paraphrase can change the ordering. For D08 and D09, the run
recorded neighbors for inspection. Answer generation and abstention were outside
this run. The scores describe this small development set. No held-out estimate
or generation accuracy is available.

## Index and integrity checks

- The run used Ubuntu/WSL2, CPython 3.14.4 and an x86-64 CPU. The local encoder uses the INT8
  ONNX export of BGE-small-en-v1.5, revision `ea104dacec62c0de699686887e3f920caeb4f3e3`.
  It produces 384-dimensional L2-normalized CLS vectors. Only queries receive
  the English BGE search instruction. [Model and version decisions](DECISIONS.md)
- The splitter used sections and a limit of 384 WordPiece tokens with 64-token
  overlap within long sections. It produced 65 chunks. The longest body used
  384 tokens. With the section path and special tokens the longest model input
  used 411 of 512 tokens. No input was truncated.
- Chroma 1.5.9 stored explicit embeddings in a persistent cosine collection.
  Smaller distances rank first. The frozen corpus SHA-256 begins with
  `2f15380888b7`. The collection fingerprint begins with `d157c05cdb99`.
  The [index manifest](../data/indexes/chroma/manifest.json) contains both full identifiers.
- Independently checked all 65 stored passages against their source character
  intervals. The largest vector length deviation from one was below `1.2e-7`.
  An exhaustive cosine scan reproduced all 45 top-five positions for the nine
  questions. Its largest distance difference from Chroma was below `4.8e-7`.
  D07's missed passage exists in the index at rank 9 in the exhaustive scan.
- Two independent replays from the saved index produced the same ranked raw file,
  SHA-256 `0c079605df3dc3cae2015078131bfec464a7a55017cd92c1a11afecaa68500ce`.

Run the [PowerShell reproduction commands](../README.md#run-dense-retrieval-locally)
to regenerate the [45 ranked hits](../runs/m1_3_dense/raw_results.jsonl) and
[machine-readable summary](../runs/m1_3_dense/summary.json). These local artifacts
include the source IDs, offsets, passages, distances, snapshot hashes and environment
versions needed to inspect this run.
