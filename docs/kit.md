# `./dev` 和 `kit.json`

`./dev help` 列出全部命令。这里只讲怎么把它配到你的项目上。`kit.json` 受保护：改它要人同意，在改动记录的 `approval` 里写明。

## 每个项目都要填的

| 字段 | 填什么 |
| --- | --- |
| `install` | 装依赖的一条命令，要用锁文件：`npm ci`、`uv sync --frozen`、`go mod download`。`./dev setup` 和 CI 都跑它。没有依赖就留空 |
| `commands` | 必须通过的检查。每项有 `name`、`run`，可选 `timeout`（秒，默认 1200）。第一条放最重要的用户路径。例：`[{"name": "test", "run": "npm test", "timeout": 600}]` |

有了代码而 `commands` 还空着，推送会被拦下。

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

| 在哪 | 缺了 Agent 能补的（记录、测试、红证明、评审） | 缺了只有人能补的（`human_note`、`approval`、产品边界） |
| --- | --- | --- |
| `./dev check` | 提醒 | 提醒 |
| 推分支 | 拦下 | 提醒 |
| CI、推主分支、`./dev check --gate` | 拦下 | 拦下 |

测试没过、守卫读不出输入，在哪一档都是失败。为什么这样分，见 [decisions/0002](decisions/0002-push-does-not-wait-for-people.md)。

## 结果为什么会“不作数”

- “检查期间文件变了”：测试往仓库里写了没忽略的文件。加进 `.gitignore`，或让测试写临时目录。
- 同一棵树不会重复跑。要强制重跑用 `./dev check --force`。
- 完整日志在 `.evidence/logs/`。
