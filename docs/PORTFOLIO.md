# Enterprise AI Service Agent

An English-language developer support assistant with local evidence retrieval,
bounded tool calling and human-reviewed ticket creation. The application runs
on a developer laptop. Its inputs are eight public GitHub Docs articles and
100 synthetic service tickets. The English demo below takes about four minutes.

![Offline documentation search with its actual source passages](portfolio/docs-workspace.png)

## Walk through one support session

**0:00–0:50 · Search the docs.** In the GitHub Docs workspace, ask how to copy
a public SSH key when PowerShell rejects input redirection. Expand the Windows
passage. It shows `cat ~/.ssh/id_ed25519.pub | clip` and links back to the
source. The screenshot shows the actual offline evidence preview. An earlier
opt-in live QA run also verified and cited the username template in an SSH
greeting. [Expanded evidence](portfolio/evidence-preview.png) · [Live QA review](QA_REPORT.md)

**0:50–1:25 · Query the tickets.** In the recoverable workflow workspace, ask
`Show ticket SYN-0014`. The exact-ID route reads the synthetic record directly.
Then open the recorded analytics example for 29 October through 27 November
2026 inclusive. It counted 6 access, 12 Git and 10 SSH tickets created in
the window. The tool filters by UTC creation time and reports denominators.
[Recorded analytics response](../runs/m2_5_native/20261201T023806350402Z/A01/result.json)

**1:25–2:00 · Follow a multi-tool request.** In the recorded native run for
SYN-0010, the first tool located the resolution on the ticket. The next tool
found its linked GitHub article. The response cited the instruction to resolve
the complex conflict in a local clone and push the change to the pull request
branch. This was a real prior provider run. Viewing its trace is offline.
[Tool sequence and rendered answer](../runs/m2_5_native/20261201T023806350402Z/M01/result.json)

**2:00–2:45 · Inspect the approval boundary.** Show the two historical owner
decisions in separate demonstration databases. D02 was rejected and has a
null ticket ID. D01 was approved and its receipt records
`TKT-45378bfee72d47ee89f234986f545334`. The M5 replay exercise additionally
tests the same confirmation twice on disposable fixtures. The row count
increases once per approved draft. [Rejection receipt](../runs/m2_5_native/20261201T023806350402Z/D02/human_decision.json) ·
[Approval receipt](../runs/m2_5_native/20261201T023806350402Z/D01/human_decision.json)

**2:45–3:45 · Explain a failure and its follow-up.** In the frozen R09 run, dense retrieval supplied the rule
for checking the host fingerprint. Hybrid supplied the verbose line with
the server and port. Neither supplied both reference facts in five passages.
Across all 13 answerable questions, hybrid still improved complete-context
coverage from 10 to 12. The question set is small, and the metric ends at the
evidence boundary. Then show the interactive desk's follow-up. With adjacent
article text and per-part retrieval, the hybrid answer quoted the verbose line
identifying the host and port and the instruction to compare the host fingerprint.
Ask the audience to find the decisive line in the quoted log. The extra lines
illustrate the remaining readability problem. [Actual follow-up answer](../evaluation/ARTICLE_FOLLOWUP_REVIEW.md) ·
[Question-by-question review](../evaluation/M5_RETRIEVAL_REVIEW.md) ·
[Methods and denominators](EVALUATION.md)

## Reproduce the demonstration

Use the local WSL environment for the retrieval demo. The evaluation commands
work offline with the prepared corpus, model, dense and sparse indices. A new
machine needs those exact assets or the verified acquisition and build steps.
The lightweight Windows core environment can exercise the CLI doctor without
the optional retrieval or graph packages.

```powershell
Set-Location -LiteralPath 'D:\RAG_Agent'
.\.venv\Scripts\python.exe -m enterprise_agent.cli doctor
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

For another terminal, use these commands to reproduce the reported comparisons.

```powershell
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_holdout
wsl.exe -d Ubuntu --cd /mnt/d/RAG_Agent --exec .venv-wsl/bin/python -m scripts.evaluate_service
```

### Fresh full environment

The clean-room check used Ubuntu under WSL, Python 3.14.4, and the two
checked-in lock files. The following shell commands use the existing venv's
pip to bootstrap a separate interpreter when Ubuntu lacks ensurepip. Use a
new environment path. Dependency installation requires access to PyPI.

```bash
cd /mnt/d/RAG_Agent
demo_venv=$(mktemp -d)
.venv-wsl/bin/python -m venv --without-pip "$demo_venv"
.venv-wsl/bin/python -m pip --python "$demo_venv/bin/python" install --only-binary=:all: -r requirements.qa-linux.lock.txt -r requirements.graph.lock.txt
.venv-wsl/bin/python -m pip --python "$demo_venv/bin/python" install --no-index --no-build-isolation --no-deps -e '.[dev,retrieval,ui,graph]'
.venv-wsl/bin/python -m pip --python "$demo_venv/bin/python" check
"$demo_venv/bin/python" -m enterprise_agent.cli doctor
"$demo_venv/bin/python" -m pytest -q -m 'not live and not network'
```

The machine used for the clean check already had the frozen data and model
assets in the source tree. The two Python installations have separate
site-packages. [Corpus and model preparation](../README.md#run-dense-retrieval-locally)

## CV wording supported by the local artifacts

- Built a Python service-desk assistant combining a local BGE/Chroma index,
  BM25 and reciprocal rank fusion over versioned GitHub documentation.
  Traced supporting text back to exact source offsets.
- Implemented a native tool-calling loop and a recoverable LangGraph workflow
  with typed tools, bounded execution and transactional human approval for
  SQLite ticket creation.
- Evaluated two retrievers on 16 frozen English questions. Hybrid retrieval
  supplied all labeled evidence for 12 of 13 answerable questions, compared
  with 10 for dense retrieval. Retained the raw context and documented misses.

## What the evidence supports

The published results in this document concern local experiments and synthetic
tickets. A later four-request live pilot on R06 and R09 found one complete
hybrid answer and three acknowledgments of insufficient evidence. Overall
answer accuracy on the holdout remains unmeasured. The revised desk was subsequently
tested on R09 and one additional GitHub CLI question. All four subanswers had
direct support, and all five cited intervals matched the stored articles. [Paired live answers](../evaluation/M5_LIVE_ANSWER_REVIEW.md) · [Two follow-up cases](../evaluation/ARTICLE_FOLLOWUP_REVIEW.md)

Timing depends on CPU,
file caches and the Windows-mounted filesystem. Historical live examples
serve as demonstrations with separate dates, data and settings. The earlier
receipt and trace links open in the prepared workspace, where ignored run
artifacts are available. The screenshots and the evaluation narrative travel
with the source files. [Corpus attribution and transformations](../data/SOURCES.md)
