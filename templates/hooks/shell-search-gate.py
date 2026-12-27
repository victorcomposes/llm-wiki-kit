"""PreToolUse gate on Bash and PowerShell: deny raw shell file searches.

Why (2026-12-08): an agent ran Git's grep.exe from Bash with about 968 expanded file
paths. One path was `shadowcopy-doc.txt`. The endpoint EDR flagged the command line as
T1490 (shadow copy deleted) and the SOC opened an incident. Root CLAUDE.md section 5
already says "Never a raw find/grep/rg sweep". This hook enforces it.

Rule: deny when a command segment STARTS with grep, egrep, fgrep, rg, find or findstr
(any path, with or without .exe). Segments split on `;`, `&&`, `||`, `&` and newline,
outside quotes. A command after a single `|` reads stdin, so it is allowed: the command
before the pipe is still checked (`find x | grep y` is denied because find heads it).
An xargs that runs a search is denied, also after a pipe: it builds the long command line (2026-12-27).
Not denied: `git grep`, Select-String, Get-ChildItem, and text inside quotes or a heredoc
body that merely mentions grep. Leading `sudo`, `env`, `time`, `command`, `&` and VAR=x
words are skipped.

Allowed (VLT-0230, 2026-12-27, Victor): in Bash only, a grep, egrep or fgrep segment
with options from a short list and 1 to 5 files typed by name. No recursion, file pattern,
variable or command substitution, and no word "shadow", which raised the alarm. See named_grep. It is off for a
command that also holds a search this hook never judges (`do grep`, `$(grep`, `xargs grep`).

A false deny is worse than a miss, so anything this parser cannot read passes. The one
exception: a grep segment that named_grep cannot read stays denied.
Bypass: the file %TEMP%\\claude-shell-search-off-<session_id>.txt allows every call.
"""

import json
import os
import re
import sys
import tempfile

REASON = (
    "Raw shell file search is blocked: long grep/find command lines trip the endpoint "
    "EDR (SOC incident 2026-12-08). Use the Grep or Glob tool, scoped to one folder. In Bash, "
    "grep on 1 to 5 files typed by name is allowed in a one-line command: no -r, no file pattern, no variable."
)
SEARCHERS = {"grep", "egrep", "fgrep", "rg", "find", "findstr"}
SKIP = {"sudo", "env", "time", "command", "nohup", "&"}
HEREDOC = re.compile(r"<<-?\s*(?:'([^']+)'|\"([^\"]+)\"|\\?(\w+))")
GREP = re.compile(r"(?:[^=]*[\\/])?[ef]?grep(?:\.exe)?", re.I)  # `[^=]`: not a VAR=x/grep prefix
OPTIONS = re.compile(r"-[nicovlLwxEFPHhqsa]*(?:([ABCme])(.*))?", re.S)
UNTYPED = re.compile(r"[*?\[{$`]")  # refused in a file name, quoted or not
# A search behind `$(`, `do`, `xargs` and the like, which segments() never hands to the rule.
UNJUDGED = re.compile(
    r"(?:\$\(|[(`!]|\{[ \t]|(?:\b(?:do|then|else|if|while|until)|-exec)[ \t])[ \t]*"
    r"(?:(?:\w{1,40}=\S{0,80}|command|env|time)[ \t]+){0,5}"
    r"(?:grep|egrep|fgrep|rg|find)\b")  # same line only: after a newline the segment rule judges it
# Text that can give the grep line more words, or another meaning, than the segment shows. On more than one line bash
# can join lines that segments() splits (an array, `${x:-`, a backslash). "shadow" raised the alarm.
NOT_PLAIN = re.compile(r"[\r\n]|xargs|GREP_OPTIONS|\bfunction\b|\([ \t]*\)|\bhash -p|\bHOME=|shadow", re.I)
# xargs builds the long command line itself, so a search behind it is refused.
XARGS_SEARCH = re.compile(r"(?<![\w.-])(?:[ef]?grep|rg|find|findstr)(?:\.exe)?(?![\w.-])", re.I)
MAX_GREP = 1000  # characters: a long command line is the harm itself
# One piece of a command line, read as bash reads it. Text that no branch matches is refused:
# an open quote, an expansion, an unquoted file pattern or brace, `#`, an operator, a newline.
PIECE = re.compile(
    r"(?P<gap>[ \t]+|\Z)"
    r"|(?P<redir>&>>?|(?:(?<![^ \t])\d+)?(?:>>|>&|<&|<>|>|<(?!<)))"
    r"|'(?P<single>[^']*)'"
    r'|"(?P<double>(?:\\.|\$(?![\w({\[@*#?$!-])|[^"\\$`])*)"'
    r"|\\(?P<escaped>[^\n])"
    r"|(?P<plain>(?:\$(?![\w({\[@*#?$!'\"-])|[^ \t\n'\"\\$`<>&|;(){*?\[#])+)",
    re.S,
)


def deny():
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": REASON,
    }}))
    sys.exit(0)


def segments(cmd):
    """Yield each command segment that does NOT read a pipe, and each xargs, as raw text."""
    out, buf = [], []
    quote = None
    after_pipe = False
    heredocs = []  # terminators waiting for their body
    i, n = 0, len(cmd)

    def flush(next_after_pipe):
        nonlocal buf, after_pipe
        text = "".join(buf).strip()
        if text and (not after_pipe or first_word(text) == "xargs"):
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
            # `2>&1`, `>&2` and `&>file` are redirects, not separators.
            if (i > 0 and cmd[i - 1] in "<>") or cmd[i + 1: i + 2] == ">":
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


def bash_words(seg):
    """(arguments, stdin files) as bash passes them, or None when that is not certain."""
    args, stdin, word, redir, pos = [], [], None, "", 0
    while True:
        m = PIECE.match(seg, pos)
        if not m:
            return None
        kind, text, pos = m.lastgroup, m.group(m.lastgroup), m.end()
        if kind not in ("gap", "redir"):
            if kind == "double":
                text = re.sub(r'\\\n|\\(["\\$`])', r"\1", text)
            word = (word or "") + text
            continue
        if word is not None:
            if not redir:
                args.append(word)
            elif redir.lstrip("0123456789") in ("<", "<>"):
                stdin.append(word)
            word, redir = None, ""
        if kind == "redir":
            if redir:
                return None
            redir = text
        elif not text:  # end of the segment
            return None if redir else (args, stdin)


def named_grep(seg):
    """True for grep, egrep or fgrep with allowed options on 1 to 5 files typed by name."""
    parsed = bash_words(seg)
    if not parsed or not parsed[0] or not GREP.fullmatch(parsed[0][0]):
        return False
    if any("shadow" in word.lower() for word in parsed[0] + parsed[1]):  # the pattern too: the EDR reads the whole line
        return False
    operands, has_e, args = [], False, iter(parsed[0][1:])
    for arg in args:
        if arg == "--":
            operands.extend(args)
        elif arg in ("--color=never", "--color=auto"):
            pass
        elif arg == "-" or not arg.startswith("-"):
            operands.append(arg)
        else:  # grep reads options after file names too, so every word is checked
            m = OPTIONS.fullmatch(arg)
            if not m:
                return False
            flag, value = m.groups()
            if flag:
                value = value or next(args, None)
                if value is None or (flag != "e" and not value.isdigit()):
                    return False
                has_e = has_e or flag == "e"
    files = operands[0 if has_e else 1:] + parsed[1]
    return 1 <= len(files) <= 5 and not any(UNTYPED.search(f) for f in files)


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
    if any(first_word(seg) == "xargs" and XARGS_SEARCH.search(seg) for seg in segments(cmd)):
        deny()
    heads = [seg for seg in segments(cmd) if first_word(seg) in SEARCHERS]
    if not heads:
        return
    # UNJUDGED: else `grep x a; for f in *; do grep x $f` would pass
    if (payload["tool_name"] != "Bash" or NOT_PLAIN.search(cmd.strip()) or UNJUDGED.search(cmd)
            or not all(len(seg) <= MAX_GREP and named_grep(seg) for seg in heads)):
        deny()


if __name__ == "__main__":
    main()
