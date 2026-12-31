# 工具和额度

机制放在 git 和 `./dev` 里，任何能跑命令的 Agent 都能用。工具专属的部分只负责提前提醒，坏了或换掉都不影响门禁。

下面各工具的行为在 2026-12-30 对照官方文档核对过。Claude Code 的钩子有自测，会话开始、命令拦截、没验证就收工、改受保护文件时的询问也都在真实的网页会话里触发过；拦 GitHub 的 MCP 工具合并或写主分支的那条只测过脚本。Codex 和 Antigravity 的命令没有在你的账号上试过，第一次用时先拿一个只读任务验证。

## 对照表

| 机制 | 工具无关的那一层 | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- | --- |
| 入口说明 | `AGENTS.md` | `CLAUDE.md` 用 `@AGENTS.md` 引入 | 直接读 `AGENTS.md` | 直接读 `AGENTS.md` |
| 技能 | `.agents/skills/` | `.claude/skills/` 软链接过去 | 读 `.agents/skills/` | 读 `.agents/skills/` |
| 按路径给上下文 | `./dev context` | 同左；也可以用 `.claude/rules/` 的 `paths` | 同左 | 同左 |
| 推送门禁 | `.githooks/pre-push` + CI | 会话开始时自动启用；另有钩子提前拦 | 靠门禁 | 靠门禁；支持 `.agents/hooks.json`，本模版没有提供 |
| 没验证就收工 | CI 会红 | Stop 钩子提醒一次 | 无对应，靠 `AGENTS.md` | 同左 |
| 独立评审 | `./dev review` 生成评审包 | `reviewer` 子代理，只给读权限 | `codex exec --sandbox read-only` | `agy -p`，未授权的工具会被拒绝 |
| 隔离 | `git worktree` | 子代理可以设 `isolation: worktree` | 自己建 worktree | 自己建 worktree |
| 循环 | 系统定时任务 | `/loop`，只在会话开着时有效 | 定时任务调 `codex exec` | 定时任务调 `agy -p` |
| 证据、账本、契约 | `kit/` | 同左 | 同左 | 同左 |

如果某天只剩一种工具，丢掉的只是提醒，不是保护。

## 额度怎么分

按任务的性质分，不按工具的喜好分。下面以“Codex 和 Antigravity 额度大，Claude Code 额度小”为例，情况不同就换掉右边两列。

| 工作 | 用谁 | 为什么 |
| --- | --- | --- |
| 你坐在屏幕前一起想的部分：定边界、定验收、难的设计 | Claude Code | 量小，值得用在最需要来回讨论的地方 |
| 按写好的验收去实现，跑很久的 | Codex | 量大，验收已经定好 |
| 读很多仓库、找所有调用方、写影响报告 | Antigravity | 大上下文，只读，出错容易发现 |
| 独立评审 | 没写这份代码的那一家 | 换一个模型，盲点不同 |
| 循环 | Codex 或 Antigravity | 小额度撑不住一直开着的循环 |

两条约束：

- 评审必须和实现分属不同会话，中高风险尽量分属不同厂商。
- 额度用完时，降低同时进行的改动数，不要跳过评审。

不需要升级任何套餐。所有命令用你各自已登录的命令行，仓库里不放任何凭证。

## 三个最常用的交接

```
# 让 Codex 按写好的验收实现
codex exec --sandbox workspace-write "按 .agents/skills/change/SKILL.md 完成 changes/<文件>.md，停在 ./dev check 通过，不要推送"

# 换一家评审（./dev review 会打印带正确文件名的完整命令）
./dev review

# 让 Antigravity 做只读的影响分析
agy -p "只读。按 docs/scaling.md 的“影响报告”回答 changes/<文件>.md 的五个问题"
```

交接的内容都在文件里，不靠复制聊天记录。换工具时，下一个会话读改动记录就能接着做。
