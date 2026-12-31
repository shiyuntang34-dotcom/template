# `./dev` 和 `kit.json`

`./dev help` 列出全部命令。这里只讲怎么把它配到你的项目上。`kit.json` 受保护：改它要人同意，在改动记录的 `approval` 里写明。

## 每个项目都要填的

| 字段 | 填什么 |
| --- | --- |
| `install` | 装依赖的一条命令，要用锁文件：`npm ci`、`uv sync --frozen`、`go mod download`。`./dev setup` 和 CI 都跑它。没有依赖就留空 |
| `commands` | 必须通过的检查。每项有 `name`、`run`，可选 `timeout`（秒，默认 1200）。第一条放最重要的用户路径。例：`[{"name": "test", "run": "npm test", "timeout": 600}]` |

有了代码而 `commands` 还空着，或者 `project` 还叫 `template`，推送会被拦下。

## 一般不用动的

| 字段 | 含义 | 什么时候改 |
| --- | --- | --- |
| `base`、`main_branches` | 改动从哪算起、哪些分支不能直接推 | 主分支不叫 `main` |
| `code_globs`、`not_code_globs` | 默认所有文件都算代码，再减去文档、锁文件 | 有大量生成代码或数据文件，加进 `not_code_globs` |
| `test_globs` | 哪些是测试。红证明撤修复时会留着它们 | 测试放在别的地方。漏了的话，好的红证明会报“仍然是绿的” |
| `evidence_ignores` | 改了不影响检查结果的目录 | 几乎不用 |
| `protected` | 改了需要人同意的文件 | 加上你自己的，比如数据库迁移、部署配置 |
| `secret_ignores` | 确认是假密钥的测试文件 | 密钥守卫误报时，由人加 |
| `budgets` | 每会话必读、单份系统文档、单次上下文的字节上限 | 先移走内容，不要先调上限，见 L-0006 |
| `redproof.dep_dirs` | 做红证明时要一起复制的依赖目录 | 依赖装在别的目录名下 |
| `redproof.invalid_red` | 输出里出现这些就是编译或装载错误，不算红 | 换了测试工具；或你的产品正常输出里就有这些字 |

## 三档标准

| 在哪 | 缺了自己能补的（记录、测试、红证明、验收命令） | 缺了要等别人的（独立评审、`human_note`、`approval`、产品边界） |
| --- | --- | --- |
| `./dev check` | 提醒 | 提醒 |
| 推分支 | 拦下 | 提醒 |
| CI、推主分支、`./dev check --gate` | 拦下 | 拦下 |

测试没过、守卫读不出输入，在哪一档都是失败。为什么这样分，见 [decisions/0002](decisions/0002-push-does-not-wait-for-people.md)。

## 已经有别的 git 钩子

husky、pre-commit、Git LFS 都有自己的钩子。`./dev setup` 看到它们就不动，只提醒你：换掉钩子路径，它们会悄悄停掉。在它们的 `pre-push` 里加上这几行就算接上了（要推的引用从标准输入来，先存一份再分给两边）：

```
refs=$(cat)
printf '%s\n' "$refs" | "$(git rev-parse --show-toplevel)/dev" pre-push || exit 1
printf '%s\n' "$refs" | 原来的命令 "$@"
```

确定不要原来的钩子了，由人运行 `git config core.hooksPath .githooks`。

## 改动从哪算起

默认是和 `base` 的分叉点。分支叠在另一个还没合并的分支上时，用 `KIT_BASE=<下面那个分支> ./dev check` 只看自己这一段。`base` 和 `main_branches` 一个都找不到时，只看得到最后一个提交，`./dev status` 和 `./dev check` 会明说。

不是这次造成的断链和工作流问题只提醒，不拦；`pull_request_target` 泄露密钥的写法多旧都拦。

## 结果为什么会“不作数”

- “检查期间文件变了”：测试往仓库里写了没忽略的文件。加进 `.gitignore`，或让测试写临时目录。
- 同一棵树不会重复跑。要强制重跑用 `./dev check --force`。
- 完整日志在 `.evidence/logs/`。
