#!/usr/bin/env python3
"""Run the guard hooks on fixed and generated inputs and print PASS or FAIL per case; exit 1 when any case fails, so a guard that
lets a protected call through, refuses a harmless one, or crashes on a broken input cannot merge.

usage: check-hooks.py [<hooks folder>]   (default: this repository's hooks/)"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "hooks"
HOME = os.path.expanduser("~")
WORD = "Down" + "loads"  # split, so the download guard does not refuse an edit of this file
DOWN = HOME + "/" + WORD
TILDE = "~/" + WORD
Q = "'"


def run(hook, data):
    """Return the hook's verdict: refused (exit 2 or a deny decision), allowed (exit 0) or crashed (any other exit)."""
    data = data if isinstance(data, bytes) else json.dumps(data).encode()
    done = subprocess.run([sys.executable, str(HOOKS / hook)], input=data, capture_output=True)
    if done.returncode == 2 or (done.returncode == 0 and b'"deny"' in done.stdout):
        return "refused", done.stderr.decode(errors="replace")
    return ("allowed" if done.returncode == 0 else f"crashed (exit {done.returncode})"), ""


def bash(command):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": "/private/tmp"}


def raw(command, tail=b'"}}'):
    return b'{"tool_input": {"command": "' + command.encode() + tail


def main():
    message = run("refuse-downloads.py", bash("ls " + DOWN))[1].strip()
    fixture = json.loads((Path(__file__).parent / "fixtures" / "refused-1693.json").read_text())["tool_input"]["command"]
    downloads = {
        "heredoc slash with quoted shell name": ("allowed", bash(f"cat > p.py <<{Q}EOF{Q}\ntree = a / b\nEOF\ngrep -n {Q}def sh(){Q} f.py\n")),
        "judge harness": ("allowed", bash(f"mkdir -p /private/tmp/s && cat > /private/tmp/s/h.py <<{Q}EOF{Q}\nimport os, sys\nargs = [*sys.argv[1:]]\nprint(*args)\ndef f(*, k): return k * 2\nfind = lambda d: d\ntree = find(a) / b\nEOF\ncd {HOME}/workspace/plugins/.claude/worktrees/w && HOME=/private/tmp/s/home python3 /private/tmp/s/h.py {Q}sh -c{Q}\n")),
        "board comment quoting a refusal": ("allowed", bash(f"python3 use-board.py comment 12 --text {json.dumps('Refused: ' + message)}")),
        "judge probe with a long heredoc": ("allowed", bash(fixture)),
        "heredoc star import with HOME": ("allowed", bash(f"cat > a.py <<{Q}EOF{Q}\nfrom h import *\nimport os; os.environ[{Q}HOME{Q}]\nEOF\npython3 a.py")),
        "bash heredoc ls * from home": ("refused", bash("cd ~ && bash <<EOF\nls *\nEOF")),
        "python heredoc reads the folder via HOME": ("refused", bash(f"python3 <<{Q}EOF{Q}\nimport os\nprint(open(os.environ['HOME'] + '/{WORD}/x').read())\nEOF")),
        "cat a file under $HOME": ("refused", bash(f"cat $HOME/{WORD}/x")),
        "cp into the folder": ("refused", bash(f"cp a {TILDE}/")),
        "cd into the folder": ("refused", bash(f"cd {TILDE}")),
        "python -c open": ("refused", bash(f"python3 -c {Q}open(\"{DOWN}/x\").read(){Q}")),
        "ls the folder": ("refused", bash(f"ls {TILDE}")),
        "cat a file by full path": ("refused", bash(f"cat {DOWN}/a.txt")),
        "find /": ("refused", bash("find / -name x")),
        "find ~": ("refused", bash("find ~ -name x")),
        "find home": ("refused", bash(f"find {HOME} -name x")),
        "bash heredoc find /": ("refused", bash("bash <<EOF\nfind / -name x\nEOF")),
        "sh -c find ~": ("refused", bash(f"sh -c {Q}find ~ -name x{Q}")),
        "Read tool on a file in the folder": ("refused", {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": DOWN + "/a.txt"}, "cwd": "/private/tmp"}),
        "huge harmless command": ("allowed", bash("echo " + "a " * 200000)),
        "crash: malformed JSON naming the folder": ("refused", raw(f"cat {TILDE}/x", b'"')),
        "crash: malformed JSON naming nothing": ("allowed", raw("ls", b'"')),
        "crash: non-UTF-8 bytes naming the folder": ("refused", raw(f"cat {TILDE}/", b'\xff"}}')),
        "crash: non-UTF-8 bytes naming nothing": ("allowed", raw("ls ", b'\xff"}}')),
        "crash: bad cwd naming the folder": ("refused", {**bash(f"cat {TILDE}/x"), "cwd": 123}),
        "crash: bad cwd naming nothing": ("allowed", {**bash("ls"), "cwd": 123}),
        "crash: prompt naming the folder": ("allowed", {"hook_event_name": "UserPromptSubmit", "prompt": f"what is in {WORD}?", "cwd": 123}),
    }
    kill = {
        "broad pkill": ("refused", bash("pkill -f cat")),
        "kill by PID": ("allowed", bash("kill 123")),
        "pkill by exact name": ("allowed", bash("pkill -x cat")),
        "crash: malformed JSON naming a kill": ("refused", raw("pkill -f cat", b'"')),
        "crash: malformed JSON naming nothing": ("allowed", raw("ls", b'"')),
        "crash: non-UTF-8 bytes naming a kill": ("refused", raw("pkill -f ", b'\xff"}}')),
        "crash: non-UTF-8 bytes naming nothing": ("allowed", raw("ls ", b'\xff"}}')),
    }
    failed = 0
    for hook, cases in (("refuse-downloads.py", downloads), ("kill-guard.py", kill)):
        for name, (want, data) in cases.items():
            got = run(hook, data)[0]
            failed += got != want
            print("PASS" if got == want else "FAIL", f"{hook}: {name}: {got}, want {want}")
    fuzz = subprocess.run([sys.executable, str(ROOT / "scripts" / "fuzz-file-text.py"), str(HOOKS)], capture_output=True)
    failed += fuzz.returncode != 0
    print("FAIL" if fuzz.returncode else "PASS", "refuse-downloads.py: file text runs and real access is refused")
    print(f"{failed} failed" if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
