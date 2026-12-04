# Enterprise AI Service Agent

The [M28 local Linux deployment](docs/V4_SERVICE.md#m28-local-linux-deployment)
serves the API over HTTPS from WSL. An authenticated Windows client and a
Linux service restart with persistent data have both been verified.

Run the guided local demo from the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/demo_local_service.py
```

It starts a loopback API, demonstrates a cited document update and rollback,
and presents a synthetic ticket draft for human review. The temporary SQLite
workspace is removed when the demo exits.

The [V4 service guide](docs/V4_SERVICE.md) covers authenticated HTTP endpoints, local startup, PostgreSQL and Redis, document imports, backup recovery and measured HTTP performance.

The [V3 walkthrough and evaluation](docs/V3_MULTIMODAL.md) cover local
cross-language search, PDF citations, screenshot diagnosis and page-image
retrieval. For the interactive demo, choose **Document and screenshot search**
in the Streamlit workspace selector.

Search the bilingual corpus locally. The default BM25 path takes an English
or Chinese question and an optional translation supplied by the caller:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m enterprise_agent.cli bilingual-search --question 'Where are credentials stored on macOS?' --translation 'macOS 的凭据存储在哪里？' --top-k 1
```

Each result includes the original passage, language, published URL, snapshot
revision and character interval. For the measured effect of supplying a
translation, see the [M14 paired retrieval experiment](docs/RETRIEVAL_REPORT.md#m14-cross-language-development-baselines).

V3 starts with a six-article English and Chinese GitHub Docs corpus. The
[M13 review packet](docs/DATA_REPORT.md#m13-bilingual-development-corpus)
links the sources and eight development questions. Verify the documents and
their reference passages offline from the project root:

```powershell
.\.venv\Scripts\python.exe scripts/check_m13.py
```

The [V2 experiment report and API demo](docs/V2_EXPERIMENTS.md) cover 105 Git
manuals, paired retrieval policies, fault handling and a measured local FastAPI service.

Search the expanded Git manuals offline with adaptive retrieval:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli manual-search --question 'How does symbolic-ref --short change display of a branch reference?'
```

The JSON response exposes the stopping decision for each question part and exact
source intervals. See [M9 development results](docs/PROGRESS.md#m9-adaptive-manual-retrieval).

The [M7 evaluation and observability report](docs/M7_EVALUATION.md) covers the V2
research corpus, development benchmark, request measurements and reference review.
The interactive GitHub Docs demo below uses the original eight-article index.
The [M8 development ablation](docs/PROGRESS.md#m8-development-retrieval-ablation-2026-12-02)
compares query rewriting, parent-child retrieval and local cross-encoder reranking.

A local developer service desk for questions about GitHub documentation and
synthetic support tickets. Readers can inspect the source passage behind a
response. Operators can look up incidents, run aggregates and review a ticket
draft before it becomes a row in SQLite. Built as a personal AI application
engineering project in Python with an English Streamlit interface.

**What the evaluation found.** On 13 new answerable questions, the top five
hybrid passages supplied all required evidence on 12 questions. Dense search
did so on 10. Both methods missed part of the SSH host-verification question.
Three additional questions had no answer in this corpus. The offline test
measured retrieval coverage. A subsequent four-request DeepSeek pilot on two
of these questions is available with original displayed answers, citations and
Chinese translations. [Paired answer review](evaluation/M5_LIVE_ANSWER_REVIEW.md)

The interactive desk now reads neighboring article text and searches the original
articles for each question part. In a follow-up, DeepSeek answered both parts of
the SSH question and both parts of a new GitHub CLI question with hybrid retrieval.
All five citations matched the stored articles. The SSH answer still included
several log lines before the line the reader needed. [Actual answers and bilingual review](evaluation/ARTICLE_FOLLOWUP_REVIEW.md)

[Evaluation and limitations](docs/EVALUATION.md) · [English demo and interview material](docs/PORTFOLIO.md)

## System architecture

```mermaid
flowchart LR
    UI["CLI / Streamlit"] --> QA["GitHub Docs QA"]
    QA --> Search["Dense / BM25 / RRF"]
    Search --> Evidence["Bounded source passages"]
    Evidence --> Preview["Offline evidence preview"]
    Evidence --> LLM["Opt-in DeepSeek"]
    LLM --> Check["Validate quotations and source spans"]
    UI --> Agent["Native tool loop / checkpointed LangGraph"]
    Agent --> Tools["Allowlisted tools"]
    Tools --> Search
    Tools --> Read["SQLite reads and aggregates"]
    Tools --> Draft["Persist pending draft"]
    Draft --> Review["Human CLI / UI decision"]
    Review --> Tx["Validate and commit once, or reject"]
```

## Try the local demo

With the prepared WSL environment and snapshot, launch the app from PowerShell.
Choose **GitHub Docs**, select **hybrid_rrf**, and ask what PowerShell pipeline
copies the public key when input redirection fails. Expand a source to inspect
the Windows instructions. The default launch is offline.

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

For setup on another machine, start with the [installation instructions](#reproduce-the-installation)
and [corpus snapshot requirements](#review-the-real-corpus). Eight public
articles supply 65 passages. The 100 service tickets come from a deterministic
synthetic seed. Publication of any bundled source material must retain its
attribution. [Data provenance](data/SOURCES.md)

The [guided demonstration](docs/PORTFOLIO.md) covers retrieval, a multi-tool
answer, an actual approval receipt and a retrieval failure. The [bilingual
review](evaluation/M5_RETRIEVAL_REVIEW.md) pairs all 16 new questions with
reference facts and observed ranks.

## Compare local retrieval strategies

These commands use the existing WSL retrieval environment and frozen dense index.
Run them in PowerShell from the project root. The build copies and verifies the
65 existing passages. The comparison uses local CPU inference and the reviewed
development questions. Each run writes a new directory under `runs/m4_retrieval/`.

~~~powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m enterprise_agent.cli build-sparse
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m enterprise_agent.cli search --strategy hybrid_rrf --top-k 5 --question "How do I identify the account in the SSH greeting?"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.compare_retrieval
~~~

Choose `dense`, `bm25` or `hybrid_rrf` on the GitHub Docs sidebar or pass
`--strategy` to `search`, `ask`, `tool` or `agent`. Dense remains the default.
Raw BM25 search can run in the Windows core venv after the sparse build.
The answer and tool paths use the BGE tokenizer for their shared context budget.
For a fresh setup, build the dense index first using the instructions below.
See the [development comparison and its limitations](docs/RETRIEVAL_REPORT.md).

## Resume a workflow after a restart

The **Recoverable workflow** workspace saves each request under a thread ID.
An exact lookup such as `Show ticket SYN-0003` goes straight to SQLite. Open-ended
questions use the shared model and tool steps when live mode is explicitly enabled.
Structured drafts work offline. LangGraph pauses at review and the business
database records the final human decision.

Run these commands from PowerShell in the project root. The first command is for
a project venv that still needs the optional dependencies. The checker runs
entirely offline and creates its own temporary ticket and checkpoint databases.

```powershell
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -c requirements.lock.txt -c requirements.graph.lock.txt -e ".[graph]"
.\.venv\Scripts\python.exe scripts/check_workflow.py
```

For interactive practice with the existing WSL UI environment:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli seed-tickets --db data/runtime/workflow-practice.sqlite3
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m streamlit run app.py --server.address 127.0.0.1 -- --db data/runtime/workflow-practice.sqlite3
```

Open `http://127.0.0.1:8501`, select **Recoverable workflow**, and save the recovery
ID above the draft form. Prepare a draft, stop the server and restart it with the
same command. Select **Recover a thread**, enter that ID, verify the fields and
destination, then approve or reject. Closing a thread in the page only closes its view.
Reopen its ID to see the receipt. If the WSL environment needs the extra, install
it with the existing UI dependencies constrained:

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m pip install --no-build-isolation -c requirements.qa-linux.lock.txt -c requirements.graph.lock.txt -e ".[graph]"
```

The same recovery works from the CLI. `inspect` reads the checkpoint. `recover`
continues interrupted work until it reaches a human decision or a terminal state.
Only use `--live` to authorize the remaining provider calls for a model-backed question.
For a practice draft in a new PowerShell session:

```powershell
$practice = 'data/runtime/workflow-practice.sqlite3'
$thread = [guid]::NewGuid().ToString('N')
$options = @('--db', $practice, '--thread-id', $thread)
'{"title":"Review training access","description":"Please check access.","category":"access","priority":"P3"}' |
    .\.venv\Scripts\python.exe -m enterprise_agent.cli workflow draft @options
$saved = .\.venv\Scripts\python.exe -m enterprise_agent.cli workflow inspect @options | ConvertFrom-Json
$saved.run.pending | ConvertTo-Json -Depth 5
```

After reading the draft, the following explicitly rejects it. Use `approve` if
you intend to create the practice ticket.

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli workflow decide @options --action-id $saved.run.pending.action_id --draft-hash $saved.run.pending.draft_hash --decision reject
```

The default ticket database uses `data/runtime/checkpoints.sqlite3`. A custom
ticket database gets its own sibling `<database-name>.checkpoints.sqlite3`.
The checkpoint store holds local conversation evidence and prepared drafts.
Keep both databases when moving a workflow. Use one local runtime at a time
for a given store. [Measured restart results](docs/PROGRESS.md#m3-stateful-langgraph-workflow-2026-12-01)

## Review the live native-agent demonstration

The [English case review with Chinese notes](evaluation/M2_5_LIVE_REVIEW.md)
links every question to its actual DeepSeek responses, displayed answer and checks.
It includes a rejected citation, its retest and both human ticket decisions.
Use the following command in the project root to read the initial six-case batch
and its current decision receipts offline:

```powershell
.\.venv\Scripts\python.exe scripts/review_native.py --inspect runs/m2_5_native/20261201T023806350402Z
```

To run a new paid evaluation after cost approval, select specific case IDs.
For example, the following starts a new live multi-tool case. Each case has a
fresh 100-ticket database under its run directory, with up to four provider
requests. A draft case stops at human review. Use the case's own database with
the [ticket review command](#review-and-decide-a-ticket-draft).

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/review_native.py --live --case M01
```

## Inspect the synthetic ticket database

From PowerShell in the project root, build the reproducible M2.1 snapshot and
check it against the independent 30-day reference. These commands run offline
with the project venv and the reviewed local corpus.

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli seed-tickets --count 100 --seed 42
.\.venv\Scripts\python.exe scripts/check_tickets.py
.\.venv\Scripts\python.exe scripts/check_tickets.py --ticket SYN-0002
```

The default database is `data/runtime/tickets.sqlite3`. A repeat seed verifies
the existing rows. For another seed choose a fresh file with `--db`, and pass
the same path to the inspection command. The reference date is November 27,
2026 (UTC). The [data report](docs/DATA_REPORT.md) explains the 97 linked
incidents and the three unresolved internal requests. Read the
[ten fault templates](data/fixtures/tickets/fault_templates.json) to inspect each
symptom, resolution and supporting source excerpt together.

## Run individual service-desk tools

Run `seed-tickets` once after upgrading an existing M2.1 database. It applies
schema v2 and verifies the original seed. Omit the tool name to inspect the
four model-visible argument schemas. These examples work in PowerShell from
the project root:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli tool
'{"ticket_id":"SYN-0002"}' | .\.venv\Scripts\python.exe -m enterprise_agent.cli tool query_tickets
'{"group_by":"category","metric":"mean_resolution_hours"}' | .\.venv\Scripts\python.exe -m enterprise_agent.cli tool analyze_tickets
'{"query":"Which username is shown in an SSH greeting?","category":"ssh","top_k":3}' | wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m enterprise_agent.cli tool search_knowledge
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/check_tools.py
```

The last command exercises all four tools against the installed retrieval index
and a disposable ticket database. It records the returned evidence, counts,
durations and two attempts at the same draft in `runs/m2_2_tools/`. No model or
web request is needed. For a pending draft in your own database, supply a
thread ID and a stable request ID from the caller:

```powershell
'{"title":"Check SSH account","description":"The SSH greeting showed an unexpected username.","priority":"P3","category":"ssh","doc_ids":["ghdocs-testing-your-ssh-connection"]}' | .\.venv\Scripts\python.exe -m enterprise_agent.cli tool create_ticket_draft --thread-id demo-thread --request-id draft-1
```

Lists default to the last 366 days of the seed snapshot, analytics to the last
30. Both filter by the creation date in UTC with an exclusive upper bound.
With one boundary, the other is 366 days away. Exact ID lookup spans all dates
unless requested otherwise. List responses report the total before truncation.
Counts use all matching tickets. A mean reports the number with a known
duration, and how many were missing. Draft expiry uses the actual UTC clock.

## Run the native tool-calling loop offline

From PowerShell in the project root, use the existing WSL retrieval environment:

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/check_agent.py
.\.venv\Scripts\python.exe -m pytest -q -rs -m "not live and not network"
```

The checker looks up synthetic ticket SYN-0002, searches the local index using its
stored resolution, and selects a sentence from the linked article. A separate
draft request runs twice in a disposable database. The output includes the
answer, the database row counts and the path to the full JSON trace. The script
supplies the model decisions. SQLite, the embedding model and Chroma execute locally.

The same orchestration is accessible through `enterprise_agent.cli agent`.
Inspect its options with `.\.venv\Scripts\python.exe -m enterprise_agent.cli agent --help`.
Live mode requires `--live` and can send the question and tool results to the configured provider
in up to four billable requests. Draft preparation requires the additional
`--allow-draft` option. A successful draft returns `NEEDS_APPROVAL` with the action ID.
The loop reads only the current turn's evidence. Its six-dispatch and 90-second
limits bound new work. An in-progress local retrieval can finish after the deadline.

## Review and decide a ticket draft

For a repeatable offline check, run the following in PowerShell from the project
root. Each CLI event starts a fresh Python process. The checker uses a temporary
100-ticket database and records the preview, decisions, ticket IDs and row
counts under `runs/m2_4_approvals/`.

```powershell
.\.venv\Scripts\python.exe scripts/check_approvals.py
```

To try the buttons yourself, give Streamlit a separate practice database:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli seed-tickets --db data/runtime/approval-practice.sqlite3
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m streamlit run app.py --server.address 127.0.0.1 -- --db data/runtime/approval-practice.sqlite3
```

Open `http://127.0.0.1:8501`, select **Service desk**, enter a title and
description, and choose **Prepare draft**. Document IDs are optional. To try
a known source, enter `ghdocs-about-ssh`. Read the full fields, source IDs,
operation, SQLite destination and expiry. **Approve and create ticket** returns
the stored ticket ID. **Reject draft** closes the action. To revise a field,
reject the old action and prepare a fresh draft. This flow works offline.

For a draft returned by `tool create_ticket_draft` or `agent --allow-draft`,
use the same database, thread and action ID in the CLI. The following PowerShell
example previews a practice draft. The separate decision command below creates
a local ticket on approval. Substitute `reject` to decline. Retries of the
same approval return the original ID, including after restarting the process.

```powershell
$practiceDb = 'data/runtime/approval-practice.sqlite3'
$threadId = 'practice-review'
$requestId = [guid]::NewGuid().ToString('N')
$draft = '{"title":"Check training repository access","description":"Please review read access.","category":"access","priority":"P3","doc_ids":["ghdocs-about-ssh"]}' |
    .\.venv\Scripts\python.exe -m enterprise_agent.cli tool create_ticket_draft --db $practiceDb --thread-id $threadId --request-id $requestId | ConvertFrom-Json
$reviewArgs = @('--db', $practiceDb, '--thread-id', $threadId, '--action-id', $draft.data.action_id)
$preview = .\.venv\Scripts\python.exe -m enterprise_agent.cli review-ticket @reviewArgs | ConvertFrom-Json
$preview | ConvertTo-Json -Depth 5
```

After reading that preview, submit your decision separately:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli review-ticket @reviewArgs --decision approve --draft-hash $preview.draft_hash
```

Pending drafts expire after 30 minutes. The CLI can recover a decision after
a browser session ends if you kept the displayed thread and action ID. New
tickets use the real creation time. Use `query_tickets` with the returned
ticket ID for an exact lookup across dates. Default lists and analytics use
the synthetic snapshot's reference date.

## Open the English QA demo

From PowerShell on the development machine, start the local server and open
`http://127.0.0.1:8501`. Use Ctrl+C in that terminal to stop it.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m streamlit run app.py
```

The default mode sends zero provider requests. Submit an English question to
inspect numbered source passages and their official links. To reproduce a single
preview or replay all nine reviewed questions without starting the UI, run:

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m enterprise_agent.cli ask --question "How can I tell which GitHub account authenticated over SSH?"
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/review_answers.py
```

The replay creates a new `runs/m1_4_qa/<UTC timestamp>-local/` directory and
records the resulting evidence, span coverage and status for each question.
The CLI includes source character offsets, contributing chunk IDs and a trace ID.

### Enable live answers after cost approval

Create a DeepSeek API key in your own account. Copy `.env.example` to `.env` in
the project root **only if that file does not already exist**. In a local editor set
`LLM_API_KEY` to your key, `LLM_BASE_URL=https://api.deepseek.com` and
`LLM_MODEL=deepseek-flash` if available to your account. Keep the key in the
ignored local file. [Official DeepSeek setup](https://api-docs.deepseek.com/)

Run the existing doctor with `--env-file .env` to check configuration presence.
The live CLI adds `--live --env-file .env` to the single-question command above.
For an interactive live session append `-- --live` to the Streamlit launch command.
Each submitted question can send one HTTPS request with the question and public
passages, with a 30-second socket timeout, up to 1,000 output tokens and zero
automatic retries. Rerendering the UI reuses the last result.

The interactive Docs desk handles up to four explicit question parts. It expands
the two highest-ranked local passages into adjacent article text and searches
the reviewed article paragraphs for each public part. The original-article
supplement is capped at 6,000 characters. The CLI preview shows the actual
source intervals. A citation outside an indexed chunk can have an empty
chunk-ID list. An empty final context skips local generation.

If a public part remains pending, the desk searches GitHub Docs for the first
such part using allowlisted technical keywords. One search can fetch up to two
articles. The default displays a related excerpt with its official link and
lookup time. To let DeepSeek assess whether that excerpt answers the open
part, add `--verify-web` to `ask --live` or select the extra-request checkbox
in the live UI. This permits **at most two billable calls per question**.
A cited web answer uses `[W1]`; its quotation is checked against the fetched
paragraph. Other pending parts stay visible. Device-specific observations
require actual output. The offline preview and frozen evaluation make no web requests.

For a separately approved nine-question run, append `--live --env-file .env` to
the replay command. Budget for up to nine calls. Review the generated claims and
quoted passages for factual support and assess whether the answer covers the
question. An exact quote match alone does not establish those judgments.

To select individual development cases, add one `--case` per ID, for example
`--case M12-D03 --case M12-D08`. This works in local preview and authorized live
mode. Unknown IDs stop the run before any provider call.

For an English request about reading the active identity from output, the live
service can request a structured, hypothetical example. It verifies the source
template and compares two concrete identifiers before displaying the result.
Factual answers display verified source wording. Invalid citations in interactive
live mode withhold the attempted answer and trigger an evidence lookup. The
[bilingual review](evaluation/M1_4_LIVE_REVIEW.md) shows how this changed D03.

The [historical paired comparison](docs/QA_REPORT.md) included an arm allowed
to answer from model memory. Its prompt and eight responses remain available.
The current comparison uses a different protocol. It abstains automatically on
empty inputs, uses the strict source prompt for public questions with evidence,
and writes to `runs/m1_4_evidence_only_comparison/`. Run only after cost
approval. It sends at most one billable request per public case with evidence.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python scripts/compare_context.py --live --env-file .env
```

## Review the real corpus

The [bilingual review](evaluation/QUESTIONS_AND_ANSWERS.md) contains the approved
wording and source excerpts for all nine questions. The [data report](docs/DATA_REPORT.md) covers corpus quality. The
[manifest](data/manifests/document_sources.csv) has one row per article.
The [attribution record](data/SOURCES.md) explains the source, license and cleaning.
From this checkout, verify both the raw-to-processed build and the evidence spans offline:

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
.\.venv\Scripts\python.exe scripts/prepare_corpus.py --check
.\.venv\Scripts\python.exe scripts/check_smoke.py
```

To rebuild `data/processed/documents.jsonl` from the existing raw cache, run
`.\.venv\Scripts\python.exe scripts/prepare_corpus.py`. A fresh checkout needs the
reviewed raw cache or an authorized run of `scripts/fetch_documents.py` with the venv
interpreter. The fetcher accepts only the eight registered pages. A content change
upstream fails the frozen hash check and requires review. `--check` compares the
existing JSONL with a fresh in-memory reconstruction without modifying either file.

## Run dense retrieval locally

On the owner's Windows machine, use PowerShell to start the existing Ubuntu/WSL
environment. The local Windows application policy blocked the Chroma native
extension. The Ubuntu environment lives in this project at `.venv-wsl`.

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent -- .venv-wsl/bin/python -m enterprise_agent.cli build-index
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent -- .venv-wsl/bin/python -m enterprise_agent.cli search --question "Which GitHub account did my SSH test authenticate as?" --top-k 3
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent -- .venv-wsl/bin/python scripts/review_retrieval.py
```

With the model and processed corpus present, these commands run offline. The
first command creates the index or verifies an existing compatible one. The last
command writes the five ranked passages for every reviewed query and the aggregate
metrics to `runs/m1_3_dense/`. See the [retrieval report](docs/RETRIEVAL_REPORT.md)
for passage-level evidence coverage and both unanswerable cases.

To recreate the WSL environment, use an Ubuntu shell in the project root with
CPython 3.14.4 on x86-64. The following bootstrap also works when the distribution
omits ensurepip. PyPI supplies the packages and Hugging Face supplies the two
checksum-pinned model files (34,472,227 bytes together). The fetch script verifies
and reuses existing files. No API key is needed.

```bash
cd /mnt/d/RAG_Agent
python3 -m venv --without-pip .venv-wsl
curl -fLsS https://bootstrap.pypa.io/pip/pip.pyz -o .venv-wsl/pip.pyz
.venv-wsl/bin/python .venv-wsl/pip.pyz --isolated install --only-binary=:all: --index-url https://pypi.org/simple -r requirements.retrieval-linux.lock.txt
.venv-wsl/bin/python -m pip install --no-index --no-build-isolation --no-deps -e ".[dev,retrieval]"
.venv-wsl/bin/python scripts/fetch_embedding.py
.venv-wsl/bin/python -m pip check
.venv-wsl/bin/python -m pytest -q -m "not live and not network"
```

For the complete M1.4 environment use `requirements.qa-linux.lock.txt` in place
of the retrieval-only lock and install the project with `-e ".[dev,retrieval,ui]"`.
The existing WSL environment on the development machine includes the UI.

## Run the offline checks

In PowerShell, use the interpreter inside the existing project environment. Activation is optional.

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
.\.venv\Scripts\python.exe -m enterprise_agent.cli doctor
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q -m "not live and not network"
```

The doctor prints the interpreter, installed project version, configuration presence and
the outcome of one scripted chat. A healthy offline installation reports
`FakeLLM offline check: passed` and `Provider capability: live_unverified`.
These commands work without a key or Internet access. Running pytest with no marker
argument selects the same offline suite. Pytest may create its usual local cache.

## Inspect the fixtures

Run from the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli inspect-fixtures
.\.venv\Scripts\python.exe -m enterprise_agent.cli inspect-fixtures --chunk-size 24 --overlap 6
```

The default 384-token limit and 64-token overlap produce eight chunks. The smaller
window produces twenty. Both counts use a local lexical rule: a word run or individual
punctuation mark consumes one token. A model tokenizer can assign different counts.
Each preview shows one sample citation per document, selected by chunk length, with
its heading path, local file URI and half-open character interval `[start, end)`.
The preview reads the files listed in the [fixture manifest](data/fixtures/manifest.json)
and writes only to the terminal. The editable installation finds fixtures relative to
the source tree. An explicit `--fixtures-dir` can select a copy of the same fixture layout.
An invalid manifest, mismatched hash or invalid budget produces exit code `1`.

## Reproduce the installation

Use a fresh checkout or directory containing the project files, with Python 3.11 installed.
On the owner's machine the launcher lists Python 3.14. The existing CPython 3.11.15
executable below supplied the base interpreter. A standard Python 3.11 installation
can supply the interpreter on another machine. The virtual environment depends on
that base installation remaining available.

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
& 'D:\anaconda_envs\Quant\python.exe' -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated --disable-pip-version-check install --no-cache-dir --index-url https://pypi.org/simple -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip --disable-pip-version-check install --no-index --no-build-isolation --no-deps -e ".[dev]"
```

The first install requires access to PyPI and its wheel host (`pypi.org` and
`files.pythonhosted.org`). The second builds the editable project with the installed
build tools and package index access disabled. Run the three checks above afterward.
The lock captures the tested Windows x64 / CPython 3.11.15 development environment,
including pip, setuptools and wheel. To regenerate it after a deliberate dependency
change in a clean, tested environment, run:

```powershell
.\.venv\Scripts\python.exe -m pip freeze --all --exclude-editable | Set-Content -Encoding ascii requirements.lock.txt
```

## Configuration and CLI

| Field | Local meaning |
| --- | --- |
| `LLM_API_KEY` | Optional secret. The doctor displays presence only. |
| `LLM_BASE_URL` | Optional HTTPS base URL without credentials, query or fragment. |
| `LLM_MODEL` | Optional provider model ID. |

The process environment takes precedence over an explicitly selected dotenv file.
Empty fields use defaults. With no file argument, the doctor reads only the process
environment. To check the supplied blank template:

```powershell
.\.venv\Scripts\python.exe -m enterprise_agent.cli doctor --env-file .env.example
.\.venv\Scripts\python.exe -m enterprise_agent.cli --help
```

For a future authorized provider check, create a DeepSeek API key in your own account.
Copy the template to an untracked `.env` if that file does not already exist, edit it
locally, and set the three fields using your key, the documented HTTPS endpoint and
a model available to your account. Use `doctor --env-file .env` to check configuration.
The model ID is intentionally user-selected. Only the documented capabilities have
been reviewed. An actual authenticated probe requires a separate cost and network decision.
[DeepSeek setup](https://api-docs.deepseek.com/)

The CLI exits with `0` for a healthy offline environment, `1` for a diagnostic or
configuration failure, and `2` for invalid command-line usage. Doctor reads settings
and runs the fake in memory. The application has no network client in M0.

## Project guide

| File | What to inspect |
| --- | --- |
| [Provider contract](src/enterprise_agent/llm.py) | Message roles, tool-call IDs, optional usage and scripted responses |
| [Configuration](src/enterprise_agent/config.py) | Typed settings, secret handling and explicit file selection |
| [CLI](src/enterprise_agent/cli.py) | Health checks and exit status |
| [Data report](docs/DATA_REPORT.md) | Real corpus review, development cases, audit counts and fixture checks |
| [Retrieval report](docs/RETRIEVAL_REPORT.md) | Dense search ranks, exact evidence checks and observed misses |
| [Loader](src/enterprise_agent/rag/loader.py) and [chunker](src/enterprise_agent/rag/chunker.py) | Manifest validation, stable IDs, section boundaries and source labels |
| [Progress](docs/PROGRESS.md) | Environment, executed checks, results and gate status |
| [Decisions](docs/DECISIONS.md) | Architecture review, dependency scope and candidate provider |
| [Learning notes](docs/LEARNING_NOTES.md) | Call chain, offline exercise and English interview practice |

The [QA report](docs/QA_REPORT.md) records the earlier live generation checks.
The [milestone log](docs/PROGRESS.md) records the latest verification.
