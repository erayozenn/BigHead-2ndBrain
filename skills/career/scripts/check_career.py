#!/usr/bin/env python3
"""Check a wins log and, optionally, CV bullets against it.

Usage:
    check_career.py --wins <wins.md> [--cv <cv.md>] [--vault <dir>]

Wins log: the first Markdown table whose header starts with `id`, columns
    id | date | project | result | baseline → after | skills | evidence
CV: every list item (outside frontmatter, callouts and code fences) is a claim and must cite
one or more wins rows as [W3] or [W3, W7]; every number in it must appear in the cited rows'
date, result or baseline cells. A strong ownership verb (designed, led, built...) the cited rows
do not use gives a `strong_verb` warning.

Prints JSON: {ok, rows, bullets, last_date, next_id, errors, warnings}; exit 0 when there are no
errors, 1 otherwise, 2 on bad arguments. Standard library only.
"""

import argparse
import json
import os
import re
import sys

COLUMNS = ["id", "date", "project", "result", "baseline", "skills", "evidence"]
ID_RE = re.compile(r"^W([1-9]\d*)$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
REF_RE = re.compile(r"\[\s*(W\d+(?:\s*(?:,|\]\s*\[)\s*W\d+)*)\s*\]")
REF_ID_RE = re.compile(r"W\d+")
# A number not glued to a letter, digit, underscore or dot on the left, nor to a letter/digit on the right.
NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])")
BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(\S.*)$")
WORD_RE = re.compile(r"[A-Za-z]+")
# Ownership and scope verbs that often overstate a share of the work. A CV bullet that uses one
# the cited rows do not use gets a warning: the skill then reads the evidence page and keeps or
# softens the word. English only; a heuristic, so a warning, never an error.
STRONG_VERBS = {
    "architect": ["architect", "architects", "architected", "architecting"],
    "build": ["build", "builds", "built", "building"],
    "champion": ["champion", "champions", "championed", "championing"],
    "conceive": ["conceive", "conceives", "conceived", "conceiving"],
    "create": ["create", "creates", "created", "creating"],
    "design": ["design", "designs", "designed", "designing"],
    "devise": ["devise", "devises", "devised", "devising"],
    "direct": ["direct", "directs", "directed", "directing"],
    "found": ["founded", "founding"],
    "head": ["headed", "heading"],
    "invent": ["invent", "invents", "invented", "inventing"],
    "lead": ["lead", "leads", "led", "leading"],
    "orchestrate": ["orchestrate", "orchestrates", "orchestrated", "orchestrating"],
    "originate": ["originate", "originates", "originated", "originating"],
    "own": ["own", "owns", "owned", "owning"],
    "pioneer": ["pioneer", "pioneers", "pioneered", "pioneering"],
    "spearhead": ["spearhead", "spearheads", "spearheaded", "spearheading"],
}
FORM_TO_VERB = {form: verb for verb, forms in STRONG_VERBS.items() for form in forms}


def strong_verbs(text):
    """Return {verb: first word as written} for the strong verbs in text (whole words only).

    A `co-` prefix ("co-designed", "co-led") is the shared, softened form and does not count.
    """
    found = {}
    for m in WORD_RE.finditer(text):
        word = m.group(0)
        if text[max(0, m.start() - 3):m.start()].lower() == "co-":
            continue
        verb = FORM_TO_VERB.get(word.lower())
        if verb and verb not in found:
            found[verb] = word
    return found


def problem(path, line, code, detail):
    return {"where": f"{os.path.basename(path)}:{line}", "code": code, "detail": detail}


def read_lines(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read().splitlines()


def split_row(line):
    """Split a table row on `|`, keeping escaped `\\|` and pipes inside [[...]] in the cell."""
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    cells, cur, depth, i = [], [], 0, 0
    while i < len(text):
        ch = text[i]
        if text.startswith("[[", i):
            depth += 1
            cur.append("[[")
            i += 2
            continue
        if text.startswith("]]", i) and depth:
            depth -= 1
            cur.append("]]")
            i += 2
            continue
        if ch == "\\" and text.startswith("\\|", i):
            cur.append("|")
            i += 2
            continue
        if ch == "|" and not depth:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def numbers(text):
    return set(NUMBER_RE.findall(text))


def link_target(raw):
    target = raw.split("|", 1)[0]
    target = target.split("#", 1)[0]
    return target.strip()


def vault_names(vault):
    names = set()
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            names.add(name.lower())
            if name.lower().endswith(".md"):
                names.add(name[:-3].lower())
    return names


def target_exists(vault, names, target):
    if "/" in target:
        full = os.path.join(vault, *target.split("/"))
        return os.path.isfile(full) or os.path.isfile(full + ".md")
    return target.lower() in names


def parse_wins(path, vault, errors, warnings):
    """Return {id: row dict}; append problems."""
    rows = {}
    try:
        lines = read_lines(path)
    except FileNotFoundError:
        errors.append(problem(path, 0, "file_not_found", path))
        return rows
    start = None
    for n, line in enumerate(lines):
        if line.strip().startswith("|") and split_row(line)[0].lower() == "id":
            start = n
            break
    if start is None:
        errors.append(problem(path, 0, "no_wins_table", "no table whose header starts with `id`"))
        return rows
    names = vault_names(vault) if vault else None
    for n in range(start + 2, len(lines)):
        line = lines[n]
        if not line.strip().startswith("|"):
            break
        lineno = n + 1
        cells = split_row(line)
        if len(cells) != len(COLUMNS):
            errors.append(problem(path, lineno, "bad_columns",
                                  f"{len(cells)} cells, expected {len(COLUMNS)}: {' | '.join(COLUMNS)}"))
            continue
        row = dict(zip(COLUMNS, cells))
        row["line"] = lineno
        rid = row["id"]
        if not ID_RE.match(rid):
            errors.append(problem(path, lineno, "bad_id", f"`{rid}` is not W<number>"))
        elif rid in rows:
            errors.append(problem(path, lineno, "duplicate_id", f"{rid} also on line {rows[rid]['line']}"))
        if not DATE_RE.match(row["date"]):
            errors.append(problem(path, lineno, "bad_date", f"`{row['date']}` is not YYYY-MM-DD"))
        links = LINK_RE.findall(row["evidence"])
        if not links:
            errors.append(problem(path, lineno, "no_evidence", "evidence cell has no [[link]]"))
        elif names is not None:
            for raw in links:
                target = link_target(raw)
                if not target_exists(vault, names, target):
                    errors.append(problem(path, lineno, "evidence_not_found", f"[[{target}]] not in vault"))
        if not numbers(row["result"]) and not numbers(row["baseline"]):
            warnings.append(problem(path, lineno, "no_number", "result has no number (not measurable)"))
        base = row["baseline"]
        if base not in ("", "-", "—") and "→" not in base and "->" not in base:
            warnings.append(problem(path, lineno, "bad_baseline", f"`{base}` should be `before → after` or `-`"))
        if ID_RE.match(rid) and rid not in rows:
            rows[rid] = row
    return rows


def check_cv(path, rows, errors, warnings):
    try:
        lines = read_lines(path)
    except FileNotFoundError:
        errors.append(problem(path, 0, "file_not_found", path))
        return 0
    count, in_front, in_fence = 0, False, False
    for n, line in enumerate(lines):
        lineno = n + 1
        stripped = line.strip()
        if n == 0 and stripped == "---":
            in_front = True
            continue
        if in_front:
            if stripped == "---":
                in_front = False
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        m = BULLET_RE.match(line)
        if not m:
            continue
        count += 1
        text = m.group(1)
        refs = []
        for ref in REF_RE.findall(text):
            refs.extend(REF_ID_RE.findall(ref))
        if not refs:
            errors.append(problem(path, lineno, "no_ref", "bullet cites no wins row like [W3]"))
            continue
        unknown = [r for r in refs if r not in rows]
        if unknown:
            errors.append(problem(path, lineno, "unknown_ref", ", ".join(unknown) + " not in the wins log"))
            continue
        allowed = set()
        for r in refs:
            row = rows[r]
            allowed |= numbers(row["date"].replace("-", " ")) | numbers(row["result"]) | numbers(row["baseline"])
        claim = REF_RE.sub(" ", text)
        missing = sorted(numbers(claim) - allowed)
        if missing:
            errors.append(problem(path, lineno, "number_not_in_row",
                                  f"{', '.join(missing)} not in {', '.join(refs)}"))
            continue
        row_verbs = set()
        for r in refs:
            row_verbs |= set(strong_verbs(rows[r]["result"]))
        unbacked = [word for verb, word in strong_verbs(claim).items() if verb not in row_verbs]
        if unbacked:
            warnings.append(problem(path, lineno, "strong_verb",
                                    f"{', '.join(unbacked)} not in {', '.join(refs)}; "
                                    "check the evidence page for who did that part"))
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a wins log and CV bullets against it.")
    parser.add_argument("--wins", help="wins log Markdown file")
    parser.add_argument("--cv", help="CV draft whose list items must cite wins rows")
    parser.add_argument("--vault", help="vault folder; check that evidence links resolve")
    args = parser.parse_args(argv)
    if not args.wins:
        parser.error("--wins is required")
    errors, warnings = [], []
    rows = parse_wins(args.wins, args.vault, errors, warnings)
    bullets = check_cv(args.cv, rows, errors, warnings) if args.cv else 0
    ids = [int(ID_RE.match(r).group(1)) for r in rows]
    dates = sorted(r["date"] for r in rows.values() if DATE_RE.match(r["date"]))
    out = {
        "ok": not errors,
        "rows": len(rows),
        "bullets": bullets,
        "last_date": dates[-1] if dates else None,
        "next_id": f"W{max(ids) + 1 if ids else 1}",
        "errors": errors,
        "warnings": warnings,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
