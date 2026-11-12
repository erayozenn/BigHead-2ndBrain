#!/usr/bin/env python3
"""List project hubs that may be out of date. Read-only. Standard library only.

Usage:
  stale_hubs.py --vault <dir> [--days 7] [--today YYYY-MM-DD] [--no-git]

A hub is projects/<name>/<name>.md; hubs with `status: archived` are skipped. For each other hub:
  as_of       first "As of YYYY-MM-DD" in its "## Current state" section, or null
  age_days    today minus as_of
  repo        the local path on its `**Repo.**` line, or null (none, or a URL)
  last_seen   the sha on its "Last seen commit:" text, or null (missing or "none")
  seen_state  repo_state.py's seen_state, or not_checked (no local repo, or --no-git),
              repo_missing (folder gone) or error (git failed, not a repo)
  unseen      commits in last_seen..HEAD when seen_state is ancestor, else null
  head, dirty from repo_state.py (dirty is reported, never a reason)
  reasons     why it is stale, in this order: old (age_days > days), no_as_of, unseen_commits,
              seen_unknown (sha not found or not an ancestor), no_last_seen (repo has commits
              but the hub names none), last_seen_unreadable (repo has commits and the hub has a
              "Last seen commit(s):" label but not one sha right after it), repo_missing,
              repo_error
  stale       reasons is not empty

Prints JSON {today, days, hubs, stale (names), skipped [{name, reason}]}. Exit 0 reported,
1 the vault folder is not readable, 2 bad arguments.

git runs only through repo_state.report, on the repo paths the hubs name. A repo's own config can
still run commands during `git status`, so use this only on a vault whose hubs the user wrote.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import project_pages as pp  # noqa: E402
import repo_state  # noqa: E402
import vault_locate as vl  # noqa: E402

AS_OF_RE = re.compile(r"\bAs of (\d{4}-\d{2}-\d{2})\b")
LAST_SEEN_RE = re.compile(r"Last seen commit:\s*`?([0-9a-fA-F]{7,64}|none)`?", re.IGNORECASE)
LAST_SEEN_LABEL_RE = re.compile(r"Last seen commits?\s*:", re.IGNORECASE)
STATUS_RE = re.compile(r"^status:\s*(\S+)\s*$", re.MULTILINE)
MAX_READ = 256 * 1024


def frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else ""


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def git_state(repo: str, sha: str | None) -> dict:
    """repo_state.report, with its exit-on-failure turned into seen_state 'error'."""
    if not os.path.isdir(repo):
        return {"seen_state": "repo_missing"}
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return repo_state.report(repo, sha, None)
    except (SystemExit, Exception):  # repo_state.fail exits; never let one repo stop the report
        return {"seen_state": "error"}


def check_hub(name: str, path: str, vault: str, today: date, days: int, use_git: bool) -> dict:
    with open(path, "rb") as f:
        text = f.read(MAX_READ).decode("utf-8-sig")  # strict: a damaged hub raises ValueError
    info = vl.read_hub(path)
    current = pp.section(text, "Current state") or ""
    found = AS_OF_RE.search(current)
    as_of = parse_date(found.group(1)) if found else None
    seen_match = LAST_SEEN_RE.search(text)
    last_seen = seen_match.group(1).lower() if seen_match else None
    if last_seen == "none":
        last_seen = None
    repo = info["repo"].replace("\\", "/") if info["repo"] else None

    entry = {
        "name": name,
        "path": os.path.relpath(path, vault).replace(os.sep, "/"),
        "as_of": as_of.isoformat() if as_of else None,
        "age_days": (today - as_of).days if as_of else None,
        "repo": repo,
        "last_seen": last_seen,
        "seen_state": "not_checked",
        "unseen": None,
        "head": None,
        "dirty": None,
    }
    reasons = []
    if as_of is None:
        reasons.append("no_as_of")
    elif entry["age_days"] > days:
        reasons.append("old")

    if repo and use_git:
        state = git_state(repo, last_seen)
        entry["seen_state"] = state["seen_state"]
        entry["head"] = state.get("head")
        entry["dirty"] = state.get("dirty")
        seen = state["seen_state"]
        if seen == "ancestor":
            entry["unseen"] = state["count"]
            if state["count"]:
                reasons.append("unseen_commits")
        elif seen in ("unknown", "not_ancestor"):
            reasons.append("seen_unknown")
        elif seen == "none" and entry["head"]:
            unreadable = not seen_match and LAST_SEEN_LABEL_RE.search(text)
            reasons.append("last_seen_unreadable" if unreadable else "no_last_seen")
        elif seen == "repo_missing":
            reasons.append("repo_missing")
        elif seen == "error":
            reasons.append("repo_error")

    order = ["old", "no_as_of", "unseen_commits", "seen_unknown", "no_last_seen",
             "last_seen_unreadable", "repo_missing", "repo_error"]
    entry["reasons"] = sorted(reasons, key=order.index)
    entry["stale"] = bool(reasons)
    return entry


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise ValueError
    return number


def iso_day(value: str) -> date:
    # Strict YYYY-MM-DD: Python 3.11+ fromisoformat also takes 20260320 and week dates.
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError
    return date.fromisoformat(value)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--vault", required=True)
    parser.add_argument("--days", type=positive, default=7)
    parser.add_argument("--today", type=iso_day)
    parser.add_argument("--no-git", action="store_true")
    args = parser.parse_args(argv)
    vault = vl.from_msys(args.vault)
    if not os.path.isdir(vault):
        print(f"stale_hubs: no such folder: {args.vault}", file=sys.stderr)
        return 1
    today = args.today or date.today()
    hubs, skipped = [], []
    for name, path in vl.list_hubs(vault):
        try:
            with open(path, "rb") as f:
                head = f.read(MAX_READ).decode("utf-8-sig")
            status = STATUS_RE.search(frontmatter(head))
            if status and status.group(1).strip("'\"").lower() == "archived":
                skipped.append({"name": name, "reason": "archived"})
                continue
            hubs.append(check_hub(name, path, vault, today, args.days, not args.no_git))
        except (OSError, ValueError):
            skipped.append({"name": name, "reason": "unreadable"})
    print(json.dumps({
        "today": today.isoformat(),
        "days": args.days,
        "hubs": hubs,
        "stale": [h["name"] for h in hubs if h["stale"]],
        "skipped": skipped,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
