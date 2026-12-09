#!/usr/bin/env python3
"""Compare the text every session loads at start, CLAUDE.md, rules/*.md, memory/MEMORY.md and the `echo` text of the
SessionStart and UserPromptSubmit hooks in settings.json, against a base copy; print both estimated token totals, then
`PASS` when the head is at most --ratio of the base, else `FAIL`.

usage: measure-always-loaded.py --base <dir> [--home <dir>] [--claude-md <file>] [--ratio <r>]
  --base       a folder holding CLAUDE.md, rules/, memory/MEMORY.md and settings.json, read as the base
  --home       the same layout, read as the head (default: ~/.claude)
  --claude-md  the head's CLAUDE.md (default: <home>/CLAUDE.md)
  --ratio      largest head/base total that passes (default: 0.5)

Tokens are estimated, since no tokenizer is installed: a run of letters counts one token per 4 letters started, each
Hangul syllable, digit run of up to 3 and other non-space character one token."""
import argparse
import json
import math
import re
from pathlib import Path

PIECE = re.compile(r"[A-Za-z]+|[0-9]{1,3}|\S")
ECHO = re.compile(r"echo\s+'(.*)'", re.S)


def tokens(text):
    """The estimated token count of text."""
    return sum(math.ceil(len(p) / 4) if p.isalpha() else 1 for p in PIECE.findall(text))


def loaded(home, claude_md):
    """The estimated tokens of everything a session loads at start from home, with claude_md as its CLAUDE.md."""
    texts = [claude_md.read_text(), (home / "memory" / "MEMORY.md").read_text()]
    texts += [p.read_text() for p in (home / "rules").glob("*.md")]
    hooks = json.loads((home / "settings.json").read_text())["hooks"]
    for event in ("SessionStart", "UserPromptSubmit"):
        texts += [m[1] for group in hooks.get(event, []) for hook in group["hooks"] if (m := ECHO.match(hook.get("command", "")))]
    return sum(tokens(t) for t in texts)


parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
parser.add_argument("--base", type=Path, required=True)
parser.add_argument("--home", type=Path, default=Path.home() / ".claude")
parser.add_argument("--claude-md", type=Path)
parser.add_argument("--ratio", type=float, default=0.5)
args = parser.parse_args()
base = loaded(args.base, args.base / "CLAUDE.md")
head = loaded(args.home, args.claude_md or args.home / "CLAUDE.md")
print(f"base {base} tokens, head {head} tokens, head/base {head / base:.3f}, pass at most {args.ratio}")
print("PASS" if head <= args.ratio * base else "FAIL")
