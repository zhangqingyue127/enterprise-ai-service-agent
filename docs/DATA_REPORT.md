# Corpus review

## V4 validation inputs

The HTTP workload used four public Git manual queries and synthetic tickets.
PDF verification used the existing support-profiles.pdf project fixture.
Departmental test strings, identities, pending actions and database backups
were generated in temporary directories. The [V4 results](V4_SERVICE.md#performance-report)
measure HTTP performance and do not extend the retrieval quality evaluation.

## V3 document and screenshot inputs

The [media manifest](../data/manifests/v3_media.json) pins the original public
GitHub Training Kit PDF and two project-authored fixtures. The unmodified
GitHub Git Cheat Sheet is attributed to GitHub Training Kit contributors under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). GitHub trademarks
remain reserved. [Publisher](https://training.github.com/) · [License](https://github.com/github/training-kit#license)

The four pages include a real two-column layout, a flow diagram, a synthetic
ruled parameter table and a raster-only maintenance handoff. The terminal
image renders stderr from a real duplicate-remote attempt in a disposable
repository. It contains no private user data. The scan values are invented
for testing and must not enter the GitHub knowledge corpus. Known limitations
include joined words in OCR and repeated decorative glyphs in the public PDF.
The M18 cases are independently stored outside runtime data.

## M13 bilingual development corpus

The six rendered GitHub Docs articles below cover different topics in each
language. Each positive question needs evidence written in the other language.
Read the [development questions, expected answers and verbatim passages](../evaluation/m13_dev.json)
alongside the documents. In each case the requested answer language is the query language.

| Case | Question language | Document to inspect | Fact to review |
| --- | --- | --- | --- |
| M13-01 | Chinese | [Testing an SSH connection](../data/m13/en-testing-your-ssh-connection.md) | Expected remote exit code |
| M13-02 | Chinese | [Checking for SSH keys](../data/m13/en-checking-for-existing-ssh-keys.md) | Listing the default key directory |
| M13-03 | Chinese | [Merge conflicts](../data/m13/en-about-merge-conflicts.md) | Editing and deleting the same file across branches |
| M13-04 | English | [Managing remote repositories](../data/m13/zh-managing-remote-repositories.md) | Effect on the hosted repository when removing a local remote |
| M13-05 | English | [Caching credentials](../data/m13/zh-caching-your-github-credentials-in-git.md) | Credential storage on macOS |
| M13-06 | English | [Setting a Git username](../data/m13/zh-setting-your-username-in-git.md) | Effect on previous and future commits |

M13-07 asks for an employer's key rotation interval. M13-08 asks for the
current author setting on the user's machine. None of these six documents
contains that policy or observes that checkout. The sample author in a
command example is an especially plausible wrong answer to M13-08.

**Acquisition and quality.** Three English snapshots come from the verified
November 28 collection. Three new Chinese Markdown responses were retrieved
December 3 (16,804 bytes total). The initial sandbox probe failed DNS resolution
and an approval attempt failed before execution. The authorized retry obtained all
three. The [manifest](../data/manifests/m13_sources.json) records each published
URL, locale, capture time, revision (raw SHA-256), normalized digest and license.
All six articles have distinct raw and normalized digests, complete metadata
and zero unresolved Liquid markers. Review found repeated platform instructions
within the credentials article, which retain their platform labels.

**Attribution and changes.** The authors are GitHub and the GitHub Docs
contributors. Their documentation is distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [upstream license statement](https://github.com/github/docs#license)
describes the coverage. Local copies normalize line endings and replace
platform wrappers with labels using the existing article cleaner. Two
presentation repairs apply to the Chinese sources: standalone line-break tags
became blank lines, and a fenced further-reading link became a list item.
The original language, command examples and source wording are preserved.
Original response bytes remain in the local raw cache. The six normalized
Markdown files are included for offline verification on a fresh checkout.

**Acceptance.** The verifier checks source and content digests (raw when
available), and locates each positive evidence quote exactly once in its
named document. It prints half-open Unicode character offsets into the
normalized Markdown. These are development labels assembled before retrieval.
Topic and language are coupled in this small sample. Its coverage cannot
support a general comparison of English and Chinese retrieval quality.

## M7 Git manual distribution

Selected 105 English Git command manuals from local Git for Windows 2.54.0.windows.1.
All 105 were readable and yielded distinct processed-content hashes and DESCRIPTION
sections. The parser reads the manual header and body, drops the page footer and
CSS, and preserves headings, option names and preformatted command lines. The
installed distribution's LICENSE.txt identifies GPL version 2. Its digest and the
105 raw/content digest pairs are in the [source manifest](../data/manifests/m7_git_manuals.json).
The full HTML and derived manual text stay local. Source links point to the
online manuals, whose current text may differ. No network acquisition was needed.
The 2,052 chunks use the existing section-aware lexical splitter at 384 tokens
with 64-token overlap. These counts are separate from the original eight GitHub
Docs articles and 65 indexed passages. The new corpus does not establish
coverage of GitHub Actions, hosting policy or private account state.

## M5 frozen questions and synthetic regressions

The retrieval holdout has 16 new English questions, including 10
single-document, three two-document and three unanswerable cases. Positive
cases require 19 facts. The author checked every reference against the local
snapshot before retrieval. The scorer records every matching location for a
frozen alternative, including repeated platform-specific instructions. The
eight previously captured articles and the source index are unchanged.
Neither the new questions nor their labels entered the index. Related
development tasks and synthetic fault families are listed in the freeze.
The Chinese reading aid was written after scoring and lives outside runtime.
[Labels](../evaluation/m5_retrieval_test.jsonl) · [Review packet](../evaluation/M5_RETRIEVAL_REVIEW.md)

The 10 service scenarios exercise a separate 100-ticket seed per strategy.
After all runs, the local workspace seed had 100 tickets, zero demo rows and
zero approvals. The fixed and graph approval fixtures each committed one
ticket to their own disposable database. All scenario counts and row changes
were checked from SQLite. Repeated ticket and workflow families are identified
as regression cases. [Service inputs](../evaluation/m5_service_regression.jsonl)

## M4 lexical index, 2026-12-01

The BM25 builder exported all 65 passages from the verified Chroma collection
over eight reviewed English articles. It checked each passage against the
corresponding article revision and character interval. The lexical vocabulary
contains 961 terms including technical compounds and their components. The
local sparse artifact records the dense manifest hash, scorer settings,
tokenizer version and a checksum of the complete ordered passage records.
The same nine development questions and fourteen positive source intervals
were reused. No corpus expansion or dataset relabeling was needed.

## M3 recovery fixture, 2026-12-01

The crash-and-restart exercise used a temporary 100-ticket synthetic seed.
Simulated review events produced one committed action, one rejected action
and one new demo ticket linked to `ghdocs-about-ssh`. The checkpoint store
was a separate temporary database. Neither the corpus nor the seed labels changed.

## M2.5 live demo data, 2026-12-01

Each live case started from the same synthetic 100-ticket seed and the reviewed
public GitHub Docs snapshot. Only the approved D01 case database gained one
`demo_user` ticket. D02 retained 100 tickets after rejection. The training lab and
its missing checklist in U01 are fictional. The seven initial development cases
and one later transfer case are separate from the future frozen evaluation.

## M2.4 approval test data, 2026-12-01

The CLI acceptance run used a disposable copy of the reproducible 100-ticket
seed. One approved practice request produced one open `demo_user` ticket
linked to `ghdocs-about-ssh`. A second, rejected request produced no ticket.
The replay returned the first ticket ID. These practice outcomes are excluded
from the original synthetic snapshot and its 30-day reference metrics.

## M2.1 synthetic ticket snapshot, 2026-11-30

The database contains 100 synthetic English incidents and 100 timestamped
comments. The first ten incidents are individually authored cases. Later linked
rows reuse these fault families across fictional project checkouts. Neither
incident frequencies nor resolution times measure real service performance.
The source checker located the resolution evidence for all ten fault templates
in the reviewed article snapshot. All eight source articles are represented.
The linkage covers 97 tickets. Three internal requests need facts outside the
GitHub documentation and deliberately remain open with no resolution or link.
The [bilingual review sheet](../evaluation/M2_1_TICKET_REVIEW.md) links the
ten examples to their captured source articles. Their semantic owner review
is pending.

| Example ticket | Reported issue | Basis for its resolution or open state |
| --- | --- | --- |
| SYN-0002 | An SSH key works for personal projects but fails for a SAML organization. | The support record authorizes the existing key for the organization. The linked About SSH article documents this requirement. |
| SYN-0010 | A pull request web editor cannot resolve a complex conflict. | The record describes resolving the conflict locally and pushing the result to the pull request branch. The linked Merge conflicts article documents the procedure. |
| SYN-0099 | The offline lab needs its internal packaging checklist. | The record stays open. Public GitHub documentation cannot identify the lab's internal checklist. |

| Status | Tickets |
| --- | ---: |
| Open | 14 |
| In progress | 18 |
| Resolved | 47 |
| Closed | 21 |

The reference window includes tickets created from 2026-10-29 00:00 UTC
through the end of 2026-11-27 UTC. Of the 28 tickets created in this window,
19 had a resolution time at the snapshot. An independent read-only SQL query
matched the per-ticket Python datetime calculation.

| Category | Created in window | With a resolution time | Total resolution seconds |
| --- | ---: | ---: | ---: |
| Access | 6 | 4 | 548400 |
| Git | 12 | 10 | 1059540 |
| SSH | 10 | 5 | 648540 |

The database passed SQLite integrity and foreign-key checks. No synthetic
comment preceded its ticket, followed its recorded resolution, or extended past
the reference date. The reproducible row fingerprint covers ordered documents,
tickets, links and comments. [Seed manifest](../data/manifests/ticket_seed.json)
· [Evaluation reference](../evaluation/m2_1_ticket_truth.json)

## M1.2 — Real English GitHub Docs, 2026-11-28

**Owner review complete.** Eight whitelisted articles were captured from the published
GitHub Docs site between 04:16:26 and 04:16:32 UTC (12:16 Beijing time).
Each record represents one complete article. The eight raw HTTP bodies total 54,387
bytes. Cleaned bodies total 41,611 Unicode characters, including Markdown.
The [source manifest](../data/manifests/document_sources.csv) records both hashes,
both URLs and the capture time for each article. [Attribution and transformations](../data/SOURCES.md)

| Official source | Raw bytes | Clean characters | Fenced code blocks |
| --- | ---: | ---: | ---: |
| [About SSH](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/about-ssh) | 3,282 | 3,283 | 0 |
| [Checking for existing SSH keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/checking-for-existing-ssh-keys) | 2,404 | 2,329 | 1 |
| [Adding a new SSH key to your GitHub account](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account) | 9,536 | 6,511 | 7 |
| [Testing your SSH connection](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection) | 2,662 | 2,604 | 5 |
| [Error: Permission denied (publickey)](https://docs.github.com/en/authentication/troubleshooting-ssh/error-permission-denied-publickey) | 18,166 | 8,696 | 21 |
| [Troubleshooting cloning errors](https://docs.github.com/en/repositories/creating-and-managing-repositories/troubleshooting-cloning-errors) | 7,435 | 7,436 | 8 |
| [Managing remote repositories](https://docs.github.com/en/get-started/git-basics/managing-remote-repositories) | 8,256 | 8,105 | 15 |
| [Merge conflicts](https://docs.github.com/en/pull-requests/reference/merge-conflicts) | 2,646 | 2,647 | 1 |

### Findings from the source review

- **Acquisition.** All 8 acquisition requests ended in HTTP 200 with `text/markdown`.
  One requested URL redirected to the current Merge conflicts article. An initial
  sandbox connectivity probe failed DNS before the authorized acquisition. No selected
  article was excluded. The approved GitHub Docs site rendered the templates upstream.
- **Completeness and identity.** All 128 manifest cells and 96 document fields were
  populated. The eight document IDs, canonical URLs, raw hashes and cleaned hashes
  were each unique. The revision field identifies the published response by SHA-256.
  GitHub's deployment commit is unknown for this representation.
- **Layout and code.** The raw pages contained 18 inline platform spans, 12 tool or
  platform wrappers and 8 decorative SVG icons. The cleaned text labels all variants
  and removes icon geometry. Ordered comparisons recovered identical payloads for
  all 58 fenced code blocks. The eight clean articles had zero Liquid opening
  delimiters, site navigation footers or remaining platform/icon HTML. A few articles
  gained one character through final newline normalization.
- **Repeated evidence.** Comparing whitespace-normalized paragraphs of at least 80
  characters found one distinct paragraph shared across documents. GitHub repeats
  its SSH key-type notice in the existing-keys and add-key guides. Both articles
  remain in the corpus. A later retrieval evaluation should account for equivalent
  support when a query targets this shared notice.
- **Scope.** Five articles cover SSH and three cover Git repository workflows. Public
  guidance can support procedural questions. Internal company policy, live private
  repository state and Python environment troubleshooting fall outside this snapshot.

### Three records to spot-check

1. **Testing your SSH connection.** Inspect the greeting, exit-status note and username
   check in the [raw article](../data/raw/github-docs/testing-your-ssh-connection.md).
   The Linux-only diagnostic has explicit boundaries in the processed article.
2. **Troubleshooting cloning errors.** The [raw article](../data/raw/github-docs/troubleshooting-cloning-errors.md)
   distinguishes a repository lookup failure from a deleted default branch. D06 is
   grounded in the remote HEAD section and links the repair to administrator access.
3. **Merge conflicts.** The [captured article](../data/raw/github-docs/about-merge-conflicts.md)
   describes resolving complex conflicts in a local clone and pushing to the pull
   request branch. The manifest retains the old whitelist address and the canonical citation URL.

### Approved development questions

Read the [approved English and Chinese wording for all nine questions and answers](../evaluation/QUESTIONS_AND_ANSWERS.md).
Each quoted passage links to the local article and identifies its line number.

Codex reviewed the English questions against the captured text. The
[development labels](../evaluation/dev_smoke.jsonl) contain the exact question wording,
expected facts, document IDs, source hashes, short excerpts and half-open character
intervals. The approved set has **7 answerable and 2 unanswerable questions**, with 14 verified
evidence spans across all 8 articles. D07 requires two documents. The English reference
answers reflect the owner's revisions to the account-identification and insufficient-evidence cases.

| ID | Question (abridged) | Expected judgment |
| --- | --- | --- |
| D01 | How can I check the default SSH key directory, and what does its absence mean? | List `~/.ssh` with `ls -al`. Absence concerns the default location. |
| D02 | How many uploads let one SSH key serve for authentication and signing? | Two, one for each use. |
| D03 | Which account did my SSH test authenticate? | The username following “Hi” in a successful greeting identifies the account. |
| D04 | How can I add another remote while keeping the existing origin name and URL? | Give the new remote a different local name. |
| D05 | Where do I resolve a complex pull request conflict and send the result? | Resolve it in a local clone and push to the pull request branch. |
| D06 | What can cause the nonexistent remote HEAD warning, and who can fix the setting? | A deleted default branch. A repository administrator can select a new default. |
| D07 | Which SSH login user and key authorization apply to an organization on github.com using SAML SSO? | Connect as `git` and authorize the key for the organization. |
| D08 | What maximum age does Cedar allow for actively used SSH keys? | Pending confirmation. The rotation period is absent. Check the current policy or ask Cedar's security team. |
| D09 | Which branch is currently the default in the private Cedar/mobile repository? | Pending confirmation. The current setting is absent. Ask a repository administrator to confirm it. |

The span checker verifies source identity and exact text. The answerability judgments
use the source review above. The [M1.3 retrieval report](RETRIEVAL_REPORT.md) records
which spans the local index returned. The [M1.4 report](QA_REPORT.md) checks them
again after assembling the generation context and records the live evaluation status.

## M1.1 fixture data report

The checked snapshot contains three project-authored English documents about a fictional
service desk. The [local manifest](../data/fixtures/manifest.json) records each file's
category, revision, SHA-256 and license statement. The revision is `fixture-v1` for
all three. Each TXT or Markdown source is stored beside the manifest.

## Reviewed records

| Source | Category | Normalized characters | Chunks 384/64 | Chunks 24/6 | Default preview evidence |
| --- | --- | ---: | ---: | ---: | --- |
| [Repository access handoff](../data/fixtures/repository-access.md) | access | 674 | 4 | 7 | `[S1]` Record the request, `[108, 309)`, names the account, role and attempted operation. |
| [Checking the active Python interpreter](../data/fixtures/python-interpreter.md) | python_env | 687 | 3 | 7 | `[S2]` Collect the interpreter path, `[145, 424)`, includes `print(sys.executable)` and a code comment. |
| [Git review handoff](../data/fixtures/git-review-handoff.txt) | git | 521 | 1 | 6 | `[S3]` Git review handoff, `[0, 520)`, explains what branch and commit information to record. |

## Checks performed

| Check | Observed result |
| --- | --- |
| Snapshot integrity | 3/3 normalized SHA-256 values matched the recorded manifest. Three distinct digests. |
| Metadata | 18/18 required manifest cells present across 3 records. Source language is English. Remote retrieval time and page fields are null for these local sources. |
| Contents | 0 empty documents. 0 documents contained Liquid opening delimiters. The heading-like Python comment stayed inside its original code block. |
| Source spans | Reading the files independently and slicing by the reported character intervals reproduced the full text of 8/8 default chunks and 20/20 small-window chunks. |
| Repeatability | Repeated loads produced identical document IDs and chunk IDs under the same config. Tests also cover line endings, BOM, moved directories and changes to content, revision or window configuration. |
| Acquisition | 0 external requests and 0 download failures. All sources were authored locally for this gate. |

Offsets count Unicode characters in the decoded source after BOM removal and newline
normalization. ATX headings supply the Markdown section path. TXT uses the manifest
title. Default chunk sizes range from 9 to 98 lexical tokens across the eight chunks.
The 24/6 run exercises overlap within a section. These measurements cover parsing,
windowing and source tracing. Embeddings, retrieval rankings and generated answers
remain unmeasured.
