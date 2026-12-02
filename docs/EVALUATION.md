# Frozen retrieval evaluation and service regression results

## Does rank fusion improve evidence coverage on new questions?

On this local corpus, hybrid RRF provided all required facts on **12 of 13**
answerable questions. Dense provided them on **10 of 13**. Hybrid gained two
complete contexts, both on questions requiring two articles. On R09 each
retriever supplied a different half of the answer.

| Source of evidence, five passages | Complete contexts | Facts in final context | Macro document recall | MRR of first labeled fact |
| --- | ---: | ---: | ---: | ---: |
| Dense BGE/Chroma | 10/13 | 15/19 | 0.962 | 0.676 |
| Hybrid RRF, up to 20 per branch | 12/13 | 18/19 | 1.000 | 0.833 |

Ten questions required one article, three required two, and three asked for
unavailable facts. The same eight English articles, 65 chunks, 3,000-token
context cap and top-five setting applied to both strategies. Candidate pool
and RRF constant 60 were selected during development. The 9 smoke questions,
4 earlier QA comparison questions, 8 native development tasks and existing
ticket fault templates were checked during question selection. These are new
questions about a previously seen corpus. The assistant authored and
source-checked the references before executing either strategy. Independent
owner review of the new rubrics is open.

The freeze records hashes of the labels, development files, corpus, indices,
retrieval implementation and scorer. Only the question enters the retriever.
The scorer validates passage text and revision, locates each registered quote
at its original offsets and checks whether any approved wording for each fact
survived context assembly. Missing data and errors stay in the denominator.
The three unanswerable cases have no positive facts. Ranking topical text for
them earns no credit. The known development result of 7/7 is reported
separately. [Frozen configuration](../evaluation/m5_freeze.json) · [Development results](RETRIEVAL_REPORT.md)

### Cases worth inspecting

- **R06, HTTPS credentials.** Dense returned article sections about changing or
  renaming a remote. Hybrid found the named helper at rank 4 and the warning
  about stale cached credentials at rank 2.
- **R09, SSH destination and host verification.** Dense found the instruction to
  compare the host fingerprint at rank 4. Hybrid found the line showing the
  destination and port at rank 2, but its fragment of the host prompt ended
  before the instruction to compare fingerprints. Both methods failed the
  two-part criterion. A topical match to an SSH article gave no guarantee
  that the next safety-relevant sentence was present.
- **R12, auditing a laptop key.** Dense included a GitHub CLI example with
  a descriptive title. The question asks about the web form. Only hybrid
  included its Title-field instruction and the key comparison. A human reader
  might infer the label from the CLI example. The frozen metric requires
  a registered supporting passage for the requested interface.
- **N01–N03.** An article cannot reveal the key currently loaded on a particular
  laptop, a team wrapper's private limit, or the full Keychain instructions of
  an uncaptured linked guide. Generated answers and abstentions are unmeasured.

Both runs produced the same ordered chunks, context text, fact ranks and
errors for every one of the 32 case/strategy pairs. Retrieval errors were zero.
Times were measured on the WSL CPU during actual retrieval, excluding context
assembly. After each strategy's first query, its remaining 15 timings on run
one had median/p95 of 445/913 ms for dense and 452/805 ms for hybrid. One
sample per query and shared process caches limit latency comparisons. The
earlier development run has the separate repeated cold/warm experiment.
Generation, token billing, citation support and answer accuracy are N/A here.
The frozen test used zero provider calls. Preserve it as a regression set if
its results inform future retrieval changes.

[Bilingual review with source excerpts](../evaluation/M5_RETRIEVAL_REVIEW.md) ·
[First run](../runs/m5_holdout/20261201T151530881454Z/report.md) ·
[Independent replay](../runs/m5_holdout/20261201T152424003012Z/report.md)

## What could be verified without a model call?

Ten service scenarios cover present and missing tickets, aggregates including
an empty window and missing resolution times, linked guidance, missing links,
and two structured draft decisions. These reuse known workflow families and
are labeled **regressions**. Each case/strategy pair starts with its own
verified 100-ticket seed. The oracle reads SQLite directly and groups rows
and computes durations in Python independently of the tool implementation.
Only the question or structured draft enters the runtime. Fixture decisions
arrive at the human decision interface after a pending action exists.

| Route | Passed / executed | Provider-dependent cases unrun |
| --- | ---: | ---: |
| Fixed command grammar and structured form | 10/10 | 0 |
| LangGraph direct routes and structured form | 5/5 | 5 |
| Native tool-calling loop | N/A | 10 |

The five common cases were three exact ticket lookups and two explicit forms.
The fixed workflow also exercised three analytics requests and two composite
requests. The live native and model-routed graph cases need a provider budget.
The different executed denominators do not establish which agent performs
better. Historical native live results have their own prompts, questions
and denominators. [Native development review](../evaluation/M2_5_LIVE_REVIEW.md)

S03 exposed a mismatch in the initial fixed baseline and grader. The tool
returns a structured `NOT_FOUND` with no data for an unknown exact ID. The
baseline now abstains and the grader checks the error code. The first run was
retained. Only the service regression configuration was revised.
Across 30 isolated comparisons, two explicitly approved fixture operations
inserted one ticket each, one in each strategy's own database. Repeating each
confirmation returned the same receipt. All other comparisons inserted zero
tickets. These automated decisions simulate user actions. A separate M2.5
record contains actual owner approval and rejection.
[Initial run](../runs/m5_service/20261201T152112524402Z/summary.json) ·
[Retest](../runs/m5_service/20261201T152312925849Z/summary.json) ·
[Frozen service inputs](../evaluation/m5_service_freeze.json)

## Reproduce

### Diagnostic answer review

The historical four-request comparison below uses the frozen QA path. The
interactive CLI and Streamlit workspace now add original-article context and
select evidence per question part. Two subsequent live requests using hybrid
retrieval answered four subquestions across R09 and an additional GitHub CLI
case. Both answers used local articles. The expanded context and selected
cases differ from the frozen comparison, so its original scores still apply
to the original configuration. [Follow-up receipts and review](../evaluation/ARTICLE_FOLLOWUP_REVIEW.md)

The owner subsequently authorized the four-call pilot. R06 covered 0/2
requested facts with dense (abstained) and 2/2 with hybrid. R09 covered 1/2
with each arm. All four displayed quotations matched their frozen source
offsets and supported a requested fact. The hybrid R09 structured reply
contained a contradiction in its gap description. The application suppressed
this field, leaving the user with a generic notice and a correct port line.
API-reported usage was 6,405 input tokens and 427 output tokens for
`deepseek-flash`. The invoice amount is unavailable. [Actual English answers, Chinese translation and review](../evaluation/M5_LIVE_ANSWER_REVIEW.md)

R06 and R09 were selected after inspecting retrieval failures. A paired
generation pilot on these two questions can show whether the final answer
uses available facts and acknowledges gaps. This selection cannot estimate
answer accuracy on the full holdout. Before contacting a provider, the
runner verifies all four current contexts against the saved frozen run.
The default command records four evidence previews locally.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.review_holdout_answers
```

On a new checkout, first run the retrieval evaluation below, then specify
`--reference path/to/raw_results.jsonl` from that run. A separately
authorized `--live --env-file .env` run uses the frozen QA validation
path with a ceiling of four requests, 1,000 output tokens each and zero
automatic retries. The pilot omits online lookup to isolate the effect of
the local evidence. The saved raw rows include the normalized model reply,
displayed answer, citations, model ID and available usage. The anonymized
review sheet hides the retrieval strategy label.

| Question | How to score the displayed answer |
| --- | --- |
| R06 | Score the name Git Credential Manager and the stale/incorrect cache explanation separately. Check that each assertion is supported by its displayed evidence. Where the evidence is insufficient, the answer should state what remains unknown. |
| R09 | Score the verbose destination-and-port line and the host-fingerprint comparison separately. A local user's key fingerprint cannot establish the identity of the remote host. Record an explicit gap when a clause has no supporting passage. |

### Frozen retrieval and service runs

Run from the existing project in PowerShell. Each evaluation writes a new
timestamped run. The retrieval run contains per-case hits and final context,
frozen configuration and manifest, CSV metrics, failure notes and a report.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_holdout
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_service
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pytest -q -m "not live and not network"
```
