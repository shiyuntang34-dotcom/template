@AGENTS.md

## 只对 Claude Code 生效

- 技能在 `.claude/skills/`，它们是 `.agents/skills/` 的软链接。只改 `.agents/` 那份。
- 中高风险改动用 `reviewer` 子代理做初评；要换模型评审时用 `./dev review` 打印的命令。
- 会话开始时钩子会自动启用推送门禁并打印 `./dev status`。
- 钩子会拦下推主分支、跳过门禁和发布命令，改受保护文件会先问人。被拦下时说明原因，不要换个写法绕过。
