# Architecture decisions

## V4 service boundary

Keep the API inside the existing modular monolith. Provision one private ticket
store per subject and share uploaded knowledge within a department. PostgreSQL
and SQLite use the same draft checks and decision logic. Serialize concurrent
approvals per owner. Publish document passages and vectors in one transaction
on the shared host volume. Redis holds scoped, expiring manual excerpts.
See the [V4 service guide](V4_SERVICE.md) for the supported deployment topology.

## V3 local inference and media evidence

Use the official BAAI dense encoder with normalized CLS vectors and optionally
score its top twelve passages with the multilingual cross-encoder on the
original question. The approved weights are pinned to publisher revisions.
Windows' commit limit made concurrent writable mappings impractical. The
inference-only CPU path uses read-only file views and assigns verified tensors
to empty model structures. Keep Hub requests out of model construction.

Use pdfplumber and local OCR for citable regions. PDF coordinates are points
from the top-left, with one-based page numbers; screenshot OCR boxes are pixels.
Poppler bounds the raster dimension. For page matching, use geometric feature
matches for image crops and reciprocal-rank fusion with lexical page results.
Visual-language inference is a separate opt-in path because its CPU cost is
substantially higher. The visual model reads only local pixels and text.
Ticket creation continues through the service desk's approval and replay checks.

## M14 baseline comparison

Keep both languages eligible for every query and fix passage windows and top-k
across conditions. A caller can supply a translation explicitly. Use a separate
CLI command so the English applications retain their original tokenizer and
indexes. Rebuild these small experimental indexes in memory from verified
article bytes. Select the English encoder only on request. Keep the original
question available to future fusion experiments because translation lost a
rank-one dense hit on the credentials case.

## M13 bilingual corpus boundary

Use six public GitHub Docs snapshots as a separate V3 development corpus.
Choose a single article language per topic so that a same-language translation
cannot satisfy the positive smoke cases. Pin the rendered source bytes by
hash because the published pages do not identify a deployment commit.
Store normalized articles under `data/m13/` and answer labels only under
`evaluation/`. The V1 and V2 indexes retain their original inputs.

## M10–M12 deployment defaults

Serve full, uncompressed lexical excerpts by default. Compression lost registered
evidence in development. Select reranking at startup, bound in-memory caches,
and limit semantic sharing to equivalent public manual questions. Keep approval
and ticket state outside the public document cache. The local HTTP interface
only exposes health and read-only search operations. The shippable Docker recipe
targets the lexical mode.

## M9 stopping policy

Expose adaptive retrieval as a separate CLI command. Keep fixed retrieval as the
demo default after the development coverage regression. The 55% query-term
overlap cutoff and exact long-option check are initial explainable heuristics.
A passing window is labeled an evidence candidate. Exact offsets verify its
origin, while semantic sufficiency still needs independent judgment.

## M7 corpus, split and measurement boundaries

Use the 2.54.0.windows.1 Git distribution already present on the development
machine. It supplies real, overlapping technical documentation with known local
bytes. Pin raw HTML and processed English text separately. Build the research
corpus beside the historical GitHub Docs corpus. Keep manual IDs used for
development evidence disjoint from those used for candidate test evidence.
Use a fresh 100-ticket seed for database reference checks. The owner reviewed the references and five evidence spans were revised. Record model-call attempts at the
provider boundary so timeouts and invalid provider outputs remain visible.
Apply dated prices after collection, when model IDs and usage are available.

## Interactive question parts and source follow-up, 2026-12-02

Use the frozen retrievers as the first stage. Enrich local evidence before
the first generation so ordinary use stays within one paid call. Search the
hash-checked original articles by paragraph and include adjacent text around
the leading hits. Assign IDs to explicit English question parts. Render only
validated quotes for supported parts, and display the actual question for a gap.
Separate the first pending public part's official search result from its optional
model review. The question parser and semantic review can both make mistakes.
The historical M5 runner keeps its frozen prompt, context budget and evidence.

## M5/M6 — From development measurement to portfolio evidence

- Freeze new source-backed English questions before querying either retriever.
  Use one case per intent group and accept alternative occurrences registered
  for the same fact. Count each required fact once. Report the known fault
  families and structured ticket workflows as regressions in a separate set.
- Keep the runtime configuration from M4. Alternate strategy order by case,
  give both the same context budget, and retain the raw passages and intervals.
  R09 and R12 remain available as failure and rubric-sensitivity examples.
- Use an explicit fixed command grammar as a service control. It reads
  user requests and calls the same typed tools. The scorer gets independent
  SQLite truth. Simulate human decisions only in disposable regression DBs.
  Provider-dependent cases carry a distinct unrun status.
- Deliver an English portfolio guide with genuine screenshots, historical
  live receipts, and a repeatable offline demonstration. Keep the model,
  SQLite files, credentials and local run directories outside the distributable
  source. Third-party documentation attribution accompanies the examples.
  External deployment, new paid trials and an original-code license are owner
  decisions. [Evaluation](EVALUATION.md) · [Portfolio](PORTFOLIO.md)

## M4 retrieval selection, 2026-12-01

- Select hybrid RRF with 20 candidates per branch, constant 60 and five
  returned passages for the next evaluation. It covered all fourteen reviewed
  source spans. Keep dense at five as the historical default for existing
  callers, including recovery of previously started graph workflows. The nine
  known development questions cannot establish generalization.
- Store BM25 passage inputs in a checksummed local artifact derived from the
  verified Chroma collection. Build postings in memory on first load. At this
  size, the standard library supports the scorer, tokenization and storage with
  no additional dependency. Pure BM25 search can run from the Windows core venv.
- Version the English tokenizer, preserve case-folded technical compounds and
  also index their components. Use corpus-wide IDF and length normalization
  even when filtering eligible candidates by article category. Return only
  candidates with lexical overlap. Equal scores use ascending stable chunk IDs.
- Expose branch ranks and score types with search results. An empty lexical
  match contributes zero to fusion. Missing or inconsistent index assets
  surface as retrieval errors. Reranking remains an optional unmeasured
  experiment. [Development comparison](RETRIEVAL_REPORT.md)

## M3 checkpoint and approval recovery, 2026-12-01

- Keep the native loop as the M2 baseline. Both orchestrators use the same bounded
  model step, tool step, citation renderer and SQLite decision service. The graph
  routes exact ticket reads and explicit form drafts to local tools. A question
  containing an ID plus an additional request stays on the model route.
- Save one bounded conversation per workflow thread. The state contains the
  current messages, evidence, pending calls, remaining-work counters and original
  limits in the typed turn. A single node at a time replaces the turn snapshot.
  An append reducer records completed graph nodes. Synchronous checkpoints keep
  the last completed node durable. The trace also identifies the next node and
  whether it is waiting for human input. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- Put the interrupt in a dedicated review node after draft preparation. Resume
  with the same thread, action and hash. Persist the decision event before invoking
  the idempotent M2 writer. If the process dies between the business commit and
  the next graph checkpoint, replay retrieves the durable ticket ID. Reconciliation
  can also settle an expired draft or reflect a decision made by the native CLI.
  [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- Use a separate SQLite checkpoint file bound to its business database, and a
  process-level file lock per thread. Record provider attempts before sending.
  If an interrupted provider response is missing, expose the unknown outcome.
  Cache completed tool results per run and normalized request. After an uncertain
  draft write, look for an existing pending action with the same content.
  The application never automatically repeats an uncertain provider request.
- The model/tool budget is four provider requests, six logical tool calls and
  90 seconds of active node work. Waiting for a user is outside this budget.
  The wall clock still governs the 30-minute draft expiry. Per-node elapsed time
  is checkpointed on node completion. A hard stop can lose timing for that node.
- Use the optional graph dependency group with a shared constraint file. The
  installed dependency closure matched on Windows Python 3.11 and WSL Python
  3.14. Tracing for these workflows is local; hosted LangSmith tracing is disabled.

## M2.5 live evaluation and citation repair, 2026-12-01

- Each English development question gets a fresh 100-ticket database. Only
  the question and runtime tools reach the provider. The checker reads labels
  and independent SQLite results locally. Save the visible provider responses,
  requested arguments, finish reasons, usage, evidence and displayed answer.
  The adapter follows the native call/result protocol. [DeepSeek tool calls](https://api-docs.deepseek.com/guides/tool_calls/)
- Preserve the first failure alongside the retest. In Q01 the source contained
  the answer, but the proposed quote jumped across a Markdown tip. Require one
  contiguous span per selection. Separate refs can point to different sentences
  in the same passage. A quote mismatch can consume one remaining model turn
  for a final-only correction. Further tool requests during that correction end
  the turn. The original call, time and token limits still apply.
- Draft review stays outside evaluation scoring and outside the LLM. The owner
  reviewed both live drafts, approved D01 and rejected D02. The application
  checked the reviewed hashes, applied these events to the case databases
  and verified the persisted decisions from new CLI processes.

## M2.4 human ticket approval, 2026-12-01

- Streamlit review buttons and the separate `review-ticket` CLI command call
  one decision service. The model's four-tool registry includes draft preparation
  only. Preview shows the complete immutable draft, operation, database file,
  action identity, expiry and digest. Revise by rejecting the old action and
  preparing a new one. A new version requires a new explicit decision.
- Reuse the v2 approvals table and the existing canonical JSON format for
  every pending draft. Check the stored payload and SHA-256 digest, caller's
  thread and action, reviewed hash, persisted state and UTC expiry. A digest
  identifies content. The local process and human-facing event provide the
  trust boundary. This single-user demo has no multi-user authentication.
- Acquire a SQLite write transaction before checking the current state. The
  approved transition, open ticket, document links and committed receipt
  become durable together. The state and unique ticket reference support
  idempotent retries after a lost response. Conflicting decisions return a
  conflict. Previous successes remain retrievable after the pending deadline.
- Preview runs in a read transaction. It displays an overdue pending action
  as expired. A decision attempt on that version persists expiry and cannot
  create a ticket. A missing link or other transaction failure rolls back the
  whole write. New tickets use the actual UTC clock and `demo_user` provenance.

## M2.3 native tool protocol and evidence, 2026-11-30

- Extend the existing DeepSeek adapter with native function schemas, assistant
  tool calls and correlated tool messages. Keep the existing structured QA mode.
  Within a batch, append a result for each identifiable request, including a
  rejection or skipped action. Reject ambiguous batches before dispatch. A
  provider finish reason of `length` cannot authorize a partially received
  tool request. [DeepSeek function calling guide](https://api-docs.deepseek.com/guides/tool_calls/)
- Let the application own the thread ID, run ID, draft permission, counters
  and deadline. A normalized call signature detects equivalent requests.
  At most four model requests and six registry dispatches can begin.
  Check the 90-second deadline between operations and cap the provider socket
  timeout by the remaining time. The application pauses after the first
  successful draft and records skipped siblings in the trace.
- Give every tool fact a current-turn reference. Render a selected ticket or
  statistic from typed data. Render a passage only if its selected text occurs
  verbatim in that passage. Keep model and tool events, including available
  usage and the provider's finish reason. A provider can still select an
  irrelevant sentence. Semantic quality needs a separate live evaluation.
- Define the knowledge filter as an article category. A ticket tagged
  `access` can reference an `ssh` article. Search across articles if their
  category is unknown, then check the source against the ticket's document IDs.
  This preserves the incident classification and corpus metadata.

## M2.2 local tool contracts, 2026-11-30

- Publish the same strict input schemas that the dispatcher validates. Return an
  outcome with a trace ID, typed data, status and error information. The CLI can
  exercise the four operations without an LLM.
- Apply document category filtering in Chroma before nearest-neighbor ranking.
  Return bounded source passages with their chunk IDs and character offsets.
  A valid category with no indexed documents produces an empty result.
- Use a read transaction for counts, selected rows and linked documents. Sort
  equal creation times by ticket ID. Bind literal search terms and date values,
  escape LIKE wildcards, and select grouping columns from a fixed mapping.
  Overall means use summed duration and the total eligible denominator.
- Schema v2 adds approvals in place. The v1 seed manifest continues identifying
  the original logical data. Draft creation validates known document IDs and
  uses one write transaction. A unique thread/request pair identifies retries.
  Sorting and deduplicating document IDs before hashing makes equivalent
  submissions stable. The application supplies these identifiers independently
  of model arguments. This milestone exposes only draft preparation.

## M2.1 reproducible SQLite snapshot, 2026-11-30

- Use standard-library SQLite with a dedicated application ID, versioned SQL
  migration, enabled foreign keys and a bounded lock wait. One immediate write
  transaction covers migration, inserts and the manifest so concurrent or
  interrupted runs cannot publish a partial snapshot.
- Use seed 42 and the specification's proposed UTC reference date of 2026-11-27.
  Fingerprint canonical logical rows for reproducible comparisons across SQLite
  installations. A repeat invocation compares stored synthetic rows and leaves
  user records intact. A different seed needs a separate file.
- Store the incident, the possible resolution and the supporting document as
  different concepts. An open incident has no recorded resolution, even when its
  template identifies a likely troubleshooting article. Keep the evaluation
  reference outside the runtime package.

## Evidence-only answers and official web lookup, 2026-11-30

Use verified source wording for factual answers and construct the hypothetical
identity example locally. The renderer owns the abstention message. This prevents
a model from appending an invented value inside a caveat or a verification step.
Date questions also require a date in the selected quotes. These checks establish
textual support. Relevance and coverage remain review criteria.

Search the official GitHub Docs API after a local gap in interactive live mode.
Project a question onto an allowlist of public technical keywords. Restrict
requests to the official host, disable redirects, bound bytes and timeouts, and
show a verbatim paragraph from an English article. The local eight-document
snapshot and its index remain reproducible. The separate online source carries
its URL and lookup time. Private operational facts require internal evidence.
[GitHub Docs API](https://docs.github.com/en/get-started/using-github-docs/github-docs-api)

## M1.4 worked identity checks, 2026-11-30

The D03 failure already had the greeting and the verification rule in S1.
Keep the retriever, model and request budget fixed. For English questions about
how to identify an active account or profile, use a structured example when
retrieved evidence contains a recognized identifier placeholder. The provider
selects the template, field and two fictional values. The application checks
their format, compares the whole values, generates the example output, and
resolves the original template to the cited passage before display.

Route selection uses observable question wording and evidence. A supported
free-text draft cannot bypass the example requirement on that route. The rule
currently recognizes a small set of English identity fields. Other diagnostic
tasks use the ordinary claim schema. An incomplete answer can still report
missing evidence. Neither branch establishes semantic completeness automatically.
The replay records the actual outgoing system message and its SHA-256 per case.

## M1.4 grounded answers and local preview, 2026-11-29

- After the live batch, preserve the model's visible draft and the final response
  separately in evaluation runs so a rejected citation can be diagnosed offline.
  The D06 repair permits one internal Markdown link expansion only when the
  surrounding wording matches uniquely in the selected passage. Display the
  original text and offsets. The recorded live error remains part of the baseline.

- Both entry points call `RAGService.answer`. The default path contains no
  provider factory. Explicit live mode creates the client only after local
  retrieval succeeds. A missing key, an unavailable index and an insufficient
  answer have distinct observable outcomes. No data is uploaded in local mode.
- Use the existing top-five dense results. Merge overlapping intervals from the
  same document revision and section after checking the shared text agrees.
  Preserve original chunk IDs, ranks and absolute offsets. Assign per-request
  source labels after merging. Count the serialized evidence with the locally
  available BGE tokenizer against a 3,000 WordPiece budget. The provider's actual
  billing tokens use its own tokenizer and are recorded when returned.
- The system prompt requests an English JSON object. Each factual claim needs a
  current source ID and an exact supporting quote. The application resolves links
  and character positions. For partial evidence it leads with “Pending confirmation.”,
  explains what is missing, gives a verification step and can then cite supported
  facts. Exact substring checks validate attribution. Semantic support and
  completeness require separate review.
- Use one standard-library HTTPS adapter for DeepSeek's text chat endpoint. This
  slice needs JSON completions with no tools, one request, 1,000 output tokens, a
  30-second socket timeout and zero automatic retries. The client accepts only
  the official host, does not follow redirects, bounds the response size and
  discards provider error bodies. It does not store model reasoning. The local
  configuration chooses the model. [Chat API](https://api-docs.deepseek.com/api/create-chat-completion/)
  · [JSON output guide](https://api-docs.deepseek.com/guides/json_mode/)
- Install Streamlit in the WSL project environment with the M1.3 pins as constraints.
  The interface binds to loopback, keeps eight turns per browser session and uses
  the latest question independently for retrieval. Subsequent UI reruns display
  stored answers without issuing another provider request.

## M1.3 dense retrieval, 2026-11-28

- The English source of truth for the development run is the owner-approved wording
  in `evaluation/dev_smoke.jsonl`. The account-identification answer uses the greeting's
  username. Both insufficient-evidence cases lead with “Pending confirmation”, explain
  which information is missing and identify a source that could confirm it.
- Use the INT8 ONNX export of BAAI/bge-small-en-v1.5, pinned to Xenova revision
  `ea104dacec62c0de699686887e3f920caeb4f3e3`. The source model card declares
  MIT and describes CLS pooling, normalization and the English retrieval query
  instruction. The loader verifies the ONNX SHA-256 and tokenizer Git blob ID.
  Both inputs are local files. [BAAI model card](https://huggingface.co/BAAI/bge-small-en-v1.5)
  · [ONNX export](https://huggingface.co/Xenova/bge-small-en-v1.5/tree/ea104dacec62c0de699686887e3f920caeb4f3e3/onnx)
- Split within sections at 384 body WordPieces with 64 source-token overlap. Count
  each resulting slice again. Encode the heading path and passage together for
  context, preserving the exact body text and its character offsets separately.
  Reject inputs over 512 tokens including special tokens. Only the query gets the
  BGE retrieval instruction.
- Store unit-length 384-dimensional vectors in a local Chroma cosine collection.
  Smaller distances indicate closer vectors. No default embedding function or model
  fallback participates. The collection name derives from the corpus, encoder,
  tokenizer, splitter and package versions. Build in a staging directory, close the
  database and publish the completed directory. Reopen and check the stored profile,
  metric, expected row count and ID digest before searching.
- The host allowed Windows ONNX inference and blocked the Chroma Rust extension.
  Use the already installed Ubuntu/WSL runtime for the full local retrieval path.
  The reviewed corpus, model files, code and persisted index stay in the project directory.

## M1.2 public snapshot, 2026-11-28

- Use the Markdown representation served by the published article URL. GitHub
  handles template branches and reusable snippets. Preserve the raw response before
  replacing platform wrappers or icons. Record the canonical URL after redirects.
- Freeze separate hashes for the received bytes and the application text. Rebuild
  offline from the raw cache and verify all records before writing the derived JSONL.
  Re-fetching matching bytes retains the original capture time in the frozen corpus.
  The eight-file acquisition budget uses one request per article with a 20-second
  socket timeout, a 256 KiB body cap and zero application retries. Redirects stay on docs.github.com.
- Review questions separately in `evaluation/dev_smoke.jsonl`. Evidence references
  the processed hash and exact character range. A source edit or cleaning change
  can move those ranges and invalidate the development labels. Keep the question set
  separate from the corpus input and the future held-out test.

## M1.1 offline ingestion, 2026-11-27

- The manifest explicitly lists each Markdown or TXT file with a title, category,
  local revision, license statement and SHA-256 digest. Decode UTF-8, remove an
  optional BOM and normalize line endings to LF before hashing. Reject missing files,
  duplicate content and snapshot mismatches. Local authorship is recorded as
  `synthetic_policy`. Remote retrieval time and page numbers are inapplicable.
- The document ID uses a fixture namespace and the filename relative to its manifest.
  A move of the entire fixture directory changes the local file URI while preserving
  the document ID. The chunk ID includes the document ID, revision, normalized content
  hash, splitter version, token window, overlap and ordinal. A source edit therefore
  changes the identity of every chunk in that document.
- Keep headings in the section path. Split each section body independently, counting
  word runs and punctuation with the versioned `atx-lexical-v1` rule. Keep whitespace
  between tokens in the returned source slice. Code fences suppress heading detection.
  Long code sections can cross a window boundary. The real embedding tokenizer and its
  special-token budget need verification before indexing.
- Source labels are assigned to the evidence list supplied by the caller, in order.
  The preview chooses the longest chunk in each document (first on ties) to make its
  citations reproducible. Validating source offsets establishes traceability.
  Semantic support for answers requires separate evaluation.

## M0 review, 2026-11-27

| Decision | Reason and consequence |
| --- | --- |
| Use the existing project root and a local venv based on CPython 3.11.15. | The Windows launcher discovered only 3.14.6. An installed 3.11.15 interpreter can create an isolated venv without changing the system or a conda environment. The local venv must be recreated if the base interpreter moves. |
| Install an editable package with a src layout. | Imports use the installed package, including from an unrelated working directory. Using the venv executable directly avoids PowerShell activation policy changes. |
| Separate dependency ranges from the tested environment. | The project declares Pydantic v2 and pydantic-settings v2. The Windows/Python development lock captures the resolver outcome, build tools and pytest. A clean rebuild and pip check exercise these pins. Wheel availability on another OS or Python version requires its own check. |
| Implement one chat interface and one scripted fake in M0. | The application can test message roles, response metadata and errors offline. Add one live adapter at the first authorized integration. Installing an SDK and a second LangChain provider wrapper now would create two normalization paths to maintain. |
| Read local configuration on demand. | Process settings override values from the explicitly selected file. Running from another directory cannot silently select a different dotenv file. The doctor redacts values and performs no provider call. |

## Risks in the target design

- **Dependency surface.** Chroma, sentence-transformers and a reranker bring additional binary
  wheels, memory use and release constraints. LangGraph and its SQLite checkpointer also
  need a compatible pair. M0 declares two direct runtime dependencies. Re-resolve a clean environment
  at the milestone that first needs each integration. A passing M0 lock covers only M0.
- **Tool-call history.** A text-only interface loses the assistant's call ID and cannot
  correlate the next tool result. The contract carries both roles, normalized arguments,
  the response's model ID, finish reason and nullable usage. The application that eventually
  executes a tool must validate its name, arguments and permissions separately.
- **Duplicate orchestration and writes.** The native loop and the later LangGraph workflow
  should share tool services and a single transaction boundary. A resumed graph node may
  repeat work. The proposed approval and idempotency checks belong in the writer used by
  both paths. M0 contains no ticket operations.
- **Evaluation boundaries.** Keep reviewed labels outside the runtime corpus, and compare
  future strategies on the same data and budgets. Today's fake can establish response
  handling and failure behavior. Retrieval quality and provider performance need real evidence.

## Candidate provider and proposed live probe

DeepSeek is a provisional first adapter candidate. Its official guides document
OpenAI-compatible chat, JSON-object output and tool-result messages linked by call ID.
The inspected process had no configured project, DeepSeek or DashScope key. Account
access, model availability, billing and observed responses remain unverified.
[API setup](https://api-docs.deepseek.com/) · [JSON output](https://api-docs.deepseek.com/guides/json_mode/) · [Tool calls](https://api-docs.deepseek.com/guides/tool_calls/)

For a separately approved probe, agree on a model and maximum spend first. Use a public,
synthetic English prompt and a local read-only test function. Allow four non-streaming
requests total (one ordinary chat, one JSON object, one tool request and one result turn),
128 output tokens per request, a 30-second timeout per request and zero automatic retries.
Validate the JSON fields locally, match the tool-call ID on the result turn, and record
actual model ID, finish reason, usage or missing usage, and any error. A truncated or
invalid response is a recorded result. Keep the probe outside default pytest.
