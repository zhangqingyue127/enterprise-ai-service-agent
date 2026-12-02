# Interactive Docs answer review · 问答审核

Both answers below came from DeepSeek using hybrid retrieval on 2 December
2026. The short English excerpts are copied from the displayed answers.
The Chinese summaries were written afterward. Open either receipt for the full
English answer, raw provider output, costs in tokens and source intervals.

## R09 · First SSH connection

**Question.** During first-time SSH setup, which line of verbose output confirms
the default destination and port, and what must I compare before accepting the host prompt?

**Live excerpts.** The first answer includes `debug1: Connecting to github.com port 22.`.
The second cites “Verify that the fingerprint in the message you see matches”
and points to GitHub's public key fingerprint, followed by the instruction to
type `yes` if they match.

**中文核对。** 第一问的输出行给出示例的目标主机 `github.com` 和端口 `22`。
第二问要求把提示中显示的指纹与 GitHub 公布的主机公钥指纹比较，匹配后才接受。
两项都有直接引文。第一问也显示了好几行无关的配置日志，读者需要自己找出关键行。

[Full R09 live response](../runs/article_followup/20261202T070402Z/R09-live.json)

## Additional question · Adding an SSH signing key with GitHub CLI

**Question.** Using GitHub CLI, which command adds a signing key and how can I give that key a title?

**Live excerpts.** The model selected `gh ssh-key add ~/.ssh/id_ed25519.pub --type signing`
and “To include a title for the new key, use the `-t` or `--title` flag.”

**中文核对。** 第一问给出添加签名公钥的命令。第二问给出标题参数 `-t` 或
`--title`。两项都有直接引文。回答分别展示了签名和标题的例子，
读者需要把两个参数放进同一条命令才能一次完成操作。

[Full CLI-key live response](../runs/article_followup/20261202T070402Z/CLI-key-live.json)

## Scope

The two public questions used exactly two requests, 5,677 input tokens and
505 output tokens. All five displayed citations matched the stored articles
at their reported character offsets. Neither question required a web lookup.
The billed amount was unavailable. R09 was a known regression. The additional
question was selected independently of the implementation and checked against
the same corpus. Two examples cannot estimate general answer accuracy.
