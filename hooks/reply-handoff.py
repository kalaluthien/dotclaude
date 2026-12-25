#!/usr/bin/env python3
"""Stop hook: block a final reply that hands the owner a command to run (a `! <command>` line, or "run `x`" beside a
code span) when no tool call of the turn was refused, since a tool the session holds can run it. The block repeats once
at most: a second stop (`stop_hook_active`), a refusal earlier in the turn, a compaction inside it included, or any error passes. A match passes when its own
sentence only reports a run, done or not done: it ends in a past tense or a copula and
holds no request or question word, since another sentence that hands a command over has its own match; so does the session's own
돌려 보니 or 돌려 보지 않습니다 told in the present tense. A sentence
naming a code span beside a run, type or paste verb is a hand-off when it is no such report and holds a request word
or ends in an imperative. A quoted request that the words after it quote passes, a sentence asking leave to act hands
nothing over, and a reply naming a step on another machine or device no tool of the session reaches passes whole."""
import json
import re
import sys

CODE = r"```.*?```|`[^`\n]+`"
BANG = re.compile(r"^[ \t]*(?:`+[ \t]*)?!\s+[\w./~$-]", re.M)
ASK = re.compile(
    r"(?:실행|입력|붙여\s*넣|돌려)\s*(?:해|하)\s*(?:주|보(?!니)|시|세|십|줄|달)|붙여\s*넣(?:(?:으|어)?\s*(?:세|시|십|주)|어(?=\s*[.!]|\s*$)|기\s*바)|직접\s*(?:실행|입력)|돌려\s*(?:보|봐)|실행하면\s*됩"
    r"|\b(?:please\s+run|you\s+(?:can|could|need\s+to|must|should)\s+run|run\s+(?:this|the\s+following|it)\s+(?:yourself|command))\b"
    r"|\b(?:run|execute)\s+(?:this|that|these|the\s+following)\b|^[ \t]*run:[ \t]*$|\b(?:run|execute|paste|type)\s+`",
    re.I | re.M,
)
VERB = re.compile(r"실행|입력|붙여\s*넣|돌려|돌리|타이핑|(?<![고닫바펼거])쳐")
# A step on another machine or device is one no tool of this session can run, so handing it over is no lapse.
UNREACHABLE = re.compile(
    r"다른\s*(?:컴퓨터|기기|장치|맥|머신|PC|노트북)|(?:도구|세션)[이가]?\s*(?:닿|접근할\s*수)\s*(?:지\s*않|없|을\s*수\s*없)|닿을\s*세션이\s*없"
    r"|\b(?:another|other)\s+(?:computer|machine|device|host|laptop)|no\s+(?:tool|session)\s+(?:here\s+)?(?:can\s+)?reach",
    re.I,
)
# Asking leave to act ("고쳐도 될까요?") hands no command over.
PERMISSION = re.compile(r"(?:어|아|여|해|워)도\s*(?:될|되|괜찮)\S*\s*[?？]?\s*$|\b(?:may|shall|should)\s+I\b", re.I)
# Narrow allow forms: a reply they do not name stays blocked.
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’')
# After a quote, or a list of quotes: words that quote it, or a particle that needs a report or a leave question.
MARKER = re.compile(r"(?:(?:이?나|와|과|,)?\s*§+)*(?:처럼|같은|(?:이)?라[는고]|(?P<particle>[는가])(?=\s))")
# The session's own act asked for, and the only run words such a question may hold beside quotes and code.
LEAVE = re.compile(r"(?:전달할|고칠|드릴)까요[?？][\s*_)]*$")
OWN_RUN = re.compile(r"(?:실행해|입력해|돌려)\s*드릴까요|입력[을이]\s*통과")
ASKING = re.compile(
    r"주세|주시|주십|줘|드립|드려|부탁|바랍|세요|셔요|십시|시기|하시|하셔|셔야|보시|해\s*주|면\s*됩|야\s*합니|시겠|나요|까요|권장|권합|추천|볼\s*것|할\s*것|하는\s*것을|[?？]"
    r"|\b(?:please|you|your)\b",
    re.I,
)
LABEL = re.compile(r"(?:실행|입력|붙여\s*넣기)\s*[:!]")
IMPERATIVE = re.compile(r"(?:어|아|려|라|줘|봐|해|요|시다|바람)[\s.!]*$")
CLOSED = re.compile(r"([가-힣])(습니|니)?다[\s.!:;,)]*$")
# The session's own run told in the present tense: what it showed, or that none is made.
OWN_REPORT = re.compile(r"돌려\s*보(?:니(?=[\s,])|지\s*않습니다(?!\w))")
# A step named after it: another run, which the noun 입력 alone does not name, a need or an advice.
NEXT_STEP = re.compile(r"필요|터미널|직접|차례|좋습|낫습|(?!입력(?!\s*[하해할한]))(?:" + VERB.pattern + ")")
REFUSED = re.compile(r"denied|blocked|refused|not allowed|hook error|disabled|no such tool|requires approval|rejected|doesn't want to proceed|not permitted", re.I)
INJECTED = re.compile(r"<(system-reminder|command-[\w-]+|task-notification|local-command-[\w-]+)>.*?</\1>", re.S)
REASON = (
    "Your reply hands the owner a command to run, but no tool call this turn was refused: {shown}. "
    "Run the step now with a tool you hold, then report the result; hand over a command only after a tool refuses it, "
    "naming the refusal."
)


def blocks(content):
    return content if isinstance(content, list) else [{"type": "text", "text": content or ""}]


def refused_this_turn(lines):
    """True when a tool result after the latest typed user message is an error that reads as a refusal; a compaction's
    summary is no typed message, so a refusal before it still counts."""
    refused = False
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        content = blocks((entry.get("message") or {}).get("content")) if isinstance(entry, dict) else []
        if entry.get("type") != "user":
            continue
        results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]
        if results:
            for b in results:
                text = json.dumps(b.get("content"), ensure_ascii=False)
                refused = refused or bool(b.get("is_error") and REFUSED.search(text))
            continue
        typed = INJECTED.sub("", "".join(b.get("text", "") for b in content if isinstance(b, dict))).strip()
        if typed and not entry.get("isMeta") and not entry.get("isCompactSummary") and not typed.startswith("[Request interrupted"):
            refused = False
    return refused


def closed(line):
    """True when the line ends as a statement of something done: a past tense or a copula."""
    end = CLOSED.search(line)
    if not end:
        return False
    last, polite = end.groups()
    if polite == "니":
        return last == "입"
    return last in "이없" or (ord(last) - 0xAC00) % 28 == 20


def sentence(reply, at, code):
    """The sentence of the reply holding position `at`: a stop counts only outside a code span and before a space or
    the end, so `a.py` or v0.20.1 splits nothing."""
    masked = code.sub(lambda span: "x" * len(span.group()), reply)
    stops = [stop.end() for stop in re.finditer(r"[.!?？](?=\s|$)|\n", masked)]
    start = max([end for end in stops if end <= at], default=0)
    end = min([end for end in stops if end > at], default=len(reply))
    return reply[start:end]


def reports(text, code):
    """Whether a sentence only reports: closed in a past tense or a copula, with no request or question word; 직접
    there says who ran it, since the closed ending already rules out a request."""
    prose = code.sub("", text)
    return closed(prose.strip(" \t-*>:;,()")) and not ASKING.search(prose)


def own_report(reply, at, code):
    """Whether position `at` opens the session's own run in a sentence that only tells it: closed in a polite present,
    with no request word and no step named after it."""
    own = OWN_REPORT.match(reply, at)
    if not own:
        return False
    prose = code.sub("", sentence(reply, at, code)).strip(" \t-*>:;,()")
    end = CLOSED.search(prose)
    return bool(end and end.group(2)) and not ASKING.search(prose) and not NEXT_STEP.search(prose.rpartition(own.group())[2])


def leave(prose):
    """Whether a sentence only asks leave for the session's own act."""
    end = LEAVE.search(prose)
    if not end or ASKING.search(prose[: end.start()]):
        return False
    return all(OWN_RUN.match(prose, run.start()) for run in VERB.finditer(prose))


def asks(text, code):
    """Whether a sentence's own words, outside code spans, hand a command over."""
    prose = code.sub("", text).strip(" \t-*>:;,()")
    if PERMISSION.search(prose) or leave(prose):
        return False
    return bool(ASKING.search(prose) or IMPERATIVE.search(prose) or LABEL.search(text))


def mentioned(reply, at, code):
    """Whether position `at` lies in quotation marks that words right after them quote, in a sentence that asks
    nothing itself."""
    masked = code.sub(lambda span: "_" * len(span.group()), reply)
    bare, close = reply, None
    for quote in QUOTED.finditer(masked):
        start, end = quote.span()
        bare = bare[:start] + "§" * (end - start) + bare[end:]
        if start < at < end:
            close = end
    marker = close and MARKER.match(bare, close)
    if not marker:
        return False
    text = sentence(bare, at, code)
    if marker["particle"] and not (reports(text, code) or leave(code.sub("", text))):
        return False
    return not asks(text, code)


def handoff(reply):
    """The first span of the reply that hands over a command, else None."""
    code = re.compile(CODE, re.S)
    found = BANG.search(reply)
    if found:
        return reply[found.start():].strip().splitlines()[0][:80]
    for m in ASK.finditer(reply):
        if reports(sentence(reply, m.start(), code), code) or mentioned(reply, m.start(), code) or own_report(reply, m.start(), code):
            continue
        if code.search(reply[max(0, m.start() - 200):m.end() + 200]):
            return reply[max(0, m.start() - 20):m.end() + 40].strip().replace("\n", " ")
    for m in VERB.finditer(reply):
        text = sentence(reply, m.start(), code)
        if not code.search(text) or reports(text, code) or mentioned(reply, m.start(), code):
            continue
        if asks(text, code):
            return text.strip().replace("\n", " ")[:120]
    return None


def main():
    try:
        event = json.load(sys.stdin)
        if event.get("stop_hook_active"):
            return
        reply = event.get("last_assistant_message") or ""
        shown = handoff(reply)
        if not shown or UNREACHABLE.search(reply):
            return
        with open(event["transcript_path"], encoding="utf-8") as transcript:
            if refused_this_turn(transcript):
                return
    except Exception:
        return
    print(json.dumps({"decision": "block", "reason": REASON.format(shown=f"“{shown}”")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
