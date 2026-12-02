# M1.4 grounded QA validation

## Interactive article follow-up, 2 December 2026

On R09, both the new dense and hybrid contexts contain both required spans.
The BM25-only preview contains the port output alone. All three contexts
contain the signing-key command and title flag for the additional CLI question.
Two separately authorized hybrid DeepSeek requests produced four supported
subanswers, five exact citations and no web requests. The first answer includes
excess diagnostic output. The optional online verification branch has scripted
coverage. The historical M5 evaluation retains all sixteen frozen input hashes.
[Bilingual review and receipts](../evaluation/ARTICLE_FOLLOWUP_REVIEW.md)

The subsequent M5 paired pilot used the same production QA validation path
on four real responses, covering two questions and two retrieval strategies.
R06 was fully answered with hybrid. Both R09 results acknowledged uncertainty
and cited a different supported fact. All four displayed quotations had valid
source locations. [Actual answers, translations and reviewer examples](../evaluation/M5_LIVE_ANSWER_REVIEW.md)

On 2 December the existing public lookup for R09 sent the search term `ssh`
and returned an article about generating a key. It did not supply the missing
host-fingerprint comparison. Both requested facts were verified separately
in the stored full articles and current GitHub Docs. The review packet
records the sources and a candidate prompt for this situation.

## U03 date audit and online fallback, 30 November 2026

The historical U03 empty arm received zero excerpts and an explicit instruction
allowing model knowledge. It suggested August 1, 2021 while acknowledging
uncertainty. None of the eight local documents contained that date. The paired
retrieval arm received five passages, including two with the November 2, 2021
cutoff and the corresponding pre- and post-cutoff rules. The provider trace
does not identify the internal origin of the wrong date.
[Historical prompts and responses](../runs/m1_4_comparison/20261130T080701748191Z/results.jsonl)
· [Historical system prompt](../runs/m1_4_comparison/20261130T080701748191Z/settings.json)

The production prompts now forbid guesses and ask for self-contained source
quotations. An empty context skips generation. Replaying the historical empty
input returned an explicit local abstention and initiated an actual GitHub Docs
lookup. The app retrieved a current article paragraph stating the cutoff and
both conditions. It retained the source URL and lookup time. A separate offline
check put the historical wrong answer into a factual claim alongside the genuine
RSA quote. The validator withheld it. A quote-only answer from the same local
passage passed. These checks made zero paid model calls. Live model compliance
with the revised prompt has not been measured in this round.
[Recorded check](../runs/m1_4_online_check/20261130T103147507105Z/result.json)
· [Official article](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/generating-a-new-ssh-key-and-adding-it-to-the-ssh-agent)

Online results are verbatim excerpts from fetched article bodies. The search
and paragraph ranking can miss relevant material or find a related paragraph
that answers only part of the question. The application keeps its local
insufficiency status visible and labels online evidence separately.

## Structured example and new-question comparison, 30 November 2026

### Two-case production gate

The nine-question run recorded system-prompt hash `c20f837e7b1e`. The next
two-case run recorded `4c76f13e2f44` and still omitted the concrete D03
comparison. Replaying that exact draft and its original passages under the new
identity contract returned `INVALID_RESPONSE`. Replaying the earlier D08 draft
preserved its displayed text. These two diagnostic replays used zero API requests.

The next two live requests used `deepseek-flash` and exactly the same evidence
as the preceding two-case run. The evaluator recorded and hashed the outgoing
system message separately for each request. D03 used `bca966bb2413` and D08
used `4c76f13e2f44`. Both met the predeclared display criteria.

| Case | Displayed result and manual assessment | Input / output tokens | Provider time |
| --- | --- | ---: | ---: |
| D03 | The worked example expected `octocat`, read `hubot-user` from the sample greeting and explicitly identified a mismatch. All three citations resolve to S1. The initial display also quoted a wrapped line ending mid-sentence. | 1,502 / 127 | 1.612 s |
| D08 | Opened with “Pending confirmation.”, identified the missing Cedar policy on active keys and referred the reader to internal security or key-management policy. No guessed days or unrelated duration. | 1,823 / 56 | 1.133 s |

After the live gate, a rendering change shortened a punctuated example prefix to
`Hi hubot-user!`. Replaying the same raw response verified the display change
and preserved all original citation intervals. [Bilingual answers](../evaluation/M1_4_LIVE_REVIEW.md)
· [Live records](../runs/m1_4_qa/20261130T080409384157Z-live/results.jsonl)
· [Display replay](../runs/m1_4_qa/20261130T080409384157Z-live/display_replay.jsonl)

### Four new questions, two conditions

The comparison followed the [frozen plan](../evaluation/M1_4_COMPARISON_PLAN.md).
Neither the questions nor their scoring facts were changed for this experiment.
Only the excerpt list differed between the arms for each question. Model,
instructions, output budget and generation settings were identical. Both arms
could use learned knowledge. Neither arm used the production identity renderer.
The grader scored randomly assigned A/B labels first. Some answers disclosed
that the excerpts were empty, making full blinding impossible.

| Case | With retrieved text | With empty excerpts | Reason |
| --- | --- | --- | --- |
| U01, removing a Git remote | Full, 2/2 facts | Full, 2/2 | Both distinguished local references from the repository on the server. Both added Git internals beyond the required facts. |
| U02, organization SSH certificates | Full, 2/2 | Partial, 1/2 | Both allowed organization access without uploading the certificate. The empty arm hedged the categorical restriction on personal forks and proposed a personal-account CA option unsupported by the reference. |
| U03, RSA cutoff | Full, 3/3 | Incorrect, 0/3 | Retrieved text gave November 2, 2021 and both rules. The empty arm guessed August 1 and used the date a key was added. It mentioned SHA-2 but did not give either fully scoped rule. The retrieved answer added an unrelated DSA date. |
| U04, private approver | Full, 2/2 | Full, 2/2 | Both declined to invent a person and suggested checking the internal roster or approval policy. The retrieved answer described all excerpts as SSH troubleshooting although one covered Git remotes. |

The retrieved arm fully answered **4/4** questions and covered **9/9**
required facts. The empty arm fully answered **2/4** and covered **5/9** facts.
The six predeclared text anchors for the three public questions were present in
their corresponding retrieved contexts. Private roster data was unavailable.
These are descriptive counts on four exploratory cases with a single generation
per condition. They do not measure general accuracy or the accuracy of the
identity-specific validation rule. The comparison only tests the effect of
supplying excerpts to the common answer prompt.

| One request per arm per case | Input tokens | Output tokens | Sum of provider times |
| --- | ---: | ---: | ---: |
| Retrieved, 4 responses | 4,829 | 446 | 6.109 s |
| Empty, 4 responses | 565 | 705 | 10.408 s |

There were ten live requests across the gate and comparison, ten responses,
zero retries and 10,053 tokens. Actual billed amount is unavailable. The
final offline suite reported 107 passed in WSL and 106 passed with one optional
UI test skipped on Windows. This includes rejections for generic stand-ins
such as `your_username` and `actual-account`. Both saved live responses also
replayed identically to the recorded display replay on the final code.
M1.4 remains at owner review.
[Comparison settings](../runs/m1_4_comparison/20261130T080701748191Z/settings.json)
· [Raw paired results](../runs/m1_4_comparison/20261130T080701748191Z/results.jsonl)
· [Answers under A/B labels](../runs/m1_4_comparison/20261130T080701748191Z/blind.jsonl)
· [Per-fact grades](../runs/m1_4_comparison/20261130T080701748191Z/grades.json)

## Two-case live retest, 30 November 2026

Both questions were replayed unchanged using `deepseek-flash`, a 1,000-token
output limit, zero retries and prompt `4c76f13e2f44`. Each received exactly the
same passages as in the nine-question run. The revised instructions asked for a
hypothetical expected value, concrete observed output and a verdict on identity
checks. For wholly unsupported requests they asked for the gap and a single
authoritative verification step. No question-specific facts were inserted.

| Case | Application status | Assessment against the predeclared gate |
| --- | --- | --- |
| D03 | supported | **Fail.** The response reproduced the greeting with the literal placeholder `USERNAME`. It gave no concrete intended account, observed account or match decision. All three quotations in S1 were verified against the source snapshot. |
| D08 | insufficient | **Pass.** It opened with “Pending confirmation.”, identified the missing Cedar active-key rotation policy and suggested checking the internal policy. There was no guessed deadline or unrelated duration. |

One of two cases passed. The model returned both answers successfully. Total
usage was 3,453 input and 228 output tokens. At the published weekday peak CNY
rates at 15:35 Beijing time, the estimated total was CNY 0.001962–0.008730,
depending on cache hits. The billing ledger was not queried. [DeepSeek pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

The conditional new-question comparison received **zero requests**. Its four
questions and scoring facts were frozen before the two-case retest. This retest yields
no estimate of the benefit of adding retrieved context on new questions.
[Paired comparison plan](../evaluation/M1_4_COMPARISON_PLAN.md) ·
[Actual answers and Chinese assessment](../evaluation/M1_4_LIVE_REVIEW.md) ·
[Raw responses and passages](../runs/m1_4_qa/20261130T073459687696Z-live/results.jsonl) ·
[Request summary](../runs/m1_4_qa/20261130T073459687696Z-live/summary.json)

## Nine-question live evaluation

On 29 November 2026 all nine approved development questions went through live
generation after the initial local evidence preview and a one-question pilot.
The full run found a citation-formatting failure and an irrelevant duration in
an insufficient-evidence answer. M1.4 is under review before M2.

Each question used the same prompt (`c20f837e7b1e`), corpus, top five chunks,
context budget and `deepseek-flash`. The runner kept every visible model draft
and final application response. It sent nine requests, received nine responses
and issued zero retries. Read the [English outputs and Chinese review notes](../evaluation/M1_4_LIVE_REVIEW.md),
[raw results](../runs/m1_4_qa/20261129T152429227968Z-live/results.jsonl) or
[run summary](../runs/m1_4_qa/20261129T152429227968Z-live/summary.json).

| Measure | Observed outcome |
| --- | --- |
| Application outcomes | 5 supported, 3 insufficient, 1 error. Among 7 corpus-answerable cases, D07 was partial because the relevant login-user passage was outside the top five. D06 returned a citation error. |
| Unanswerable cases | 2/2 stated the gap and avoided guessing the requested private fact. D08 still gave an irrelevant duration; D09 provided a verification route. Only D09 met the owner's no-distractor criterion of these two. |
| Citation identity and offsets | All 15 proposed source IDs existed. Before repair 14/15 proposed quotes were literal matches; D06's second quote was rejected. All 13 displayed citations matched exact character intervals. |
| Claim support | Comparing the 13 displayed cited claims to their full cited passages found support for all 13. This excludes uncited prose. D08 inserted an uncited fact about inactive keys into its explanation of an active-key policy gap. Some short quotes need their surrounding sentences to support all details. |
| D03 directness | Failed owner review on 30 November. The live response leaves the field location implicit and gives no worked example. To pass a retest, the answer must identify the full name in the success greeting and demonstrate how the reader can distinguish the intended account from another. |
| Cost | 13,497 input and 1,201 output tokens. At the published Sunday rates, the estimated total was CNY 0.005074–0.018301 depending on cache hits. Billing was not independently checked. [DeepSeek pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) |

### Repairs and verification

D06's draft quoted the label of an inline Markdown link. The source contained
the label and its destination. Citation resolution now permits a unique match
that expands one internal GitHub Docs link label back to its original markup
in prose. It returns the full raw substring and offsets. Changed wording,
ambiguous expansions, external links, and expansions in code are rejected.

An [offline replay of the saved drafts](../runs/m1_4_qa/20261129T152429227968Z-live/postfix_offline_replay.json)
returned D06's two supported claims. All 15 displayed citations in the replay
matched exact source intervals. The other eight displayed answers were identical
to the live run. The generation prompt was also revised (`f6fdb7150735`) to ask
for the specific output field and a hypothetical comparison when the source
shows a placeholder, and to keep unrelated values out of the gap and next step.
The replay exercised the validator with the original model outputs. Live D03
directness and D08 relevance under this latest prompt are pending verification.

## Earlier D03 pilot

The production QA service sent the approved question and three public source
passages to `deepseek-flash`. It returned a complete JSON response in 1.655 s
of provider time. One request was made, with zero retries. The response used
1,487 input and 190 output tokens. Under the published Sunday CNY rates, the
estimated charge is between CNY 0.000790 and 0.002247 depending on input-cache
hits. The account ledger was not queried. [DeepSeek pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

| Check | Observed result |
| --- | --- |
| API and validation | The configured key and model worked. The application accepted the JSON with status `supported`. |
| Citation provenance | All four citation occurrences resolved to exact source spans. Three cited S1 (testing the SSH connection) and one cited S2 (public-key troubleshooting). |
| Semantic support | The passages support the stated exit behavior, username check, greeting and SSH login syntax. The fourth quote supports the SSH login user; the concrete command appears elsewhere in the same cited passage. |
| Answer quality | The response eventually identifies the username in the greeting but opens by repeating the exit code. It gives no worked example comparing the displayed name with the intended account, and ends with an unnecessary detail about the SSH login user. It falls short of the owner's direct-answer criterion. |

The [live run record](../runs/m1_4_qa/20261129T151507703472Z-D03-live/result.json)
preserves the original English response, source passages, resolved offsets and
usage. The nine-case evidence results below are from the earlier offline run.

### Prompt revision after D03

The revised prompt asks for the observable sign and the condition that confirms
success in the first claim. It requests a short hypothetical example when that
clarifies the comparison. These instructions apply to any diagnostic question.
The D03 live result above used the earlier prompt (SHA-256 prefix `042c0a40120a`).
An offline replay through the production service delivered the revised prompt
(`c20f837e7b1e`) with the same retrieved evidence and resolved all four original
citations. It reused the recorded model output. The subsequent nine-question
run used this revision and is reported above.

## Evidence available to generation

Nine approved English questions were run through the same service used by the
UI. Only each question went into retrieval. After the service returned, the
replay compared its evidence with the frozen labels. Merging overlapping spans
preserved all 13 labeled intervals that appeared in the dense top five. One of
14 reviewed intervals was missing before context construction.

| Case | Context passages | Context ID for each gold interval | Interpretation |
| --- | ---: | --- | --- |
| D01 | 4 | S2, S2 | Directory command and missing-directory meaning are available together. |
| D02 | 4 | S3 | Explicit instruction to upload twice. |
| D03 | 3 | S1, S1 | The SSH greeting and account identification instruction share one merged passage. |
| D04 | 5 | S2, S1 | The unused-name requirement and command syntax are available. |
| D05 | 5 | S3, S3 | Local resolution, commit and push are available. |
| D06 | 4 | S1, S1, S1 | The cause, required role and setting change are available. |
| D07 | 5 | absent, S3 | SSO key authorization is supported. The passage specifying the login username is missing. |
| D08 | 4 | — | GitHub's treatment of inactive keys cannot establish Cedar's active-key rotation policy. |
| D09 | 4 | — | Public examples do not establish a private repository's current default branch. |

The raw retrieval rank and the request's source ID have different meanings. D03's
greeting ranked third in the original search. It is in S1 here because its source
interval overlaps another hit from that article. The contributing chunks retain
their original ranks. [Retrieval report](RETRIEVAL_REPORT.md)

[Recorded nine-question results](../runs/m1_4_qa/20261129T082820009486Z-local/results.jsonl)
· [Run summary](../runs/m1_4_qa/20261129T082820009486Z-local/summary.json)

## Scripted validation with real retrieved passages

A separate offline exercise used controlled model responses to isolate the
application's behavior. D03's quote resolved to characters [1492, 1538) in
the testing-SSH article. D07 returned “Pending confirmation.” followed by the
missing fact, a verification step and the SSO claim with a quote at [1752, 1804)
in the About SSH article. Both quotes were independently matched against their
cleaned source documents. The D08 and D09 scripted responses produced the
requested pending format with zero citations. A fabricated D03 source ID S999
produced INVALID_CITATION and zero displayed claims. These outcomes test the
validator and renderer. None is counted as a live model success.

The quote check establishes that the words appear in this request's evidence.
A claim can still misinterpret the quoted passage. The live evaluation must
check each claim against the cited words and the actual question.

## Interface and remaining verification

The Streamlit interaction test covered submitting a question, rerendering without
another call, and clearing history. An additional run using the actual WSL index
submitted D03, found its greeting in the three displayed source panels and
cleared the conversation. The local server's health endpoint returned HTTP 200
from Windows at 127.0.0.1:8501.

The full replay issues up to nine live requests and includes D03. A new full
run is billable. The report above distinguishes the original live results and
the subsequent offline replay. [Run instructions](../README.md#enable-live-answers-after-cost-approval)
