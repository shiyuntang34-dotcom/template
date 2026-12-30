"""红证明：把修复撤掉，测试必须真的变红。

在临时副本里做，不动工作区：
  1. 当前代码跑一遍，必须绿；
  2. 只把非测试文件退回 base（或打上 --break 补丁），再跑，必须红；
  3. 编译错误、找不到模块、没收集到用例，都不算红。
"""
import os
import re
import shutil
import subprocess
import tempfile

from . import evidence, util


def redproof(root, cfg, cmd, base=None, break_patch=None):
    rp = cfg["redproof"]
    base = base or util.base_commit(root, cfg)
    if not base and not break_patch:
        raise util.KitError("没有可比较的 base，用 --break 给一个破坏补丁")
    tmp = tempfile.mkdtemp(prefix="redproof-")
    try:
        for p in util.files(root):
            src, dst = os.path.join(root, p), os.path.join(tmp, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst, follow_symlinks=False)
        for d in rp["link_dirs"]:
            if os.path.isdir(os.path.join(root, d)) and not os.path.exists(os.path.join(tmp, d)):
                os.symlink(os.path.join(root, d), os.path.join(tmp, d))
        green = evidence.run(tmp, "green", cmd, rp["timeout_seconds"])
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
            for p in undone:
                dst = os.path.join(tmp, p)
                blob = subprocess.run(["git", "-C", root, "show", "%s:%s" % (base, p)], capture_output=True)
                if blob.returncode == 0:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(dst, "wb") as f:
                        f.write(blob.stdout)
                elif os.path.lexists(dst):
                    os.remove(dst)
            what = "撤掉 %d 个非测试文件的改动" % len(undone)
        red = evidence.run(tmp, "red", cmd, rp["timeout_seconds"])
        with open(os.path.join(tmp, red["log"]), encoding="utf-8") as f:
            out = f.read()
        if red["exit"] == 0:
            return False, what + "后测试仍然是绿的：它没有守住这个修复", red
        if red["exit"] == 124:
            return False, what + "后超时，不算红", red
        for pat in rp["invalid_red"]:
            m = re.search(pat, out)
            if m:
                return False, what + "后是编译/装载错误（%s），不算红；用 --break 给一个只破坏行为的补丁" % m.group(0), red
        lines = [x.strip() for x in out.splitlines() if re.search(r"FAIL|Error|assert|expected|want", x)]
        return True, what + "后变红：" + (lines[0] if lines else "exit %d" % red["exit"])[:160], red
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
