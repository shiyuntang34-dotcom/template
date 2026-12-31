"""./dev 的子命令。"""
import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

from . import evidence, guards, util
from . import redproof as rp

HELP = """./dev <命令>

第一次
  init --name X       把模版变成你的项目。--stage 从哪一级开始，默认 1；--keep-research 留下研究资料和实验
  setup               启用推送门禁，装依赖（kit.json 的 install）。每个克隆跑一次

每次改动
  status              现在走到哪了，还差什么
  context [路径...]   改这些文件或目录前该读什么。不给路径就看当前改动的文件
  check               跑全部检查。--gate 按合并的标准查；--force 不用上次的结果
  redproof -- <命令>  撤掉修复再跑这条测试，必须变红。--break P 改用一个破坏补丁

阶段 2 起（kit.json 的 stage，见 docs/scaling.md）
  change new <短名>   新建改动记录
  review              生成独立评审包
  lesson new|seen|recurred|due   记教训、记重复、列出该升级成检查的
  metrics             返工、漏到用户的问题、人写理解的比例

门禁自己用
  selftest            门禁的自测，每个守卫都会被弄坏一次
  check --merged      合并后的主分支用
"""


BLIND = ("找不到 %s，只看得到本地主分支之后（或最后一个提交）的改动。仓库还没推过就正常；"
         "推过就先 git fetch，主分支不叫这个名字就改 kit.json 的 base（写远端的，例如 origin/trunk）和 main_branches")


def say(s=""):
    print(s, flush=True)


def fix_commands(cfg, ctx):
    """修复类改动：门禁自己重跑一遍红证明，不采信文字。"""
    out = []
    for p, m in ctx["records"].items():
        if m.get("type") == "fix" and not util.blank(m.get("red_cmd")):
            out.append((m.get("id", p), m["red_cmd"], m.get("red_patch") or None))
    return out


def wanted(root, cfg, ctx):
    """这份代码该跑哪些 -> (命令, 红证明, 两者合起来的名字和命令)"""
    cmds, reds = util.commands(cfg, ctx["changed"]), fix_commands(cfg, ctx)
    cmds = cmds + [{"name": "contract " + c["id"], "run": c["acceptance"]} for c in guards.touched_contracts(root, ctx)]
    return cmds, reds, cmds + [{"name": "redproof " + i, "run": c} for i, c, _ in reds]


def do_check(root, cfg, gate, force):
    ctx = guards.context(root, cfg, gate)
    if ctx["blind"]:
        say("! " + BLIND % cfg["base"] + "。密钥照样查全部文件和历史")
    bad, got = 0, guards.run_all(root, cfg, ctx)
    quiet = [name for name, found in got.items() if found == ([], [])]
    say("✓ 守卫：%d 项没有问题" % len(quiet))
    for name, (fails, warns) in got.items():
        if name in quiet:
            continue  # 只列有话要说的，全过时一行就够
        say("%s %s" % ("✗" if fails else "!", name))
        for x in fails:
            say("    ✗ " + x)
        for x in warns:
            say("    ! " + x)
        bad += len(fails)
    if bad:
        say("\n守卫失败 %d 项，项目命令没有跑" % bad)
        return 1
    cmds, reds, want = wanted(root, cfg, ctx)
    owed = guards.owed(got)
    done = "✓ 测试通过，合并前还差 %d 项，见上面的“补齐”" % len(owed) if owed else "✓ 全部通过"
    if not cfg["commands"] and got["project"] == ([], []):
        say("! kit.json 的 commands 是空的：现在的“通过”只代表守卫通过，不代表产品能用")
    if not want:
        return 0
    old = evidence.load(root, ctx["key"])
    if not force and evidence.covers(old, want):
        say("%s（%s 跑的，代码没变，不重复跑）" % (done, old["finished"]))
        return 0
    results, before = [], ctx["snapshot"]
    for c in cmds:
        say("… %s：%s" % (c["name"], c["run"]))
        r = evidence.run(root, c["name"], c["run"], c.get("timeout"))
        say("%s %s（%ss，日志 %s）" % ("✗" if r["exit"] else "✓", c["name"], r["seconds"], r["log"]))
        if r["exit"]:
            say("    " + "\n    ".join(r["tail"]))
        results.append(r)
    for i, c, patch in reds:
        ok, why, r = rp.redproof(root, cfg, c, ctx["base"], os.path.join(root, patch) if patch else None)
        say("%s redproof %s：%s" % ("✓" if ok else "✗", i, why))
        results.append({"name": "redproof " + i, "cmd": c, "exit": 0 if ok else 1, "seconds": r["seconds"], "log": "", "tail": [why]})
    after = evidence.snapshot(root, cfg)
    if evidence.digest(after) != ctx["key"]:
        moved = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
        say("✗ 检查期间文件变了，这次结果不作数：%s。是测试生成的就加进 .gitignore，是代码生成的就先生成、提交再检查" % ", ".join(moved[:5]))
        return 1
    e = evidence.save(root, ctx["key"], results)
    say("%s（证据 %s）" % (done if e["ok"] else "✗ 没通过，完整日志在 .evidence/logs/", ctx["key"][:12]))
    return 0 if e["ok"] else 1


def do_prepush(root, cfg, lines):
    """一次推送可以带好几个引用：先每个都看过，再按最严的一档跑一次检查。"""
    zero, gate = "0" * 40, None
    for line in lines:
        part = line.split()
        if len(part) != 4:
            continue
        ref, sha, remote = part[0], part[1], part[2]
        main = remote in ["refs/heads/" + b for b in cfg["main_branches"]]
        if main and os.environ.get("KIT_ALLOW_MAIN") != "1":
            say("✗ 不直接推 %s：走 PR。只有人在仓库初始化时可以用 KIT_ALLOW_MAIN=1" % remote)
            return 1
        if sha == zero:
            continue
        commit = util.git(root, "rev-parse", sha + "^{commit}").strip()
        if remote.startswith("refs/tags/") and util.git(root, "branch", "-r", "--contains", commit).strip():
            continue  # 标签指向的提交已经在远端验过；发布流水线会再核对它的 gate
        if commit != util.git(root, "rev-parse", "HEAD").strip() or util.git(root, "status", "--porcelain").strip():
            say("✗ 要推的 %s 不是当前干净的工作区：在别的树上跑的结果不能证明它。先切过去、提交或收起改动" % ref)
            return 1
        gate = "merge" if main or gate == "merge" else "push"
    return do_check(root, cfg, gate, False) if gate else 0


def expand(root, names, args):
    """把人和 Agent 会写的各种路径（./x、绝对路径、目录、还不存在的文件）变成仓库里的路径。"""
    out = []
    for a in args:
        full = os.path.abspath(a)
        if not os.path.lexists(full) and os.path.lexists(os.path.join(root, a)):
            full = os.path.join(root, a)
        rel = os.path.relpath(os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full)), os.path.realpath(root))
        if rel == ".." or rel.startswith(".." + os.sep):
            raise util.KitError("%s 不在这个仓库里" % a)
        if rel == ".":
            out += names
            continue
        rel = rel.replace(os.sep, "/")
        out += [rel] + ([rel + "/"] + [p for p in names if p.startswith(rel + "/")] if not os.path.isfile(full) else [])
    return out


def do_context(root, cfg, paths):
    ctx = guards.context(root, cfg)
    shown = paths = paths or [p for p in ctx["changed"] if not util.match(p, cfg["evidence_ignores"])]
    paths = expand(root, ctx["files"], paths)
    if not paths:
        say("没有改动，也没给路径：./dev context src/foo.py")
        return 0
    hit = lambda globs: any(util.match(p, util.aslist(globs)) for p in paths)
    must, rules, gone = [], [], 0
    for p, m, _ in util.docs_with_front(root, "docs/system"):
        if hit(m.get("paths")):
            must.append((p, len(util.read(root, p).encode())))
    for p, m, _ in util.docs_with_front(root, "docs/decisions"):
        if m.get("status") == "active" and hit(m.get("applies_to")):
            must.append((p, len(util.read(root, p).encode())))
    for c in guards.registry(root):
        full = os.path.join(root, c.get("path") or "")
        if c.get("path") and os.path.exists(full) and hit(util.aslist(c.get("paths")) + [c["path"]]):  # 缺字段、文件不在，由 contracts 守卫说
            must.append((c["path"], os.path.getsize(full)))
            rules.append("契约 %s v%s：生产者 %s；消费者 %s；验收 %s" % (
                c.get("id"), c.get("version"), c.get("producer"), ", ".join(c.get("consumers") or ["没写"]), c.get("acceptance")))
    for p, m, _ in util.docs_with_front(root, "lessons"):
        if m["status"] == "retired" or not hit(m.get("applies_to")):
            continue
        if m["status"] == "guarded" and not guards.lesson_state(m, cfg, ctx["today"])[0]:
            gone += 1  # 机器已经守住，不占上下文
        else:
            rules.append("%s %s（%s）" % (m["id"], m["rule"], p))
    say("改动涉及：" + ", ".join(shown[:8]) + (" …" if len(shown) > 8 else ""))
    say("\n先读：")
    for p, n in must or [("（没有登记的系统文档；如果这里有不变量，先补 docs/system/）", 0)]:
        say("- %s%s" % (p, "  %d 字节" % n if n else ""))
    say("\n规则：")
    for r in rules or ["（无）"]:
        say("- " + r)
    if gone:
        say("- 另有 %d 条已由守卫强制，不必记" % gone)
    total = sum(n for _, n in must)
    if total > cfg["budgets"]["context_bytes"]:
        say("\n! 合计 %d 字节，超过 %d：这次改动跨度太大，或文档该拆了" % (total, cfg["budgets"]["context_bytes"]))
    return 0


def do_change(root, cfg, slug):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,48}", slug):
        raise util.KitError("短名只用小写字母、数字和连字符")
    i = "%s-%s" % (datetime.date.today().isoformat(), slug)
    path = os.path.join("changes", i + ".md")
    if os.path.exists(os.path.join(root, path)):
        raise util.KitError(path + " 已存在")
    with open(os.path.join(root, path), "w", encoding="utf-8") as f:
        f.write(util.read(root, "changes/_template.md").replace("{{id}}", i))
    say(path)
    return 0


def do_lesson(root, cfg, a):
    all_ = {m["id"]: (p, m) for p, m, _ in util.docs_with_front(root, "lessons")}
    today = datetime.date.today().isoformat()
    if a.action == "due":
        n = 0
        for i, (p, m) in all_.items():
            due, late, why = guards.lesson_state(m, cfg, datetime.date.today())
            if due:
                n += 1
                say("%s %s%s — %s" % (i, "[逾期] " if late else "", m["rule"], why))
        say("共 %d 条该升级" % n)
        return 0
    if a.action == "new":
        if not a.arg:
            raise util.KitError("./dev lesson new <短名>")
        i = "L-%04d" % (max([int(x[2:]) for x in all_] or [0]) + 1)
        path = "lessons/%s-%s.md" % (i, a.arg)
        with open(os.path.join(root, path), "w", encoding="utf-8") as f:
            f.write(util.read(root, "lessons/_template.md").replace("{{id}}", i).replace("{{date}}", today))
        say(path)
        return 0
    if a.arg not in all_ or not a.evidence:
        raise util.KitError("./dev lesson %s L-0001 --evidence <提交/PR/日志>" % a.action)
    path, m = all_[a.arg]
    text = util.read(root, path)
    end = text.index("\n---", 4)
    head, body = text[:end], text[end:]
    days = util.aslist(m.get(a.action)) + ([] if today in util.aslist(m.get(a.action)) else [today])
    line = "%s: [%s]" % (a.action, ", ".join(days))
    head = re.sub(r"(?m)^%s:.*$" % a.action, line, head) if re.search(r"(?m)^%s:" % a.action, head) else head + "\n" + line
    with open(os.path.join(root, path), "w", encoding="utf-8") as f:
        f.write(head + body.rstrip("\n") + "\n- %s：%s\n" % (today, a.evidence))
    say("%s %s：%d 个不同日期" % (a.arg, a.action, len(days)))
    return 0


def do_review(root, cfg):
    ctx = guards.context(root, cfg)
    if not ctx["base"]:
        raise util.KitError("没有 base，没什么可评审")
    if not ctx["changed"]:
        raise util.KitError("没有改动，没什么可评审。要看刚合并的那个提交，用 KIT_BASE=HEAD^1 ./dev review")
    e = evidence.load(root, ctx["key"])
    k = ctx["change_key"][:12]
    out = [util.front(util.read(root, ".agents/skills/review/SKILL.md"))[1], "\n# 评审对象\n", "reviewed_key: %s" % k,
           "base: %s" % ctx["base"], "本机证据: %s" % (json.dumps([{x: r[x] for x in ("name", "cmd", "exit")} for r in e["results"]], ensure_ascii=False) if e else "无")]
    for p in ctx["records"]:
        out += ["\n## " + p, util.read(root, p)]
    ignore = [":(exclude,glob)" + g for g in cfg["evidence_ignores"]]
    diff = util.git(root, "diff", "--no-renames", ctx["base"], "--", ".", *ignore)
    tracked = set(util.git(root, "ls-files", "-z").split("\0"))
    extra = [p for p in ctx["changed"] if p not in tracked and not util.match(p, cfg["evidence_ignores"]) and os.path.isfile(os.path.join(root, p))]
    out += ["\n## diff\n", diff]
    for p in extra:
        with open(os.path.join(root, p), encoding="utf-8", errors="replace") as f:
            text = f.read()
        out.append("\n### 新文件 %s\n%s" % (p, "（二进制，%d 字节）" % os.path.getsize(os.path.join(root, p)) if "\0" in text else text))
    path = ".evidence/review-%s.md" % k
    os.makedirs(os.path.join(root, ".evidence"), exist_ok=True)
    with open(os.path.join(root, path), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    say("评审包：%s（%d 字节）。用没参与实现的会话，最好换一个模型：\n" % (path, os.path.getsize(os.path.join(root, path))))
    say("  Codex        codex exec --sandbox read-only -o .evidence/verdict-%s.md - < %s" % (k, path))
    say("  Antigravity  agy -p \"读 %s，按其中的要求只读评审并给出结论\"" % path)
    say("  Claude Code  让 reviewer 子代理评审 %s" % path)
    say("\n结论写回改动记录：reviewer、verdict、reviewed_key: %s。之后再改代码，评审自动失效。" % k)
    return 0


def do_status(root, cfg):
    ctx = guards.context(root, cfg)
    got = guards.run_all(root, cfg, ctx, ["secrets"] if ctx["blind"] else [])  # 那时要翻全部历史，会让会话开场超时
    owed, broken = guards.owed(got), any(fails for fails, _ in got.values())
    e, want = evidence.load(root, ctx["key"]), [] if broken else wanted(root, cfg, ctx)[2]  # 登记表坏了，算不出该跑什么
    fresh, stage = cfg["project"] == "template", ctx["stage"]
    if fresh:
        say("这还是模版原样，先做下面三件里的一件：")
        say("  开新项目        按 .agents/skills/kickoff/SKILL.md 做（kickoff 技能）")
        say("  接入已有的项目  按 docs/scaling.md 的“已有的系统怎么接入模版”做")
        say("  改模版本身      照常按 AGENTS.md 做，它自己在阶段 %d" % stage)
    else:
        name, then = util.STAGES[stage]
        say("阶段：%d %s%s" % (stage, name, "。%s，就该升到 %d，见 docs/scaling.md" % (then, stage + 1) if then else ""))
        if stage > cfg["stage"]:
            say("  kit.json 里写的是 %d，比主分支低：合并之后才算数，这次改动仍按 %d 查" % (cfg["stage"], stage))
    say("分支：%s，比主分支改了 %d 个文件" % ((util.git(root, "branch", "--show-current") or "").strip() or "（不在分支上）", len(ctx["changed"])))
    if broken:
        say("检查：守卫没过，项目的测试不会跑，先修下面列的")
    elif e and not e["ok"]:
        say("检查：没通过，%s，日志在 .evidence/logs/" % e["finished"])
    elif evidence.covers(e, want):
        say("检查：通过，" + e["finished"])
    else:
        say("检查：" + ("现在这份代码还没跑过，跑 ./dev check" if want else "还没有可跑的测试，先填 kit.json 的 commands"))
    for p, m in ctx["records"].items():
        say("改动：%s（%s 风险，%s）" % (m.get("title") or "未命名", m.get("risk"), p))
    if owed:
        say("合并前还差：\n" + "\n".join("  - " + x for x in owed))
    for i, m in [(m["id"], m) for _, m, _ in util.docs_with_front(root, "lessons")]:
        due, late, why = guards.lesson_state(m, cfg, datetime.date.today())
        if due:
            say("! 教训 %s 该升级成检查了：%s" % (i, why))
    for p, m, _ in util.docs_with_front(root, "changes"):
        if cfg["stage"] >= 2 and not fresh and p not in ctx["records"] and m.get("risk") in ("medium", "high") and util.blank(m.get("human_note")):
            say("! %s 已经合并但没人写 human_note：没人用自己的话说清楚它改了什么" % p)
    if gate_hint(root):
        say("! " + gate_hint(root))
    if ctx["blind"]:
        say("! " + BLIND % cfg["base"] + "。这时要翻全部历史找密钥，status 不查，跑 ./dev check 才查")
    if cfg.get("install") and installed(root) != cfg["install"]:
        say("! 这个克隆还没装依赖（%s）：./dev setup" % cfg["install"])
    return 0


def do_session(root, cfg):
    """会话开始时由钩子调用。没人占着钩子路径就直接启用门禁：靠人记得跑 setup，等于门禁不在必经之路上。"""
    enable_hooks(root)
    return do_status(root, cfg)


def do_metrics(root, cfg):
    today = datetime.date.today()
    recs = [m for _, m, _ in util.docs_with_front(root, "changes")]
    les = [m for _, m, _ in util.docs_with_front(root, "lessons") if m.get("origin") != "magpie"]
    pct = lambda n, d: "%d/%d" % (n, d) + (" (%.0f%%)" % (100 * n / d) if d else "")
    filled = lambda k: sum(not util.nothing(m.get(k)) for m in recs)
    risky = [m for m in recs if m.get("risk") in ("medium", "high")]
    say("每会话必读            %d / %d 字节" % (sum(guards.loaded(root).values()), cfg["budgets"]["always_loaded_bytes"]))
    say("改动记录              %d" % len(recs))
    say("返工（reworks 非空）  %s" % pct(filled("reworks"), len(recs)))
    say("逃逸到用户（escaped） %s" % pct(filled("escaped"), len(recs)))
    say("有没跑的检查          %s" % pct(filled("not_run"), len(recs)))
    say("中高风险有人写理解    %s" % pct(sum(not util.blank(m.get("human_note")) for m in risky), len(risky)))
    say("本地教训              %d，其中有守卫 %d，守卫后再犯 %d，该升级 %d" % (
        len(les), sum(m["status"] == "guarded" for m in les), sum(bool(util.aslist(m.get("recurred"))) for m in les),
        sum(guards.lesson_state(m, cfg, today)[0] for m in les)))
    cost = [float(m["cost_minutes"]) for m in recs if re.fullmatch(r"\d+(\.\d+)?", str(m.get("cost_minutes", "")))]
    say("人工分钟/改动（中位） %s" % (sorted(cost)[len(cost) // 2] if cost else "未记录"))
    say("\n这些数只描述趋势，不证明因果。改了记录口径的那天，前后不可比。")
    return 0


README = """# %s

待填：一句话说明它替谁解决什么问题。

## 开始

```
./dev setup     # 启用推送门禁，装依赖
./dev check     # 跑全部检查
./dev status    # 现在走到哪了，还差什么
```

## 用 Agent 开发

打开 Claude Code，直接说要什么。它从 [AGENTS.md](AGENTS.md) 开始读，命令由它跑。

人要亲自做的：定边界（[product/CHARTER.md](product/CHARTER.md)），看 PR，%s合并，发布。

## 目录

| 在哪 | 是什么 |
| --- | --- |
| `product/` | 做什么、不做什么 |
| `docs/` | [流程和名词](docs/workflow.md)、[`kit.json` 怎么填](docs/kit.md)、为什么这么定 |
| `dev`、`kit/`、`kit.json` | 门禁。平时只改 `kit.json` |
| `lessons/` | 踩过的坑，改到相关文件时会自动提示 |
| `changes/`、`contracts/`、`loops/` | %s |
"""


LATER = ("现在不用管。项目长到[阶段 2、3](docs/scaling.md) 才用得上", "每次改动的记录、服务之间的契约、无人值守的循环（默认关闭），见 [docs/scaling.md](docs/scaling.md)")
TITLE = "# AI-Native 项目模版"  # 模版自己的 README 第一行，init 靠它认出“这还是模版”
SAMPLES = ["research/magpie/**", "experiments/README.md", "experiments/001-plain-vs-loop.md", "experiments/scorecard.csv"]


def do_init(root, cfg, name, stage, keep):
    if cfg["project"] != "template":
        raise util.KitError("已经初始化过了，项目名是 %s。再跑一次会覆盖 README，要改名就直接改 kit.json" % cfg["project"])
    if not name.strip() or name == "template":
        raise util.KitError("给它起个真名字：./dev init --name <名字>")
    if util.git(root, "rev-parse", "-q", "--verify", "HEAD", check=False) is None or util.git(root, "status", "--porcelain").strip():
        raise util.KitError("先提交：init 会改写和删除文件，工作区干净才找得回来")
    if not (util.read(root, "README.md") if os.path.isfile(os.path.join(root, "README.md")) else "").startswith(TITLE + "\n"):
        raise util.KitError("README.md 不是模版那份，这里像是已有的项目，init 会覆盖它，所以不跑。接入办法见 docs/scaling.md")
    today = datetime.date.today()
    text = util.read(root, "kit.json").replace('"project": "template"', '"project": %s' % json.dumps(name, ensure_ascii=False))
    new = {"kit.json": re.sub(r'"stage": \d+', '"stage": %d' % stage, text), "README.md": README % (name, "在改动记录里写同意（`approval`）和理解（`human_note`），" * (stage >= 2), LATER[stage >= 2])}
    gone = [p for p, _, _ in util.docs_with_front(root, "changes")]  # 模版自己的改动记录，留着会混进你的指标
    if not keep:
        gone += [p for p in util.files(root) if util.match(p, SAMPLES)]
        new["kit.json"] = new["kit.json"].replace(', "research/**", "experiments/**"', "")  # 目录没了，免检也要收回
    for p, m, _ in util.docs_with_front(root, "lessons"):
        if m["status"] == "judgement":  # 复核日从你开始用的那天算起，不然半年后的新项目一上来就过期
            late = (today + datetime.timedelta(days=90)).isoformat()
            new[p] = re.sub(r"(?m)^review_by:.*$", "review_by: " + late, util.read(root, p), count=1)
    i = today.isoformat() + "-init"
    if stage >= 2:
        rec = util.read(root, "changes/_template.md").replace("{{id}}", i)
        for k, v in (("title", "从模版初始化"), ("type", "kit"), ("not_run", "无")):
            rec = re.sub(r"(?m)^%s:.*$" % k, "%s: %s" % (k, v), rec)
        new["changes/%s.md" % i] = rec
    for p in gone:  # 全部读完、算好了才动文件，半路出错不留半成品
        os.remove(os.path.join(root, p))
        d = os.path.dirname(p)
        while d and d != "changes" and not os.listdir(os.path.join(root, d)):
            os.rmdir(os.path.join(root, d))
            d = os.path.dirname(d)
    for p, text in new.items():
        with open(os.path.join(root, p), "w", encoding="utf-8") as f:
            f.write(text)
    say("删掉：%s" % "、".join(sorted({"research/magpie/" if p.startswith("research/") else p for p in gone}) or ["（无）"]))
    say("改写：%s；lessons/ 里 %d 条的复核日改成从今天算起" % (
        "、".join(sorted(p for p in new if not p.startswith("lessons/"))), sum(p.startswith("lessons/") for p in new)))
    say("\n已改名为 %s，从阶段 %d（%s）开始。" % (name, stage, util.STAGES[stage][0]))
    if stage >= 2:
        say("初始化记在 changes/%s.md。它动了受保护文件，那份记录里的 approval 由你写一句，不写合并会被拦下" % i)
    say("接下来：")
    say("  1. 填 product/CHARTER.md 和 README.md 里的“待填”。人来定，Agent 可以起草")
    say("  2. 写最重要的那条用户路径，和一条能重复跑它的命令")
    say("  3. 把命令填进 kit.json 的 install 和 commands，跑 ./dev setup && ./dev check")
    enable_hooks(root)
    return 0


def hooks_dir(root):
    return os.path.join(root, util.git(root, "rev-parse", "--git-path", "hooks").strip())


def gate_hint(root):
    """推送门禁没接上时该怎么办；接上了就是空。从别的钩子里调用 ./dev pre-push 也算接上。"""
    d = hooks_dir(root)
    for p in (os.path.join(d, "pre-push"), os.path.join(os.path.dirname(d), "pre-push")):  # 后一个是 husky：钩子路径指向 .husky/_
        if os.path.isfile(p) and re.search(r'dev"? pre-push', util.read(root, p)):
            return ""
    mine = other_hooks(root)
    if not mine:
        return "这个克隆还没启用推送门禁：./dev setup"
    return "推送门禁没启用：%s 里已经有别的钩子，直接换掉，它们会悄悄停掉。接法见 docs/kit.md 的“已经有别的 git 钩子”" % mine


def other_hooks(root):
    """别人（husky、pre-commit、Git LFS……）已经装了钩子的地方；没有就是空。"""
    path = (util.git(root, "config", "core.hooksPath", check=False) or "").strip()
    if path:
        return "" if path == ".githooks" else path
    d = hooks_dir(root)
    return ".git/hooks" if os.path.isdir(d) and any(not n.endswith(".sample") for n in os.listdir(d)) else ""


def enable_hooks(root):
    """没人占着钩子路径才启用；占着就只说明，不替人换掉。"""
    if gate_hint(root) and not other_hooks(root):
        util.git(root, "config", "core.hooksPath", ".githooks")
        say("已启用推送门禁（.githooks/pre-push）")


def installed(root):
    try:
        return util.read(root, ".evidence/installed")
    except OSError:
        return None


def do_setup(root, cfg):
    enable_hooks(root)
    code = install(root, cfg["install"]) if cfg.get("install") else 0
    if gate_hint(root):  # 装完再看：husky 会在 npm ci 时把钩子路径换掉
        say("! " + gate_hint(root))
    return code


def install(root, cmd):
    say("… 装依赖：%s" % cmd)
    code = subprocess.run(cmd, shell=True, cwd=root).returncode
    if code:
        say("✗ 装依赖失败（exit %d）" % code)
        return 1
    os.makedirs(os.path.join(root, ".evidence"), exist_ok=True)
    with open(os.path.join(root, ".evidence", "installed"), "w", encoding="utf-8") as f:
        f.write(cmd)
    say("✓ 依赖已装")
    return 0


def do_selftest(root, only):
    """每个用例都有自己的临时项目，所以分几份同时跑。跑到的数量对不上也算失败。"""
    import unittest  # 只有这里用得到，放在顶上会拖慢每一次 ./dev
    names = []

    def walk(suite):
        for t in suite:
            walk(t) if isinstance(t, unittest.TestSuite) else names.append(t.id())
    # 文件名故意不叫 test_*：不然项目自己的 pytest 会把门禁的自测也收进去
    walk(unittest.defaultTestLoader.discover(os.path.join(root, "kit", "tests"), "check_*.py", root))
    names = [n for n in names if not only or any(o in n for o in only)]
    if not names:
        raise util.KitError("没有匹配的用例")
    n = min(4, os.cpu_count() or 1, len(names))
    procs = [subprocess.Popen([sys.executable, "-B", "-m", "unittest", *names[i::n]], cwd=root, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for i in range(n)]
    ran, bad = 0, 0
    for p in procs:
        out = p.communicate()[0]
        m = re.search(r"(?m)^Ran (\d+) tests? in ", out)
        ran += int(m.group(1)) if m else 0
        if p.returncode:
            bad += 1
            say(out)
    say("%s 自测 %d/%d 个用例%s" % ("✗" if bad or ran != len(names) else "✓", ran, len(names), "，有失败" if bad else ""))
    return 1 if bad or ran != len(names) else 0


def main(argv, root):
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
        os.environ.pop(k, None)  # 钩子里带着这些变量，测试里的 git 会误伤真仓库
    if not argv or argv[0] in ("help", "-h", "--help"):
        say(HELP)
        return 0
    cmd, rest = argv[0], argv[1:]
    try:
        cfg = util.config(root)
        ap = argparse.ArgumentParser(prog="./dev " + cmd)
        if cmd == "check":
            ap.add_argument("--gate", action="store_true")
            ap.add_argument("--merged", action="store_true")
            ap.add_argument("--force", action="store_true")
            a = ap.parse_args(rest)
            return do_check(root, cfg, "merged" if a.merged else "merge" if a.gate else False, a.force)
        if cmd == "pre-push":
            return do_prepush(root, cfg, sys.stdin.read().splitlines())
        if cmd == "context":
            return do_context(root, cfg, rest)
        if cmd == "change":
            ap.add_argument("action", choices=["new"])
            ap.add_argument("slug")
            return do_change(root, cfg, ap.parse_args(rest).slug)
        if cmd == "redproof":
            ap.add_argument("--base")
            ap.add_argument("--break", dest="patch")
            ap.add_argument("run", nargs=argparse.REMAINDER)
            a = ap.parse_args(rest)
            run = a.run[1:] if a.run[:1] == ["--"] else a.run
            if not run:
                raise util.KitError("./dev redproof -- <测试命令>")
            ok, why, _ = rp.redproof(root, cfg, run[0] if len(run) == 1 else shlex.join(run), a.base, a.patch)
            say(("✓ " if ok else "✗ ") + why)
            return 0 if ok else 1
        if cmd == "lesson":
            ap.add_argument("action", choices=["new", "seen", "recurred", "due"])
            ap.add_argument("arg", nargs="?")
            ap.add_argument("--evidence")
            return do_lesson(root, cfg, ap.parse_args(rest))
        if cmd == "init":
            ap.add_argument("--name", required=True)
            ap.add_argument("--stage", type=int, choices=range(len(util.STAGES)), default=1)
            ap.add_argument("--keep-research", action="store_true")
            a = ap.parse_args(rest)
            return do_init(root, cfg, a.name, a.stage, a.keep_research)
        if cmd == "selftest":
            return do_selftest(root, rest)
        simple = {"setup": lambda: do_setup(root, cfg), "status": lambda: do_status(root, cfg), "session": lambda: do_session(root, cfg),
                  "review": lambda: do_review(root, cfg), "metrics": lambda: do_metrics(root, cfg)}
        if cmd in simple:
            return simple[cmd]()
        say(HELP)
        return 2
    except (util.KitError, ValueError, OSError) as e:
        say("✗ %s" % e)
        return 2
