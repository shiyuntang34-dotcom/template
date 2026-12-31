"""红证明：把修复撤掉，测试必须真的变红。

在临时副本里做，不动工作区：
  1. 当前代码跑一遍，必须绿；
  2. 只把非测试文件退回 base（或打上 --break 补丁），再跑，必须红；
  3. 编译错误、找不到模块、没收集到用例，都不算红。这时再逐个文件单独撤一次。
"""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import time

from . import evidence, util

LOAD = "后是编译/装载错误"


def copy_deps(root, tmp, names):
    """把装好的依赖（node_modules、.venv，哪一层的都算）复制进副本。

    不用软链接：uv、npm 会顺着链接改到你真正的环境；monorepo 里 node_modules 的相对链接也会指回原来的代码，
    测试跑的就不是副本。-> 复制出来的目录"""
    out = []
    for here, dirs, _ in os.walk(root):
        rel = os.path.relpath(here, root)
        for d in [d for d in dirs if d in names]:
            dst = os.path.normpath(os.path.join(tmp, rel, d))
            if not os.path.lexists(dst):
                shutil.copytree(os.path.join(here, d), dst, symlinks=True)
                out.append(dst)
        dirs[:] = [d for d in dirs if d not in names and d not in (".git", ".evidence", "worktrees")]
    return out


def redirect(root, tmp, deps, env):
    """虚拟环境里的脚本、.pth 和可编辑安装都写着原来的绝对路径。不改成副本的，撤了修复，测的还是原来的代码。"""
    old = re.compile("(?<![\\w.-])(?:%s)(?=[/:;\"'\\s]|$)" % "|".join(sorted({re.escape(os.path.abspath(root)), re.escape(os.path.realpath(root))})))
    for d in [d for d in deps if os.path.isfile(os.path.join(d, "pyvenv.cfg"))]:
        for pat in ("bin/*", "Scripts/*", "**/site-packages/*.pth", "**/site-packages/*.egg-link", "**/site-packages/*editable*"):
            for p in glob.glob(os.path.join(glob.escape(d), pat), recursive=True):
                if os.path.islink(p) or not os.path.isfile(p):
                    continue
                with open(p, encoding="utf-8", errors="surrogateescape", newline="") as f:
                    text = f.read()
                if "\0" not in text and old.search(text):
                    with open(p, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                        f.write(old.sub(lambda _: tmp, text))
    for k in ("PATH", "VIRTUAL_ENV", "PYTHONPATH", "NODE_PATH"):
        if env.get(k):
            env[k] = old.sub(lambda _: tmp, env[k])
    src = os.path.join(tmp, "src")
    if glob.glob(os.path.join(glob.escape(src), "*", "__init__.py")) and not glob.glob(os.path.join(glob.escape(src), "*.py")):
        # Python 的 src 布局，环境可能装在仓库外面（poetry、conda），改不到，就让副本排在前面。
        # src 里直接放着 .py 的不算：把它放进搜索路径，一个 types.py 就能盖住标准库
        env["PYTHONPATH"] = os.pathsep.join([src] + [x for x in [env.get("PYTHONPATH")] if x])


def undo(root, tmp, base, paths):
    """把副本里的这些文件退回 base；base 里没有的删掉。"""
    for p in paths:
        dst = os.path.join(tmp, p)
        blob = subprocess.run(["git", "-C", root, "show", "%s:%s" % (base, p)], capture_output=True)
        if blob.returncode == 0:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(blob.stdout)
        elif os.path.islink(dst) or os.path.isfile(dst):  # 子模块退不回去，留着现在的
            os.remove(dst)


def put_back(root, tmp, p):
    src, dst = os.path.join(root, p), os.path.join(tmp, p)
    if os.path.isdir(src) and not os.path.islink(src):  # git 子模块
        shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(".git"), dirs_exist_ok=True)
        return
    if os.path.lexists(dst):
        os.remove(dst)
    if os.path.lexists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst, follow_symlinks=False)


def judge(tmp, cmd, rp, env):
    """跑一次，-> (算不算红, 说明, 结果)"""
    red = evidence.run(tmp, "red", cmd, rp["timeout_seconds"], env)
    with open(os.path.join(tmp, red["log"]), encoding="utf-8") as f:
        out = f.read()
    if red["exit"] == 0:
        return False, ("后测试仍然是绿的：它没有守住这个修复。如果测试文件也在撤掉的名单里（路径不像测试，"
                       "或测试和实现写在同一个文件），用 --break 给一个只破坏行为的补丁"), red
    if red["exit"] == 124:
        return False, "后超时，不算红", red
    for pat in rp["invalid_red"]:
        m = re.search(pat, out)
        if m:
            return False, LOAD + "（%s），不算红；用 --break 给一个只破坏行为的补丁" % m.group(0), red
    lines = [x.strip() for x in out.splitlines() if re.search(r"FAIL|Error|assert|expected|want", x) and not x.startswith("===")]
    return True, "后变红：" + (lines[0] if lines else "exit %d" % red["exit"])[:160], red


def redproof(root, cfg, cmd, base=None, break_patch=None):
    rp = cfg["redproof"]
    base = base or util.base_commit(root, cfg)
    if not base and not break_patch:
        raise util.KitError("没有可比较的 base，用 --break 给一个破坏补丁")
    tmp = tempfile.mkdtemp(prefix="redproof-")
    try:
        for p in util.files(root):
            put_back(root, tmp, p)
        util.git(tmp, "init", "-q")  # 有些测试和构建会调用 git，副本也得是个仓库
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")  # 一秒内来回换文件，大小又一样时，Python 会用错旧缓存
        redirect(root, tmp, copy_deps(root, tmp, rp["dep_dirs"]), env)
        green = evidence.run(tmp, "green", cmd, rp["timeout_seconds"], env)
        if green["exit"]:
            return False, "带着修复也没过（exit %d）：%s" % (green["exit"], " / ".join(green["tail"])), green
        if break_patch:
            p = subprocess.run(["git", "apply", os.path.abspath(break_patch)],
                               cwd=tmp, capture_output=True, text=True)
            if p.returncode:
                raise util.KitError("破坏补丁打不上：" + p.stderr.strip())
            what = "打上破坏补丁"
        else:
            undone = [p for p in util.changed(root, base)
                      if not util.match(p, cfg["test_globs"]) and not util.match(p, cfg["evidence_ignores"])]
            if not undone:
                return False, "相对 base 没有非测试改动可撤", green
            undo(root, tmp, base, undone)
            what = "撤掉 %d 个非测试文件的改动（%s）" % (len(undone), ", ".join(undone[:3]) + (" …" if len(undone) > 3 else ""))
        ok, why, red = judge(tmp, cmd, rp, env)
        if ok or break_patch or not why.startswith(LOAD):
            return ok, what + why, red
        # 分支里还有别的功能时，测试文件往往也导入了它，全撤就装载失败。逐个文件单独撤，有一个能让测试真的变红就算守住了
        t = time.time()
        for p in [p for p in undone if util.is_code(p, cfg)][:10]:
            if len(undone) == 1 or time.time() - t > rp["timeout_seconds"]:
                break
            for q in undone:
                put_back(root, tmp, q)
            undo(root, tmp, base, [p])
            one, said, got = judge(tmp, cmd, rp, env)
            if one:
                return True, "只撤掉 %s 的改动%s" % (p, said), got
        return False, what + why, red
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
