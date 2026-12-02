# M2.1 ticket resolution review

The rows below summarize the ten source-linked fault families. For each row,
compare the incident symptom with the proposed resolution and the cited
article. The incidents and their reported outcomes are synthetic. Automated
checks located all ten reference quotes in the frozen corpus. Owner review of
the symptom-to-resolution interpretation is pending.

审核时看一个问题即可：在工单已知的条件下，引用的文档是否真的支持这项处理？
原始英文描述、处理记录和逐字引文放在同一份[模板文件](../data/fixtures/tickets/fault_templates.json)中。

| Example | Symptom and proposed action | 核对重点 | Frozen article |
| --- | --- | --- | --- |
| SYN-0001 | Adding a second remote named origin fails. Give the new remote its own name. | 保留已有的 origin，给镜像另取名是否有依据？ | [Managing remote repositories](../data/raw/github-docs/managing-remote-repositories.md) |
| SYN-0002 | An existing SSH key works for personal projects. Authorize it for the organization using SAML SSO. | 工单已明确用户有仓库权限，缺的是组织对这把密钥的授权。 | [About SSH](../data/raw/github-docs/about-ssh.md) |
| SYN-0003 | No supported key pair was found during setup. Generate a new pair. | 先检查现有密钥，再决定是否生成。 | [Checking existing keys](../data/raw/github-docs/checking-for-existing-ssh-keys.md) |
| SYN-0004 | The public key is absent from the account. Register the public authentication key using the authenticated GitHub CLI. | 上传的是公钥；工单已说明 CLI 已登录。 | [Adding an SSH key](../data/raw/github-docs/adding-a-new-ssh-key-to-your-github-account.md) |
| SYN-0005 | SSH authentication succeeds. Compare the complete greeting username with the intended username. | 结论只涉及这次用了哪个账号。 | [Testing SSH](../data/raw/github-docs/testing-your-ssh-connection.md) |
| SYN-0006 | A push fails under sudo with a key created by the ordinary user. Run it as the user who owns that key. | 工单限定了普通用户与提权会话使用不同密钥的情形。 | [Public-key errors](../data/raw/github-docs/error-permission-denied-publickey.md) |
| SYN-0007 | HTTPS cloning rejects an account password. Authenticate using a personal access token. | 核实 HTTPS 的凭据类型。 | [Cloning errors](../data/raw/github-docs/troubleshooting-cloning-errors.md) |
| SYN-0008 | A manually typed clone URL fails for a repository visible in the browser. Copy the clone URL from its repository page. | 工单中仓库可见，因此应先核对手输的地址。 | [Cloning errors](../data/raw/github-docs/troubleshooting-cloning-errors.md) |
| SYN-0009 | An existing remote points to an old URL. Update it with git remote set-url. | 修改的是已有 remote 的地址。 | [Managing remote repositories](../data/raw/github-docs/managing-remote-repositories.md) |
| SYN-0010 | The web editor cannot resolve a complex merge conflict. Resolve it locally and push to the pull request branch. | 处理结果应推回该拉取请求的分支。 | [Merge conflicts](../data/raw/github-docs/about-merge-conflicts.md) |

As a boundary case, inspect `SYN-0099`. A lab checklist needs an internal
owner, so this ticket stays open with no resolution or document link. To see
any complete stored record, run `python scripts/check_tickets.py --ticket SYN-0099`
with the project interpreter.
