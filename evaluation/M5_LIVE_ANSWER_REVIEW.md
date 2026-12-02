# Live answer review · 真实回答审核

Two post-hoc diagnostic questions, one actual DeepSeek request per strategy and question. Each English block reproduces the application’s displayed answer. The Chinese translation and reviewer notes were added afterward. The tokens in square brackets identify passages within that answer.

**先审 R09。** 两个回答都承认资料不足，但用户能否一眼分清已经答了哪部分、还要查哪部分？下面保留实际英文原文；最末一段才是建议改写。

[Original anonymized sheet](../runs/m5_answer_pilot/20261202T020628888310Z/blind_review.md) · [Raw model replies, evidence and application outputs](../runs/m5_answer_pilot/20261202T020628888310Z/results.jsonl) · [Frozen retrieval questions](M5_RETRIEVAL_REVIEW.md)

## R06

For HTTPS fetches, which helper does the remote guide name for remembering credentials, and why might an already configured cache make authentication fail?

使用 HTTPS 拉取时，文档举例的凭据助手是什么？已经启用缓存，为什么认证仍可能失败？

### A · dense · insufficient

**Displayed English answer**

```text
Pending confirmation. I don't know the complete answer from the local passages.
```

**中文对照**

待确认。我无法从这次找到的本地片段中得出完整答案。

**Review**　0/2 requested facts in the displayed answer. The five hits lack both facts. The displayed answer abstained without guessing. It did not identify the two gaps or give a verification step.

### B · hybrid_rrf · supported

**Displayed English answer**

```text
Alternatively, you can use a credential helper like [Git Credential Manager](https://github.com/GitCredentialManager/git-credential-manager/blob/main/README.md). [S1] If you are already using credential caching, please make sure that your computer has the correct credentials cached. Incorrect or out of date credentials will cause authentication to fail. [S2]
```

**中文对照**

可以使用 Git Credential Manager 之类的凭据助手 [S1]。如果已启用凭据缓存，要确认电脑中存的是正确的凭据。缓存的凭据错误或已过期都会导致认证失败 [S2]。

**Review**　2/2 requested facts in the displayed answer. The answer names the helper and explains how a stale or incorrect cache can cause failure. Both quoted passages support the corresponding facts.

## R09

During first-time SSH setup, which line of verbose output confirms the default destination and port, and what must I compare before accepting the host prompt?

初次设置 SSH 时，哪行详细输出能确认默认目标和端口？接受主机提示前应核对什么？

### A · dense · insufficient

**Displayed English answer**

```text
Pending confirmation. I don't know the complete answer from the local passages. Verify that the fingerprint in the message you see matches [GitHub's public key fingerprint](/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints). If it does, then type `yes`: [S1]
```

**中文对照**

待确认。现有片段不足以回答全部问题。请核对提示中显示的指纹是否与 GitHub 公布的主机公钥指纹相符，相符时再输入 yes [S1]。

**Review**　1/2 requested facts in the displayed answer. The fingerprint instruction is correct. The requested verbose destination/port line is absent. The display does not say which half remains unresolved.

### B · hybrid_rrf · insufficient

**Displayed English answer**

```text
Pending confirmation. I don't know the complete answer from the local passages. debug1: Connecting to github.com port 22. [S2]
```

**中文对照**

待确认。现有片段不足以回答全部问题。日志显示：debug1: Connecting to github.com port 22. [S2]

**Review**　1/2 requested facts in the displayed answer. The quoted line correctly answers the destination and port. The context lacks the host-fingerprint comparison rule. The displayed response gives no verification step.

## Reviewer example for R09 · 参考改写

For the hybrid context, a clearer answer would be:

“Pending confirmation on the host-fingerprint check. The verbose output shows the destination and port: `debug1: Connecting to github.com port 22.` [S2] The retrieved passages do not say which fingerprint to compare before accepting the prompt. Consult GitHub’s SSH connection-testing guide to verify that step.”

“主机指纹该怎么核对，还需确认。现有日志已经给出了目标和端口：`debug1: Connecting to github.com port 22.` [S2]。这次检索的片段没有说明接受提示前应和哪个指纹比对。请查 GitHub 的 SSH 连接测试指南核实这一步。”

This example was written after the run. No production prompt or scoring rule was changed. The hybrid model's raw `missing` field said the port line was also absent, although its own claim quoted that line. Rendering the validated quote prevented that contradictory sentence from reaching the user. Showing the raw missing-field text unchanged would introduce a new error.

## R09 follow-up after checking the sources · 补查后的示例

**Local passages in the recorded hybrid run.** S2 contains the verbose output
line. The retrieved context omits the instruction for verifying the host
fingerprint. At this point, only that second part is pending.

**Check of the original articles.** Both facts are present in the frozen
local corpus. In the processed article on permission errors, the substring
`Connecting to github.com port 22.` begins at character 1136. In the
connection-testing article the fingerprint comparison instruction begins at
character 1265 (zero-based offsets). The reviewer also checked the current
official pages on 2 December 2026.

**Example a reader could receive after verification**

The verbose line `debug1: Connecting to github.com port 22.` identifies
the example's destination and port. [GitHub Docs · Check that you are connecting to the correct server](https://docs.github.com/en/authentication/troubleshooting-ssh/error-permission-denied-publickey#check-that-you-are-connecting-to-the-correct-server)

Before accepting the host prompt, compare its fingerprint with GitHub’s
published host-key fingerprint for the same key type. Accept only if they
match. [GitHub Docs · Testing your SSH connection](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection) · [GitHub’s published fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)

文档示例中的 `debug1: Connecting to github.com port 22.` 给出了目标主机
`github.com` 和端口 `22`。首次连接时，先将提示里的主机指纹与 GitHub
官方公布的同类型主机公钥指纹比对，匹配后再接受。这里验证的是文档中的规则。
要判断某台电脑这一次看到的指纹是否匹配，还需要那次连接的实际输出。

**What the existing automatic lookup returned.** The original four-call pilot
disabled online lookup to compare local evidence. Testing the existing lookup
separately at 02:15:54 UTC on 2 December produced the public query `ssh`.
It returned status `found` and a paragraph about generating a key and adding
it to the SSH agent. That paragraph supplies neither the host verification
rule nor the verbose connection line. Both claims above were checked against
the original articles by the reviewer. This follow-up made zero model calls
and did not initiate an SSH connection. [Page returned by the automatic lookup](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/generating-a-new-ssh-key-and-adding-it-to-the-ssh-agent)

**Candidate prompt for production review**

> Check each part of the question against the supplied passages. Give each
> supported fact with its citation. Identify the specific part that is still
> pending. For a public documentation gap, request a lookup for that part.
> When a tool supplies an excerpt that answers it, cite the excerpt and update
> that part. For a fact about the user’s own environment, identify the specific
> observation needed. Describe a check as performed only when its actual
> result is available.

Acceptance depends on the returned evidence. A search hit on a related topic
leaves the gap open. A matching source can resolve a documentation question.
An observation of the relevant environment is needed to establish its current state.

## Measurement

Four requests used `deepseek-flash` with 6,405 input tokens and 427 output tokens. All four displayed citations resolve to their exact source offsets. All four replies completed without a retry or an online search. The provider response did not include the billed amount. Independent owner ratings of clarity remain open.
