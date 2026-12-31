"""证据：一次跑完的检查，绑定到它真正检查过的那棵树。

键 = 全部文件内容的哈希（排除 changes/、lessons/ 等说明性目录）。工作区与提交内容相同则键相同，
所以“在另一棵树上跑过”不会被当成通过；没跑完就没有文件，所以“推送时还在跑”也不会。
"""
import datetime
import hashlib
import json
import os
import re
import signal
import subprocess
import tempfile
import time

from . import util


DEFAULT_TIMEOUT = 1200  # 没写 timeout 的命令也有上限：一条卡住的测试不该锁住一整晚


def digest(blobs):
    h = hashlib.sha256()
    for path, blob in sorted(blobs.items()):
        h.update(("%s\0%s\n" % (path, blob)).encode())
    return h.hexdigest()


def key_worktree(root, cfg, names=None):
    return digest(snapshot(root, cfg, names))


def snapshot(root, cfg, names=None):
    """文件 -> 内容哈希，不含说明性目录。"""
    links, plain = [], []
    for p in names or util.files(root):
        full = os.path.join(root, p)
        if os.path.islink(full):
            links.append((p, util.git(root, "hash-object", "--stdin", stdin=os.readlink(full)).strip()))
        elif os.path.isfile(full):
            plain.append(p)
    for line in util.git(root, "ls-files", "-s", "-z").split("\0"):
        if line.startswith("160000 "):
            links.append((line.split("\t", 1)[1], submodule(root, *reversed(line.split("\t", 1)))))
    blobs = util.git(root, "hash-object", "--stdin-paths", stdin="\n".join(plain) + "\n").split() if plain else []
    return {p: b for p, b in links + list(zip(plain, blobs)) if not util.match(p, cfg["evidence_ignores"])}


def submodule(root, path, entry):
    """子模块的内容：现在检出的提交，加上没提交的改动。没初始化就用主仓库记的那个提交。"""
    full = os.path.join(root, path)
    if not os.path.exists(os.path.join(full, ".git")):
        return entry.split()[1]
    mess = util.git(full, "status", "--porcelain") + (util.git(full, "diff", "HEAD", check=False) or "")
    return util.git(full, "rev-parse", "HEAD").strip() + (hashlib.sha256(mess.encode()).hexdigest() if mess else "")


def key_change(root, cfg, base):
    """改动本身的键：diff 去掉行号。变基后内容没变，评审仍有效；改动变了，评审失效。
    （证据绑定整棵树，所以变基后测试要重跑。两者故意不同。）"""
    if not base:
        return key_worktree(root, cfg)
    fd, idx = tempfile.mkstemp(prefix="kit-index-")
    os.close(fd)
    os.remove(idx)
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    try:
        for args in (["read-tree", "HEAD"], ["add", "-A"]):
            subprocess.run(["git", "-C", root, *args], env=env, check=True, capture_output=True)
        out = subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", "-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false", "diff",
                              "--cached", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv", "--binary", "-U3",
                              "--diff-algorithm=myers", base], env=env, check=True, capture_output=True).stdout
    finally:
        if os.path.exists(idx):
            os.remove(idx)
    h = hashlib.sha256()
    for part in re.split(rb"(?m)^(?=diff --git )", out):
        head = re.match(rb'diff --git "?a/(.*?)"? "?b/', part)
        if head and not util.match(head.group(1).decode("utf-8", "replace"), cfg["evidence_ignores"]):
            part = re.sub(rb"(?m)^index .*\n", b"", part)
            h.update(re.sub(rb"(?m)^@@ .*$", b"@@", part))
    return h.hexdigest()


def _path(root, key):
    return os.path.join(root, ".evidence", key[:16] + ".json")


def load(root, key):
    try:
        with open(_path(root, key), encoding="utf-8") as f:
            e = json.load(f)
    except (OSError, ValueError):
        return None  # 读不出 = 没有证据，不是通过
    return e if e.get("key") == key else None


def _kill(p):
    """连它启动的子进程一起停。只停外壳的话，npm、uv 拉起来的测试进程还占着输出，超时就等于没有。"""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (AttributeError, ProcessLookupError, PermissionError):
        p.kill()


def run(root, name, cmd, timeout=None, env=None):
    t, timeout = time.time(), timeout or DEFAULT_TIMEOUT
    p = subprocess.Popen(cmd, shell=True, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         text=True, encoding="utf-8", errors="replace", start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        code = p.returncode
    except subprocess.TimeoutExpired:
        _kill(p)
        out, _ = p.communicate()
        code, out = 124, (out or "") + "\n[超时 %ss]" % timeout
    except BaseException:  # Ctrl-C：子进程在自己的会话里，收不到，要替它停
        _kill(p)
        raise
    os.makedirs(os.path.join(root, ".evidence", "logs"), exist_ok=True)
    log = os.path.join(".evidence", "logs", "%s-%d.log" % ("".join(c if c.isalnum() else "-" for c in name), int(t)))
    with open(os.path.join(root, log), "w", encoding="utf-8") as f:
        f.write(out)  # 日志整份保留，不经过 tail
    return {"name": name, "cmd": cmd, "exit": code, "seconds": round(time.time() - t, 1), "log": log,
            "tail": out.strip().splitlines()[-3:]}


def save(root, key, results):
    os.makedirs(os.path.join(root, ".evidence"), exist_ok=True)
    head = (util.git(root, "rev-parse", "-q", "--verify", "HEAD", check=False) or "").strip()
    e = {"key": key, "head": head, "finished": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
         "ok": all(r["exit"] == 0 for r in results), "results": results}
    tmp = _path(root, key) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(root, key))
    return e


def covers(e, commands):
    """这份证据是否覆盖了现在要求跑的每一条命令，且都通过。"""
    if not e or not e.get("ok"):
        return False
    return {(c["name"], c["run"]) for c in commands} <= {(r["name"], r["cmd"]) for r in e["results"] if r["exit"] == 0}
