# M7 evaluation and observability

The V1 baseline is commit `a251d9f2fdfdd78c02acdaaabeeb9e326bef871f`.
The original Windows offline test run passed 199 tests and skipped six. The
[capture](../evaluation/m7_inputs.json) records its tree, 16 verified M5
retrieval inputs and nine verified service inputs. Baseline generation and
retrieval remain reproducible against that revision and its pinned local assets.

## Reference review

The candidate split has 20 ordinary documentation questions, 20 exact-term
questions, 20 two-document questions, 15 requests needing clarification or
private observations, 15 service tasks and 10 reliability scenarios. The last
group specifies expected behavior for later fault testing. A written answer
about a fault does not demonstrate that the runtime survives it. Development
has 22 separate questions. Across both files, 98 source intervals resolve in
hash-checked manuals, and 14 structured ticket references agree with SQL on a
fresh seed. The review packet shows the question, reference, expected tools,
actual source text or SQL result. For behavior-only cases it shows the rubric.

Owner review corrected the three-way merge citation in D020 and refined the
evidence for T041, T042, T043 and T056. The manifest preserves the original
label digests alongside the frozen reviewed version. Test outcomes remain sealed. Some labels specify just one valid
source span even when the same information appears elsewhere.

## Development result

On the 105-manual research corpus, the existing BM25 scorer placed **all
registered evidence intervals in its top five chunks for 7 of 16** eligible dev
queries. Six other dev cases have no retrieval labels. Each required interval
must fit entirely inside a retrieved chunk. Alternate wording or an adjacent
chunk can therefore produce a miss. This is an evidence coverage measure.
The one Windows run built 2,052 lexical chunks and the in-memory index in
1,114 ms. Warm search latency was 3.13 ms at P50 and 4.95 ms at P95 across
16 searches, using nearest ranks. With 16 observations P95 is the maximum.
There were zero model calls and zero provider spend. End-to-end answer
accuracy, streaming TTFT and production throughput remain unmeasured.

The [candidate questions](../evaluation/m7_test_candidates.jsonl) and
[development questions](../evaluation/m7_dev.jsonl) stay outside runtime data.
The new corpus runs in the development benchmark. The interactive application
continues to use its historical GitHub Docs index. In one fresh Windows CLI
process a BM25 evidence preview took 4.74 s, including 4.67 s for retrieval and
context construction and 68 ms for article expansion. It made zero model calls.
This request exercises a different corpus, tokenizer and startup path from the
warm benchmark. In the restricted Windows shell application control blocked a
NumPy DLL. The same offline command succeeded in the normal Windows environment.

## Reproduce locally

From the repository root in PowerShell, with the prepared project environment
and the matching Git manual distribution:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/prepare_m7_corpus.py --manual-dir 'C:/Program Files/Git/mingw64/share/doc/git-doc' --license-file 'C:/Program Files/Git/LICENSE.txt' --revision 2.54.0.windows.1
& $py scripts/check_m7.py --review-html runs/m7/reference-review.html
& $py scripts/benchmark_m7_dev.py --output runs/m7/dev-retrieval.json
& $py -m enterprise_agent.cli ask --question 'How can I test my SSH connection to GitHub?' --strategy bm25
& $py -m pytest -q -m "not live and not network"
```

The QA call path is CLI or Streamlit → InteractiveQA.answer → question parts →
retrieval and context → source expansion → optional provider → citation checks.
In the CLI JSON and the UI's Request measurements panel, stage durations include
their child provider calls. Each call record carries its own duration, returned
model and nullable usage. The parent stage and child duration overlap. Model
setup failures before a chat attempt have zero calls. A timed-out attempt counts
as a call with unknown cost. Measurements contain no user text or credentials.

For an authorized response with provider usage, save the CLI JSON and run
`python scripts/price_m7_trace.py answer.json rate-card.json`. The card requires
`as_of`, `source` and `models`. Each exact model ID maps to `input`,
`cached_input` and `output` rates in USD per million tokens. Use the price
schedule applicable at request time. The estimate excludes local compute and
is separate from the actual provider invoice.

## Remaining roadmap

| Gate | Deliverable |
| --- | --- |
| M8 | Query rewrite, cross-encoder, parent-child retrieval and a retrieval ablation |
| M9 | Query router, evidence sufficiency, adaptive top-k and bounded follow-up |
| M10 | Versioned caches, context compression, model routing and joint quality/cost measurements |
| M11 | Fault injection, bounded retries, untrusted input handling and session isolation |
| M12 | Local FastAPI and Docker service, concurrency measurements, English report and demo |
