"""守卫：把规则变成会变红的检查。

每个守卫返回 (fails, warns)。加一个守卫必须同时在 kit/tests/check_guards.py 里加一个
“手工弄坏它，它就变红”的用例；没有这个用例，test_every_guard_is_broken_by_hand 会失败。

ctx["gate"] 分档：False 平时，缺项只提醒；"push" 推分支，自己能补的缺项拦下，要等别人的（评审、同意、理解）提醒；
"merge" PR 的 CI 和推主分支，全部拦下；"merged" 合并之后主分支的 CI，同上，只是评审键对不上不算错。
推分支时不为等别人而拦，是因为云端会话的容器会被回收，推不上去工作就没了。

ctx["stage"] 是项目走到哪一级（docs/scaling.md）。没到那一级的规则不催。
"""
import datetime
import json
import os
import re

from . import evidence, util

blank = util.blank


def levels(ctx, todo, others):
    """按当前这一档，把“自己能补的”和“要等别人的”分成失败和提醒。"""
    todo, others = ["%s（推送前补齐）" % x for x in todo], ["%s（合并前补齐）" % x for x in others]
    full = (todo + others, [])
    return {"merge": full, "merged": full, "push": (todo, others)}.get(ctx["gate"], ([], todo + others))


def owed(got):
    """run_all 的结果里，合并之前必须解决的。"""
    return [x for fails, warns in got.values() for x in fails + [w for w in warns if w.endswith("补齐）")]]


def sort_by_age(ctx, found):
    """[(这次造成的吗, 说明)] -> (fails, warns)。接入已有仓库时，旧问题只提醒，不挡新改动。"""
    old = "（以前就有）" if ctx["base"] else ""
    return [x for new, x in found if new or not old], [x + old for new, x in found if old and not new]


def rows(text, prefix):
    """表格行 | <编号> | 规则 | 由什么守住 |  -> (编号, 守住方式)"""
    return [(m.group(1), m.group(2).strip()) for m in re.finditer(r"(?m)^\|\s*(%s-\d+)\s*\|.*\|([^|\n]*)\|\s*$" % prefix, text)]


def unguarded(root, where, found):
    fails = []
    for i, how in found:
        refs = re.findall(r"`((?:kit|path|cmd):[^`]+)`", how)
        if not refs and "人工判断" not in how:
            fails.append("%s 的 %s 没写由什么守住（守卫，或“人工判断”）" % (where, i))
        fails += ["%s 的 %s 指向不存在的守卫 %s" % (where, i, r) for r in refs if not guard_exists(root, r)]
    return fails


# ---------- 上下文 ----------

def loaded(root):
    """每个会话必然加载的文件：AGENTS.md、CLAUDE.md，以及它们 @ 引入的一切。"""
    seen, todo = {}, ["AGENTS.md", "CLAUDE.md"]
    while todo:
        p = todo.pop()
        full = os.path.join(root, p)
        if p in seen or not os.path.isfile(full):
            continue
        text = util.read(root, p)
        seen[p] = len(text.encode())
        for m in re.finditer(r"(?m)(?:^|\s)@([\w./-]+\.md)\b", re.sub(r"`[^`]*`", "", text)):
            todo.append(os.path.normpath(os.path.join(os.path.dirname(p), m.group(1))))
    return seen


def context_budget(root, cfg, ctx):
    got, cap = loaded(root), cfg["budgets"]["always_loaded_bytes"]
    if sum(got.values()) > cap:
        return ["每会话必读 %d 字节，超过预算 %d：%s。把细节挪到 docs/system/ 或 lessons/，由 ./dev context 按需给出；"
                "不要靠删理由来凑字节" % (sum(got.values()), cap, got)], []
    return [], []


def links(root, cfg, ctx):
    found = []
    for p in ctx["files"]:
        if not p.endswith(".md"):
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", util.read(root, p), flags=re.S)
        for m in re.finditer(r"\]\(([^)\s]+)\)", text):
            t = m.group(1).split("#")[0]
            if not t or re.match(r"[a-z]+:", t):
                continue
            gone = os.path.normpath(t.lstrip("/") if t.startswith("/") else os.path.join(os.path.dirname(p), t)).replace(os.sep, "/")
            if not os.path.exists(os.path.join(root, gone)):  # / 开头是从仓库根算，GitHub 也这么认
                new = p in ctx["changed"] or any(c == gone or c.startswith(gone + "/") for c in ctx["changed"])
                found.append((new, "%s 链接断了：%s" % (p, m.group(1))))
    return sort_by_age(ctx, found)


def system_docs(root, cfg, ctx):
    fails, warns, all_files = [], [], ctx["files"]
    for p, meta, body in util.docs_with_front(root, "docs/system"):
        for k in ("owner", "paths", "verified"):
            if blank(meta.get(k)):
                fails.append("%s 缺 %s" % (p, k))
        for g in util.aslist(meta.get("paths")):
            if not any(util.match(f, [g]) for f in all_files):
                warns.append("%s 的 paths %s 匹配不到任何文件，文档可能过期" % (p, g))
        n = len(util.read(root, p).encode())
        if n > cfg["budgets"]["system_doc_bytes"]:
            fails.append("%s 有 %d 字节，超过 %d：没人（也没有 Agent）会读完，按职责拆开" % (p, n, cfg["budgets"]["system_doc_bytes"]))
        fails += unguarded(root, p, rows(body, "INV"))
        touched = [f for f in ctx["changed"] if f != p and util.match(f, util.aslist(meta.get("paths")))]
        if touched and p not in ctx["changed"]:
            warns.append("%s 描述的 %s 变了，文档没变：仍成立就更新 verified，不成立就改掉" % (p, touched[0]))
    return fails, warns


# ---------- 经验与规则 ----------

def _days(meta, k):
    out = set()
    for d in util.aslist(meta.get(k)):
        out.add(datetime.date.fromisoformat(d))
    return out


def guard_exists(root, ref):
    kind, _, what = ref.partition(":")
    if kind == "kit":
        return what in GUARDS
    if kind == "path":
        return os.path.exists(os.path.join(root, what.split("#")[0]))
    return kind == "cmd" and what in {c["name"] for c in util.config(root)["commands"]}


def lesson_state(meta, cfg, today):
    """-> (到期该升级吗, 逾期了吗, 原因)"""
    since = meta.get("guard_since") or "0001-01-01"
    seen, rec = _days(meta, "seen"), {d for d in _days(meta, "recurred") if d.isoformat() > since}
    st = meta.get("status")
    if st in ("retired", "judgement"):
        return False, False, ""
    if st == "guarded":
        why, last = ("守卫没拦住（%d 次再犯），把检查挪到必经之路上" % len(rec), max(rec)) if rec else ("", None)
    elif meta.get("severity") == "critical":
        why, last = "严重级别 critical，一次就升级", max(seen)
    elif len(seen) >= cfg["lessons"]["promote_after_days"]:
        why, last = "在 %d 个不同日期出现" % len(seen), max(seen)
    else:
        why, last = "", None
    if not why:
        return False, False, ""
    return True, (today - last).days > cfg["lessons"]["overdue_days"], why


def lessons(root, cfg, ctx):
    fails, warns, ids = [], [], {}
    for p, meta, body in util.docs_with_front(root, "lessons"):
        i = meta.get("id", "")
        if not re.fullmatch(r"L-\d{4}", i) or not os.path.basename(p).startswith(i):
            fails.append("%s 的 id 与文件名不符" % p)
        if i in ids:
            fails.append("%s 与 %s 编号重复" % (p, ids[i]))
        ids[i] = p
        for k in ("rule", "status", "severity", "applies_to", "seen", "evidence"):
            if blank(meta.get(k)):
                fails.append("%s 缺 %s" % (p, k))
        if meta.get("status") not in ("observed", "guarded", "judgement", "retired"):
            fails.append("%s 的 status 只能是 observed/guarded/judgement/retired" % p)
            continue
        try:
            due, late, why = lesson_state(meta, cfg, ctx["today"])
        except ValueError as e:
            fails.append("%s 日期格式错误：%s" % (p, e))
            continue
        if meta["status"] == "guarded" and not guard_exists(root, meta.get("guard", "")):
            fails.append("%s 说自己有守卫，但 %r 不存在" % (p, meta.get("guard", "")))
        if meta["status"] == "judgement":
            by = meta.get("review_by", "")
            if blank(by):
                fails.append("%s 靠人工判断的规则必须写 review_by" % p)
            elif datetime.date.fromisoformat(by) < ctx["today"]:
                warns.append("%s 过了复核日 %s：还成立就续期，不成立就 retired" % (p, by))
        if late:
            fails.append("%s 逾期未升级：%s" % (p, why))
        elif due:
            warns.append("%s 该升级了：%s" % (p, why))
    return fails, warns


def standards(root, cfg, ctx):
    found = rows(util.read(root, "docs/standards.md"), "S")
    if not found:
        return ["docs/standards.md 里一条 S- 规则都没读到"], []
    return unguarded(root, "docs/standards.md", found), []


def decisions(root, cfg, ctx):
    fails, ids = [], {}
    for p, meta, body in util.docs_with_front(root, "docs/decisions"):
        n = re.match(r"\d+(?!\d|-\d\d-)", os.path.basename(p))  # 0001-x；2026-01-31-x 是日期，不是编号
        if n and n.group() in ids:
            fails.append("%s 与 %s 编号重复，用下一个没用过的" % (p, ids[n.group()]))
        if n:
            ids[n.group()] = p
        for k in ("status", "date", "decided_by"):
            if blank(meta.get(k)):
                fails.append("%s 缺 %s" % (p, k))
        if meta.get("status") != "active" or blank(meta.get("overrides")):
            continue
        if blank(meta.get("expires")):
            fails.append("%s 覆盖了 %s，必须写 expires：长期口头例外会悄悄取代规则" % (p, meta["overrides"]))
        elif datetime.date.fromisoformat(meta["expires"]) < ctx["today"]:
            fails.append("%s 的例外已在 %s 到期：续期、改规则，或撤销" % (p, meta["expires"]))
    return fails, []


# ---------- 契约与改动 ----------

def registry(root):
    path = "contracts/registry.json"
    try:
        reg = json.loads(util.read(root, path))
    except ValueError as e:
        raise util.KitError("%s 读不出来：%s" % (path, e))
    reg = reg.get("contracts") if isinstance(reg, dict) else None
    if not isinstance(reg, list) or not all(isinstance(c, dict) for c in reg):
        raise util.KitError('%s 要写成 {"contracts": [{…}, …]}，见 contracts/README.md' % path)
    return reg


def contracts(root, cfg, ctx):
    fails, reg = [], registry(root)
    old = {}
    if ctx["base"]:
        raw = util.git(root, "show", ctx["base"] + ":contracts/registry.json", check=False)
        old = {c["id"]: c for c in json.loads(raw)["contracts"]} if raw else {}
    declared = {c for m in ctx["records"].values() for c in util.aslist(m.get("contracts"))}
    for c in reg:
        for k in ("id", "path", "version", "producer", "consumers", "acceptance"):
            if not c.get(k):
                fails.append("契约 %s 缺 %s" % (c.get("id", "?"), k))
        if not c.get("path"):
            continue
        if not os.path.exists(os.path.join(root, c["path"])):
            fails.append("契约 %s 的文件不存在：%s" % (c.get("id"), c["path"]))
        if c["path"] in ctx["changed"] and c.get("id") in old:
            if c.get("version") == old[c["id"]].get("version"):
                fails.append("契约 %s 内容变了但版本号没变；受影响的消费者：%s" % (c["id"], ", ".join(c.get("consumers", []))))
            if c["id"] not in declared and ctx["stage"] >= 2:
                fails.append("契约 %s 变了，但没有改动记录在 contracts 里声明它" % c["id"])
    gone = set(old) - {c.get("id") for c in reg} - declared if ctx["stage"] >= 2 else ()
    fails += ["契约 %s 被移除，但没有改动记录声明" % i for i in sorted(gone)]
    return fails, []


def touched_contracts(root, ctx):
    """契约文件或实现它的代码（paths）被改动的契约。"""
    return [c for c in registry(root) if c.get("path") and any(util.match(f, [c["path"]] + util.aslist(c.get("paths"))) for f in ctx["changed"])]


def change_records(root, cfg, ctx):
    """改动记录。只看这次新增的；以前合并过的记录可以随时补 reworks、escaped，不会拿旧评审去比新改动。"""
    problems, others, notes, stage = [], [], [], ctx["stage"]
    known = {i for _, _, body in util.docs_with_front(root, "docs/system") for i, _ in rows(body, "INV")}
    for p, m in ctx["records"].items():
        for k in ("id", "title", "type", "risk"):
            if blank(m.get(k)):
                problems.append("%s 缺 %s" % (p, k))
        if m.get("type") not in ("feature", "fix", "refactor", "contract", "docs", "kit"):
            problems.append("%s 的 type 不认识：%r" % (p, m.get("type")))
        if m.get("risk") not in ("low", "medium", "high"):
            problems.append("%s 的 risk 只能是 low/medium/high" % p)
        problems += ["%s 提到的不变量 %s 在 docs/system/ 里不存在" % (p, i) for i in util.aslist(m.get("invariants")) if i not in known]
        if blank(m.get("not_run")):
            problems.append("%s 没写 not_run：没跑的检查必须列出来，都跑了就写“无”" % p)
        if m.get("type") == "fix" and blank(m.get("red_cmd")):
            problems.append("%s 是修复，但没有 red_cmd：撤掉修复后哪条测试会红？" % p)
        if m.get("risk") in ("medium", "high"):
            need = others if m["risk"] == "high" or stage >= 3 else notes
            if blank(m.get("reviewer")) or m.get("verdict") != "approve":
                need.append("%s 是 %s 风险，需要独立评审（reviewer + verdict: approve）" % (p, m["risk"]))
            elif m.get("reviewed_key") != ctx["change_key"][:12] and ctx["gate"] == "merged" and not blank(m.get("reviewed_key")):
                notes.append("%s 合并后和评审时不一样：期间主分支动了紧挨着的地方，或评审后又改过。已经合并，没法重审，看一眼合并结果" % p)
            elif m.get("reviewed_key") != ctx["change_key"][:12]:
                need.append("%s 评审的是 %s，现在的改动是 %s：评审之后又改过，要重新评审" % (p, m.get("reviewed_key") or "（空）", ctx["change_key"][:12]))
            if blank(m.get("human_note")):
                others.append("%s 缺 human_note：由人用自己的话写一句，这次改动让系统的哪条事实变了" % p)
    if stage < 2:  # 还没到记账的阶段：写了就帮着看，没写不催
        return [], problems
    code = {f: n for f, n in ctx["changed"].items() if util.is_code(f, cfg) and not util.match(f, cfg["test_globs"])}
    if sum(code.values()) >= cfg["change_record"]["min_changed_lines"] and not ctx["records"]:
        problems.append("改了 %d 行代码（%s）但没有改动记录：./dev change new <短名>" % (sum(code.values()), ", ".join(sorted(code)[:3])))
    prot = sorted(f for f in ctx["changed"] if util.match(f, cfg["protected"] + ctx["was"].get("protected", [])))
    if prot and ctx["base"] and all(blank(m.get("approval")) for m in ctx["records"].values()):
        others.append("动了受保护文件 %s，改动记录里需要 approval（谁、何时同意）" % ", ".join(prot[:5]))
    fails, warns = levels(ctx, problems, others)
    return fails, warns + notes


def project(root, cfg, ctx):
    """有了代码，就要有能跑的验收和写下来的边界。否则全绿只说明模版自己没坏。"""
    kit = util.KIT_FILES + [".*", ".claude/**", ".agents/**", ".github/**", "contracts/**", "kit.json"]
    own = [f for f in ctx["files"] if util.is_code(f, cfg) and not util.match(f, kit)]
    if not own:
        return [], []
    todo, human, charter = [], [], "product/CHARTER.md"
    if cfg["project"] == "template":
        todo.append("已经有代码（%s）了，但还没初始化：新项目跑 ./dev init --name <名字>；接入已有项目就把 kit.json 的 project 改成它的名字" % own[0])
    if not cfg["commands"]:
        todo.append("已经有代码（%s）了，但 kit.json 的 commands 是空的：把最重要的那条用户路径写成能重复跑的命令" % own[0])
    if not os.path.isfile(os.path.join(root, charter)):
        human.append("没有 %s：Agent 判断一条需求该不该做时没有依据" % charter)
    elif "待填" in util.read(root, charter):
        human.append("%s 还有“待填”：替谁解决什么、明确不做什么" % charter)
    if os.path.isfile(os.path.join(root, "README.md")) and re.search("(?m)^待填：", util.read(root, "README.md")):
        human.append("README.md 还有“待填”：一句话说明这个项目是什么")
    return levels(ctx, todo, human) if ctx["stage"] else ([], todo + human)


# ---------- 密钥 ----------

SECRET_FILE = re.compile(r"(^|/)(\.env(?![^/]*\.(?:example|sample|template)$)(\.[^/]*)?|[^/]+\.(pem|p12|pfx|keystore)|id_(rsa|dsa|ecdsa|ed25519))$")
SECRET_TEXT = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----|\bAKIA(?![0-9A-Z]*EXAMPLE\b)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_\w{40,}"
                         r"|\bsk-(?:ant-|proj-)?[\w-]{40,}|\b[sr]k_live_[A-Za-z0-9]{20,}|\bxox[abprs]-[\w-]{20,}|\bAIza[\w-]{35}")


def secrets(root, cfg, ctx):
    """推上去就收不回来，所以连这次推送里“加了又删”的历史一起看。只认形状明确的，不报内容。"""
    skip, found, since = cfg.get("secret_ignores", []), {}, ctx["public"]
    if since and since == util.git(root, "rev-parse", "HEAD").strip():  # 就在主分支上（合并后的 CI）：看这次新增的
        since = ctx["base"]
    for p in util.changed(root, since) if since else ctx["files"]:  # 远端还没有主分支：第一次推送会把一切都公开
        full = os.path.join(root, p)
        if util.match(p, skip) or not os.path.isfile(full) or os.path.islink(full):
            continue
        if SECRET_FILE.search(p):
            found[p] = "看文件名是密钥或本机配置"
        elif os.path.getsize(full) < 2000000:
            with open(full, encoding="utf-8", errors="replace") as f:
                if SECRET_TEXT.search(f.read()):
                    found[p] = "里面有形状像密钥的内容"
    if ctx["base"]:
        once, span = "在这个分支的历史里出现过，后来删了也会随推送公开", since + "..HEAD" if since else "HEAD"
        for p in util.git(root, "log", "--name-only", "-z", "--no-renames", "--format=", span).replace("\n", "\0").split("\0"):
            if SECRET_FILE.search(p) and not util.match(p, skip):  # 二进制文件在 -p 里没有内容，只能看名字
                found.setdefault(p, once)
        p, head = "", False
        for line in util.git(root, "log", "-p", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--src-prefix=a/",
                             "--dst-prefix=b/", "--format=", "-U0", span).split("\n"):
            if line.startswith(("diff --git ", "@@ ")):
                head = line.startswith("diff")
            elif head and line.startswith("+++ "):  # 名字带空格时 git 会在行尾补一个 tab
                p = line[4:].strip('\t"')[2:] if "/dev/null" not in line else ""
            elif line.startswith("+") and p and p not in found and not util.match(p, skip) and SECRET_TEXT.search(line):
                found[p] = once
    return ["%s：%s。没推过就从 base 另开一个分支，去掉它再提交；推过就当它已经泄露，先作废再说。确认是假的，由人加进 kit.json 的 secret_ignores"
            % x for x in sorted(found.items())], []


# ---------- CI 与工具 ----------

def workflows(root, cfg, ctx):
    found = []
    for p in ctx["files"]:
        if not re.match(r"\.github/workflows/[^/]+\.ya?ml$", p):
            continue
        text, new = "\n".join(re.sub(r"(^|\s)#.*$", "", x) for x in util.read(root, p).splitlines()), p in ctx["changed"]
        if re.search(r"\bpull_request_target\b", text) and re.search(r"actions/checkout|secrets\.", text):
            found.append((True, "%s 用 pull_request_target 又检出代码或读密钥：任何人的 PR 都能拿走密钥" % p))  # 多旧都拦
        if not re.search(r"(?m)^permissions:", text):
            found.append((new, "%s 没有顶层 permissions，会拿到仓库默认令牌" % p))
        for m in re.finditer(r"uses:\s*([^\s@]+)@(\S+)", text):
            if not m.group(1).startswith("./") and not re.fullmatch(r"[0-9a-f]{40}", m.group(2)):
                found.append((new, "%s 的 %s@%s 没有固定到提交 SHA" % (p, m.group(1), m.group(2))))
        conc = re.search(r"(?m)^concurrency:\s*\n((?:[ \t]+.*\n?)+)", text)
        if re.search(r"(?m)^\s+push:|^on:\s*push|^on:\s*\[.*push", text) and conc:
            if not re.search(r"github\.(sha|run_id)", conc.group(1)):
                found.append((new, "%s 在 push 上共用一个 concurrency 组：排队中的运行会被下一次推送顶掉"
                                   "（cancel-in-progress: false 也一样），组名里要带 github.sha" % p))
    return sort_by_age(ctx, found)


def skills(root, cfg, ctx):
    fails = []
    d = os.path.join(root, ".agents", "skills")
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        src = os.path.join(d, name, "SKILL.md")
        if not os.path.isfile(src):
            fails.append(".agents/skills/%s 没有 SKILL.md" % name)
            continue
        meta, _ = util.front(util.read(root, ".agents/skills/%s/SKILL.md" % name))
        if not meta or meta.get("name") != name or blank(meta.get("description")):
            fails.append(".agents/skills/%s/SKILL.md 的 name/description 不对" % name)
        twin = os.path.join(root, ".claude", "skills", name, "SKILL.md")
        if not os.path.isfile(twin) or util.read(root, os.path.relpath(twin, root)) != util.read(root, os.path.relpath(src, root)):
            fails.append(".claude/skills/%s 与 .agents/skills/%s 不一致：Claude Code 与其他工具会读到两套规则" % (name, name))
    return fails, []


def loops(root, cfg, ctx):
    """循环是无人值守的权限，所以预算、停止条件和禁止动作必须写下来。"""
    fails = []
    for p, m, _ in util.docs_with_front(root, "loops"):
        fails += ["%s 缺 %s" % (p, k) for k in ("status", "trigger", "budget", "stop", "may", "must_not") if blank(m.get(k))]
    return fails, []


GUARDS = {
    "context-budget": context_budget, "links": links, "system-docs": system_docs, "lessons": lessons,
    "standards": standards, "decisions": decisions, "contracts": contracts, "change-records": change_records,
    "project": project, "secrets": secrets, "workflows": workflows, "skills": skills, "loops": loops,
}


def context(root, cfg, gate=False, today=None):
    base = util.base_commit(root, cfg)
    ch, names = util.changed(root, base), util.files(root)
    old = set(util.git(root, "ls-tree", "-r", "-z", "--name-only", base, "changes/").split("\0")) if base else set()
    recs = {p: m for p, m, _ in util.docs_with_front(root, "changes") if p in ch and p not in old}
    snap = evidence.snapshot(root, cfg, names)
    try:
        was = json.loads(util.git(root, "show", base + ":kit.json", check=False) or "{}") if base else {}
    except ValueError:
        was = {}
    started = was.get("project") == "template" and cfg["project"] != "template"  # 这次就是初始化，模版自己的级别不算数
    # 标准按改之前和改之后里更严的算：不然在分支里把 stage 调低、把受保护名单清空，这次改动就没人管了
    stage = max(cfg["stage"], was.get("stage", 3) if was and not started else 0)
    public = util.public_commit(root, cfg)
    return {"base": base, "public": public, "blind": base and not public and not os.environ.get("KIT_BASE"), "was": was, "stage": stage, "changed": ch, "files": names, "records": recs, "gate": gate, "today": today or datetime.date.today(),
            "snapshot": snap, "key": evidence.digest(snap), "change_key": evidence.key_change(root, cfg, base)}


def run_all(root, cfg, ctx, skip=()):
    out = {}
    for name, fn in [x for x in GUARDS.items() if x[0] not in skip]:
        try:
            out[name] = fn(root, cfg, ctx)
        except (util.KitError, ValueError, OSError, KeyError) as e:
            out[name] = (["%s 守卫读不了输入：%s（读不出算失败，不算通过）" % (name, e)], [])
    return out
