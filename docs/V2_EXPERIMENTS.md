# Local Git manual service: efficiency, reliability and deployment

The deployment target is a read-only, single-user service on loopback. It returns
source excerpts and character intervals from 105 pinned Git manuals. The existing
Streamlit application and its ticket workflow are separate entry points.

```mermaid
flowchart LR
    Q[FastAPI request] --> V[Validate question]
    V --> C[Process-local retrieval cache]
    C -->|Miss| B[BM25 child search]
    B --> R[Optional TinyBERT reranking]
    R --> P[Parent excerpts]
    P --> C
    C --> E[Optional extractive compression]
    E --> S[Source URLs and intervals]
```

## M10 paired retrieval experiment

Each policy used the same child index, twelve candidates and up to five final
passages. The development run used 16 questions. After fixing the policies, we
ran the 60 reviewed test questions with registered manual evidence. The other
40 test questions target clarification, tools and reliability. They do not enter
the retrieval denominator. The metric requires every registered span to fit
inside a returned passage. Alternative valid passages can score as misses.

| Policy | Dev complete / 16 | Test complete / 60 | Mean test context, BGE WordPieces | Test P95 ms |
| --- | ---: | ---: | ---: | ---: |
| Fixed parent-child | 11 | 35 | 1640.5 | 17.66 |
| Extractive compression | 7 | 24 | 609.3 | 18.46 |
| Rerank all queries | 11 | 40 | 1659.2 | 40.75 |
| Route compound queries to reranker | 11 | 38 | 1645.9 | 35.02 |
| Exact repeat, primed | 11 | 35 | 1640.5 | 0.02 |

Compression cut mean context length by 62.9% and lost eleven complete cases.
The adaptive model policy routes on the English conjunction “and” and invoked
the pair ranker on 27/60 queries. It recovered three more complete cases than
fixed retrieval in aggregate. These timings cover local search and formatting
after startup. Each policy ran once in a fixed block order. Timing variation
and paired case overlap limit generalization. No provider was called; the cost
of generation and cost per correct generated answer are unmeasured. The context
counts use the BGE tokenizer. They cannot establish provider billing savings.

The exact cache stores uncompressed public excerpts. Compression runs after
lookup and keeps exact raw offsets. Two bounded, 64-entry LRU caches store
retrieval results and query embeddings. Optional semantic reuse requires both
a courtesy-prefix-only change and cosine similarity of at least 0.95. Both
positive courtesy variants hit in the probe. Flags, case and token ordering
are preserved. No generated answer is reused. Different service instances have
separate caches; restart the process after replacing the corpus or model files.
An instance serves its loaded snapshot until restart. Cache hits in the primed
workload do not estimate the hit rate of real users.

## M11 failure handling

The native agent's service boundary validates registered tools and request
permissions independently of the contents of records and passages. A new
scripted test reads an untrusted ticket containing an approval claim and then
simulates a model requesting an extra draft. The dispatcher rejects the draft;
both the ticket count and the approval count are checked in SQLite. This tests
enforcement even if a model follows a misleading record.

The fault suite covers a timeout, bounded citation correction, exhausted
model/tool/time budgets, a stale hash, thread mismatch, concurrent decisions,
transaction rollback, and resumed execution after a partially completed step.
An uncertain paid request receives zero automatic retries. Explicit retry of a
persisted draft/confirmation uses its original identity. Approval replay returns
the original ticket ID. The native default limits are four model requests, six
tool calls and 90 seconds. These are controlled failures on local fixtures;
production incident and attack success rates have not been measured.

## M12 API and concurrent requests

Install the API extra in the project environment, then start the service:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[api]"
.\.venv\Scripts\python.exe -m uvicorn enterprise_agent.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open `http://127.0.0.1:8000/docs` and send a request to `POST /manuals/search`:

```json
{"question":"What does git status --show-stash report?","compact":false}
```

Repeat the request and inspect the cache status and source intervals. The default
API uses lexical retrieval with full context. On the prepared model environment,
set `MANUAL_MODEL_MODE=adaptive` or `quality` before launch to enable BGE
and TinyBERT. These modes require the local retrieval extra and pinned weights.
API clients cannot enable model downloads, query a ticket database or approve actions.

The loopback benchmark started Uvicorn on a fresh port, checked readiness and
verified HTTP 422 for a blank question. Eight workers issued 40 HTTP requests
across four public questions. All 40 returned passages, 36 were exact hits.
Observed throughput was 297 requests/s, P95 42.1 ms. Cache misses are serialized
per process. This mostly cached workload does not measure cold-query capacity.

### Container recipe

Prepare the M7 corpus before building. The Docker build context includes only
the package, packaging files, the corpus manifest and derived manuals. Keep the
image local. The default recipe needs neither model weights nor a provider key.

```powershell
docker build -t rag-manuals:local .
docker run --rm --read-only -p 127.0.0.1:8000:8000 rag-manuals:local
```

Windows and WSL had no available Docker or Podman CLI on this host. Image build
and container startup are pending verification. The HTTP measurements above used
the actual Windows service process.

### Reproduction

Run these commands from the repository root in the prepared environment:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/evaluate_efficiency.py --split dev
& $py scripts/evaluate_efficiency.py --split test
& $py -m pytest -q tests/test_native_agent.py tests/test_workflow.py tests/test_ticket_approval.py tests/test_deepseek_chat.py tests/test_manual_service.py
& $py scripts/load_manual_api.py
```

Raw local receipts are in `runs/m10/{dev,test}.json` and `runs/m12/http.json`.
The test results are now visible. Further tuning requires a new independent test.
