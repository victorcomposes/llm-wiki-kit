"""PreToolUse gate on Bash and PowerShell: deny raw shell file searches.

Why (2026-12-08): an agent ran Git's grep.exe from Bash with about 968 expanded file
paths. One path was `shadowcopy-doc.txt`. The endpoint EDR flagged the command line as
T1490 (shadow copy deleted) and the SOC opened an incident. Root CLAUDE.md section 5
already says "Never a raw find/grep/rg sweep". This hook enforces it.

Rule: deny when a command segment STARTS with grep, egrep, fgrep, rg, find or findstr
(any path, with or without .exe). Segments split on `;`, `&&`, `||`, `&` and newline,
outside quotes. A command after a single `|` reads stdin, so it is allowed: the command
before the pipe is still checked (`find x | grep y` is denied because find heads it).
Not denied: `git grep`, Select-String, Get-ChildItem, and text inside quotes or a heredoc
body that merely mentions grep. Leading `sudo`, `env`, `time`, `command`, `&` and VAR=x
words are skipped.

A false deny is worse than a miss, so anything this parser cannot read passes.
Bypass: the file %TEMP%\\claude-shell-search-off-<session_id>.txt allows every call.
"""

import json
import os
import re
import sys
import tempfile

REASON = (
    "Raw shell file search is blocked: long grep/find command lines trip the endpoint "
    "EDR (SOC incident 2026-12-08). Use the Grep or Glob tool, scoped to one folder."
)
SEARCHERS = {"grep", "egrep", "fgrep", "rg", "find", "findstr"}
SKIP = {"sudo", "env", "time", "command", "nohup", "&"}
HEREDOC = re.compile(r"<<-?\s*(?:'([^']+)'|\"([^\"]+)\"|\\?(\w+))")


def deny():
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": REASON,
    }}))
    sys.exit(0)


def segments(cmd):
    """Yield each command segment that does NOT read a pipe, as raw text."""
    out, buf = [], []
    quote = None
    after_pipe = False
    heredocs = []  # terminators waiting for their body
    i, n = 0, len(cmd)

    def flush(next_after_pipe):
        nonlocal buf, after_pipe
        text = "".join(buf).strip()
        if text and not after_pipe:
            out.append(text)
        buf = []
        after_pipe = next_after_pipe

    while i < n:
        c = cmd[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(cmd[i + 1])
                i += 1
            elif c == "`" and quote == '"' and i + 1 < n:
                buf.append(cmd[i + 1])
                i += 1
            elif c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"":
            quote = c
            buf.append(c)
        elif c == "\n":
            flush(False)
            while heredocs:  # skip the body of each pending heredoc
                tag = heredocs.pop(0)
                while i + 1 < n:
                    j = cmd.find("\n", i + 1)
                    line = cmd[i + 1: j if j != -1 else n]
                    i = j if j != -1 else n
                    if line.strip() == tag:
                        break
        elif c == ";":
            flush(False)
        elif c == "&":
            # `2>&1` and `>&2` are redirects, not separators.
            if i > 0 and cmd[i - 1] in "<>":
                buf.append(c)
            elif cmd[i + 1: i + 2] == "&":
                flush(False)
                i += 1
            else:
                flush(False)
        elif c == "|":
            if cmd[i + 1: i + 2] == "|":
                flush(False)
                i += 1
            else:
                flush(True)
        else:
            if c == "<" and cmd[i: i + 2] == "<<" and cmd[i: i + 3] != "<<<":
                m = HEREDOC.match(cmd, i)
                if m:
                    heredocs.append(m.group(1) or m.group(2) or m.group(3))
            buf.append(c)
        i += 1
    flush(False)
    return out


def first_word(text):
    """Return the head word of a segment, after skipped prefixes, or ''."""
    rest = text
    for _ in range(8):
        rest = rest.lstrip()
        if not rest:
            return ""
        if rest[0] in "'\"":
            end = rest.find(rest[0], 1)
            word = rest[1:end] if end != -1 else rest[1:]
            rest = rest[end + 1:] if end != -1 else ""
        else:
            m = re.match(r"[^\s]+", rest)
            word, rest = m.group(0), rest[m.end():]
        low = word.lower()
        if low in SKIP or re.fullmatch(r"[A-Za-z_]\w*=\S*", word):
            continue
        name = re.split(r"[\\/]", low)[-1]
        return name[:-4] if name.endswith(".exe") else name
    return ""


def bypassed(payload):
    sid = re.sub(r"[^\w.-]", "", str(payload.get("session_id") or ""))
    if not sid:
        return False
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir()
    return os.path.isfile(os.path.join(temp, "claude-shell-search-off-%s.txt" % sid))


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return  # never block on a payload we cannot read
    if payload.get("tool_name") not in ("Bash", "PowerShell"):
        return
    cmd = (payload.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return
    if bypassed(payload):
        return
    for seg in segments(cmd):
        if first_word(seg) in SEARCHERS:
            deny()


if __name__ == "__main__":
    main()
