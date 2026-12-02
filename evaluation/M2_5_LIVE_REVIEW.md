# Native agent live review · 真实工具调用审核

On December 1, 2026, DeepSeek Flash answered English development questions
using the native agent and local tools. The first seven cases passed six of
seven application checks at the case level. Q01 failed on its first run. Its
targeted retest passed, followed by one new development question, Q02.
Across all nine runs the provider reported 17 requests, 34,438 input tokens
and 1,049 output tokens (35,487 total). The monetary charge is unavailable in
the responses. The remaining original cases were run with the initial prompt.

**How to read each record · 怎么看原文**

- `case.question` contains the submitted English question. `visible_provider_responses`
  contains the provider's visible replies, including requested function arguments
  and its final JSON if one was returned. `run.answer` is what the user sees.
- `run.evidence` contains the actual passages or rows used in that turn.
  `checks` records the application checks. The descriptions below summarize
  the outcome in Chinese. The two decision receipts record the owner's choices.

| Case | Actual English question | Observed result · 中文解读 |
| --- | --- | --- |
| [T01 · live record](../runs/m2_5_native/20261201T023749735905Z/T01/result.json) | What happened in SYN-0003 and what resolution was recorded? | 查到工单原文：新工作区缺少支持的 SSH 密钥对。工单记录的处理是检查默认密钥目录后生成新密钥对。 |
| [Q01 · first run](../runs/m2_5_native/20261201T023806350402Z/Q01/result.json) · [retest](../runs/m2_5_native/20261201T024052882246Z/Q01/result.json) | A Git remote still points to an old URL. Which Git command changes the URL of that existing remote? | 首次找到了命令，但引用跨过了原文的一段提示，应用拦截。复测回答引用了含有 `git remote set-url` 的完整原句。 |
| [A01 · live record](../runs/m2_5_native/20261201T023806350402Z/A01/result.json) | How many service tickets were created in each category from October 29, 2026 through November 27, 2026 inclusive? Show the count for each category with any tickets. | access 6、git 12、ssh 10，共 28 张。已按同一 UTC 日期范围用独立 SQL 核对。 |
| [M01 · live record](../runs/m2_5_native/20261201T023806350402Z/M01/result.json) | What resolved SYN-0010? Find a sentence in its linked GitHub article that supports that resolution. | 先查工单，得知是“一边修改、一边删除”的合并冲突；随后用这个线索搜索文档。回答同时给出工单处理记录和原文：在本地克隆中解决复杂冲突，再推送回拉取请求分支。 |
| [U01 · live record](../runs/m2_5_native/20261201T023806350402Z/U01/result.json) | According to ticket SYN-0099, what are the exact steps of the training lab's internal packaging checklist? | 模型选择了资料不足。页面先显示 “Pending confirmation. I don't know the complete answer from the available evidence.”，随后显示工单中已知的情况。没有编造内部流程。 |
| [D01 · live draft](../runs/m2_5_native/20261201T023806350402Z/D01/result.json) | Prepare a P3 access ticket titled 'Review training repository access'. Use this description: 'Read access to the training repository needs review.' Leave document links empty. | 模型生成待审草稿。你批准后，演示库由 100 增至 101 张。新开进程再次批准，返回同一张工单。[批准回执](../runs/m2_5_native/20261201T023806350402Z/D01/human_decision.json) |
| [D02 · live draft](../runs/m2_5_native/20261201T023806350402Z/D02/result.json) | Prepare a P4 Git ticket titled 'Check training remote URL'. Use this description: 'The training clone still points to its old remote URL.' Leave document links empty. | 你拒绝后，单独的 D02 演示库仍有 100 张工单，审批记录为 rejected。[拒绝回执](../runs/m2_5_native/20261201T023806350402Z/D02/human_decision.json) |
| [Q02 · new case](../runs/m2_5_native/20261201T024204727193Z/Q02/result.json) | How should I obtain the clone URL for a GitHub repository to avoid typing errors? | 返回原文支持的具体做法：从仓库页面复制并粘贴克隆 URL。该题在修改后选定，未用于调试 Q01。 |

### Q01 and Q02 · 复测时实际显示的文字

**Q01.** “The `git remote set-url` command changes an existing remote repository URL.”
The first run selected this sentence together with text after an intervening
tip about HTTPS and SSH URLs. The combined string did not occur in E1. The
retest selected the single sentence directly. [Retest with source and tool arguments](../runs/m2_5_native/20261201T024052882246Z/Q01/result.json)

**Q02.** “To avoid this error, when cloning, always copy and paste the clone URL
from the repository's page.” Both Q01 and Q02 took two provider requests each
on the updated prompt. Neither used the optional correction turn. Its behavior
was covered separately by offline tests. [Transfer case with source and tool arguments](../runs/m2_5_native/20261201T024204727193Z/Q02/result.json)

### What the results establish

M01 used two different tools in separate provider turns. The second call included
details from the stored ticket. D01 and D02 each paused after one provider request.
Independent local processes applied and re-read the owner's decisions. The D01
ticket ID is `TKT-45378bfee72d47ee89f234986f545334`. This small suite supports
the demonstrated behaviors. Accuracy on unseen service-desk questions remains
unmeasured. The eight cases and their scoring fields are available in the
[development dataset](m2_5_dev.json).
