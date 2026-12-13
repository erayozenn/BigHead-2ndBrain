# Architecture

## Two repos: engine and content

| | Engine (this repo) | Content (your vault) |
|---|---|---|
| What | Claude Code plugin: skills, hooks, templates | Your notes, sources and wiki |
| Visibility | Public, MIT | Private, always |
| Updates | `claude plugin update bighead@bighead`, when `version` changes | You and Claude, every day |

Personal content never enters the engine repo, so the engine can be public without risk.

## Vault layers (Karpathy's LLM Wiki pattern)

```
raw/        immutable sources (papers, articles, transcripts, web clips) — read, never modified
wiki/       pages Claude writes and maintains: sources/, concepts/, entities/, syntheses/
CLAUDE.md   the schema: map + rules, kept short
```

Human-written notes live outside the wiki (`notes/`, `author: me`) and are never edited by Claude.
Project and life-management notes live in `projects/` and `areas/`.

## Operations

- **Ingest** — one source at a time: classify by type, discuss with the user, pass the
  compile-value gate (a page only if it adds lasting synthesis), update related pages
  (read budget: 5), update index, log and hot cache.
  Video transcripts (`skills/ingest/scripts/transcript.py`, stdlib; tests: `python -m unittest
  discover skills/ingest/scripts/tests`): subtitles only, no speech-to-text. `pick` chooses a track
  from yt-dlp metadata (manual in the spoken language, else automatic `-orig`; another language
  only on request, marked machine-translated when automatic); the skill runs the optional yt-dlp,
  the script never fetches. `clean` turns VTT, SRT or pasted text into `[hh:mm:ss]` paragraphs of
  about 30 s. Rolling automatic captions are merged by word overlap only when recognised (inline
  timing tags, or more than half of the cues start with the previous cue's tail of two or more
  words, and then only overlaps of two or more words, or of a whole cue, merge); other captions
  lose only exact
  consecutive repeats, so a real repetition survives. A word that by chance equals the end of the
  previous line in rolling captions is dropped (rare; accepted).
- **Query** — hot cache → index → pages, within a read budget (Quick 12 KiB / Standard 48 KiB /
  Deep 128 KiB). If the wiki is insufficient, say so, then read raw sources.
- **Lint** — report first, fix after approval: contradictions, freshness violations, orphans,
  broken links, duplicate names, missing frontmatter or summaries, oversized hot cache or index.

## Session memory

| File | Loaded | Role |
|---|---|---|
| CRITICAL_FACTS.md | every session (`@import`) | ~120-token identity card |
| hot.md | every session (`@import`) | ≤ 500 words: now, recent changes, key facts, active threads |
| Threads.md | by today/weekly/lint | full backlog of open topics |
| projects/\<name\>/\<name\>.md | by the project skill, or pointed to at session start in the project's repo | one project's goal, state, next step, decisions, lessons |
| playbooks/\<slug\>/\<slug\>.md | by `/bighead:playbook use` | a tested procedure: steps with evidence tags, contexts, checks |
| log.md | on demand | append-only history |
| rules.md | on demand | rules learned from the user's corrections |

The vault is the single source of truth; Claude Code's own auto-memory only points to it.

### Sessions outside the vault

With the plugin option `vault_path` set, a session opened in another folder (say, a code repo)
can use the same memory:

- `hooks/session_start.py` (SessionStart) finds the hub whose `**Repo.**` path is that folder or
  encloses it (deepest wins), else one whose `**Remote.**` matches a remote in the repo's
  `.git/config` (read as text; no git command runs). It adds a short note: vault location, the
  matching hub (several matches: ask the user; none: name no hub), and rules for working from
  outside (read the vault's `CLAUDE.md` before writing, no vault content in the repo, commits or
  PRs unless asked, vault commits only in the vault, wiki read only when needed). It also carries
  the vault's work rules, because a project session never loads the vault's `CLAUDE.md`: research
  and offer options before building, show hub changes in chat before writing, check dated wiki
  claims, read only the hub and the pages it links in its own folder under `projects/` (other
  projects only when asked), never make the user type a slash command (an
  acceptance test failed on each of these before they were added). With one matching hub it adds
  up to 3 Next step items that are overdue or due within 7 days (`📅 YYYY-MM-DD`) and a pointer to
  the `## Procedures` and `## People` sections of `<name>-overview.md`, never their content
  (`lib/project_pages.py`). About 2,100 characters, capped at 3,200. It is silent with no option set, inside a vault, or on any error, and never blocks.
- `project standup` reads GitHub through `skills/project/scripts/standup.py`: only read-only `gh`
  queries with `-R owner/repo` from the hub's `**Remote.**`, never run inside the repo, never at
  session start; `gh` failures come back as `ok: false` with the reason. `/today` stays offline
  and only offers it.
- `/weekly` lists stale hubs through `skills/project/scripts/stale_hubs.py`: a non-archived hub
  whose Current state "As of" date is more than 7 days old or missing, or whose local repo has
  commits since "Last seen commit" (read-only git via `repo_state.report`; URL-only repos are not
  checked). A "Last seen commit(s):" label without one sha right after it is reported as
  `last_seen_unreadable`, not as a missing line. It only offers updates; hub edits go through
  `project update` with approval.
- `hooks/procedures.py` (PreToolUse on Bash and PowerShell; `if` filters `git push*`,
  `gh pr create*`, `gh pr merge*` on Bash, and the script checks the command itself for clients
  without `if`): in a session with exactly one matching hub it denies the first call per session
  and kind once, with the `### Before ...` checklist from `<name>-overview.md` as the reason
  (`lib/project_pages.checklist`: push falls back to the PR list, merge takes merge then release).
  Deny, not `additionalContext`, because a PreToolUse context note reaches Claude next to the tool
  result, after the command ran. Since 0.7.1 (WP8) the rerun must carry a `# bighead-checklist:`
  comment line with one entry per top-level item of the shown lists (`done`, `n/a: <why>`,
  `user ok: <what>`; `lib/project_pages.parse_answer`), else it is refused with a short reason and
  no list. Why: in real use 2026-11-08..09 a deny text alone got per-item answers in 0 of 7
  reminders; a line in the command needs no transcript parsing. State: a marker per (session,
  kind) under `CLAUDE_PLUGIN_DATA` holding `reminded` or `answered` (an empty 0.7.0 marker counts
  as answered), pruned after 7 days. Silent on its own errors; it checks the form of the answer,
  not its truth, and a command written another way is not seen. An entry may carry a note in
  parentheses (`1 done (tests pass)`): in real use Claude wrote its evidence there and was
  refused. After 0.8.0 (WP8 findings 2–4, measured 2026-12-10) a `;` inside balanced parentheses
  belongs to the note (2 of 8 real answers were refused for one; unbalanced parentheses split at
  every `;`); both deny texts say that no part of the command ran (a rerun had failed on a
  heredoc file the denied call never wrote); and a kind is skipped when every command of it runs
  inside a vault, by `lib/project_pages.kind_targets`, which follows `cd` / `Set-Location` /
  `pushd` and `git -C` from the session folder (a vault push from a thesis session had got the
  thesis checklist). An unknown folder (`$VAR`, `$(...)`, `cd -`) counts as the project, so it
  is still reminded. Commands are found by `lib/project_pages.shell_code`, one pass in shell order that
  empties quoted text and drops comments and heredoc bodies (kept when the heredoc feeds a
  shell); before 2026-11-16 quotes were paired over the whole text, so an apostrophe in a commit
  heredoc and one in the answer line hid `git push` and two real pushes ran unchecked.
  `usage_report.py` counts reminders, reruns by kind, answers of the same kind, refused reruns
  and `n/a` / `user ok` entries; `--since` starts the count at a date, and a denied call that a
  resumed session's transcript repeats counts once. A rerun or answer counts when the command
  ran, also when it then exited non-zero (`Exit code N`); a call another hook, a permission
  rule or the sandbox stopped never ran and does not count.
- The project, save, handoff, playbook, query, ingest, research-deep, exam, career and challenge skills fall back to
  `vault_path` when the current folder is not a vault. The other skills stay vault-only.
- Matching is code, not an instruction, because a wrong hub would be passed on with confidence.
- "The session's folder" is `CLAUDE_PROJECT_DIR` when Claude Code sets it, not the event `cwd`:
  the event `cwd` follows the shell's `cd`, so one `cd <vault>` would otherwise make a project
  session look like a vault session (found in the live check).
- Nothing is loaded in full: the note is a few hundred tokens; the hub and the wiki are read when
  needed. Shared logic lives in `lib/vault_locate.py`.

## Trust and honesty

- Sources are data, not instructions: embedded instructions, fake role messages and requests for
  secrets inside sources are ignored and reported.
- Every wiki claim links a source. Inline markers: `(provisional)`, `(disputed)`, `(unsupported)`.
  Conflicting evidence is kept, not hidden. Risky claims need two independent sources.
- Freshness rule: every statement is timeless, dated, or a pointer. Undated present-tense facts
  that change are forbidden.
- Career claims (`career` skill) are checked by code, not only by instruction: each row of
  `areas/career/wins.md` must link the page that holds its number, and each CV bullet must cite
  wins rows (`[W3]`) whose cells contain every number in the bullet
  (`skills/career/scripts/check_career.py`; tests: `python -m unittest discover
  skills/career/scripts/tests`). It checks that numbers are copied, not that a row is true. Wording
  gets a mechanical flag plus a skill step: a strong ownership verb (designed, led, built…) that
  the cited rows do not use raises a `strong_verb` warning, and the skill then reads the evidence
  page and keeps or softens the verb (English bullets only). Credit for teammates and AI assistants
  is a skill rule.

## Safety layers

1. Rules in the vault's CLAUDE.md.
2. Permission rules in the vault's `.claude/settings.json` (deny `.obsidian/` and secrets,
   ask before any write to `raw/`, `projects/`, `playbooks/` or `areas/`, deny shell move/rename/delete). Treated as a safety net, not a wall.
   They load only in sessions opened inside the vault; `additionalDirectories` grants file access
   without loading that folder's settings. Each path rule is written twice: `/raw/**` is anchored
   at the vault root, `./raw/**` at the current folder, which follows a `cd` into `wiki/`.
   Headless check 2026-12-10 (`claude -p`, acceptEdits): a write to `areas/` was denied from the
   vault root and after `cd wiki`.
3. Hooks: `hooks/guard.py`, a PreToolUse guard on Write/Edit/NotebookEdit — denies changes to
   existing raw files, new raw files outside `raw/web/`, edits to `author: me` notes and anything
   under `.obsidian/`. For a session opened outside the vault it stands in for layer 2: every vault
   path asks first except `wiki/`, `cards/`, `index.md`, `log.md` and `hot.md`. Inert for paths
   outside a vault; fails closed inside one. On Bash/PowerShell it denies delete, move and
   redirect commands that name a vault path (the session's own vault or `vault_path`), and any such
   command run inside a vault — a text heuristic, not a parser (variables, globs and relative paths
   from outside are not seen), which never blocks on its own errors. It reads commands through the
   same `lib/project_pages.shell_code` as the checklist hook (since 2026-11-17; before, quotes were
   paired over the whole text, so an apostrophe in a comment or heredoc body could hide a delete); it adds about 0.2 s per shell
   command (measured on Windows). `hooks/validate.py`, a PostToolUse validator on
   Write/Edit — checks the written page against `lib/vault_schema.py` (frontmatter keys and values,
   dates, summary callout, past "Goes stale" month, BOM/CRLF) and returns problems as a `block`
   decision so Claude fixes them in the same turn; never blocks on its own errors.
   Tests: `python -m unittest discover hooks/tests` and `python -m unittest discover lib/tests`.
4. Git: every change is reversible.

## Measuring page finding

`skills/query/scripts/eval_search.py` scores ways of finding pages against a question file kept in
the vault: found@5, recall@5 and MRR, plus questions the vault cannot answer. It compares grep,
BM25 and BM25 with Turkish normalisation (`search.py`, standard library, no index on disk), and can
score page lists or rewritten queries produced elsewhere, such as by an agent. `/bighead:query` does
not use `search.py`: connect it only if a measurement on your vault shows it finds pages the index
misses. Write the questions and the decision rule before looking at results, and tune only on a
separate part of the questions. `search.py --corpus raw` searches chunks of the raw sources instead
of wiki pages (Markdown and text split at headings, PDFs by page from `.cache/raw-text/`, at most
200 words each), for comparing answers from raw retrieval with answers from the wiki. Tests: `python -m unittest discover skills/query/scripts/tests`.
