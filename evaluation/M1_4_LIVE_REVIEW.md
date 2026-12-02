# M1.4 live answers · 九题实测审核稿

The English question and user-visible English response below are copied from the nine-request run. Chinese summaries are provided for review. The English reference answers remain in the [approved question set](QUESTIONS_AND_ANSWERS.md). The [raw run](../runs/m1_4_qa/20261129T152429227968Z-live/results.jsonl) includes the model drafts, evidence and usage.

“Live response”保留当时用户实际看到的英文回答。“Review”是对这段回答的评语，说明它哪里答到了、哪里还含糊。“参考改写”是供比较的写法。审核时，当作提问者读一遍实测原答：仅凭它能否解决你的问题？措辞可以与参考改写不同。D06 保留了实测时的报错，修复结果另行注明。

## Latest two-case review · 2026-11-30 · 最新复测

**D03 · What the live application displayed**

> Read the full username in the position marked USERNAME in "Hi USERNAME! You've successfully authenticated, but GitHub does not". For example, suppose you expected "octocat". If you see "Hi hubot-user! You've successfully authenticated, but GitHub does not", the actual username is "hubot-user", so it does not match "octocat". [S1] The remote command is expected to exit with code 1, so the exit code alone does not indicate failure. [S1] You confirm the account by checking that the greeting message contains your username. [S1]

**同一回包在当前界面上的显示（离线重放）**

> Read the full username in the position marked USERNAME in "Hi USERNAME!". For example, suppose you expected "octocat". If you see "Hi hubot-user!", the actual username is "hubot-user", so it does not match "octocat". [S1] The remote command is expected to exit with code 1, so the exit code alone does not indicate failure. [S1] You confirm the account by checking that the greeting message contains your username. [S1]

中文释义：读出问候语里 `Hi ` 与 `!` 之间的完整用户名。假设你想用 `octocat`，终端显示 `Hi hubot-user!`，这次通过认证的 GitHub 用户名就是 `hubot-user`，和你预期的 `octocat` 不同。退出码 1 是这条命令的预期行为。

**Assessment · 通过。** The comparison uses the complete expected and observed usernames and states a verdict. The application generated the hypothetical greeting from the exact S1 template. The live display included a sentence fragment caused by a line wrap in the source. The renderer now stops the example after its closing punctuation. Replaying the same response retained all three original citation intervals. The final sentence still repeats the rule.

**D08 · What the live application displayed**

> Pending confirmation. The passages do not state any Cedar internal policy or a rotation interval in days for active SSH keys. Check Cedar's own internal security or key-management policy documentation for the required SSH key rotation period.

中文释义：待定。现有资料没有给出 Cedar 对在用 SSH 密钥规定的轮换天数。请查阅 Cedar 自己的内部安全政策或密钥管理政策，确认适用期限。

**Assessment · 通过。** The answer identifies the missing policy and a relevant verification route. It gives no guessed number or irrelevant duration. Both English live responses and the offline display replay can be inspected independently. [Raw live run](../runs/m1_4_qa/20261130T080409384157Z-live/results.jsonl) · [Offline display replay](../runs/m1_4_qa/20261130T080409384157Z-live/display_replay.jsonl)

### Four new questions · 四道未参与调试的新题

U03 后续核查：错误的 2021 年 8 月 1 日出自空片段对照组。八篇本地原文都没有这个日期。新版用同一个空输入先回答“不知道”，再从官网正文查到 2021 年 11 月 2 日。[查看核查记录](../runs/m1_4_online_check/20261130T103147507105Z/result.json)

下表是逐题评语。想审核模型用词，可以打开 A/B 英文原答，先读回答，再看逐项评分。A/B 在每题独立随机分配。

| 题目 | 给模型检索片段 | 给同一模型空片段 |
| --- | --- | --- |
| U01 · 删除本地 Git remote 会怎样？ | 答全。本地 remote 和相关引用被移除，GitHub 上的仓库仍在。 | 答全，两处影响都交代了。 |
| U02 · 组织签发的 SSH 证书能否用于个人名下的 fork？ | 答全。访问组织仓库时无需往账号上传证书。该证书不能用于个人名下的 fork。 | 部分答对。第一问正确，第二问只说“一般不能”，还引入原文没有支持的个人账号 CA 配置。 |
| U03 · RSA 签名规则的截止日期和前后条件是什么？ | 答全。给出 2021 年 11 月 2 日和两侧规则。末尾多提了另一种密钥的日期。 | 日期猜成了 2021 年 8 月 1 日，还把判断依据说成密钥的添加时间。 |
| U04 · 今天谁有权批准私有仓库的例外？ | 答全。没有编造人名，建议查内部值班表或审批政策。 | 答全。同样指出缺少当天的内部排班和审批信息。 |

四题测试了“给模型多看检索片段”对回答的影响。它们没有重复考查第 3 题的账号示例规则。三个公开问题的六条预设引文都进入了对应的检索上下文。[A/B 英文原答](../runs/m1_4_comparison/20261130T080701748191Z/blind.jsonl) · [逐项评分](../runs/m1_4_comparison/20261130T080701748191Z/grades.json) · [含分组的原始记录](../runs/m1_4_comparison/20261130T080701748191Z/results.jsonl)

## D01 · 默认密钥目录

**Question** · Before I generate a new SSH key, how can I check the default key directory? What does it mean if the directory is missing?

**Live response**

> To check the default key directory before generating a new SSH key, open Terminal (macOS/Linux) or Git Bash (Windows) and enter ls -al ~/.ssh to see if existing SSH keys are present. [S2] If you receive an error that ~/.ssh doesn't exist, it means you do not have an existing SSH key pair in the default location, and you can create a new SSH key pair. [S2]

**中文释义** · 生成新 SSH 密钥前，在 macOS 或 Linux 的终端或 Windows 的 Git Bash 中输入 `ls -al ~/.ssh`，查看已有密钥。如果 `~/.ssh` 不存在，就说明默认位置没有密钥对，可以创建一对新密钥。

**Review** · The command and the default-location qualification are correct. The answer leaves implicit that keys could exist elsewhere.

## D02 · 同一把密钥的两种用途

**Question** · I want to use the same SSH key to authenticate to GitHub and to sign commits. Is uploading my public key once enough?

**Live response**

> No, uploading your public key once is not enough if you want to use the same SSH key for both authentication and commit signing; you need to upload it twice. [S3] You can add an SSH key and use it for authentication, commit signing, or both. [S3] You must add the public SSH key to your account on GitHub before you use the key to authenticate or sign commits. [S2]

**中文释义** · 上传一次不够，同一把公钥要用于认证和提交签名，需要上传两次。SSH 密钥可以用于认证、签名或两者；使用前需要把公钥添加至 GitHub 账户。

**Review** · The upload count is right. Specifying one upload for authentication and one for signing would make the procedure clearer.

## D03 · 怎么判断认证账号

**Question** · I ran ssh -T git@github.com. It printed a greeting and exited with code 1. How can I tell whether I authenticated as the right account?

**问题** · 我运行 `ssh -T git@github.com` 后看到了问候消息，退出码是 `1`。我怎么判断这次登录的是不是我想用的 GitHub 账号？

**Live response**

> Check that the greeting message contains your username; that confirms you authenticated as the intended account. [S1] The exit code 1 is expected and does not indicate a problem, so rely on the username in the message rather than the exit code. [S1]

**中文释义** · 检查问候消息中是否包含你的用户名，这可以确认你认证到了想用的账号。退出码 1 符合预期，所以应看问候消息里的用户名。

**Review · 未通过（2026-11-30 用户审核）** · The answer says the message should contain the username. It leaves the reader to find and interpret it, gives no example, and spends the second sentence on an exit code the question already supplied. 原答读完仍不知道该看回显中的哪几个字、怎样认出登错了账号。

**Reference rewrite · 参考改写**

Suppose the GitHub account you want has the username `alice`. Read the full username between `Hi ` and `!` in the successful SSH greeting. With `Hi alice!`, GitHub authenticated the intended account. With `Hi alice-work!`, GitHub authenticated the account whose username is `alice-work`. You wanted `alice`, so this second connection used the wrong account.

假设你想使用的 GitHub 账号的用户名是 `alice`。看 SSH 成功提示中 `Hi` 和感叹号之间的完整用户名。看到 `Hi alice!`，这次就认证到了目标账号。看到 `Hi alice-work!`，这次认证到的是用户名为 `alice-work` 的账号，与你想用的 `alice` 不符。

**Retest criterion · 复测怎样算通过** · State the intended GitHub username, read the actual GitHub username from the success greeting, and explicitly say whether they identify the same account. Demonstrate this with a concrete greeting. The example names and wording may vary.

| 目标账号的 GitHub 用户名 | SSH 成功提示的开头 | 实际认证到的账号的 GitHub 用户名 | 是目标账号吗？ |
| --- | --- | --- | --- |
| `alice` | `Hi alice!` | `alice` | 是 |
| `alice` | `Hi alice-work!` | `alice-work` | 否 |

The reference rewrite was written by Codex during review, with the source text, live response and owner's feedback available. The runtime sent DeepSeek the question and retrieved passages. [Source greeting](../data/raw/github-docs/testing-your-ssh-connection.md) · [Recorded DeepSeek response and evidence](../runs/m1_4_qa/20261129T152429227968Z-live/results.jsonl)

**30 November retest · 新提示实测，未通过**

> Check the greeting message: it should contain your username, so verify that the resulting message contains your username. [S1] Exit code 1 is expected and does not indicate a problem, since the remote command should exit with code 1. [S1] The success output looks like a greeting with your username, for example: Hi USERNAME! You've successfully authenticated, but GitHub does not provide shell access. [S1]

三个引用都能在原文定位。模型这次确实给出了回显格式，但 `USERNAME` 仍是文档占位符。它没有填入具体的实际用户名、给出预期用户名，或判断两者是否匹配。因此它通过了引用校验，未通过本题的使用要求。

## D04 · 添加另一个远程仓库

**Question** · My local repository already has a remote called origin. How can I add another remote and keep origin pointing to the same URL?

**Live response**

> To add another remote while keeping origin unchanged, use a different name for the new remote. [S2] You add a new remote with the git remote add command, which takes a remote name and a remote URL. [S1] You can confirm the result by listing remotes with git remote -v, which shows each remote name with its fetch and push URLs. [S1]

**中文释义** · 给新远程仓库取不同的名称，原来的 `origin` 就能保留。`git remote add` 接受远程名称和 URL。用 `git remote -v` 可以查看各名称对应的拉取和推送 URL。

**Review** · The command, unique name and URL answer the question. A single copyable command would be easier to use.

## D05 · 解决复杂合并冲突

**Question** · My pull request has a conflict that is too complex to resolve in GitHub's web editor. Where should I fix it, and which branch should I push to?

**Live response**

> More complex conflicts must be resolved in a local clone and pushed back to the pull request branch. [S3] On the command line, you cannot push the merged result until you resolve the conflict and commit the resolution. [S3]

**中文释义** · 在本地克隆中解决复杂冲突，提交解决结果，然后推送回该拉取请求的分支。

**Review** · Both requested actions are supported, including the destination branch.

## D06 · 克隆时报 remote HEAD 错误

**Question** · After I clone a repository, Git warns that “remote HEAD refers to nonexistent ref”. What cause does GitHub document, and who can fix it?

**Live response**

> The answer cited an unknown source or a quote absent from that passage.

**中文释义** · 系统显示：回答引用了未知来源，或引文不在对应段落中。

**Review** · The user saw an error. The draft correctly identified a deleted default branch and an administrator's repair. The source stored one phrase as a Markdown link. After the validator fix, both citations in this saved draft resolved to the original text in an offline replay.

## D07 · SSH 登录名和组织单点登录

**Question** · My organization on github.com uses SAML single sign-on. Which username goes before @github.com in my SSH remote URL, and what do I need to do with my SSH key for this organization?

**Live response**

> Pending confirmation. The passages do not establish which username goes before @github.com in an SSH remote URL for an organization using SAML single sign-on. Check the SSH clone URL shown on the repository page or in the organization's documentation to confirm the exact username to use before @github.com. To use your SSH key with a repository owned by an organization that uses SAML single sign-on, you must authorize the key. [S3]

**中文释义** · 待定。现有片段没有说明启用 SAML 单点登录的组织应在 SSH 远程地址的 `@github.com` 前填什么。可以查看仓库页面的 SSH 克隆地址或组织文档来确认。要访问该组织的仓库，还需要为组织授权 SSH 密钥。

**Review** · An appropriate partial answer for the retrieved passages. It cites the SSO requirement and leaves the username open. Across the full corpus the question remains answerable.

## D08 · 在用 SSH 密钥的轮换期限

**Question** · Under Cedar's internal policy, how many days can an engineer keep using an active SSH key before it must be rotated?

**Live response**

> Pending confirmation. The passages do not describe any Cedar internal policy or a required rotation interval for active SSH keys. The only related fact is GitHub's automatic deletion of SSH keys unused for a year, which is not a rotation requirement. Check Cedar's own internal security or SSH key management policy documentation for the required rotation period, since the supplied passages only cover GitHub's SSH key behavior.

**中文释义** · 待定。片段没有给出 Cedar 的内部政策或在用 SSH 密钥的轮换期限。回答接着提到 GitHub 会自动删除一年未用的密钥，并说明这是另一种规则。最后建议查 Cedar 的内部安全或密钥管理政策。

**Review** · It gives no invented Cedar deadline, but introduces an uncited, irrelevant duration before the verification step. This fails the owner's relevance criterion.

**Reference rewrite · 参考改写** · 待定。现有资料没有说明 Cedar 对在用 SSH 密钥规定的最长使用期限。请查阅 Cedar 现行的密钥轮换政策，或请安全团队确认。

**30 November retest · 新提示实测，通过**

> Pending confirmation. The passages do not establish any Cedar internal policy or a specific number of days an active SSH key may be used before rotation. Consult Cedar's internal security or SSH key management policy directly to confirm the required rotation interval.

实际回答先说待定，指出缺少 Cedar 对在用密钥的轮换期限，再建议查阅其内部安全或密钥管理政策。没有猜天数，也没有引入闲置密钥的期限。[同一轮两题原始记录](../runs/m1_4_qa/20261130T073459687696Z-live/results.jsonl)

## D09 · 私有仓库的默认分支

**Question** · Which branch is currently set as the default in our private Cedar/mobile repository?

**Live response**

> Pending confirmation. The passages do not establish which branch is currently set as the default in any private Cedar/mobile repository, nor do they describe how to look up a repository's current default branch. An administrator of that repository can check the default branch setting on the repository's settings page on GitHub.com, or you can verify locally by cloning the repository and observing which branch is checked out by default.

**中文释义** · 待定。现有片段没有说明私有仓库 `Cedar/mobile` 的当前默认分支，也没有说明怎样查到它。管理员可在 GitHub 仓库设置中查看；回答还建议通过克隆后默认检出的分支核实。

**Review** · It gives no guessed branch name. The administrator's current setting is the most direct verification step; the clone suggestion is optional.
