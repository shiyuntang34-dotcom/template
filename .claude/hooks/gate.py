#!/usr/bin/env python3
"""Claude Code 钩子：把“别这么做”变成当场拦下。

它防的是手滑，不防蓄意绕过。真正的墙是 pre-push、CI 和 GitHub 分支保护，它们对任何工具都生效。
"""
import json
import os
import re
import shlex
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from kit import evidence, util  # noqa: E402


def bad_command(cmd, mains):
    """-> 拒绝理由，或 None"""
    if "KIT_ALLOW_MAIN" in cmd:
        return "KIT_ALLOW_MAIN 只给人在初始化仓库时用"
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        words = cmd.split()
    parts, cur = [], []
    for w in words:
        if re.fullmatch(r"[;&|()\n]+", w):
            parts.append(cur)
            cur = []
        else:
            cur.append(w)
    for p in parts + [cur]:
        s = " ".join(p)
        if re.match(r"(\S+=\S* )*git( -\S+( \S+)?)*? push\b", s):
            if any(w == "--no-verify" for w in p):
                return "不跳过推送门禁；它红了就修，修不了就说明原因"
            if any(w.startswith("--force") or w == "-f" or w.startswith("+") for w in p):
                return "不强推：别人的提交可能在上面"
            if "--tags" in p or any(re.fullmatch(r"(refs/tags/)?v\d\S*", w) for w in p):
                return "打发布标签由人来做"
            if any(w in mains or w.split(":")[-1].replace("refs/heads/", "") in mains for w in p[2:]):
                return "不直接推主分支，走 PR"
        if re.search(r"\bgit commit\b", s) and ("--no-verify" in p or "-n" in p):
            return "不跳过提交钩子"
        if re.search(r"\bgit config\b.*core\.hookspath", s, re.I):
            return "不改钩子路径；启用门禁用 ./dev setup"
        if re.match(r"(\S+=\S* )*(gh pr merge|gh release (create|edit|delete)|(npm|pnpm|yarn|cargo) publish|twine upload)\b", s):
            return "合并和发布由人点头，不由会话决定"
    return None


def main():
    ev = json.load(sys.stdin)
    cfg = util.config(ROOT)
    if ev.get("hook_event_name") == "PreToolUse":
        inp = ev.get("tool_input") or {}
        if ev.get("tool_name") == "Bash":
            why = bad_command(inp.get("command", ""), cfg["main_branches"])
            if why:
                print(why, file=sys.stderr)
                return 2
        else:
            path = inp.get("file_path") or inp.get("notebook_path") or ""
            rel = os.path.relpath(os.path.join(ROOT, path), ROOT)
            if path and util.match(rel, cfg["protected"]):
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse", "permissionDecision": "ask",
                    "permissionDecisionReason": "%s 是受保护文件（门禁、CI 或产品边界），需要你同意，并在改动记录的 approval 里写明" % rel}}, ensure_ascii=False))
        return 0
    if ev.get("hook_event_name") == "Stop" and not ev.get("stop_hook_active") and cfg["commands"]:
        code = [p for p in util.changed(ROOT, util.base_commit(ROOT, cfg)) if util.match(p, cfg["code_globs"])]
        got = evidence.load(ROOT, evidence.key_worktree(ROOT, cfg)) if code else None
        if code and not evidence.covers(got, cfg["commands"]):
            print(json.dumps({"decision": "block", "reason":
                "改了 %s 等 %d 个代码文件，但当前这棵树没有通过的检查记录。跑 ./dev check；如果确实不该跑或跑不了，"
                "就在回复里明确写出哪些没验证、为什么，然后结束。" % (code[0], len(code))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
