# 契约登记

`registry.json` 登记所有别人依赖的东西：HTTP 接口、事件、数据库表、配置格式、CLI 输出。它回答一个问题：改了这个，谁会坏，怎么验证没坏。

```json
{
  "contracts": [
    {
      "id": "run-callback",
      "path": "contracts/run-callback.schema.json",
      "paths": ["services/runner/callback/**"],
      "version": "2.1.0",
      "producer": "runner",
      "consumers": ["scheduler", "repo:eval-dashboard"],
      "compat": "只加可选字段；删除字段要先标记弃用一个版本",
      "acceptance": "pytest tests/contracts/test_run_callback.py"
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `path` | 契约本身，机器可读：OpenAPI、JSON Schema、proto，或一组真实样本 |
| `paths` | 可选。实现它的代码。改到这些文件也会触发验收 |
| `version` | 内容变了必须升。含义变了而字段没变，也算变 |
| `consumers` | 其他仓库写 `repo:<名字>`。不知道有谁，写 `unknown`，不要留空 |
| `acceptance` | 一条命令。消费者视角：用消费者真实的读法去读生产者真实的输出 |

门禁会检查：内容变了版本没变；阶段 2 起，还有变了没有改动记录声明、被删除但没声明。契约文件或 `paths` 被改动时，`acceptance` 会自动加入这次必须跑的检查。

门禁看不出来的：语义变化。比如 `status: done` 从“已写库”变成“已入队”，结构完全没变。这类变化由评审技能专门问，并在改动记录里写清楚。

多个仓库怎么共用登记表，见 [docs/scaling.md](../docs/scaling.md)。
