# Learning notes

## V4 service exercise and interview

**Exercise.** As support, submit a department document and poll its task. As an
employee, retrieve it. Replace the text and restore the first revision. Record
the revision hashes and one HTTP request ID.

- **How do two workers avoid creating duplicate tickets?** They serialize decisions in a database transaction, compare the reviewed draft hash and return the existing ticket ID for a committed approval.
- **How do you avoid stale citations after an update?** The worker computes the replacement chunks and vectors, then publishes both indexes atomically. Readers use a consistent snapshot.
- **What did the capacity test establish?** The warmed extractive endpoint handled bursts of up to 100 client threads on loopback. Sustained capacity requires a workload duration and latency objective.
- **How did you verify recovery?** I restored a PostgreSQL backup into a fresh database and compared the committed ticket ID. I also tested service restart, a missing database and restoration of a hybrid knowledge index.

## V3 multimodal interview

**Why does cross-language reranking help?** Dense retrieval quickly narrows
the candidates. The cross-encoder then reads the original question and each
candidate jointly. Its benefit depends on whether the candidate pool contains
the evidence and must be checked against its CPU latency.

**How do you cite an extracted table value?** Keep the document hash, page,
bounding box, row label, column header and units. The same number in an
adjacent row can mean something different.

**How do you localize a screenshot failure?** Compare the original image,
OCR boxes, visual model output, query and cited passage. Successful text
recognition can still lead to an irrelevant document.

**What can a page-crop test establish?** It checks whether a rendered excerpt
matches the correct page under known transformations. Open-ended semantic
queries require a separate text-to-image evaluation.

**Exercise.** Examine the four page-crop cases in the V3 report. For a missed
page, check the individual text and visual ranks before interpreting the
fused result. Explain which source signal the system lacked.

## M14 retrieval interview

**How does a query reach a citation?** The CLI passes the original or supplied
query to the selected retriever. A ranked window carries the URL, revision
and half-open character offsets in the normalized original article.

**What does the translation experiment isolate?** Holding the corpus, windows
and retriever fixed shows how rankings change with a supplied translation.
An automatic translation system would introduce its own errors and latency.

**Why score passages instead of documents?** A hit on the credentials article
can return a Windows section for a macOS question. The answer needs evidence
specific to the requested platform.

**Exercise.** Look up M13-05 in both M14 result files and compare the top
passage offsets with the reference printed by `scripts/check_m13.py`.

## M13 cross-language evidence

**Why choose different topics in each language?** Each positive question
must cross a language boundary to reach the registered evidence. The tradeoff
is that this small set cannot separate topic difficulty from language difficulty.

**Why keep two hashes?** The raw hash identifies the response captured from
the publisher. The content hash identifies the text that a citation points into
after formatting changes.

**What does an exact quote check establish?** It verifies that a labeled
passage exists at a reproducible location. Retrieval and answer generation
need separate experiments.

**Exercise.** Read M13-08 and the Chinese username article. Identify the command
that could resolve the question locally, and explain why the example output
does not establish the user's actual configured name.

## M10–M12 interview demo

**How did you evaluate compression?** I measured source coverage and tokenizer
length on the same reviewed questions. Shorter contexts lost eleven complete
cases on the 60-question test, so compression remains optional.

**When is replay safe?** A cached public evidence lookup has no external side
effect. A confirmed ticket write requires an application-checked identity,
matching state and an idempotent transaction.

**What can you infer from the load test?** It measures single-process loopback
HTTP with eight concurrent clients and four repeated questions. Deployment
startup, cold queries and a multi-user production workload need separate tests.

**Exercise.** Send the same lookup twice, enable compression on the second
request, and locate each returned substring at its source offsets.

## M9 stopping decisions

**What bounds the retrieval loop?** Each of up to two parts gets one shallow
search and at most one deeper retry. A request therefore makes at most four searches.

**How can an early stop fail?** D004 reached the word-overlap threshold before
the selected passages included the registered evidence. D017 demonstrates the
opposite error: the gate withheld a result despite evidence in fixed retrieval.

**How is provenance checked?** The CLI builds its index from hash-verified manuals.
It slices each returned excerpt from the recorded document and reports the interval.

**Exercise.** Compare D004 and D017 in the M9 receipt. Decide which failure would
benefit from searching deeper and which calls for changing evidence selection.

## M8 interview practice

**Why use a cross-encoder after retrieval?** It processes query and passage
together. Scoring twelve candidate pairs bounds its cost per query.

**Why can a small retrieval window help?** A focused child can match a specific
option. Expanding its original source interval can recover the surrounding explanation.

**Why keep the baseline?** The paired comparison on development questions
separates changes in retrieval from changes in generation. A held-out comparison
is still needed before changing defaults.

**Exercise.** In the M8 receipt, find a query for which parent-child succeeded
and baseline missed. Compare the source intervals and identify which required
fact became available.

## M7 interview practice

**How did you preserve the original baseline?** I captured the Git commit and
tree IDs, verified the frozen artifact hashes and reran the baseline offline tests
before changing the request path. The research corpus has separate inputs.

**How did you reduce evaluation leakage?** I used disjoint manual IDs for dev
and test evidence. The development benchmark opens only the dev labels. Public
manuals still repeat some facts across commands, so disjoint IDs alone cannot
prove conceptual independence.

**What does the latency measurement cover?** I measured elapsed time with a
monotonic clock. The development benchmark times a warm in-memory search. A
separate interactive trace includes local setup, retrieval and article expansion.

**How do you calculate provider spend?** I count attempted requests and preserve
reported token usage. A dated rate card can price cached input, other input and
output. Missing usage or unknown rates leave the estimate unavailable.

**Exercise.** Open the recorded dev retrieval results, select one missed case,
and inspect its top five chunks. Determine whether the source is absent, a
different passage from the same manual ranked higher, or the chosen gold span
crosses a chunk boundary. Record the case ID and supporting passage before
proposing a change.

## Following up on missing evidence

**What can an exact citation check establish?** It establishes that the quoted
text occurs in the named source. A reviewer must also check that the text
answers the question under the same conditions.

**Why look at the neighboring paragraph?** A chunk may show a terminal prompt
while the following paragraph explains the decision the reader must make.
The original article preserves that relationship.

**How do you control the cost of checking online evidence?** Search the first
unresolved public part and show the source. Permit one extra model call only
when web verification is enabled. Validate the selected quotation after the call.

**Exercise.** Preview R09 with dense and hybrid retrieval. Locate the
connection output and the fingerprint comparison, then inspect their source
intervals. Explain what additional evidence would identify a real laptop's host.

## M6 — Demonstrating a claim

**Exercise.** Open the portfolio guide and present R09 in one minute. Show
the returned passages, state the missing fact for each strategy and explain
what additional experiment would measure the quality of the final answers.
[Demo script](PORTFOLIO.md)

**What did the clean installation verify?**  
Fresh isolated environments exercised the pinned dependencies and application
package. The full WSL install also ran all offline tests and issued a real
hybrid search from outside the repository using the existing verified assets.

**Which part of the demonstration involved an actual human decision?**  
The historical D01 and D02 receipts came from the owner's CLI decisions.
The later regression harness submitted simulated decisions in disposable
databases to check state transitions, inserts and replay.

**What evidence would you need before claiming production reliability?**  
I would measure representative traffic, sustained latency, failure recovery,
access controls and operating costs in the intended deployment. This project
provides local reproducibility and scoped regression results.

## M5 — Reading a paired holdout

**Exercise.** Find R06 and R09 in the bilingual review. For each question,
mark which facts are supported by each strategy's returned context, then
compare your marks with the frozen rubric. Keep any proposed alternative
labels as a separate analysis. [Review packet](../evaluation/M5_RETRIEVAL_REVIEW.md)

**Why freeze a scorer and the dataset before running a comparison?**  
The required facts, source intervals, cutoff and metric define the experiment.
Freezing them before seeing rankings prevents easy misses from being removed
or redefined after the result is known.

**How can retrieval get the expected article and still fail?**  
An article spans several chunks. On R09 hybrid found the correct SSH
troubleshooting article, but its host-prompt passage ended before the
fingerprint comparison instruction.

**Why compute ticket metrics with a separate oracle?**  
A test that reuses the production aggregate can reproduce its own bug.
The oracle reads seed rows and recomputes durations and group counts in
Python. The application computes the corresponding aggregates through SQL.

**How would you compare the native and graph agents fairly?**  
Use the same real provider, questions, tool schemas, budgets and initial DB
state. Compare task success only on the shared executed population. Disclose
provider-dependent trials that were unrun.

## M4 — Reading the evidence behind a rank

**Exercise.** Run the D07 query from the development set with each strategy.
Find the first hit that explicitly gives the SSH username and the first that
states the SAML authorization requirement. Compare those ranks with the first
hit from each expected article. Read the text before deciding whether a
support agent could answer both parts. [Question and reviewed evidence](../evaluation/QUESTIONS_AND_ANSWERS.md)

**When would you try BM25 for a developer support question?**  
An exact path, error identifier or version can be highly informative.
BM25 rewards lexical matches, gives rarer terms more weight and limits the
benefit of repeated occurrences. A paraphrase can lose useful overlap.

**How does Reciprocal Rank Fusion combine two search methods?**  
For a chunk at ranks 2 and 4, our two branches contribute 1/62 and 1/64.
A missing branch contributes zero. Higher totals rank first. The resulting
number describes agreement and rank, with no interpretation as answer confidence.
[Cormack, Clarke and Buettcher](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)

**How can document recall be high while a support answer is incomplete?**  
A hit from the right article earns document credit even if it only introduces
the topic. A multi-part question may need another paragraph or a second article.
Measure whether each required quote fits in the actual assembled context.

**What would a cross-encoder change?**  
It would score each query and candidate passage jointly. Our dense retriever
can precompute passage vectors. A cross-encoder incurs new inference per
candidate at query time, and it can reorder only the candidates it receives.

## M3 — Recovering after a business commit

A model request and a SQLite ticket write have different recovery properties.
The provider may have processed a request even when its response never reached
the checkpoint. A committed SQLite ticket has a receipt the application can
retrieve. The graph uses this difference to decide what can be replayed safely.

**Exercise.** Run `scripts/check_workflow.py`. In its JSON output, find the
`inspect` event whose next node is `decision`. Compare its ticket count and
missing graph receipt with the following `recover` event. Explain how a count of
101 and an unfinished graph can both be correct. Check the repeated confirmation
for the same ticket ID.

**What does a checkpoint identify?**
It records the state already persisted for a thread and the next work that
LangGraph must perform. The business database records whether the ticket exists.

**Why is the approval interrupt in its own node?**
LangGraph re-enters the interrupted node from the beginning. The review node
can reconstruct its prompt without creating another draft or performing a write.

**How can you recover after the ticket commits but before the graph finishes?**
Replay the saved human decision through the same transaction service. It reads
the committed action and returns the existing ticket ID. The graph then persists
its final receipt.

**Why not automatically retry a model call after a crash?**
The provider might already have processed and billed it. The application records
an attempt before sending and reports an unknown outcome when no response was
saved. The owner can decide whether to start a fresh request.

## M2.5 — Trace a failure before changing the system

The native runner sends a question and tool schemas to DeepSeek. The registry
executes the selected tools locally. The model then selects evidence, and the
application renders the answer. In Q01 the first sentence of E1 contained the
answer. DeepSeek's proposed quote joined that sentence to a later paragraph.
The validator correctly rejected the combined string. The change focused on
how the model selects and corrects citations. The same local corpus and index
served the retest.

**Exercise.** Open the Q01 baseline and retest from the review sheet. Find
the Markdown tip inside E1, then compare the model's proposed quotes and
the resulting user-visible answers. Check the M01 trace for information used
in the second search that was absent from the user's question.

**How do you distinguish a retrieval failure from a generation failure?**
Check the retrieved passage first. If it already contains the answer, inspect
the model's selected span and the validator's output.

**What proves that a multi-tool run used the result of its first call?**
The ticket lookup returned a modify/delete conflict. The later document
search used that detail even though the initial question supplied only a
ticket ID and requested supporting documentation.

**What does an exact-quote check guarantee?**
It establishes that the displayed text occurs in the cited passage. Whether
the text answers the question and includes necessary conditions still needs review.

**Why record the first failed result as well as the successful retest?**
The first result measures the original system. A targeted retest shows whether
one known problem was addressed. A fresh development case provides a separate
check and still leaves broader accuracy unmeasured.

## M2.4 — One human decision, one ticket

A user opens a draft with `review_ticket`. The UI or CLI shows the stored
fields, linked document IDs, destination and hash. On approval, `decide_ticket`
locks the database for writing, checks the identifiers, digest, state and
deadline, writes the ticket and links, and stores the ticket ID. The next
confirmation reads that stored ID. The provider plays no part in this path.

**Exercise.** In the practice database, approve one CLI draft twice. Record
both ticket IDs. Then prepare another draft, reject it, and try approving
the rejected action. Predict the final ticket count before querying SQLite.
Compare with `after_approval`, `after_replay` and `final` in the offline trace.

**Why bind an approval to both an action ID and a draft hash?**
The action ID identifies the request. The hash binds the decision to the exact
content the user reviewed. Two separate actions can have identical content.

**How do you handle a double-click or a lost response?**
Acquire the write lock before reading the state. A committed action stores its
ticket ID, so the next confirmation can return the same receipt.

**What happens if an insert fails halfway through approval?**
SQLite rolls back the ticket, its links and the approval transition together.
The draft remains pending and can be retried while valid.

**How do you keep model output from becoming consent?**
Only the UI's decision buttons and the dedicated CLI command call the decision
service. The model can request a draft. A message saying “approved” has no
route to the ticket writer.

## M2.3 — Following evidence across two tool calls

The example asks what resolved SYN-0002 and which sentence in the linked
GitHub article supports the resolution. The CLI calls `NativeAgent.run`.
The loop calls the provider and passes its requested function to
`ToolRegistry.execute`. SQLite returns the incident and its linked document ID.
The next model input includes that record under the original call ID. The
offline model script then uses the stored resolution as the search query.
After retrieval, the loop checks the selected quote against that run's evidence
before displaying it.

**Exercise.** Run `scripts/check_agent.py` in the WSL environment. In the JSON
trace compare `lookup_arguments.query` with the resolution in
`lookup.evidence.E2`. Follow the passage selection back to its document ID.
Compare the two draft action IDs and the before/after ticket counts.

**What does a tool call ID identify?**
It identifies one function request in the conversation. Returning that ID
lets the provider match a result or error to its request even in a batch.

**Why keep a separate run ID for draft retries?**
A client may retry with a new provider call ID. A stable application thread
and run ID identify the same intended action across those attempts.

**What can this offline test establish?**
It checks the message protocol, data passed between calls, exact source
selection, database effects and stopping rules. A separate live measurement
is needed to evaluate the provider's tool choices on unseen questions.

**Can a verified quote still be a poor answer?**
Yes. A real sentence can address a different account, time period or policy.
Quote validation checks the text against the source. Reviewing the question
and the full conditions in the passage checks relevance.

## M2.2 — From tool arguments to measured results

The CLI passes a tool name and a JSON object to `ToolRegistry.execute`. The
registry checks the allowlist and validates the arguments. A repository query
or local retrieval then produces a typed result. The independent evaluation
reference is read only by the checker. Draft preparation also receives the
thread and request identity from the application and persists a pending action.

**Exercise.** Run the category mean with the default window. The SSH group
contains ten tickets, of which five have a known duration. Change the metric
to count and compare the two denominators. Query one of the ticket IDs to
inspect its stored timestamps.

**Why filter a knowledge category before searching?** Filtering after top-k
can discard all selected hits even when relevant documents exist within the
requested category.

**Why does an empty mean return null?** Division requires at least one known
duration. Zero hours describes a measured value and would misrepresent missing data.

**Why allowlist SQL grouping columns?** A parameter represents a value. A group
column changes the query structure, so code maps allowed choices to fixed identifiers.

**How does a retried tool call avoid creating two drafts?** A transaction and a
unique thread/request key identify the earlier operation. A matching content hash
returns the existing action. Reusing the key with different content returns a conflict.

## M2.1 — Inspect a ticket and reproduce a metric

**Exercise.** Inspect `SYN-0002` and `SYN-0099` with
`python scripts/check_tickets.py --ticket ID`. One incident has a resolution
and a linked article. The other still needs an internal source. In the 30-day
audit, divide the SSH group's total resolution seconds by 3,600 and by the
number of completed incidents. You should obtain 36.03 hours (rounded).

**Why use a foreign key for a ticket's document link?** It catches a missing
document ID at insertion time, including when the application passes a well-formed
but nonexistent identifier.

**Why is the mean resolution time based on five SSH tickets?** Ten SSH tickets
were created in the reference window. Five had a known completion time. The
other five have an unknown duration. Including them as zero would distort the mean.

**What makes seeding idempotent?** A transaction serializes competing writers.
The stored manifest and actual synthetic rows must match the requested seed.
Repeating the operation then verifies the rows without inserting another batch.

**How did you verify the SQL aggregate independently?** I grouped the raw rows
using Python and subtracted parsed UTC timestamps. I compared those frozen counts
and sums with a separate read-only SQL aggregation over the same half-open window.

## M1.4 — Trace an unsupported value

**Why did the two RSA answers disagree?** One request had the cutoff in two
passages. The other had empty excerpts and its prompt explicitly allowed model
knowledge. The latter guessed a date after saying it could not confirm it.

**Why skip generation on empty input?** With an evidence-only contract there
is no factual claim to support. The application can say it does not know and
look for a public source without spending a generation call.

**Why fetch an article after searching?** Search highlights can end halfway
through a condition. Fetching the article provides a complete passage, a source
URL and a check time. A related passage may still leave part of the question open.

**Exercise.** Run `python -m pytest -q tests/test_evidence_fallback.py` and
inspect the case with a false date attached to a genuine quote. Then compare the
separate unavailable and no-match outcomes.

## M1.4 — When a prompt requests an example and the model omits it

**Why did the earlier response pass citation validation?** Its quote actually
occurred in S1. The reader still needed two concrete values and a decision.
Presence in a document and usefulness to the reader are separate checks.

**What belongs in code for this example?** The model extracts a source template
and proposes two fictional usernames. Python verifies both values, inserts the
observed value into the template, compares the complete values and attaches
the source reference. A second model call is unnecessary for string comparison.

**How can you isolate a display change?** Replay the same recorded provider
message and passages through the updated renderer. This holds generation fixed
and makes an offline before-and-after comparison possible.

**Exercise.** In the worked identity test, change the observed value to the
expected value with different capitalization. Predict the status and run the
test. This route promises a worked mismatch, so a case-only change cannot
supply an unambiguous example of two different identities.

## M1.4 — Trace a claim to its source

A CLI question or UI submission calls `RAGService.answer()`. The service retrieves
the top five chunks and `build_context()` merges overlapping source intervals.
In live mode, `DeepSeekChat.chat()` receives the question and bounded evidence.
`Draft.model_validate_json()` checks structure, then `resolve()` matches each
quoted passage against the current evidence. The application supplies the link
and exact source coordinates. In the local preview you can inspect the evidence
that would be available to the model.

**Exercise.** Run the local nine-question replay and find D03 in its results file.
Locate the successful greeting in S1 and identify its username placeholder. For
D08, read the closest passage and name the two relevant differences between the
question and the source. The question concerns Cedar's active keys. The deletion
rule in the public documentation concerns GitHub's inactive keys.

**Can a valid citation still accompany a wrong answer?** Yes. The quote may
exist in the cited passage while referring to a different organization or condition.
Check the claim against the scope and meaning of the quote.

**Which part of RAG should I change?** Inspect what the generator actually received.
For D03, S1 contained both the successful greeting template and the instruction to
verify the username. DeepSeek cited the verification instruction and omitted the
example. Work on how the generator explains diagnostic output and test it on a
fresh question. For D07, the passage explicitly stating the SSH login user ranked
ninth, outside the five retrieved chunks. Investigate retrieval for that missing
evidence. A controlled comparison keeps the model and question fixed and changes
only the evidence, such as using the retrieved passages or the reviewed source
passages. Reviewed evidence belongs only in the evaluation arm of that comparison.
The current run documents these failure locations. It does not measure the benefit
over answering without retrieval or reading all eight documents.

**Why deduplicate overlapping chunks before generation?** Overlapping windows
can repeat the same evidence. Merging their exact source intervals saves tokens
while retaining the original offsets and chunk IDs for inspection.

**How should a RAG assistant handle a partly answerable question?** Identify the
missing fact, explain how to verify it and give citations for any part that the
available evidence supports.

**What can you validate without a live provider?** Real retrieval and context
coverage, source mapping, schema checks and UI behavior. Scripted outputs exercise
failure handling. Measuring the provider's factual accuracy requires actual outputs.

## M1.3 — Inspect a nearest neighbor

`build-index` loads the approved corpus, calls `split_document()` with the model's
offsets, sends each section path and passage to `BGEEncoder.embed_documents()`,
and stores the vectors and source spans in Chroma. `search` encodes one question
with `embed_query()`, queries the compatible collection and returns ranked evidence.

**Exercise.** Run the approved D03 query, then inspect the first five passages.
Which one actually contains the successful greeting? Compare its rank with the
rank of the first passage from the SSH connection article. See the evidence spans
in `evaluation/dev_smoke.jsonl`.

**Why record the tokenizer revision?** A different tokenizer can change passage
boundaries and model input IDs. The old vectors and source spans can become stale.

**What does a cosine distance tell you?** It ranks vectors by their angular
separation. A low distance alone cannot establish that the passage answers a question.

**Why score source passages as well as articles?** Retrieving the right article can
still return the wrong section. Checking the gold passage offsets exposes that failure.

**What happens on an unanswerable query?** A nearest-neighbor index still returns its
closest passages. The evidence must be checked before the application can claim an answer.

## M1.2 — Review real evidence

Follow one article from `fetch_documents.py` (HTTP bytes and receipt) into
`clean_article()` (published Markdown to application text), then `prepare()` (manifest
and JSONL). `check_smoke.py` reads the corpus and development labels offline and
checks each cited substring against its recorded document hash and offsets.

**Exercise.** Find D03 in `evaluation/dev_smoke.jsonl`. Read the two cited passages in
the SSH connection test article. Explain why the exit status alone is insufficient,
then run `python scripts/check_smoke.py` with the project venv.

**Why keep two hashes for an article?** The raw hash identifies the exact response we
received. The cleaned hash identifies the text that downstream retrieval will consume.

**How can a URL stay valid while an evidence label becomes stale?** The publisher can
revise the article, or our cleaning can move a passage. The source hash and exact
offset check detect those changes even when the URL still resolves.

**How did you decide that a question was unanswerable?** I compared the requested fact
with the scope and content of the eight captured articles. A company's internal key
rotation policy and the current branch setting of a private repository require
evidence that this public corpus does not contain.

## M1.1 — Trace a source span

`inspect-fixtures` calls `load_fixtures()` to validate source files against
the manifest. `split_document()` selects a heading path and slices the source by token
boundaries. `map_citations()` associates each preview label with one selected chunk.
Follow the second preview citation into [the Python fixture](../data/fixtures/python-interpreter.md).
Its default source interval is `[145, 424)`. Reading the normalized document at those
offsets recovers the complete section body, including the fenced example.

**Exercise.** Run the preview at 384/64 and at 24/6, as shown in the
[README](../README.md). Predict which file gains the most chunks, then check the output.
The plain-text Git handoff grows from one chunk to six. Inspect its first slice in
both runs to see how the same source gets different chunk boundaries.

**Why keep a document ID and a chunk ID?**  
The document ID identifies the source across edits. The chunk ID identifies one
specific passage under a particular source revision and splitting configuration.

**How would you check a citation without an LLM?**  
I resolve its label against the evidence list for that request, open the identified
source revision, and compare the stored passage with the source at its character offsets.

**Why might a 384-token fixture chunk exceed an embedding model's input budget?**  
Our fixture splitter counts word runs and punctuation. The model may split a word
into several subwords and reserve positions for special tokens. I would verify lengths
with that model's tokenizer before building the index.

## M0 — Offline environment

## Follow one health check

1. Python runs the installed module and calls `main()` in [cli.py](../src/enterprise_agent/cli.py).
   The parser selects `doctor` and forwards the optional environment-file path.
2. `doctor()` reports the interpreter and uses `load_settings()` in
   [config.py](../src/enterprise_agent/config.py). Pydantic validates the endpoint and
   key locally. The CLI prints only whether each field is present.
3. The doctor passes a user message to `FakeLLM.chat()` in
   [llm.py](../src/enterprise_agent/llm.py). The fake consumes one predefined response.
   The doctor checks its text, prints the live capability status and returns an exit code.
4. The module passes the code to `SystemExit`. PowerShell exposes it as `$LASTEXITCODE`.

## Concepts

- **Virtual environment.** The base installation provides the interpreter and standard
  library. The venv has its own site-packages. Using its executable selects the environment
  even when the shell has another Python on its PATH.
- **Editable install.** The installed distribution points to the source tree. Source edits
  are immediately importable. Changes to package metadata or dependency declarations
  can require another install.
- **Protocol and validation.** The typing protocol defines the method a caller may use.
  Pydantic validates the shape of response data constructed at runtime. A tool request
  that passes schema validation still needs permission checks before any future execution.
- **Usage and completion.** A provider may report a tool request, a truncated answer or
  missing token counts. Preserve its finish reason and represent missing usage with
  `None`. This keeps later reports from treating unknown costs as zero.

## Exercise

Run the doctor with a deliberately invalid, non-secret URL. Predict the exit code and
check whether the diagnostic prints the URL. The following PowerShell command sets
the URL for the child process only:

```powershell
.\.venv\Scripts\python.exe -c "import os, subprocess, sys; env = dict(os.environ, LLM_BASE_URL='http://example.invalid'); sys.exit(subprocess.call([sys.executable, '-m', 'enterprise_agent.cli', 'doctor'], env=env))"
$LASTEXITCODE
```

Expected result: a configuration error for `base_url` and exit code `1`. Trace that
failure from the endpoint validator to the CLI error handler.

## Interview practice

**Why use a virtual environment and a dependency lock together?**  
The virtual environment isolates installed packages. The lock records the exact versions
that passed our checks, so a fresh environment can reproduce that combination.

**What does a fake LLM let you test?**  
I can test how my code handles text, tool requests, missing usage and unexpected extra
turns with deterministic responses. Provider compatibility and answer quality require
separate live checks.

**Why keep the tool-call ID in the provider interface?**  
A model can request several tools in one turn. Each result needs the original call ID so
the next request can associate the result with the correct call.

**Why can the doctor pass with no API key?**  
Its job is to verify the offline environment, configuration and scripted chat path.
It reports live capability separately. Possessing a key alone cannot establish model
access, tool support or a successful round trip.
