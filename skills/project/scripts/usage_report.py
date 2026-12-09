#!/usr/bin/env python3
"""How project sessions use their hub, measured from Claude Code transcripts. Read-only, stdlib only.

Usage:
  usage_report.py [--projects-dir <dir>] [--days N] [--since YYYY-MM-DD] [--human] [--names]

Reads the session transcripts `<projects-dir>/<folder>/<session>.jsonl` (default: the `projects`
folder under CLAUDE_CONFIG_DIR, else ~/.claude/projects). Subagent transcripts are not read. A
session counts when the BigHead SessionStart note is in it; the note says whether a hub matched.

For sessions whose note named a hub, after the first note:
  hub_read             a successful Read, or a Grep whose path is the hub (lower bound)
  hub_read_with_shell  also a Bash/PowerShell command naming the hub (upper bound: naming is not reading)
  edited_project       a successful Write/Edit/NotebookEdit outside the vault
  hub_updated          a successful Write/Edit of the hub (the user approved it)
  edited_without_hub_update  edited_project and not hub_updated
  procedure_reminders  shell calls the procedure hook denied with its checklist (WP7)
  reran_after_reminder reminders followed by a shell call of the same kind (push, pr, merge) that
                       ran: exit 0, or a result starting "Exit code N" (the hook let it through and
                       the command failed); the command text may differ
  checklist_answered   reminders followed by such a call of the same kind holding a valid
                       `# bighead-checklist:` line (WP8); answer_n_a / answer_user_ok count its entries
  checklist_refused    reruns the hook refused for a missing or malformed answer line

--days picks transcripts by file time; --since narrows the four procedure counts to reminders and
refusals dated that day (UTC) or later, to measure after a change. A resumed or forked session's
transcript repeats earlier records: each denied call counts once, in the session listed first.

The transcript format is undocumented and may change; lines it cannot read are counted under
`skipped_lines`. Nothing is written anywhere. Output names no project or path unless --names.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import project_pages as pp  # noqa: E402

WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
NOTE_START = "[bighead] "
PROCEDURE_TAG = "[bighead procedures]"
# A failed shell call that ran: Bash and PowerShell results start with its exit code (seen
# 2026-12-10). Hook denials, permission refusals and sandbox blocks never ran.
RAN_RE = re.compile(r"Exit code \d+\b")
MATCH_RE = re.compile(r'^This folder belongs to the project "([^"]+)"\. Hub: (.+)$', re.MULTILINE)
VAULT_RE = re.compile(r"^\[bighead\] Your vault \(second brain\) is at (.+?)\.$", re.MULTILINE)


def norm(path: str) -> str:
    return path.strip().strip('"').replace("\\", "/").rstrip("/").lower()


def default_projects_dir() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return Path(base) / "projects"


def note_text(record: dict) -> str | None:
    att = record.get("attachment")
    if not isinstance(att, dict) or att.get("hookEvent") != "SessionStart":
        return None
    for field in ("stdout", "content"):
        raw = att.get(field)
        if not isinstance(raw, str) or NOTE_START.strip() not in raw:
            continue
        try:
            ctx = json.loads(raw).get("hookSpecificOutput", {}).get("additionalContext", "")
        except (ValueError, AttributeError):
            ctx = raw
        if isinstance(ctx, str) and ctx.startswith(NOTE_START):
            return ctx
    return None


def is_prompt(record: dict) -> bool:
    if record.get("type") != "user" or record.get("isMeta"):
        return False
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        kinds = {c.get("type") for c in content if isinstance(c, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False


def result_text(c: dict) -> str:
    content = c.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(x.get("text", "")) for x in content if isinstance(x, dict))
    return ""


def scan(path: Path, since: str | None = None) -> tuple[dict | None, int]:
    """One session's facts, or None if the BigHead note never appears.

    `since` (YYYY-MM-DD, UTC) keeps only the reminders and refusals whose record is dated that
    day or later; one without a timestamp cannot be placed and is left out. The result also
    holds `_reminders` ({denied call id: {"reran", "answer"}}) and `_refused` (call ids), which
    main() merges so that a reminder copied into a resumed transcript counts once.
    """
    skipped = 0
    s = None
    calls: dict[str, tuple[str, dict]] = {}
    ok: set[str] = set()
    ran: set[str] = set()  # ok, plus shell calls that ran and exited non-zero
    reminded: set[str] = set()
    refused: set[str] = set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except ValueError:
                skipped += 1
                continue
            if not isinstance(rec, dict):
                skipped += 1
                continue
            text = note_text(rec)
            if text is not None:
                if s is None:
                    m = MATCH_RE.search(text)
                    v = VAULT_RE.search(text)
                    kind = "match" if m else ("several" if "Several project hubs" in text else "none")
                    s = {"kind": kind, "project": m.group(1) if m else None,
                         "hub": norm(m.group(2)) if m else None, "vault": norm(v.group(1)) if v else None,
                         "date": str(rec.get("timestamp", ""))[:10], "prompts": 0}
                continue
            if s is None:
                continue
            if is_prompt(rec):
                s["prompts"] += 1
            content = (rec.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue
            for c in content:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_use" and isinstance(c.get("input"), dict):
                    calls[c.get("id", "")] = (c.get("name", ""), c["input"])
                elif c.get("type") == "tool_result":
                    if not c.get("is_error"):
                        ok.add(c.get("tool_use_id", ""))
                        ran.add(c.get("tool_use_id", ""))
                    elif RAN_RE.match(result_text(c)):
                        ran.add(c.get("tool_use_id", ""))
                    elif PROCEDURE_TAG in result_text(c):
                        if since and str(rec.get("timestamp", ""))[:10] < since:
                            continue
                        if "Rerun refused" in result_text(c):
                            refused.add(c.get("tool_use_id", ""))
                        else:
                            reminded.add(c.get("tool_use_id", ""))
    if s is None:
        return None, skipped
    hub, vault = s["hub"], s["vault"]
    read = shell = edited = updated = False
    for tid, (name, inp) in calls.items():
        if tid not in ok:  # counts only with a successful result
            continue
        target = norm(str(inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or ""))
        if name in WRITE_TOOLS:
            if hub and target == hub:
                updated = True
            elif target and not (vault and (target == vault or target.startswith(vault + "/"))):
                edited = True
        elif hub and name in ("Read", "Grep") and target == hub:
            read = True
        elif hub and name in SHELL_TOOLS and hub in norm(str(inp.get("command", ""))):
            shell = True
    order = list(calls)

    def kinds(t: str) -> set[str]:
        cmd = calls[t][1].get("command")
        return set(pp.kinds_in(cmd)) if calls[t][0] in SHELL_TOOLS and isinstance(cmd, str) else set()

    # A rerun is a later shell call with a reminded kind that ran (2026-12-10: one passed the hook,
    # then failed on a file the denied call would have written); Claude often edits the
    # command text in between (2026-11-10 finding), so exact text is not required. An answer
    # is such a call holding a valid line: a valid line on another kind's command answers that
    # kind's reminder, not this one (2026-11-13 finding).
    reminders: dict[str, dict] = {}
    for tid in reminded:
        if tid not in calls:
            continue
        want = kinds(tid)
        later = [t for t in order[order.index(tid) + 1:] if t in ran and want & kinds(t)]
        answer = None
        for t in later:
            a = pp.parse_answer(calls[t][1]["command"], None)
            if a["ok"]:
                answer = {"call": t, "n_a": a["n_a"], "user_ok": a["user_ok"]}
                break
        reminders[tid] = {"reran": bool(later), "answer": answer}
    s.update(hub_read=read, hub_read_with_shell=read or shell, edited_project=edited, hub_updated=updated,
             _reminders=reminders, _refused=refused)
    return s, skipped


def merge_reminders(sessions: list[dict]) -> tuple[dict, set]:
    """Reminders and refusals of several sessions, each denied call counted once.

    A resumed or forked session's transcript repeats the earlier records with the same call
    ids; the copy that saw a rerun or an answer wins.
    """
    merged: dict[str, dict] = {}
    refused: set[str] = set()
    for s in sessions:
        refused |= s["_refused"]
        for tid, r in s["_reminders"].items():
            m = merged.setdefault(tid, {"reran": False, "answer": None})
            m["reran"] = m["reran"] or r["reran"]
            m["answer"] = m["answer"] or r["answer"]
    return merged, refused


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--projects-dir", type=Path, default=None)
    ap.add_argument("--days", type=int, default=14, help="only transcripts changed in the last N days; 0 = all")
    ap.add_argument("--human", action="store_true", help="a readable table instead of JSON")
    ap.add_argument("--names", action="store_true", help="show project names (check before sharing)")
    ap.add_argument("--since", default=None, metavar="YYYY-MM-DD",
                    help="count only procedure reminders and refusals dated that day (UTC) or later")
    args = ap.parse_args()
    if args.since is not None:
        try:
            if date.fromisoformat(args.since).isoformat() != args.since:
                raise ValueError
        except ValueError:
            sys.exit(f"--since must be a date as YYYY-MM-DD, got: {args.since}")
    root = args.projects_dir or default_projects_dir()
    if not root.is_dir():
        sys.exit(f"no transcript folder: {root}")
    cutoff = time.time() - args.days * 86400 if args.days > 0 else None

    sessions, scanned, skipped = [], 0, 0
    seen: set[str] = set()
    for path in sorted(root.glob("*/*.jsonl")):
        if cutoff is not None and path.stat().st_mtime < cutoff:
            continue
        scanned += 1
        s, bad = scan(path, args.since)
        skipped += bad
        if s is not None:
            # A session's row counts the reminders first seen in it (see merge_reminders).
            s["procedure_reminders"] = len(set(s["_reminders"]) - seen)
            seen |= set(s["_reminders"])
            sessions.append(s)

    notes = {k: sum(1 for s in sessions if s["kind"] == k) for k in ("match", "none", "several")}
    match = [s for s in sessions if s["kind"] == "match"]
    reminders, refused = merge_reminders(match)
    answers = {r["answer"]["call"]: r["answer"] for r in reminders.values() if r["answer"]}
    summary = {
        "count": len(match),
        "hub_read": sum(s["hub_read"] for s in match),
        "hub_read_with_shell": sum(s["hub_read_with_shell"] for s in match),
        "edited_project": sum(s["edited_project"] for s in match),
        "hub_updated": sum(s["hub_updated"] for s in match),
        "edited_without_hub_update": sum(s["edited_project"] and not s["hub_updated"] for s in match),
        "procedure_reminders": len(reminders),
        "reran_after_reminder": sum(r["reran"] for r in reminders.values()),
        "checklist_refused": len(refused),
        "checklist_answered": sum(1 for r in reminders.values() if r["answer"]),
        "answer_n_a": sum(a["n_a"] for a in answers.values()),
        "answer_user_ok": sum(a["user_ok"] for a in answers.values()),
    }
    rows = [{"date": s["date"], "kind": s["kind"], "prompts": s["prompts"],
             **{k: s[k] for k in ("hub_read", "hub_read_with_shell", "edited_project", "hub_updated",
                                  "procedure_reminders")},
             **({"project": s["project"]} if args.names else {})} for s in sessions]

    if not args.human:
        print(json.dumps({"days": args.days, "since": args.since, "sessions_scanned": scanned,
                          "skipped_lines": skipped, "notes": notes, "match_sessions": summary,
                          "sessions": rows}, indent=2, ensure_ascii=False))
        return
    print(f"Transcripts scanned: {scanned} (last {args.days} days)" if args.days else
          f"Transcripts scanned: {scanned} (all)")
    print(f"BigHead note: hub matched {notes['match']}, no hub {notes['none']}, several {notes['several']}")
    if match:
        print(f"Hub matched ({summary['count']}): read {summary['hub_read']} "
              f"(with shell {summary['hub_read_with_shell']}); edited project files {summary['edited_project']}; "
              f"hub updated {summary['hub_updated']}; edited without hub update {summary['edited_without_hub_update']}; "
              f"procedure reminders{' since ' + args.since if args.since else ''} "
              f"{summary['procedure_reminders']} (rerun {summary['reran_after_reminder']}, "
              f"answered {summary['checklist_answered']}, refused reruns {summary['checklist_refused']}, "
              f"n/a {summary['answer_n_a']}, user ok {summary['answer_user_ok']})")
    yn = lambda b: "yes" if b else "-"  # noqa: E731
    for r in rows:
        name = f"  {r['project']}" if args.names and r.get("project") else ""
        print(f"{r['date']}  {r['kind']:<7} prompts {r['prompts']:>3}  read {yn(r['hub_read']):<3} "
              f"edited {yn(r['edited_project']):<3} hub updated {yn(r['hub_updated']):<3} "
              f"reminders {r['procedure_reminders']}{name}")
    if skipped:
        print(f"Skipped unreadable lines: {skipped}")


if __name__ == "__main__":
    main()
