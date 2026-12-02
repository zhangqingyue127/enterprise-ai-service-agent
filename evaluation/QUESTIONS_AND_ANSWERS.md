# M1.2 approved development questions · 九道开发题中英对照审定版

**审核什么？** 先读问题，看它是否像用户真的会问的话；再读参考答案，看它是否答全、答准。D01–D07 可以对照每题下方的 GitHub 英文原句。D08–D09 要看回答是否说清缺少的材料，以及怎样才能确认答案。

The owner approved the revised questions and answers for development evaluation. The GitHub excerpts and line numbers refer to the snapshot captured on 28 November 2026. Cedar is the fictional organization used in the last two cases. [English evaluation records](dev_smoke.jsonl) · [Source attribution and license](../data/SOURCES.md)

## D01 · Checking for existing keys / 检查已有的 SSH 密钥

**Question** · Before I generate a new SSH key, how can I check the default key directory? What does it mean if the directory is missing?

**问题** · 生成新的 SSH 密钥前，我可以用什么命令检查默认的密钥目录？如果目录不存在，能说明什么？

**Answer** · Run `ls -al ~/.ssh`. If the directory does not exist, there is no key pair in that default location. You may still have a key stored elsewhere.

**回答** · 运行 `ls -al ~/.ssh`。如果目录不存在，说明默认位置没有密钥对。你仍可能在其他位置保存过密钥。

**Source excerpt · Checking for existing SSH keys**

> `ls -al ~/.ssh` to see if existing SSH keys are present

> you do not have an existing SSH key pair in the default location

[Open the local article (lines 24, 38)](../data/raw/github-docs/checking-for-existing-ssh-keys.md) · [Read on GitHub Docs](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/checking-for-existing-ssh-keys)

## D02 · One key for two uses / 同一把密钥用于认证和签名

**Question** · I want to use the same SSH key to authenticate to GitHub and to sign commits. Is uploading my public key once enough?

**问题** · 我想用同一把 SSH 密钥连接 GitHub 并为提交签名。公钥上传一次就够了吗？

**Answer** · No. Add the same public key twice on GitHub, once as an authentication key and once as a signing key.

**回答** · 需要上传两次。将同一把公钥添加到 GitHub，一次选作认证密钥，另一次选作签名密钥。

**Source excerpt · Adding a new SSH key to your GitHub account**

> for both authentication and signing, you need to upload it twice

[Open the local article (line 22)](../data/raw/github-docs/adding-a-new-ssh-key-to-your-github-account.md) · [Read on GitHub Docs](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account)

## D03 · Interpreting the SSH test / 判断 SSH 测试结果

**Question** · I ran `ssh -T git@github.com`. It printed a greeting and exited with code `1`. How can I tell whether I authenticated as the right account?

**问题** · 我运行 `ssh -T git@github.com` 后看到一条问候消息，退出码是 `1`。怎么判断我是否成功认证到了想用的账号？

**Answer** · If you meant to use `octocat`, a greeting that starts with `Hi octocat! You've successfully authenticated` confirms you authenticated as `octocat`. If the same success message starts with `Hi work-account!`, GitHub authenticated you as `work-account`.

**回答** · 假设你想用的账号是 `octocat`，回显以 `Hi octocat! You've successfully authenticated` 开头，就表示你已用 `octocat` 成功认证。如果同一条成功提示以 `Hi work-account!` 开头，这次认证到的就是 `work-account`。

**Source excerpt · Testing your SSH connection**

> Hi USERNAME! You've successfully authenticated

> Verify that the resulting message contains your username.

[Open the local article (lines 33, 55)](../data/raw/github-docs/testing-your-ssh-connection.md) · [Read on GitHub Docs](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection)

## D04 · Adding another remote / 添加另一个远程仓库

**Question** · My local repository already has a remote called `origin`. How can I add another remote and keep `origin` pointing to the same URL?

**问题** · 本地仓库已经有一个名为 `origin` 的远程仓库。我想再添加一个，同时让 `origin` 继续指向原来的地址，该怎么做？

**Answer** · Give the new remote an unused name. For example, if `upstream` is available, run `git remote add upstream <URL>` with the new remote's URL.

**回答** · 给新的远程仓库取一个尚未使用的名称。例如，若 `upstream` 还没被使用，可运行 `git remote add upstream <URL>`，把 `<URL>` 换成新远程仓库的地址。

**Source excerpt · Managing remote repositories**

> Use a different name for the new remote.

[Open the local article (lines 9, 11, 12, 39)](../data/raw/github-docs/managing-remote-repositories.md) · [Read on GitHub Docs](https://docs.github.com/en/get-started/git-basics/managing-remote-repositories)

## D05 · A complex merge conflict / 处理复杂的合并冲突

**Question** · My pull request has a conflict that is too complex to resolve in GitHub's web editor. Where should I fix it, and which branch should I push to?

**问题** · 我的拉取请求有一处复杂的合并冲突，无法在 GitHub 的网页编辑器里解决。我应该在哪里处理，又该推送到哪个分支？

**Answer** · Resolve the conflict in a local clone, commit the resolution, and push that commit to the source branch of the pull request.

**回答** · 在本地克隆的仓库中解决冲突并提交修改，再把这次提交推送到发起该拉取请求的源分支。

**Source excerpt · Merge conflicts**

> resolved in a local clone and pushed back to the pull request branch

> resolve the conflict and commit the resolution

[Open the local article (lines 14, 17)](../data/raw/github-docs/about-merge-conflicts.md) · [Read on GitHub Docs](https://docs.github.com/en/pull-requests/reference/merge-conflicts)

## D06 · A missing remote HEAD / 克隆时找不到远程 HEAD 指向的分支

**Question** · After I clone a repository, Git warns that “remote HEAD refers to nonexistent ref”. What cause does GitHub document, and who can fix it?

**问题** · 克隆仓库时，Git 提示“remote HEAD refers to nonexistent ref”。GitHub 文档提到了什么原因？谁能修复这个设置？

**Answer** · GitHub documents this warning when the repository's default branch has been deleted. A repository administrator can select an existing branch as the new default.

**回答** · GitHub 文档提到，仓库原来的默认分支被删除后，克隆时可能出现这条警告。仓库管理员可以把一个现有分支设为新的默认分支。

**Source excerpt · Troubleshooting cloning errors**

> the default branch of a repository has been deleted

> you'll need to be an administrator of the repository

> change the default branch

[Open the local article (lines 120, 136, 137)](../data/raw/github-docs/troubleshooting-cloning-errors.md) · [Read on GitHub Docs](https://docs.github.com/en/repositories/creating-and-managing-repositories/troubleshooting-cloning-errors)

## D07 · SSH login and SAML SSO / SSH 登录名与组织授权

**Question** · My organization on `github.com` uses SAML single sign-on. Which username goes before `@github.com` in my SSH remote URL, and what do I need to do with my SSH key for this organization?

**问题** · 我在 `github.com` 上的组织启用了 SAML 单点登录。SSH 远程地址里，`@github.com` 前面应填哪个用户名？我的 SSH 密钥还需要针对该组织做什么？

**Answer** · Use `git` as the SSH username, as in `git@github.com`. Also authorize your SSH key for the organization that uses SAML SSO.

**回答** · SSH 用户名填 `git`，即 `git@github.com`。另外，还要为这个启用了 SAML 单点登录的组织授权你的 SSH 密钥。

**Source excerpt · Error: Permission denied (publickey)**

> must be made as the "git" user

[Open the local article (line 33)](../data/raw/github-docs/error-permission-denied-publickey.md) · [Read on GitHub Docs](https://docs.github.com/en/authentication/troubleshooting-ssh/error-permission-denied-publickey)

**Source excerpt · About SSH**

> uses SAML single sign-on, you must authorize the key

[Open the local article (line 11)](../data/raw/github-docs/about-ssh.md) · [Read on GitHub Docs](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/about-ssh)

## D08 · Cedar's key rotation policy / 公司密钥轮换期限

**Question** · Under Cedar's internal policy, how many days can an engineer keep using an active SSH key before it must be rotated?

**问题** · 按照 Cedar 的内部规定，工程师正在使用的 SSH 密钥最多可以用多少天才必须更换？

**Answer** · **Pending confirmation.** The available documentation does not specify Cedar's rotation period for actively used SSH keys. Check Cedar's current key rotation policy or ask its security team to confirm the maximum age for an active key.

**回答** · **待定。** 现有资料没有说明 Cedar 对在用 SSH 密钥规定的最长使用期限。请查阅 Cedar 现行的密钥轮换政策，或向公司的安全团队确认在用密钥最多可以使用多少天。

## D09 · The current default branch / 私有仓库当前的默认分支

**Question** · Which branch is currently set as the default in our private `Cedar/mobile` repository?

**问题** · 我们的私有仓库 `Cedar/mobile` 目前把哪个分支设为了默认分支？

**Answer** · **Pending confirmation.** The available documentation does not show the current settings of `Cedar/mobile`. Ask a repository administrator to check the default branch setting and confirm the exact branch name shown there.

**回答** · **待定。** 现有资料没有记录 `Cedar/mobile` 当前的默认分支设置。请仓库管理员查看该仓库的默认分支设置，并确认其中显示的完整分支名。
