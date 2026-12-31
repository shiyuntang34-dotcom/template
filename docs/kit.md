# `./dev` 和 `kit.json`

`./dev help` 列出全部命令。这里只讲怎么把它配到你的项目上。`kit.json` 受保护：改它要人同意。阶段 2 起，在改动记录的 `approval` 里写明；更低的阶段，人合并那个 PR 就是同意。

## 每个项目都要填的

| 字段 | 填什么 |
| --- | --- |
| `stage` | 项目走到哪一级，0 到 4，决定拦什么。`./dev init` 填 1，每一级的含义和升级条件在 [scaling.md](scaling.md) |
| `install` | 装依赖的一条命令，要用锁文件：`npm ci`、`uv sync --frozen`、`go mod download`。`./dev setup` 和 CI 都跑它。没有依赖就留空 |
| `commands` | 必须通过的检查。每项有 `name`、`run`，可选 `timeout`（秒，默认 1200）。第一条放最重要的用户路径。例：`[{"name": "test", "run": "npm test", "timeout": 600}]` |

有了代码而 `commands` 还空着，或者 `project` 还叫 `template`，推送会被拦下（`stage` 是 0 时只提醒）。

## 一般不用动的

| 字段 | 含义 | 什么时候改 |
| --- | --- | --- |
| `base`、`main_branches` | 改动从哪算起、哪些分支不能直接推。`base` 写远端的，例如 `origin/trunk`：密钥检查靠它知道哪些已经公开 | 主分支不叫 `main` |
| `code_globs`、`not_code_globs` | 默认所有文件都算代码，再减去文档、锁文件 | 有大量生成代码或数据文件，加进 `not_code_globs` |
| `test_globs` | 哪些是测试。红证明撤修复时会留着它们 | 测试放在别的地方。漏了的话，好的红证明会报“仍然是绿的” |
| `evidence_ignores` | 改了不影响检查结果的目录 | 几乎不用 |
| `protected` | 改了需要人同意的文件 | 加上你自己的，比如数据库迁移、部署配置 |
| `secret_ignores` | 确认是假密钥的测试文件 | 密钥守卫误报时，由人加 |
| `budgets` | 每会话必读、单份系统文档、单次上下文的字节上限 | 先移走内容，不要先调上限，见 L-0006 |
| `redproof.dep_dirs` | 做红证明时要一起复制的依赖目录 | 依赖装在别的目录名下 |
| `redproof.invalid_red` | 输出里出现这些就是编译或装载错误，不算红 | 换了测试工具；或你的产品正常输出里就有这些字 |

## 三档标准

`stage` 决定有哪些规则，下面这三档决定缺了东西时拦不拦。

| 在哪 | 缺了自己能补的（记录、测试、红证明、验收命令） | 缺了要等别人的（独立评审、`human_note`、`approval`、产品边界） |
| --- | --- | --- |
| `./dev check` | 提醒 | 提醒 |
| 推分支 | 拦下 | 提醒 |
| PR 的 CI、推主分支、`./dev check --gate` | 拦下 | 拦下 |
| 合并后主分支的 CI（`--merged`） | 拦下 | 拦下；只有评审键对不上改成提醒，那时已经没法重审 |

测试没过、守卫读不出输入，在哪一档都是失败。为什么这样分，见 [decisions/0002](decisions/0002-push-does-not-wait-for-people.md)。

## 已经有别的 git 钩子

`./dev setup` 看到别的钩子就不动，只提醒你：换掉钩子路径，它们会悄悄停掉。按它们放在哪，有两种接法。

**husky 这类，钩子在版本库里（`.husky/`）**：在它的 `pre-push` 里加上这几行。要推的引用从标准输入来，先存一份再分给两边。

```
refs=$(cat)
printf '%s\n' "$refs" | "$(git rev-parse --show-toplevel)/dev" pre-push || exit 1
printf '%s\n' "$refs" | 原来的命令 "$@"
```

**pre-commit、Git LFS 这类，钩子在 `.git/hooks/` 里**：那里不进版本库，换个克隆就没了，会话也会在新克隆里直接启用 `.githooks`。所以反过来，把它们的调用写进 `.githooks/`：

- pre-commit：新建可执行的 `.githooks/pre-commit`，内容是 `#!/bin/sh` 和 `exec pre-commit run`。
- Git LFS：`git lfs update --manual` 会打印每个钩子该加的行。它的 `pre-push` 也要读标准输入，按上面的写法分一份给它。

写好后由人运行一次 `git config core.hooksPath .githooks`。

## 改动从哪算起

默认是和 `base` 的分叉点。工作区干净、提交又都已经在远端主分支上，就是没有改动。分支叠在另一个还没合并的分支上时，用 `KIT_BASE=<下面那个分支> ./dev check` 只看自己这一段。远端还没有主分支时（仓库还没推过），密钥按全部文件和全部历史查，其余只看得到本地主分支之后的改动。这时 `./dev check` 会慢一些，`./dev status` 不查密钥，两个都会明说。接 GitHub Actions 以外的 CI 时，主分支上要传 `KIT_BASE=<推送前的提交>`，否则算作没有改动。

以前就有的断链和工作流问题，在你没改到那个文件时只提醒，改到了就要一起修；`pull_request_target` 泄露密钥的写法多旧都拦。

## 结果为什么会“不作数”

- “检查期间文件变了”：测试往仓库里写了没忽略的文件。加进 `.gitignore`，或让测试写临时目录。
- 同一棵树不会重复跑。要强制重跑用 `./dev check --force`。
- 完整日志在 `.evidence/logs/`。
