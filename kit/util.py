"""公共小工具：git、配置、front matter、glob。只用标准库，Python 3.9+。"""
import json
import os
import re
import subprocess


class KitError(Exception):
    pass


def git(root, *args, check=True, stdin=None):
    # quotePath：不关掉的话，中文文件名会变成 "\351\205…"，后面按路径判断的守卫全都看不见它
    p = subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", *args], input=stdin, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and p.returncode:
        raise KitError("git %s: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout if p.returncode == 0 else None


STAGES = [  # docs/scaling.md 的分级：名字，什么时候该升到下一级
    ("原型", "决定留下它"), ("有真实验收", "有了第一个真实用户，或第二次修同一类问题"),
    ("有门禁和账本", "改 A 时弄坏了 B，而且当时不知道 B 依赖它"), ("有契约和不变量", "跨仓库，或契约由别的团队改"), ("跨服务验收", "")]
KIT_FILES = ["kit/**", "dev", ".githooks/**", ".claude/hooks/**"]


def config(root):
    try:
        with open(os.path.join(root, "kit.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except ValueError as e:
        raise KitError("kit.json 不是合法的 JSON：%s" % e)
    need = ("project", "base", "main_branches", "commands", "code_globs", "not_code_globs", "test_globs", "evidence_ignores",
            "protected", "budgets", "change_record", "lessons", "redproof")
    gone = [k for k in need if k not in cfg]
    if gone:
        raise KitError("kit.json 缺 %s，字段说明在 docs/kit.md" % ", ".join(gone))
    if cfg.setdefault("stage", 3) not in range(len(STAGES)):
        raise KitError("kit.json 的 stage 只能是 0 到 %d，每一级的含义在 docs/scaling.md" % (len(STAGES) - 1))
    for c in cfg["commands"]:
        if not isinstance(c, dict) or not c.get("name") or not isinstance(c.get("run"), str) or not c["run"].strip():
            raise KitError('kit.json 的 commands 每一项都要有 name 和 run，例如 {"name": "test", "run": "pytest -q"}；看不懂：%s'
                           % json.dumps(c, ensure_ascii=False))
    return cfg


def is_code(path, cfg):
    """要不要当代码管。默认全算，再减去文档、锁文件这类：名单漏写一个目录时，宁可多管，不能静默放过。"""
    return match(path, cfg["code_globs"]) and not match(path, cfg["not_code_globs"] + cfg["evidence_ignores"])


def commands(cfg, paths):
    """这次必须跑的命令。动了门禁自己，就连它的自测一起跑。"""
    own = [{"name": "kit selftest", "run": "./dev selftest"}] if any(match(p, KIT_FILES) for p in paths) else []
    return cfg["commands"] + own


def read(root, path):
    with open(os.path.join(root, path), encoding="utf-8") as f:
        return f.read()


def glob_re(pat):
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pat.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pat[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pat[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pat[i]), i + 1
    return re.compile(out + r"\Z")


def match(path, pats):
    return any(glob_re(p).match(path) for p in pats)


def files(root):
    """已跟踪 + 未跟踪但未忽略、且此刻真实存在的文件。"""
    out, seen = git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard"), {"": False}

    def linked(d):  # 目录换成了软链接：git 认为里面的文件已经删了，照着路径读到的是别处的内容
        if d not in seen:
            seen[d] = os.path.islink(os.path.join(root, d)) or linked(os.path.dirname(d))
        return seen[d]
    return sorted({p for p in out.split("\0") if p and not linked(os.path.dirname(p)) and os.path.lexists(os.path.join(root, p))})


def front(text):
    """解析 front matter 的一个小子集：标量、[a, b]、以及 "- item" 列表。解析不了就报错，不当成空。"""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end < 0:
        raise KitError("front matter 没有结束标记")
    meta, key = {}, None
    for n, line in enumerate(text[4:end].split("\n"), 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"\s+- (.*)$", line)
        if item and key:
            if not isinstance(meta[key], list):
                if meta[key] != "":
                    raise KitError("第 %d 行：%s 既是标量又是列表" % (n, key))
                meta[key] = []
            meta[key].append(_scalar(item.group(1)))
            continue
        kv = re.match(r"([A-Za-z_][\w-]*):(?:\s+(.*))?$", line)
        if not kv:
            raise KitError("第 %d 行看不懂：%s" % (n, line))
        key, val = kv.group(1), (kv.group(2) or "").strip()
        if val.startswith("["):
            inner = re.match(r"\[(.*)\]\s*(#.*)?$", val)
            if not inner:
                raise KitError("第 %d 行的列表没写完：%s" % (n, line))
            meta[key] = [_scalar(v) for v in inner.group(1).split(",") if v.strip()]
        else:
            meta[key] = _scalar(val)
    return meta, text[end + 4:].lstrip("-").lstrip("\n")


def _scalar(v):
    v = v.strip()
    quoted = re.match(r"""(["'])(.*)\1\s*(#.*)?$""", v)
    return quoted.group(2) if quoted else re.sub(r"(^|\s+)#.*$", "", v).strip()


def blank(v):
    """没填。写了“无”算填了：那是一句明确的话。"""
    return not v or (isinstance(v, str) and v.strip().lower() in ("", "n/a", "tbd", "todo"))


def nothing(v):
    return blank(v) or v in ("无", "none", "0")


def aslist(v):
    return v if isinstance(v, list) else ([v] if v else [])


def public_commit(root, cfg):
    """已经公开到哪；远端还没有主分支就是空字符串。不看 KIT_BASE：说“从哪算起”，不等于那里已经公开。
    例外是 CI 里第一次推主分支，GitHub 给的上一个提交是 40 个 0，那就是还没公开过。"""
    if re.fullmatch("0+", os.environ.get("KIT_BASE", "")):
        return ""
    remote = (git(root, "rev-parse", "--symbolic-full-name", cfg["base"], check=False) or "").startswith("refs/remotes/")
    return merge_base(root, [cfg["base"]] * remote + ["origin/" + b for b in cfg["main_branches"]])


def merge_base(root, names):
    for b in names:
        base = (git(root, "merge-base", b, "HEAD", check=False) or "").strip()
        if base:
            return base
    return ""


def base_commit(root, cfg):
    """改动从哪算起：与 base 的 merge-base。没有历史则 None。"""
    head = (git(root, "rev-parse", "-q", "--verify", "HEAD", check=False) or "").strip()
    if not head:
        return None
    base = merge_base(root, [os.environ.get("KIT_BASE") or cfg["base"]] + ["origin/" + b for b in cfg["main_branches"]] + cfg["main_branches"])
    if base and base != head:
        return base
    dirty = git(root, "status", "--porcelain").strip()
    if dirty or (not os.environ.get("KIT_BASE") and head == public_commit(root, cfg)):
        return head  # 都已经在远端主分支上：什么都没改，别把上一个合并进去的提交当成这次的
    return (git(root, "rev-parse", "-q", "--verify", "HEAD^1", check=False) or "").strip() or None


def changed(root, base):
    """相对 base 的改动文件 -> 增删行数（含未跟踪文件）。"""
    if not base:
        return {}
    out = {}
    for line in filter(None, git(root, "diff", "--numstat", "--no-renames", "-z", base).split("\0")):
        a, d, p = line.split("\t", 2)
        out[p] = (0 if a == "-" else int(a)) + (0 if d == "-" else int(d))
    tracked = set(git(root, "ls-files", "-z").split("\0"))
    for p in files(root):
        if p not in tracked:
            try:
                out[p] = read(root, p).count("\n") + 1
            except (UnicodeDecodeError, IsADirectoryError):
                out[p] = 1
    return out


def docs_with_front(root, folder):
    """folder 下每个带 front matter 的 .md：(path, meta, body)。README 与 _ 开头的模板不算。"""
    d = os.path.join(root, folder)
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".md") and not name.startswith("_") and name != "README.md":
            path = folder + "/" + name
            try:
                meta, body = front(read(root, path))
            except KitError as e:
                raise KitError("%s：%s" % (path, e))
            if meta is None:
                raise KitError("%s：缺 front matter" % path)
            yield path, meta, body
