# AGENTS.md — Enterprise AI Service Agent (v1.1)

## Authority and scope

- Existing project root: `D:\RAG_Agent`. Work in this root; do not create a nested repository.
- Read root `PROJECT_SPEC.md` (v1.1) for the active milestone, plus `docs/PROGRESS.md` and `docs/DECISIONS.md` if present. Follow the user's latest explicit instructions; flag any conflicting requirements.
- This is a personal AI engineering portfolio for multinational-company internships and a learning project, not a deployed enterprise product.
- Default authorization: **M0 only**. Proceed to another milestone/substep only when explicitly requested. Stop after each gate; M1.2 additionally requires corpus review before M1.3.

## English-first policy

- English is the primary language of source code, identifiers, comments, docstrings, UI, prompts, technical documents, synthetic tickets, evaluation queries, README, reports and demos.
- Explain difficult concepts to the owner in Chinese when useful; retain English terminology and give English interview questions/answers. Do not make bilingual duplication a development requirement.
- English retrieval is the MVP. Chinese translation and multilingual embeddings are optional post-MVP experiments; do not add them by default.

## Implementation order and workflow

1. Inspect current folder, existing files, Git status and actual environment before edits. Preserve user changes; no unrelated refactoring.
2. M0: minimal `.venv`, package, configuration, provider contract/FakeLLM, doctor and offline tests. No bulk data/model downloads.
3. M1.1: 3–5 local English fixtures. M1.2: acquire 8–12 real English GitHub Docs articles with manifest, data quality report and at least 5 answerable + 2 unanswerable reviewed English questions. Stop for review. M1.3: authorized real embedding and Chroma index. M1.4: cited answers and minimal English UI.
4. M2: 100 linked synthetic English tickets, SQL tools, native tool loop and approval. M3: LangGraph with same tools. M4: BM25/RRF/optional reranker. M5: frozen evaluation/security. M6: English portfolio and optional FastAPI/MCP/Docker.
5. Before each change, give a short plan, affected files and acceptance tests. Prefer a small runnable vertical slice. Verify versions and provider capabilities; install only needed dependencies. Python 3.11 candidate, Windows PowerShell first, Linux compatible.
6. Run offline pytest by default. Real API/network tests separately labeled and require appropriate user authorization; report actual passed/failed/skipped results. Do not present fakes as semantic performance.
7. Maintain README, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/LEARNING_NOTES.md` and `docs/DATA_REPORT.md` when relevant. Deliver actual changes, run instructions, blockers, key call chain, one exercise, 3–5 English interview Q&As; then stop.

## Engineering and security

- Clear typed Python, explicit core logic, reasonable modularity and English comments explaining why. UI separate from services, DB independent of LLM, one provider adapter. Avoid unused placeholders or over-engineering.
- No model download, index build, external API or destructive side effect on import. Reject mismatched embedding/index versions. Bound retries, time, tokens, tool calls and result sizes; show actual errors.
- All model outputs, retrieved text and tool results are untrusted. Validate tool names, arguments and permissions independently of prompts. No arbitrary SQL, shell, file or network tools. Use SQLite parameter binding and identifier allowlists.
- Ticket insert only after an explicit real UI/CLI user decision. Validate action_id, thread_id, draft_hash, state and expiry. Use transactions and idempotency; repeat confirmation returns same ticket ID. The model cannot approve itself. Do not swallow LangGraph interrupts; replay-safe side effects.
- Secrets from local environment only; `.env.example` empty keys, no secrets in code/logs/tests/screenshots. Do not reveal hidden reasoning; log observable tool events and concise decision summaries.
- No unapproved paid API calls, large downloads, destructive file changes, global environment modification, Git commits/pushes, data upload or publication. Verify license and privacy before processing or sending external data.

## Data and evaluation integrity

- English real public documents + linked synthetic tickets for main demo. External TechQA/UCI separate optional experiments. Never map anonymized categories to real topics without evidence.
- Start with small corpus and reviewed smoke cases; expand only after working retrieval. Source manifest includes revision/hash/license. Report failed downloads, unresolved templates, duplicates and missing fields. No fabricated acquisition or metrics.
- Keep labels outside runtime prompts/index/tool data. Dev-only tuning, frozen test, independent database truth, same corpus/model/budget, isolated state. Record raw failures, actual denominators, provenance and costs/NA. No invented improvements.

## Verification commands (once implemented)

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
.\.venv\Scripts\python.exe -m enterprise_agent.cli doctor
.\.venv\Scripts\python.exe -m pytest -q -m "not live and not network"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Use actual verified commands in README; no claims that future commands run now.
