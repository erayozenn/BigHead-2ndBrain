"""Read project pages: a `## section` body and the due dates on a hub's Next step lines.

Due dates use the Obsidian Tasks format: `📅 YYYY-MM-DD` on a step line. Only the hub's
`## Next step` section counts; a done task (`- [x]`) and an invalid date are ignored.

Also shared by the procedures hook and usage_report.py: the kinds of reminded shell commands
(`kinds_in`), checklist item counts and the `# bighead-checklist:` answer line (`parse_answer`).

Standard library only; Python 3.10+.
"""

from __future__ import annotations

import os
import re
from datetime import date

DUE_WINDOW = 7    # days ahead that count as near
MAX_STEP = 80     # characters of step text kept

FENCE_RE = re.compile(r"^(```|~~~)")
DUE_RE = re.compile("\U0001F4C5️?\\s*(\\d{4}-\\d{2}-\\d{2})")
MARKER_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+(?:\[ \]\s+)?")
DONE_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+\[[xX]\]")


def _prose_lines(text: str) -> list[str]:
    """Lines outside fenced code blocks, without line endings."""
    out, fenced = [], False
    for line in text.splitlines():
        if FENCE_RE.match(line.strip()):
            fenced = not fenced
            continue
        if not fenced:
            out.append(line)
    return out


def section(text: str, heading: str) -> str | None:
    """Body of the first `## <heading>` section (outside code), or None if there is none."""
    body, inside = [], False
    for line in _prose_lines(text):
        if re.match(r"^##\s", line):
            if inside:
                break
            inside = line[2:].strip() == heading
            continue
        if inside:
            body.append(line)
    return "\n".join(body) if inside else None


# --- reminded shell commands and the checklist answer line (procedures hook, usage report) ---

DOUBLE_QUOTED = re.compile(r'"(?:\\.|[^"\\])*"')
HEREDOC = re.compile(r"""<<-?[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|\\?([A-Za-z_][\w.-]*))""")
SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
SEPARATORS = re.compile(r"&&|\|\||[;|&\n]")
ENV_PREFIX = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")
GIT_PUSH = re.compile(r"^git(?:\s+(?:-C|-c)\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+push(?:\s|$)")
GH_PR = re.compile(r"^gh(?:\s+(?:-R|--repo)\s+\S+)?\s+pr\s+(create|merge)(?:\s|$)")
ITEM_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+\S")
ANSWER_RE = re.compile(r"#[ \t]*bighead-checklist:[ \t]*([^\n]*)", re.IGNORECASE)
ENTRY_RE = re.compile(r"^(?:\d+[.):]?\s+)?(done|not done|n/a|user ok)\s*(?::\s*(.*)|\((.*)\))?$",
                      re.IGNORECASE)


HERE_STRING = re.compile(r"""@(['"])[ \t]*\r?\n""")


def _feeds_shell(simple_command: str) -> bool:
    """True when a simple command may run a shell, so its heredoc body is code, not data.

    Any word naming a shell counts, so `sudo bash`, `env A=1 sh -s` and `sudo -u x bash` do too;
    reading data as code only reminds or denies once more, the safe side for both hooks.
    """
    for word in simple_command.split():
        name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if (name[:-4] if name.endswith(".exe") else name) in SHELLS:
            return True
    return False


def _piped_to_shell(rest_of_line: str) -> bool:
    """True when the text after a heredoc operator pipes into a shell (`cat <<EOF | bash`)."""
    return any(_feeds_shell(part) for part in rest_of_line.split("|")[1:])


def shell_code(command: str, quoted: list[str] | None = None) -> str:
    """The command with quoted text emptied and comments and heredoc bodies removed.

    With a `quoted` list, each quoted span becomes `'<n>'` instead of `''` and its text (quotes
    removed) is appended to the list as item n, so a caller can read a quoted path back.

    One pass in shell order, so an apostrophe in a comment or a heredoc body cannot pair with a
    later one and hide the commands between them (real use 2026-11-12/13). A `#` starts a comment
    only at the start of a word. A heredoc body is data unless the heredoc feeds a shell
    (`bash <<EOF`, `sudo sh <<EOF`, `cat <<EOF | bash`). A PowerShell here-string (`@'` or `@"`
    at a line end, closed by `'@` or `"@` at a line start) is quoted text. A quote that never
    closes is kept as a plain character, so what follows stays visible. A backslash before a newline does not join the lines: in PowerShell a path
    may end in a backslash, and reading one command too many only reminds once more.
    A text heuristic for Bash and PowerShell, not a parser.
    """
    def blank(text: str) -> str:
        if quoted is None:
            return "''"
        quoted.append(text)
        return f"'{len(quoted) - 1}'"

    out: list[str] = []
    current: list[str] = []   # the simple command being read, for _feeds_shell
    pending: list[tuple[str, int]] = []   # (terminator, end of operator) of heredocs on this line
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if ch == "\n":
            line_end = i
            out.append(ch)
            current = []
            i += 1
            for word, start in pending:
                if _piped_to_shell(command[start:line_end]):
                    continue   # body is code: read it like any other line
                while i < n:
                    end = command.find("\n", i)
                    line = command[i:end if end != -1 else n]
                    i = end + 1 if end != -1 else n
                    if line.strip() == word:
                        break
            pending = []
            continue
        if ch == "\\" and i + 1 < n and command[i + 1] != "\n":
            out.append(command[i:i + 2])
            current.append(command[i:i + 2])
            i += 2
            continue
        if ch == "@":
            m = HERE_STRING.match(command, i)
            close = command.find("\n" + m.group(1) + "@", m.end() - 1) if m else -1
            if close != -1:
                token = blank(command[m.end():close])
                out.append(token)
                current.append(token)
                i = close + 3
                continue
        elif ch == "'":
            end = command.find("'", i + 1)
            if end != -1:
                token = blank(command[i + 1:end])
                out.append(token)
                current.append(token)
                i = end + 1
                continue
        elif ch == '"':
            m = DOUBLE_QUOTED.match(command, i)
            if m:
                token = blank(m.group(0)[1:-1])
                out.append(token)
                current.append(token)
                i = m.end()
                continue
        elif ch == "#" and (i == 0 or command[i - 1] in " \t\n;&|("):
            end = command.find("\n", i)
            i = end if end != -1 else n
            continue
        elif ch == "<" and command.startswith("<<<", i):
            out.append("<<<")
            i += 3
            continue
        elif ch == "<" and command.startswith("<<", i):
            m = HEREDOC.match(command, i)
            if m:
                if not _feeds_shell("".join(current)):
                    pending.append((m.group(1) or m.group(2) or m.group(3), m.end()))
                i = m.end()
                continue
        out.append(ch)
        if ch in ";&|":
            current = []
        else:
            current.append(ch)
        i += 1
    return "".join(out)


CD_WORDS = ("cd", "chdir", "pushd", "set-location", "sl", "push-location")
PLACEHOLDER = re.compile(r"'(\d+)'")


def _literal(word: str, quoted: list[str]) -> str | None:
    """A word with its quoted parts put back, or None when the shell would expand it."""
    try:
        text = PLACEHOLDER.sub(lambda m: quoted[int(m.group(1))], word)
    except IndexError:  # not one of ours: unknown, so the caller still reminds
        return None
    return None if any(c in text for c in "$`") else text


def _change_folder(cwd: str | None, path: str | None) -> str | None:
    if cwd is None or path is None or path == "-":
        return None
    from vault_locate import from_msys
    path = from_msys(os.path.expanduser(path))
    if re.fullmatch(r"[A-Za-z]:", path):  # Git Bash `/c` is the drive root, not drive-relative `c:`
        path += os.sep
    return os.path.normpath(os.path.join(cwd, path))


def _cd_target(words: list[str], quoted: list[str]) -> str | None:
    """The folder a cd / Set-Location / pushd word list names; `~` when it names none."""
    args = [w for w in words[1:] if not (w.startswith("-") and w != "-")]
    return _literal(args[0], quoted) if args else "~"


def kind_targets(command: str, base: str | None) -> list[tuple[str, str | None]]:
    """(kind, folder) for each reminded command (push, pr, merge) in a shell command line, in order.

    The folder starts at `base` and follows `cd`, `Set-Location` (`sl`), `pushd` and `chdir`
    earlier in the command and `git -C` in the command itself. It is None when the shell would
    expand the path (`$VAR`, `$(...)`, backticks), for `cd -`, or when base is None. A text
    heuristic like `shell_code`: a subshell's `cd` is not undone at its closing parenthesis.
    """
    quoted: list[str] = []
    code = shell_code(command, quoted)
    cwd = base
    found = []
    for segment in SEPARATORS.split(code):
        segment = ENV_PREFIX.sub("", segment.strip().lstrip("(").rstrip(")").strip())
        words = segment.split()
        if not words:
            continue
        if words[0].lower() in CD_WORDS:
            cwd = _change_folder(cwd, _cd_target(words, quoted))
            continue
        kind, here = None, cwd
        if GIT_PUSH.match(segment):
            kind = "push"
            for flag, value in zip(words[1:], words[2:]):
                if value == "push":
                    break
                if flag == "-C":
                    here = _change_folder(here, _literal(value, quoted))
        else:
            m = GH_PR.match(segment)
            if m:
                kind = "pr" if m.group(1) == "create" else "merge"
        if kind:
            found.append((kind, here))
    return found


def kinds_in(command: str) -> list[str]:
    """Kinds of reminded commands (push, pr, merge) in a shell command line, in order, no repeats."""
    found = []
    for kind, _ in kind_targets(command, None):
        if kind not in found:
            found.append(kind)
    return found


def count_items(body: str) -> int:
    """Top-level list lines (`-`, `*`, `+`, `1.`, `1)`) of a checklist body, outside code."""
    return sum(1 for line in _prose_lines(body) if ITEM_RE.match(line))


def _split_entries(line: str) -> list[str]:
    """Split an answer line at `;`, except inside parentheses (WP8 finding 4: 2 of 8 real answers
    put a `;` in a note). With unbalanced parentheses, split at every `;`, so an unclosed `(`
    cannot swallow the entries after it."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(line):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return line.split(";")
        elif ch == ";" and depth == 0:
            parts.append(line[start:i])
            start = i + 1
    if depth != 0:
        return line.split(";")
    parts.append(line[start:])
    return parts


def parse_answer(command: str, expected: int | None) -> dict:
    """Check the `# bighead-checklist:` line of a command.

    `expected` is the item count (0 means at least one entry; None skips the count check).
    An entry's text follows a colon or sits in parentheses: `done (tests pass)`, `n/a (dry run)`.
    Entries are separated by `;`; a `;` inside balanced parentheses belongs to the note.
    Returns {"ok", "problem", "entries", "done", "n_a", "user_ok"}; problem is "" or one of
    "missing", "entry" (unknown entry, or n/a / user ok without text), "not done", "count".
    """
    out = {"ok": False, "problem": "", "entries": 0, "done": 0, "n_a": 0, "user_ok": 0}
    m = ANSWER_RE.search(command)
    if not m:
        out["problem"] = "missing"
        return out
    entries = [e.strip() for e in _split_entries(m.group(1)) if e.strip()]
    out["entries"] = len(entries)
    for entry in entries:
        em = ENTRY_RE.match(entry)
        if not em:
            out["problem"] = "entry"
            return out
        status, text = em.group(1).lower(), (em.group(2) or em.group(3) or "").strip()
        if status == "not done":
            out["problem"] = "not done"
            return out
        if status == "done":
            out["done"] += 1
        elif not text:
            out["problem"] = "entry"
            return out
        else:
            out["n_a" if status == "n/a" else "user_ok"] += 1
    if expected is not None and len(entries) != max(expected, 1):
        out["problem"] = "count"
        return out
    if not entries:
        out["problem"] = "count"
        return out
    out["ok"] = True
    return out


# Command kind -> words a `### Before ...` heading may name, best first.
CHECKLIST_WORDS = {
    "pr": ("pr", "pull request"),
    "push": ("push", "pr", "pull request"),
    "merge": ("merge", "merging", "release"),
}


def checklist(overview_text: str, kind: str) -> tuple[str, str] | None:
    """(heading, body) of the `### Before ...` subsection of `## Procedures` for a command kind.

    `push` falls back to the PR list; `merge` takes a merge, then a release list. None when the
    kind is unknown, there is no matching subsection or its body is empty.
    """
    body = section(overview_text, "Procedures")
    words = CHECKLIST_WORDS.get(kind)
    if body is None or not words:
        return None
    subs, current = [], None
    for line in body.splitlines():
        if re.match(r"^###\s", line):
            current = [line[3:].strip(), []]
            subs.append(current)
        elif current is not None:
            current[1].append(line)
    for word in words:
        pattern = re.compile(rf"^before\s+(?:(?:a|an|the)\s+)?{re.escape(word)}\b", re.IGNORECASE)
        for heading, lines in subs:
            if pattern.match(heading):
                text = "\n".join(lines).strip()
                return (heading, text) if text else None
    return None


def due_items(hub_text: str, today: date, window: int = DUE_WINDOW) -> list[dict]:
    """Next step items that are overdue or due within `window` days, oldest date first.

    Each item: {"step": text without marker and date, "date": "YYYY-MM-DD", "days": int},
    where days < 0 means overdue.
    """
    body = section(hub_text, "Next step")
    if not body:
        return []
    items = []
    for line in body.splitlines():
        match = DUE_RE.search(line)
        if not match or DONE_RE.match(line):
            continue
        try:
            due = date.fromisoformat(match.group(1))
        except ValueError:
            continue
        days = (due - today).days
        if days > window:
            continue
        step = MARKER_RE.sub("", DUE_RE.sub("", line)).strip()
        step = re.sub(r"\s{2,}", " ", step)
        if len(step) > MAX_STEP:
            step = step[:MAX_STEP - 3].rstrip() + "..."
        items.append({"step": step, "date": due.isoformat(), "days": days})
    items.sort(key=lambda i: i["date"])
    return items


def due_phrase(days: int) -> str:
    if days < 0:
        return f"overdue by {-days} day{'s' if days != -1 else ''}"
    if days == 0:
        return "due today"
    return f"in {days} day{'s' if days != 1 else ''}"
