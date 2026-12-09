#!/usr/bin/env python3
"""Measure the text every session loads at start from this setup: CLAUDE.md, rules/*.md, memory/MEMORY.md and the
literal `echo` text of the SessionStart and UserPromptSubmit hooks in settings.json; print a table of estimated tokens
per source and, with --base, `PASS` when the total is at most --ratio of the base total, else `FAIL`.

usage: measure-always-loaded.py [--home <dir>] [--claude-md <file>] [--base <dir>] [--ratio <r>]
  --home       folder holding rules/, memory/MEMORY.md and settings.json (default: ~/.claude)
  --claude-md  CLAUDE.md to measure (default: <home>/CLAUDE.md)
  --base       a folder of the same layout, holding CLAUDE.md, read as the base
  --ratio      largest head/base total that passes (default: 0.5)

Tokens are estimated, since no tokenizer is installed: a run of letters counts one token per 4 letters started, each
Hangul syllable, digit run of up to 3 and other non-space character one token. Base and head use the same estimate."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

PIECE = re.compile(r"[A-Za-z]+|[0-9]{1,3}|\S")
ECHO = re.compile(r"^\s*echo\s+'(.*)'\s*$", re.S)


def tokens(text):
    """The estimated token count of text."""
    return sum(math.ceil(len(p) / 4) if p[0].isascii() and p[0].isalpha() else 1 for p in PIECE.findall(text))


def hook_texts(settings):
    """The literal text each SessionStart or UserPromptSubmit `echo` hook adds to the context."""
    try:
        hooks = json.loads(settings.read_text()).get("hooks", {})
    except (OSError, ValueError):
        return []
    found = []
    for event in ("SessionStart", "UserPromptSubmit"):
        for group in hooks.get(event, []):
            for hook in group.get("hooks", []):
                m = ECHO.match(hook.get("command", ""))
                if m:
                    found.append((f"{event} echo", m.group(1)))
    return found


def sources(home, claude_md):
    """Each always-loaded source as (name, text)."""
    found = [("CLAUDE.md", claude_md.read_text())]
    found += [(f"rules/{p.name}", p.read_text()) for p in sorted((home / "rules").glob("*.md"))]
    index = home / "memory" / "MEMORY.md"
    if index.exists():
        found.append(("memory/MEMORY.md", index.read_text()))
    return found + hook_texts(home / "settings.json")


def total(rows):
    return sum(tokens(text) for _, text in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--home", type=Path, default=Path.home() / ".claude")
    parser.add_argument("--claude-md", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--ratio", type=float, default=0.5)
    args = parser.parse_args()
    head = sources(args.home, args.claude_md or args.home / "CLAUDE.md")
    base = sources(args.base, args.base / "CLAUDE.md") if args.base else []
    names = list(dict.fromkeys([n for n, _ in base] + [n for n, _ in head]))
    print("| source | base tokens | head tokens |\n| --- | --- | --- |")
    for name in names:
        b = sum(tokens(t) for n, t in base if n == name)
        h = sum(tokens(t) for n, t in head if n == name)
        print(f"| {name} | {b if base else '-'} | {h} |")
    print(f"| total | {total(base) if base else '-'} | {total(head)} |")
    if not base:
        return 0
    ratio = total(head) / total(base)
    print(f"head/base = {ratio:.3f}, pass at most {args.ratio}")
    print("PASS" if ratio <= args.ratio else "FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
