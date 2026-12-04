# Milestone progress

## M28 Linux HTTPS acceptance (2026-12-04)

Deployed two Uvicorn workers and an Nginx TLS proxy as WSL systemd user
services. A native Windows client verified the local certificate and received
401 without credentials and 200 for its authorized ticket lookup. A real API
restart preserved a synthetic knowledge answer and its citation hash. The
local deployment stays on loopback with its own private persistent data.
Internet-facing cloud deployment awaits a host and authorized access scope.
See [startup, checks and shutdown](V4_SERVICE.md#m28-local-linux-deployment).

## Local-first walkthrough

The single-command Windows demo exercised the real loopback API and verified
the answer text and source revision after document publication, replacement
and restoration. The unattended run displayed the validated ticket draft and
left it pending. The separate recovery check exercises ticket creation and
idempotent replay in a disposable test store.

## V4 service verification (2026-12-04)

The versioned API, scoped identities, transactional approvals, document queue,
hybrid updates and request metrics have local verification. The Compose CLI
validated both service configurations. Windows offline pytest passed 230 tests.
Four HTTP integration tests passed on private WSL PostgreSQL and Redis instances
with checked-in fixtures. Backup and restore preserved the committed ticket ID.
Two real Uvicorn processes served an approval across a restart on Windows and
WSL Linux. The [service guide](V4_SERVICE.md) records commands and load measurements.

Container startup, hosted CI execution, long-duration capacity and external
TLS deployment remain open. These runs made zero authenticated provider calls.

## V3 local retrieval, document and media gates

- **M14.** Both official multilingual snapshots are on D: and their ten
  assets passed digest verification. Real CPU inference covered all six
  development references in the top three with BGE-M3. Reranking put all
  six first. On four separately registered questions it moved one additional
  reference to rank one, at a substantial latency cost.
- **M15.** Three registered PDF cases produced correctly located structured
  regions at rank one. The fixed-window extraction baseline missed all three
  under the clean-region rubric. Inputs included an actual public two-column
  PDF, a synthetic table and a raster-only page.
- **M16.** An uploaded diagnostic was read using real local OCR and retrieved
  its Chinese documentation passage. The Streamlit test sent the incident
  to the existing ticket form, checked that no ticket existed before approval
  and checked that exactly one ticket existed after approval in an isolated DB.
  After correcting imported normalization weights, local Gemma also read the
  exact diagnostic. It did not finish a source-grounded English reply within
  the generation budget, and the UI withheld the incomplete output.
  Replaying the same evidence with a 12-minute answer budget produced an
  English explanation in 410 seconds and a Chinese quote verified against
  the pinned source. Both attempts are preserved in the V3 report.
- **M17.** The crop-only geometric matcher found three of four reference
  pages at rank one. The text-only page baseline found two. All raw rankings
  and the unrecognized crop were retained.
  In a separate text-to-page experiment, cached Gemma image tokens gave
  3/4 top-one hits. Fusion with BM25 gave 2/4. Scoring four pages took
  about seven minutes per question on this CPU.
- **M18.** The evaluation keeps multilingual, screenshot, region and page
  scores separate. The Windows offline suite with the UI extra passed 225
  tests. An initial Windows AppTest failure exposed the stdlib loopback
  socketpair used by asyncio. The test fixture now allows only the stdlib
  wakeup pair and still denies application-originated network connections.

[Run the demos and inspect the results](V3_MULTIMODAL.md)

## M14 baseline experiments, 2026-12-03

Moved from M13 review to the paired cross-language retrieval experiment.
The bilingual CLI returns citable passages for original and caller-translated
queries. Measured four configurations on the M13 development set. The
Windows offline suite passed 215 tests with six skips. Multilingual model
retrieval and reranking are pending a large-download budget decision.
[Experiment and ranked lists](RETRIEVAL_REPORT.md#m14-cross-language-development-baselines)

## M13 bilingual corpus review, 2026-12-03

Prepared three English and three Chinese GitHub Docs articles and eight
development cases. Reviewed six cross-language references against the source
text and two abstentions against the scope of the corpus. The offline verifier
matched all six original and normalized snapshots and located six reference
passages. Windows offline pytest passed 212 tests with six skips. The owner
review is pending before M14 retrieval experiments.
[Review packet](DATA_REPORT.md#m13-bilingual-development-corpus) ·
[Verifier](../scripts/check_m13.py)

## M10–M12 local verification

Completed the development and reviewed test retrieval comparisons, checked
agent failures and approval isolation, and exercised the FastAPI service over
real concurrent loopback connections. The focused fault and cache suite passed
47 cases. Docker build and startup await an available container runtime.
Full offline regression passed 212 tests with six optional skips on Windows
and 217 with one optional skip on WSL. The WSL run emitted 17 upstream
deprecation warnings. Lexical, adaptive and quality API lifespan configurations
each returned five actual source passages on the Windows model environment.
[Experiment report, limitations and demo](V2_EXPERIMENTS.md)

## M9 adaptive manual retrieval

The experimental CLI routes requests needing local observations to clarification.
For up to two explicit question parts it searches three child passages per part,
expands the source windows, and checks query-term overlap and exact long-option
presence. A part with no qualifying candidate gets one rewritten search over
twelve children. The response returns up to five excerpts overall and at most
2,000 characters per excerpt. Source IDs index the response's passages starting
at one. This offline path never calls a model.

Run `python scripts/evaluate_m9.py` to compare the fixed M8 parent-child
retriever with M9 on the reviewed development labels. The raw observations are
in `runs/m9/dev.json`. Complete registered evidence was present on 11/16 fixed
and 9/16 adaptive queries. On D004 the shallow search stopped on a candidate
without the reference span. D017 exhausted its budget and withheld the result
even though fixed retrieval found the span. Both systems covered both parts of
D019 and missed the first fact of D020. All three observation/ambiguity cases
requested clarification before search. There were 20 index calls across these
19 questions. The service and reliability cases are outside the manual search
experiment. Windows offline pytest passed 209 tests with six optional skips.

## M8 development retrieval ablation, 2026-12-02

Ran five paired strategies on 16 development questions with source intervals.
All use BM25 candidate selection, 12 candidates, at most five results and
2,000 characters per result. The parent-child variant searches 128-token
children with 24 tokens of overlap and expands their source intervals by up to
400 characters on each side. Baseline passages use 384 tokens and 64 overlap.
The cross-encoder scores query/passage pairs truncated to 256 tokens on CPU.
Strategy order rotates by case. Warm measurements exclude index and model setup.

| Strategy | All required intervals in final passages | P95 search and rerank |
| --- | ---: | ---: |
| Baseline | 7/16 | 4.55 ms |
| Rule-based query rewrite | 7/16 | 3.42 ms |
| Parent-child | 11/16 | 8.56 ms |
| TinyBERT rerank | 9/16 | 46.13 ms |
| Rewrite + parent-child + rerank | 11/16 | 36.09 ms |

These results concern development evidence coverage. P95 is the maximum of
16 observations. The same ceiling allows different actual amounts of text.
The parent-child result includes the effect of changing the child window.
Keep the production-facing demo default. These are the rerun results after owner review of the M7 references.

Run `python scripts/compare_m8.py` in the prepared project environment.
The local JSON receipt is `runs/m8/dev-ablation.json`. To prepare another
machine, download `tokenizer.json` and `onnx/model_quint8_avx2.onnx` from
the [Apache-2.0 model revision](https://huggingface.co/cross-encoder/ms-marco-TinyBERT-L2-v2/tree/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc)
into `data/models/m8-tinybert/`, using their basenames. PairRanker checks both
hashes before loading the quantized ONNX model. No Torch or remote inference is required.

## M7 reference review, 2026-12-02

Captured the M6 commit and tree, verified both historical M5 manifests, and ran
the original Windows offline suite (199 passed, six skipped). The V2 development
branch adds local Git manual ingestion, request measurements on the Docs desk,
a 100-question candidate test split and an independent 22-question development
split. The reviewed test labels are frozen in m7_inputs.json. Only the development
retrieval cases have been scored. [Acceptance evidence and commands](M7_EVALUATION.md)

## Portfolio closeout, 2026-12-02

The v1.1 roadmap ends at M6. Its local portfolio gate passed. The README,
English walkthrough and evaluation guide now cover both the frozen R09
failure and the subsequent interactive answer. Rechecked the two saved
follow-up receipts, all five citation intervals and sixteen frozen M5 hashes.
All 59 local file link occurrences inspected across the README, portfolio,
evaluation guide and follow-up review resolved in the prepared workspace.
Windows offline pytest passed 199 tests with six optional skips. This check
used existing receipts and incurred no new provider requests.

The owner's readability assessment remains open. Full-holdout live answer
accuracy and a paid native-versus-graph comparison remain unmeasured.
FastAPI, MCP and Docker are optional extensions in the specification.

## Interactive QA follow-up, 2026-12-02

The CLI and Streamlit Docs workspace now use per-part evidence selection,
bounded expansion into the reviewed original articles and a focused lookup
for the first public gap. Official excerpts show their link and lookup time.
Optional web verification can use one extra model request. Questions about
actual device state can request an observation. No shell tool was added.

Six Windows offline previews covered dense, BM25 and hybrid retrieval for
R09 and an additional two-part GitHub CLI question. R09 had both required
facts with dense and hybrid and one with BM25. The CLI question had both
with all three. Two authorized hybrid DeepSeek answers covered all four
subquestions. Five cited intervals matched the stored source exactly.
The answers used 5,677 input and 505 output tokens. Actual price was unavailable.
The optional online verifier was exercised with scripted responses only.

Windows project venv: 199 passed, 6 optional skips. WSL: 205 passed with
17 upstream deprecation warnings. All 16 M5 frozen inputs verified.
The bilingual review includes the remaining readability issue and both receipts.
[Owner review](../evaluation/ARTICLE_FOLLOWUP_REVIEW.md)

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not live and not network"
.\.venv\Scripts\python.exe -m enterprise_agent.cli ask --strategy hybrid_rrf --question "Using GitHub CLI, which command adds a signing key and how can I give that key a title?"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
```

## Paired live answer pilot, 2026-12-02

The owner authorized at most four DeepSeek calls on the public questions
R06 and R09. The new pilot runner first matched all four local contexts
against the original M5 freeze. The offline preview made zero requests.
The live run made exactly four requests with zero retries or web lookups.
The adapter returned `deepseek-flash`, 6,405 input tokens and 427 output
tokens. The invoiced amount was unavailable.

R06 produced a complete two-fact answer with hybrid retrieval and an
abstention with dense. On R09 each answer included its one supported fact
and signaled insufficient evidence. All four displayed citations matched
their original document intervals. The hybrid model's raw gap description
contradicted its own quoted port line on R09. The application displayed the
validated quote and a generic uncertainty sentence. Source support, missing
information and readability are assessed separately in the bilingual packet.
The two cases were selected after retrieval analysis. Full-suite live
generation and comparative live agent performance remain unmeasured.

Added `scripts/review_holdout_answers.py` and a single-request guard test.
Updated the QA, evaluation and portfolio records. Windows now has 190 passing
offline tests and six optional skips. WSL has 196 passing tests and 17
upstream warnings. The separate Windows core venv passed 178 with seven
optional skips. A common-secret-format scan found zero matches in the
selected source, documentation, fixture and test files.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.review_holdout_answers
# The following command spends a new request budget each time it runs.
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.review_holdout_answers --live --env-file .env
```

[Bilingual live answers and reviewer example](../evaluation/M5_LIVE_ANSWER_REVIEW.md) ·
[Local preview](../runs/m5_answer_pilot/20261202T020308895276Z/results.jsonl) ·
[Actual live output and token usage](../runs/m5_answer_pilot/20261202T020628888310Z/results.jsonl)

## M6 portfolio and reproduction, 2026-12-01

**Local portfolio gate passed.** The README now opens with the measured
result, architecture diagram, quick start and data provenance. The English
portfolio guide contains a four-minute walkthrough, two screenshots of the
actual offline Streamlit session, historical live traces and owner receipts,
and three CV bullets grounded in the experiment. No publication or Git action
was performed. The current specification ends at M6.

| Environment | Checks observed |
| --- | --- |
| Fresh Windows 3.11.15 core/dev venv | Installed the core lock from PyPI and built the project locally. `pip check` and the doctor passed. Final suite had 177 passes and seven optional graph/UI skips in 6.94 s. |
| Existing Windows project venv | 189 passed and six UI skips in 9.26 s. |
| Existing WSL environment | 195 passed in 139.20 s. |
| Fresh WSL Python 3.14.4, full extras | Installed both Linux QA and graph lock files. `pip check` and doctor passed. A query from outside the checkout returned five hybrid passages. All 195 offline tests passed in 13.33 s on the temporary Linux filesystem, with 17 upstream LangSmith deprecation warnings. |
| Local UI | Submitted a real offline question to the loopback Streamlit server. Captured and inspected the source list and expanded Windows answer passage. The capture server was then stopped. |

The Linux image lacks ensurepip. Its existing pip installed into the fresh
venv using `--python`, with no system changes. Both fresh installs used
package downloads. The full demonstration reused the existing verified
model, corpus and indices. Capture used an isolated headless browser profile.
The secret-format scan covered public-facing text, and ignore rules and the
blank key field in the example were checked. No original-code license or
publication destination was selected.

[README](../README.md) · [Portfolio, screenshots and reconstruction steps](PORTFOLIO.md) ·
[Exercises and interview Q&A](LEARNING_NOTES.md)

## M5 frozen evaluation and service checks, 2026-12-01

**Offline gate passed.** Two independent runs of the frozen retrieval pair
reproduced all 32 ordered hit lists, context texts and fact ranks. Hybrid
covered 18/19 facts and 12/13 complete contexts. Dense covered 15/19 and
10/13. Three unanswerable cases were inspected separately. This narrower
retrieval holdout plus 10 labeled service regressions prioritizes distinct
intents over the specification's approximate 40 held-out system cases.
The assistant checked labels against sources. Independent owner ratings
and live generation/agent comparisons were not obtained in this stage.

Fixed routing passed 10/10 service scenarios on retest. The first run
exposed a missing-ticket handling bug in the fixed control and its grader.
LangGraph passed all five routes executable without a provider. Five graph
cases and ten native cases were blocked for live evaluation by the absence
of a new paid trial authorization. Across 30 isolated case/strategy states
there were zero unexpected ticket writes. All approval actions at this stage
were simulated fixtures. No model API or public documentation search ran.

The full suite exercised tool contracts, citation validation, human approval,
cross-thread isolation, stale actions, expiry and idempotent recovery.
New scorer tests cover repeated source spans, out-of-bound evidence, retained
failures, negative denominators and unsupported fixed-workflow inputs.

**Code and artifacts.** Added `scripts/evaluate_holdout.py`, `scripts/evaluate_service.py`,
`src/enterprise_agent/agent/fixed.py`, `tests/test_holdout.py`,
`evaluation/m5_retrieval_test.jsonl`, `evaluation/m5_service_regression.jsonl`,
two freeze manifests, the bilingual M5 review, and `docs/EVALUATION.md`.
M6 added `docs/PORTFOLIO.md` and two PNGs in `docs/portfolio/`. Updated
README, progress, decisions, data report and learning notes. Raw outputs
and per-run summaries are in `runs/m5_holdout/` and `runs/m5_service/`.

**Executed entry points**

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_holdout
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_service
.\.venv\Scripts\python.exe -m pytest -q -rs -m "not live and not network"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
```

[Metrics and raw runs](EVALUATION.md) · [Bilingual question review](../evaluation/M5_RETRIEVAL_REVIEW.md) ·
[Freeze and routing decisions](DECISIONS.md)

## M4 retrieval comparison, 2026-12-01

**Gate passed.** Dense, BM25 and hybrid RRF can be selected in the GitHub Docs
workspace and through the CLI. On seven answerable development questions at
five passages, the final evidence context was complete on 6/7 for dense, 5/7
for BM25 and 7/7 for hybrid. At three passages hybrid fell to 5/7. Two private
questions returned topical results with no labeled answer. The run used only
the installed CPU model and existing corpus. M5 is pending owner instruction.

| Executed verification | Observed outcome |
| --- | --- |
| WSL sparse build and repeat build | 65 passages, 961 lexical terms. The artifact SHA-256 stayed identical on repeat. |
| WSL development comparison | 36 scored rows across four configurations. Recomputing the summary reproduced all four metric sets. |
| Dense baseline compatibility | Projecting the nine dense results into the M1.3 format reproduced its raw file byte for byte. |
| WSL real CLI evidence preview | The D03 hybrid `ask` command returned `evidence_only` with the literal GitHub username greeting. |
| Windows core venv | BM25 `search` returned ranked passages. The offline doctor passed. |
| Windows full offline pytest | 186 passed, 6 optional Streamlit tests skipped in 7.96 s. The follow-up dense/hybrid regression run passed all 16 tests. |
| WSL full offline pytest | 192 passed in 117.66 s. The 17 warnings came from the LangSmith dependency's deprecated asyncio check on Python 3.14. The UI test switched strategy, submitted a question and verified the recorded strategy after another switch. |

**Files.** Added `rag/sparse.py`, `rag/fusion.py`, `scripts/compare_retrieval.py`
and `tests/test_hybrid_retrieval.py`. Updated `rag/index.py`, `rag/answer.py`,
`enterprise_agent/cli.py`, `app.py`, `tests/test_qa_ui.py` and the M1.3
reporter's historical output projection in `scripts/review_retrieval.py`.
Updated the README, progress, decisions, learning notes, data report and
retrieval report. Local generated files are `data/indexes/bm25/index.json`,
`raw_results.jsonl` and `summary.json` under the linked run directory.

**Reproduce from PowerShell at the project root**

~~~powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m enterprise_agent.cli build-sparse
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.compare_retrieval
.\.venv\Scripts\python.exe -m pytest -q -rs -m "not live and not network"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
~~~

For each question, the service ranks the verified local passages, optionally
fuses branch ranks, then assembles the evidence within the shared token budget.
Answer generation and validation are downstream. The gate recorded zero LLM
requests. Hybrid at five is the candidate for evaluation on new questions.
[Comparison and failure analysis](RETRIEVAL_REPORT.md) ·
[Run summary](../runs/m4_retrieval/20261201T083516032306Z/summary.json) ·
[Exercise and interview questions](LEARNING_NOTES.md)

## M3 stateful LangGraph workflow, 2026-12-01

Added the optional English **Recoverable workflow** workspace and `workflow`
CLI with a separate SQLite checkpoint store. The native baseline and graph
call the same model and tool steps. The graph persists their conversation,
evidence, budgets and next node. Approval still goes through the M2 transaction
service. An exact ticket ID and an explicit draft form both work offline.

| Executed verification | Observed outcome |
| --- | --- |
| Windows offline pytest | 179 passed, 6 skipped in 5.68 seconds. All skips require the optional Streamlit environment. |
| WSL offline pytest | 185 passed in 110.18 seconds. All six UI tests ran. LangSmith emitted 17 upstream Python 3.14 deprecation warnings about `asyncio.iscoroutinefunction`. |
| Fresh Streamlit session | Reopened the pending draft by its saved thread ID, displayed the same content and approved it. A third session recovered the committed receipt. |
| Cross-process CLI exercise | Eight checks passed. Started with 100 tickets. Restarting at review and attempting a wrong thread or hash left the count at 100. |
| Forced termination after business commit | The worker exited with code 71 immediately after the real SQLite commit. A new process found 101 tickets and a graph waiting at the decision node. Recovery and repeated confirmation returned the same ticket ID. |
| Offline M01 multi-tool replay | Four checks passed. Three recorded model responses drove two actual local operations, ticket lookup followed by BGE/Chroma search. The rendered answer and its evidence references matched the M2.5 answer. |
| Rejection and isolation | Final fixture contained 101 tickets, one committed action, one rejected action and one new linked ticket. Read-only inspection found 100 tickets and zero approvals in the workspace seed. |
| Package compatibility | LangGraph 1.2.24 and SQLite checkpointer 3.1.3 were installed into the two project venvs. Both passed `pip check`. The graph dependency closure matched across platforms. |

Other offline checks covered unchanged native output for a read, synthetic
model-driven draft creation, staged tool budgets, thread isolation, conflicting
decisions, expiry, interrupted tool receipts and an uncertain model call. Draft
preparation and final writes were interrupted at different points to test each
recovery path. External provider requests for M3 were zero.

**Commands**

```powershell
.\.venv\Scripts\python.exe scripts/check_workflow.py
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/check_workflow.py --replay runs/m2_5_native/20261201T023806350402Z/M01/result.json
.\.venv\Scripts\python.exe -m pytest -q -rs -m "not live and not network"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
```

[Restart trace and database counts](../runs/m3_workflow/20261201T082228268189Z/results.json) ·
[Multi-tool replay](../runs/m3_workflow/20261201T082220252616Z/results.json) ·
[Interactive practice](../README.md#resume-a-workflow-after-a-restart)

**Files in this step**

- Added [workflow orchestration](../src/enterprise_agent/agent/workflow.py),
  [CLI commands](../src/enterprise_agent/workflow_cli.py) and the
  [recovery page](../src/enterprise_agent/workflow_ui.py). Updated the
  [native loop](../src/enterprise_agent/agent/loop.py), [approval service](../src/enterprise_agent/db/approval.py),
  [shared review controls](../src/enterprise_agent/ticket_ui.py), [CLI entry](../src/enterprise_agent/cli.py)
  and [Streamlit entry](../app.py).
- Added the [offline checker](../scripts/check_workflow.py),
  [workflow tests](../tests/test_workflow.py) and [page recovery test](../tests/test_workflow_ui.py).
  Updated [package configuration](../pyproject.toml) and added
  [tested graph constraints](../requirements.graph.lock.txt).
- Updated [README](../README.md), this progress record, [decisions](DECISIONS.md),
  [fixture provenance](DATA_REPORT.md) and [learning notes with an exercise and four interview questions](LEARNING_NOTES.md).

The checkpoint database and lock files are for a trusted, single-user local
demo. Live model performance and comparative strategy accuracy were not
measured in M3. The next milestone is M4, hybrid retrieval.

## M2.5 live native tool calls and human decisions, 2026-12-01

**Gate passed.** DeepSeek Flash completed the ticket, analytics and dependent
multi-tool cases against the synthetic seed. A private checklist question
produced an explicit abstention. The owner approved D01 and rejected D02.
Both decisions and their exact database effects were verified in independent
processes. Each case used an isolated database. The workspace seed retained
100 tickets and zero approvals.

| Executed check | Outcome |
| --- | --- |
| Seven initial live development cases | Six cases passed all their checks. Q01 retrieved the right document but submitted a noncontiguous quote. The application withheld it. |
| Q01 targeted retest and new Q02 | Both passed with the revised excerpt instruction, existing retriever and same provider. Each used two requests. The optional one-turn correction was exercised offline. |
| M01 dependent query | Three model requests, two tools. The document search used the modify/delete conflict revealed by the first ticket lookup. The final answer included the incident and its linked source sentence. |
| Approved/rejected side effects | D01 gained one open demo ticket, including after an approval replay. D02 gained zero. Receipts include the reviewed fields and actual final SQL counts. |
| Provider usage across the original seven, one retest and one new case | 17 requests, 34,438 input and 1,049 output tokens. Billed cost was not provided. |
| Windows offline suite | 167 passed, 5 optional Streamlit tests skipped. |
| WSL offline suite | 172 passed including the UI tests. |

The [bilingual review](../evaluation/M2_5_LIVE_REVIEW.md) links all nine run
records and the two human receipts. [README reproduction commands](../README.md#review-the-live-native-agent-demonstration)
include a read-only inspection command and opt-in live evaluation.

**Changes.** Added the [development cases](../evaluation/m2_5_dev.json),
[live runner and offline inspector](../scripts/review_native.py) and bilingual
review. Updated [native orchestration](../src/enterprise_agent/agent/loop.py),
[citation checking](../src/enterprise_agent/agent/evidence.py),
[regression tests](../tests/test_native_agent.py), README, this record,
[decisions](DECISIONS.md), [data provenance](DATA_REPORT.md) and
[learning notes](LEARNING_NOTES.md). No dependencies were added.

These are development demonstrations, with earlier cases retained under their
original prompt. M3, the LangGraph implementation, is a separate milestone.

## M2.4 human ticket decisions, 2026-12-01

The English Service desk page and the `review-ticket` CLI command show the
complete draft, operation, destination, linked source IDs, UTC expiry and
content hash. An explicit human decision can commit or reject the draft.
The UI accepts a manual offline draft and the same pending action returned by
the native loop. Model access remains limited to the four existing tools.

| Verification | Observed result |
| --- | --- |
| Windows offline regression | 164 passed, 5 optional Streamlit tests skipped in 4.06 seconds. |
| WSL offline regression | 169 passed in 74.27 seconds, including the two earlier QA UI tests and three new decision UI cases. |
| WSL Streamlit startup with a temporary practice database | Local health endpoint returned HTTP 200 and `ok` after 20.7 seconds. The server was then stopped. An initial 15-second probe timed out during startup. |
| Fresh CLI process per event, disposable 100-ticket database | All seven checks passed. Preview, wrong thread and wrong hash left the count at 100. Approve returned a ticket ID and raised it to 101. A fresh process replayed the approval with the same ID and count. |
| Reject a second draft and attempt to approve it later | Final database contained 101 tickets, one committed action and one rejected action. The one new ticket was open, had demo_user provenance, matched the reviewed fields and links, and passed foreign-key checks. |
| Concurrent decisions and transaction failure | Two confirmations returned one ID. Competing approve/reject events produced one winner. A simulated failure on the second document link rolled back the ticket, first link and state change. Retry then succeeded. |
| Expiry, content integrity and model access | Decisions at the exact expiry boundary produced zero inserts. Tests also rejected an unknown action, modified stored content, old hashes and model calls to decision functions. |
| Workspace verification | Read-only counts before and after the checks both showed 100 tickets and zero approvals. The acceptance run used no external provider calls. |

**Reproduce**

```powershell
.\.venv\Scripts\python.exe scripts/check_approvals.py
.\.venv\Scripts\python.exe -m pytest -q -rs -m "not live and not network"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
```

[CLI trace with before/after counts](../runs/m2_4_approvals/20261201T022855023946Z/results.json) ·
[Interactive practice and CLI commands](../README.md#review-and-decide-a-ticket-draft)

**Changes**

- Added the [approval service](../src/enterprise_agent/db/approval.py) and
  [Streamlit review screen](../src/enterprise_agent/ticket_ui.py). Updated the
  [repository](../src/enterprise_agent/db/repository.py), [CLI](../src/enterprise_agent/cli.py)
  and [app entry point](../app.py). The existing v2 database schema supports this flow.
- Added the [cross-process checker](../scripts/check_approvals.py),
  [transaction and security tests](../tests/test_ticket_approval.py) and
  [UI tests](../tests/test_ticket_approval_ui.py).
- Updated [README](../README.md), this progress record, [decisions](DECISIONS.md),
  [data provenance](DATA_REPORT.md) and [learning notes with an exercise and four interview questions](LEARNING_NOTES.md).

This is a local single-user decision boundary. Browser session loss can be
recovered through the CLI with the saved thread and action IDs. The UI's native
model-to-draft route was exercised with a scripted provider. M2.5 includes a
separate, chargeable live tool-calling evaluation and requires approval.

## M2.3 native tool-calling loop, 2026-11-30

A single CLI turn now handles native function batches, correlated results,
current-turn evidence, normalized repeats, time and call budgets, and a pause
on the first pending draft. The trace includes provider finish reasons, available
token usage, tool outcomes, evidence references and the final stop reason.

| Executed check | Observed result |
| --- | --- |
| Windows offline pytest | 155 passed, 2 skipped. The Windows environment lacks the optional Streamlit UI extra. |
| WSL offline pytest | 157 passed, including the two UI tests. |
| WSL offline end-to-end checker | Seven checks passed. Three scripted model turns performed two real local operations. The second used the resolution from SYN-0002 to retrieve the linked About SSH article and returned its SAML authorization sentence. |
| Retry the same draft against disposable SQLite | Both runs returned the same pending action ID. Pending rows went from zero to one. Ticket rows stayed at 100. A separate read-only check of the workspace database found 100 tickets and zero approvals. |
| Native CLI | Verified CLI help and the normal command path with an injected offline provider. The end-to-end run sent zero external provider requests. |

The first run passed the ticket category `access` to the article filter. It
retrieved zero passages and returned the verified ticket with an insufficient
evidence status. Its linked article is tagged `ssh`. The tool description now
clarifies which category the filter accepts. With the same question, resolution
text and top-k, omitting the unsupported filter retrieved the source.
[First run](../runs/m2_3_agent/20261130T135902465127Z/results.json) ·
[Retest](../runs/m2_3_agent/20261130T140118497216Z/results.json)

The scripted run establishes the application protocol and database behavior.
Actual provider tool selection and answer relevance on unseen questions await
live evaluation. The next substep is M2.4, an explicit human approval or
rejection and an idempotent ticket write. [Reproduction commands](../README.md#run-the-native-tool-calling-loop-offline)

**Files in this step**

- New runtime modules: [loop.py](../src/enterprise_agent/agent/loop.py) and
  [evidence.py](../src/enterprise_agent/agent/evidence.py).
- Updated entry points and contracts: [cli.py](../src/enterprise_agent/cli.py),
  [llm.py](../src/enterprise_agent/llm.py), [provider.py](../src/enterprise_agent/provider.py),
  [tools.py](../src/enterprise_agent/agent/tools.py) and [review_answers.py](../scripts/review_answers.py).
- Added [check_agent.py](../scripts/check_agent.py) and [test_native_agent.py](../tests/test_native_agent.py).
  Shared the ticket fixture in [conftest.py](../tests/conftest.py) and updated
  [test_agent_tools.py](../tests/test_agent_tools.py) and [test_deepseek_chat.py](../tests/test_deepseek_chat.py).
- Updated [README](../README.md), this progress record, [decisions](DECISIONS.md)
  and [learning notes](LEARNING_NOTES.md). The two JSON traces are linked above.

## M2.2 four allowlisted tools, 2026-11-30

Implemented strict input and output models, the tool registry and its local CLI
entry point. The database migration added the approvals table to the existing
v1 database inside a transaction. The frozen seed still matched its original
row hash. The workspace database contained 100 tickets and zero approvals
after verification.

| Tool | Observed result |
| --- | --- |
| `search_knowledge` | Actual local BGE/Chroma retrieval returned source text with verified offsets. For the question about the username in the SSH greeting, the specific verification sentence was absent at k=3 and present in chunk rank 6 at k=10. The alternate wording retrieved it at rank 2. The empty Python-environment category returned zero hits. |
| `query_tickets` | Exact lookup of SYN-0002 returned the stored resolution and its About SSH document ID. The 30-day SSH filter reported ten matches and returned two rows for a requested limit of two. |
| `analyze_tickets` | All category counts and duration means matched the frozen independent reference. Across the window, 19 of 28 tickets had a known duration. The overall mean was 32.99 hours. The five completed SSH tickets averaged 36.03 hours. |
| `create_ticket_draft` | Two submissions of the same request against a disposable seed returned the same pending action and hash. Approval rows went from zero to one. Ticket rows stayed at 100. |

The initial local check assumed a particular article would rank first and
failed. The recorded run keeps that original wording, measures evidence at both
cutoffs, and records the alternate phrasing separately. Ten local calls used
zero provider requests. [Trace records](../runs/m2_2_tools/20261130T133319606389Z/results.json)
· [Run the tools](../README.md#run-individual-service-desk-tools)

Windows offline tests reported **141 passed, 2 optional UI tests skipped**.
WSL offline tests reported **143 passed**. Tests include literal wildcard
search, date boundaries, zero and missing duration, unknown operations, schema
upgrade, concurrent draft retries and changed-content conflicts.
The next substep is M2.3, the bounded native tool-calling loop.

## M2.1 ticket database, 2026-11-30

After the owner's instruction to proceed from M1.4, built the first M2
database slice. The M1.4 online lookup had a real source check. The latest
M1.4 prompt still has no new paid generation measurement.

| Executed check | Result |
| --- | --- |
| Windows `python -m enterprise_agent.cli seed-tickets --count 100 --seed 42`, invoked twice | Schema v1, 100 tickets, 100 distinct titles, 100 comments, 97 linked tickets and 8 distinct referenced articles. Same row hash on both runs. |
| `python scripts/check_tickets.py` | SQLite integrity passed, zero foreign-key violations. Independent SQL matched the frozen Python reference for status counts and 30-day denominators and duration sums. |
| `python scripts/check_tickets.py --ticket SYN-0002` | Displayed the synthetic incident, resolution, source identity, article link and dated support comment. |
| Windows `python -m pytest -q -rs` | 132 passed, 2 optional Streamlit tests skipped. |
| WSL `python -m pytest -q` | 134 passed. |

The test suite covers concurrent initialization, refusal to overwrite a different
snapshot, preserved user rows, rollback on an invalid record and temporal and
foreign-key checks. This step required no model calls, downloads or new
dependencies. The next specified substep is M2.2, the four allowlisted tools.
[Data report](DATA_REPORT.md) · [Reproduction commands](../README.md#inspect-the-synthetic-ticket-database)

## M1.4 evidence-only answers and online lookup, 2026-11-30

Traced U03's incorrect August date to the historical empty-excerpt control.
Eight local articles were checked. Two contain the November cutoff. Revised
the production prompts, UI, CLI and comparison runner to withhold unsupported
values. Live interactive questions with a local evidence gap can now search
official public GitHub Docs and display a source paragraph. Private operational
facts refer the user to their internal source.

| Verification | Outcome |
| --- | --- |
| Replay U03 empty input with a real public lookup | Local abstention, correct RSA paragraph and official URL. Verified the lookup in Windows and WSL. |
| Replay the historic guess inside a claim with a genuine citation | The application withheld the answer. A quote-only response with the correct cutoff passed. |
| Replay the D03 and D08 inputs | D03 retained the concrete mismatch. D08 abstained and called neither the provider nor a public endpoint. |
| Windows `python -m pytest -q -rs` | 119 passed, 2 optional Streamlit tests skipped. |
| WSL `python -m pytest -q` | 121 passed, including UI ordering and no repeated lookup on rerun. |

No paid requests in this round. The web lookup uses the current official
article body. The saved experiment and frozen corpus remain available for
audit. M1.4 awaits owner review. [U03 audit and source record](QA_REPORT.md)

## M1.4 worked comparison and held-out questions, 2026-11-30

Implemented a source-checked identity example in the common UI/CLI service.
The previous D03 draft now fails an offline replay. With the same evidence,
model and per-call budget, D03 and D08 both passed a fresh production call.
A display-only replay verified a shorter D03 greeting while preserving citations.
The four predeclared new questions then received one generation per condition.
Full answers covered 4/4 with retrieved excerpts and 2/4 with empty excerpts.
Final offline results were 107 passed in WSL and 106 passed, one optional UI
test skipped on Windows. The gate and comparison made ten requests with zero
retries. M1.4 awaits owner review. [QA report](QA_REPORT.md) ·
[Bilingual production responses](../evaluation/M1_4_LIVE_REVIEW.md)

## D03 and D08 live retest, 2026-11-30

Revised the general prompt for worked identity checks and missing private facts.
Added repeatable `--case` selection to the review command. Two live requests used
the same evidence as the previous run. D08 passed. D03 still substituted a literal
placeholder for a worked example, so the conditional paired comparison did not
run. Four new cases and their rubric were prepared without sending them to the
provider. [Retest report](QA_REPORT.md) · [Comparison plan](../evaluation/M1_4_COMPARISON_PLAN.md)

## D03 owner review, 2026-11-30

The owner found the nine-case run's D03 answer unclear and pointed out that it
contains no example. Recorded a failed usability check and added a bilingual
worked comparison to the [review document](../evaluation/M1_4_LIVE_REVIEW.md).
The raw model output is preserved. The current prompt already requests a worked
example when the source shows a placeholder. Its live effect remains unverified.

## M1.4 nine-case live evaluation, 2026-11-29

Ran the current development set once with the revised diagnostic prompt and
zero automatic retries. The live application returned five supported answers,
three insufficient answers and one citation error. D06's formatting mismatch
was repaired and verified against the frozen model output. D03 now opens with
an account check but omits the worked comparison. D08 abstains yet introduces
an irrelevant period. The latest prompt changes for these two cases await live
verification. M2 has not started.

| Executed check | Result |
| --- | --- |
| WSL `python scripts/review_answers.py --live --env-file .env` | 9 requests, 9 responses, 1 application error (process exit 1), 14,698 tokens |
| Production retrieval and citation resolution with all nine saved drafts | Identical retrieved evidence, D06 recovered, 15/15 replayed citations match original spans; zero provider calls |
| Windows `python -m pytest -q -rs` | 88 passed, 1 optional UI test skipped |
| WSL `python -m pytest -q` | 89 passed in 29.28 s, zero skipped |

Changed `scripts/review_answers.py` to retain model drafts, request counts,
duration and the prompt fingerprint. Updated `rag/answer.py`, regression tests
and the [QA report](QA_REPORT.md). The [bilingual review](../evaluation/M1_4_LIVE_REVIEW.md)
preserves all original user-visible answers, including the D06 error.

## M1.4 first live check, 2026-11-29

The owner authorized D03 as the first live case. The existing QA service returned
a validated DeepSeek answer on one request with zero retries. All four citations
matched the source documents. The answer eventually identified the username in
the greeting but led with the known exit code and omitted the concrete account
comparison requested in the review. Eight cases still await live evaluation.
The [QA report](QA_REPORT.md) records the result, manual assessment, token usage
and estimated cost.

After reviewing D03, revised the general diagnostic-answer prompt to put the
observable sign and the success condition in the first claim. An offline replay
verified the prompt, retrieved passages and citation mapping. Live answer quality
under this revision remains open for the M1.4 nine-question evaluation.

## M1.4 offline checkpoint preceding the live run, 2026-11-29

The owner authorized the next development step. An English Streamlit chat and
the `ask` CLI now use the same grounded answer service. Local preview works on
the existing WSL installation with zero provider requests. At this checkpoint,
live QA awaited credentials and separate cost approval. The [QA report](QA_REPORT.md)
covers the nine cases and scripted checks.

| Command or check | Result |
| --- | --- |
| Windows project Python, baseline `-m pytest -q` | 61 passed |
| WSL pip install of Streamlit against `requirements.retrieval-linux.lock.txt`, then offline editable install and `pip check` | Streamlit 1.67.0 and 12 supporting packages added. All 90 previous pins preserved. No broken requirements. |
| WSL `python -m pip freeze --all --exclude-editable` | 103 exact pins captured in `requirements.qa-linux.lock.txt`; a separate fresh installation was not performed |
| Windows `python -m pytest -q -rs` | 82 passed, 1 skipped (optional Streamlit absent), 0 failed in 1.99 s |
| WSL `python -m pytest -q -rs` | 83 passed, 0 skipped, 0 failed in 32.61 s, including Streamlit AppTest |
| WSL `python scripts/review_answers.py` | 9/9 returned evidence_only. Context contained 13/14 labeled spans. Zero provider responses. |
| WSL `python -m enterprise_agent.cli ask` through Windows PowerShell | Evidence preview returned a trace and three source passages on the README query. Explicit live mode with blank settings returned exit 1 and PROVIDER_UNCONFIGURED before sending a request. |
| Real index with scripted model outputs | D03 quote and D07 partial quote mapped to correct source offsets. D08 and D09 showed the pending format. A fabricated S999 was rejected. |
| Local Streamlit server, loopback health check and actual D03 through AppTest | HTTP 200 from Windows, three source panels, greeting present, conversation cleared |

Added `app.py`, `.streamlit/config.toml`, `src/enterprise_agent/provider.py`,
`src/enterprise_agent/rag/context.py`, `src/enterprise_agent/rag/answer.py`,
`scripts/review_answers.py`, `requirements.qa-linux.lock.txt`, `docs/QA_REPORT.md`
and three test modules (`test_grounded_answers.py`, `test_deepseek_chat.py`,
`test_qa_ui.py`). Updated `cli.py`, `pyproject.toml`, `.env.example`, README,
the data report, progress, decisions and learning notes. Generated the local
run under `runs/m1_4_qa/`. No new datasets, model weights, paid API calls,
commits or pushes were involved.

## M1.3 complete, 2026-11-29

The owner approved the revised bilingual review and authorized the next step.
The English evaluation records now carry the reviewed questions and reference
answers. D03 identifies the account from the username in the successful greeting.
D08 and D09 start with "Pending confirmation", name the missing information and
say who can confirm it. Evidence review added two spans, bringing the total to 14.

The local retrieval CLI indexes the eight frozen articles as 65 passages. The
[retrieval report](RETRIEVAL_REPORT.md) gives ranks for all nine dev questions.
The next approval gate is M1.4, covering cited answers and the minimal UI.

| Executed command or verification | Observed result |
| --- | --- |
| Windows project Python, offline pytest before implementation | 52 passed |
| `python scripts/fetch_embedding.py` | Verified pinned INT8 ONNX weights and tokenizer, 34,472,227 bytes total |
| WSL `python -m pip check`, `python -m enterprise_agent.cli doctor` | No broken requirements, active project venv, offline provider check passed |
| WSL `python scripts/prepare_corpus.py --check` and `python scripts/check_smoke.py` | 8 articles, 41,611 characters, 7 answerable and 2 unanswerable questions, all 14 labeled spans verified |
| WSL `python -m enterprise_agent.cli build-index`, then run again in a fresh process | Both returned the same collection and 65 chunks |
| WSL `python -m enterprise_agent.cli search --question "Which GitHub account did my SSH test authenticate as?" --top-k 3` | Three ranked passages with source and span metadata. The second contains the example greeting for this shorter query. |
| WSL `python scripts/review_retrieval.py` | Document Recall@5 0.9286, MRR@5 0.9048, full passage evidence on 6/7 answerable cases, 13/14 spans found. Two independent final runs produced the same raw SHA-256. |
| Independent cosine scan and source checks | All 45 returned positions matched exact search. All 65 stored texts matched their source slices. D07's missing evidence ranked ninth. |
| Windows `python -m pytest -q -m "not live and not network"`, WSL `python -m pytest -q` with the default offline markers | 61 passed in 1.95 s on Windows and 61 passed in 6.86 s on WSL, zero failed or skipped in both runs |

The host's Windows application policy blocked the native Chroma Rust extension.
The complete path ran on the already installed Ubuntu/WSL2 with CPython 3.14.4
using a separate virtual environment inside the checkout. The Linux lock contains
90 exact package versions. It was captured from the working environment. A second
fresh installation from that lock was not exercised. No provider account or key
was required. Paid API calls, dataset downloads, commits and pushes for this
milestone were all zero.

| Changed files | Purpose |
| --- | --- |
| `evaluation/QUESTIONS_AND_ANSWERS.md`, `evaluation/dev_smoke.jsonl`, `scripts/check_smoke.py`, `docs/DATA_REPORT.md` | Approved questions, English answers, evidence checks and review status |
| `src/enterprise_agent/rag/embeddings.py`, `chunker.py`, `index.py`, `src/enterprise_agent/cli.py` | Local encoder, token-aware chunks, persistent index and retrieval commands |
| `scripts/fetch_embedding.py`, `scripts/review_retrieval.py`, `tests/test_dense_retrieval.py` | Explicit asset download, ranked results, evidence scoring and regression checks |
| `pyproject.toml`, `requirements.retrieval-linux.lock.txt`, `.gitignore` | Optional retrieval dependencies, tested platform versions and generated paths |
| `README.md`, `docs/RETRIEVAL_REPORT.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/LEARNING_NOTES.md` | Reproduction commands, results, decisions, exercise and four English interview questions with answers |

Generated locally under `.venv-wsl/`, `data/models/`, `data/indexes/chroma/` and
`runs/m1_3_dense/`. The Windows project venv also received the optional retrieval
dependencies during the native compatibility check.

## M1.2 ready for owner review, 2026-11-28

The owner authorized acquisition of 8–12 whitelisted public English GitHub Docs
articles. Eight were captured and reviewed. The [data report](DATA_REPORT.md)
contains per-article checks and nine English development questions. The
[source record](../data/SOURCES.md) identifies the license and immutable content digests.

| Executed check | Observed result |
| --- | --- |
| Offline pytest before edits | 40 passed |
| `python scripts/fetch_documents.py` | 8/8 final HTTP 200, one redirect, 54,387 response bytes |
| `python scripts/prepare_corpus.py` and `--check` | 8 articles, 41,611 cleaned characters, identical JSONL digest |
| `python scripts/check_smoke.py` | 7 answerable, 2 unanswerable, 12 exact evidence spans |
| `python -m pytest -q -m "not live and not network"` | 52 passed, 0 failed, 0 skipped |
| `python -m enterprise_agent.cli doctor` and `python -m pip check` | Offline doctor passed, live_unverified, no broken requirements |

Added corpus acquisition, preparation and smoke verification scripts, the small
GitHub Docs cleaning module and regression tests. Generalized the document capture
timestamp field to support public records. Updated ignore rules, README and project
documentation. The managed shell blocked a direct invocation of `pytest.exe`.
The supported venv `python -m pytest` entry point ran successfully.
At the M1.2 checkpoint, model download and index construction were pending owner review.

## M1.1 passed on 2026-11-27

The next-step request authorized the offline fixture gate. Added three English
synthetic documents and their manifest in `data/fixtures/`, the `rag` package with
`loader.py` and `chunker.py`, and `tests/test_ingestion.py`. Extended `cli.py` with a
read-only preview and updated the README, decisions and learning guide. The
[data report](DATA_REPORT.md) records the observed counts and source checks.

| Executed command (project venv) | Observed result |
| --- | --- |
| `python -m pytest -q -m "not live and not network"` before edits | 19 passed in 1.63 s |
| `python -m enterprise_agent.cli inspect-fixtures` | 3 documents, 8 chunks, 3 sample citations, exit 0 |
| `python -m enterprise_agent.cli inspect-fixtures --chunk-size 24 --overlap 6` | 3 documents, 20 chunks, 3 sample citations, exit 0 |
| `python -m enterprise_agent.cli inspect-fixtures --chunk-size 6 --overlap 6` | Invalid overlap rejected, exit 1 |
| `python -m pytest -q -m "not live and not network"` after implementation | 40 passed in 2.01 s, 0 failed, 0 skipped |
| `python -m enterprise_agent.cli doctor` and `python -m pip check` | Offline provider check passed, live_unverified, no broken requirements |

The package was already editable. M1.1 used the existing dependencies and required
zero external requests, model calls or downloads. M1.2 (8–12 real documents) awaits
explicit acquisition approval. A reviewed real corpus, model token counts and semantic
retrieval performance remain future work.

## M0 passed on 2026-11-27

The installed package imports, the offline doctor succeeds without credentials, and
all 19 tests pass in both the project venv and a fresh venv on the same machine.
Provider status at that gate was `live_unverified`.

## Development machine

| Item | Observed result |
| --- | --- |
| Initial project | The existing root contained only AGENTS.md and PROJECT_SPEC.md. Git status reported no repository. Both inputs were read before implementation. |
| OS and CPU | Windows 11 x64, kernel 10.0.26300, Intel Core i5-13500H, 16 logical processors visible to the process. |
| Memory and disk | 15.69 GiB physical RAM, 1.94 GiB available at inspection. D: had about 127.0 GiB free. These are point-in-time measurements. |
| GPU | NVIDIA GeForce RTX 3050 6GB Laptop GPU, 6144 MiB total, driver 610.60. M0 runs on CPU. |
| Python | The launcher and PATH selected CPython 3.14.6. The project venv uses CPython 3.11.15, based on D:\anaconda_envs\Quant\python.exe, with system site-packages disabled. |
| Tools | Git 2.54.0.windows.1, venv pip 24.0, setuptools 79.0.1, wheel 0.48.0. |
| Application and tests | enterprise-agent 0.1.0, Pydantic 2.14.4, pydantic-settings 2.16.3, pytest 9.2.0. All 16 environment pins are in the lock. |
| Network | The WLAN interface was up. In-sandbox DNS lookup for PyPI failed. An approved public HTTPS HEAD request to the pytest index returned 200. PyPI subsequently supplied the small build, runtime and test dependencies. The production API was not contacted. |

CIM resource queries were unavailable in the sandbox. The CPU registry entry, Windows
memory API, filesystem free-space query and nvidia-smi provided the hardware observations.
The optional uv interpreter inventory also failed to persist its sandbox cache. The
implementation uses the standard library venv and pip.

## Actual changes

| Area | Files and purpose |
| --- | --- |
| Project root | README.md, pyproject.toml, requirements.lock.txt, .env.example, .gitignore. These cover setup, packaging, exact environment versions and local configuration. |
| Installed application | src/enterprise_agent/__init__.py, config.py, llm.py and cli.py. These implement typed settings, normalized messages and responses, a scripted fake and the doctor command. |
| Offline tests | tests/conftest.py, test_config.py, test_llm.py and test_cli.py. Coverage includes configuration precedence, error redaction, tool metadata, script exhaustion and the installed module running outside the checkout. |
| Documentation | docs/PROGRESS.md, docs/DECISIONS.md and docs/LEARNING_NOTES.md. The decision record reviews the design and the future probe. The learning guide includes an exercise and four interview answers. |
| Generated locally | .venv/, editable-install metadata and Python/pytest caches. Local generated files are ignored by the supplied .gitignore. |

## Executed checks and results

Commands below were run from the existing root. `<venv-python>` denotes the full
project venv executable. Use the [PowerShell quick start](../README.md) to replay.

| Command or check | Observed outcome |
| --- | --- |
| `py -0p`, `python -VV`, `git --version`, `git status --short --branch` | Identified the default interpreter and Git version. Git status exited 1 with “not a git repository.” |
| `D:\anaconda_envs\Quant\python.exe -I -B -m venv .venv` | Created .venv. sys.prefix and sys.base_prefix differed, user site was disabled, SSL imported and pyvenv.cfg showed include-system-site-packages=false. |
| `<venv-python> -m pip --isolated --disable-pip-version-check install --no-cache-dir --index-url https://pypi.org/simple --retries 1 --timeout 25 -e ".[dev]"` | Built and installed the editable package into the project venv. |
| `<venv-python> -I -c "import enterprise_agent; print(enterprise_agent.__file__)"` (also read distribution version) | Import resolved to the project's src/enterprise_agent/__init__.py. Distribution version was 0.1.0. |
| `<venv-python> -m enterprise_agent.cli --help` | Listed doctor as the available subcommand. Exit 0. |
| `<venv-python> -m enterprise_agent.cli doctor` and `doctor --env-file .env.example` | Package found, venv active, all three settings unset, fake check passed, live_unverified. Exit 0. |
| Doctor with a temporary HTTP endpoint | Reported a redacted base_url configuration error. Expected exit 1. |
| `<venv-python> -m pip check` | No broken requirements found. Exit 0. |
| `<venv-python> -m pytest -q -m "not live and not network"` | 19 passed in 3.51 s, 0 failed, 0 skipped. |
| `<venv-python> -m pytest -q` | Default offline selection also passed all 19 tests in 1.13 s. |
| `<venv-python> -m pip freeze --all --exclude-editable` | Wrote 16 pins to requirements.lock.txt. The local editable application is installed separately. |

**Clean rebuild.** Created a temporary CPython 3.11.15 venv, installed
`-r requirements.lock.txt`, then installed the project using
`--no-index --no-build-isolation --no-deps -e ".[dev]"`. Compared the new freeze with
the lock line for line. All 16 entries matched. Pip check passed, the doctor passed
from outside the project, and pytest reported **19 passed in 1.45 s, 0 failed, 0 skipped**.
The temporary environment was cleaned up.

During one earlier editable rebuild, setuptools interpreted the braces in the managed
sandbox's temporary path as a variable and failed. Repeating the local build with
`TMPDIR` pointing to a plain directory under .venv succeeded. The clean rebuild
also succeeded with an ordinary Windows temporary path.

## Gate and limitations

- The Windows offline gate has no outstanding installation step. Linux and other
  interpreter versions have not been tested.
- No project or candidate-provider key was present in the inspected process. The
  candidate is DeepSeek. Ordinary chat, JSON output, tool calls, round trips, latency
  and cost remain unmeasured. See the [bounded probe plan](DECISIONS.md).
- M0 activity included package downloads and reading public provider documentation.
  There were zero authenticated provider calls, corpus or model downloads, Git commits
  or pushes. There is no retrieval or ticket-management demo at this gate.
