"""Tests for stale_hubs.py. Run: python -m unittest discover skills/project/scripts/tests

All fixtures are fictional.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stale_hubs.py")
TODAY = "2026-03-20"


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


def hub(repo_line, as_of="2026-03-18", status="active", extra=""):
    state = f"As of {as_of}: parser works, tests pass." if as_of else "Parser works."
    return (f"---\ntype: project\nstatus: {status}\ncreated: 2026-01-01\nupdated: 2026-03-18\n---\n"
            "> [!summary]- For future agent\n> What: hub.\n\n"
            f"# demo\n\n**Goal.** A demo.\n\n{repo_line}\n\n"
            f"## Current state\n{state}\n\n## Next step\n1. More tests.\n{extra}")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.vault = os.path.join(self.tmp.name, "vault")
        os.makedirs(os.path.join(self.vault, "projects"))
        with open(os.path.join(self.vault, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("# Vault Schema & Rules\n")
        with open(os.path.join(self.vault, "index.md"), "w", encoding="utf-8") as f:
            f.write("# Index\n")

    def tearDown(self):
        self.tmp.cleanup()

    def make_repo(self, name, commits=1):
        repo = os.path.join(self.tmp.name, name)
        os.mkdir(repo)
        subprocess.run(["git", "init", "-q", repo], check=True)
        shas = []
        for i in range(commits):
            git(repo, "commit", "-q", "--allow-empty", "-m", f"c{i}")
            shas.append(git(repo, "rev-parse", "--short=7", "HEAD"))
        return repo.replace("\\", "/"), shas

    def write_hub(self, name, text):
        folder = os.path.join(self.vault, "projects", name)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{name}.md")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def report(self, *extra, code=0):
        result = run("--vault", self.vault, "--today", TODAY, *extra)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout) if code == 0 else result

    def by_name(self, data):
        return {h["name"]: h for h in data["hubs"]}


class DateTests(Base):
    def test_fresh_hub_without_repo_is_not_stale(self):
        self.write_hub("alpha", hub("**Repo.** none. Last seen commit: none"))
        data = self.report()
        h = self.by_name(data)["alpha"]
        self.assertEqual(h["as_of"], "2026-03-18")
        self.assertEqual(h["age_days"], 2)
        self.assertFalse(h["stale"])
        self.assertEqual(h["reasons"], [])
        self.assertEqual(data["stale"], [])
        self.assertEqual(data["today"], TODAY)
        self.assertEqual(data["days"], 7)

    def test_exactly_seven_days_is_not_stale_eight_is(self):
        self.write_hub("seven", hub("**Repo.** none.", as_of="2026-03-13"))
        self.write_hub("eight", hub("**Repo.** none.", as_of="2026-03-12"))
        h = self.by_name(self.report())
        self.assertFalse(h["seven"]["stale"])
        self.assertTrue(h["eight"]["stale"])
        self.assertEqual(h["eight"]["reasons"], ["old"])
        self.assertEqual(h["eight"]["age_days"], 8)

    def test_days_option(self):
        self.write_hub("alpha", hub("**Repo.** none.", as_of="2026-03-12"))
        self.assertFalse(self.by_name(self.report("--days", "14"))["alpha"]["stale"])

    def test_missing_as_of_is_stale(self):
        self.write_hub("alpha", hub("**Repo.** none.", as_of=None))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["as_of"])
        self.assertIsNone(h["age_days"])
        self.assertEqual(h["reasons"], ["no_as_of"])

    def test_as_of_outside_current_state_is_ignored(self):
        text = hub("**Repo.** none.", as_of=None,
                   extra="\n## Decisions\n- As of 2026-03-19: chose X.\n")
        self.write_hub("alpha", text)
        self.assertEqual(self.by_name(self.report())["alpha"]["reasons"], ["no_as_of"])

    def test_archived_hub_is_skipped(self):
        self.write_hub("old", hub("**Repo.** none.", as_of="2025-01-01", status="archived"))
        self.write_hub("live", hub("**Repo.** none."))
        data = self.report()
        self.assertEqual([h["name"] for h in data["hubs"]], ["live"])
        self.assertEqual(data["skipped"], [{"name": "old", "reason": "archived"}])

    def test_hubs_sorted_and_stale_list(self):
        self.write_hub("zeta", hub("**Repo.** none.", as_of="2026-01-01"))
        self.write_hub("beta", hub("**Repo.** none.", as_of="2026-01-01"))
        self.write_hub("mid", hub("**Repo.** none."))
        data = self.report()
        self.assertEqual([h["name"] for h in data["hubs"]], ["beta", "mid", "zeta"])
        self.assertEqual(data["stale"], ["beta", "zeta"])

    def test_path_is_vault_relative_with_slashes(self):
        self.write_hub("alpha", hub("**Repo.** none."))
        self.assertEqual(self.by_name(self.report())["alpha"]["path"], "projects/alpha/alpha.md")

    def test_folder_without_hub_file_is_ignored(self):
        os.makedirs(os.path.join(self.vault, "projects", "loose"))
        with open(os.path.join(self.vault, "projects", "loose", "notes.md"), "w", encoding="utf-8") as f:
            f.write("# notes\n")
        self.assertEqual(self.report()["hubs"], [])


class RepoTests(Base):
    def test_unseen_commits_make_hub_stale(self):
        repo, shas = self.make_repo("r", commits=3)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `{shas[0]}`"))
        h = self.by_name(self.report())["alpha"]
        self.assertEqual(h["repo"], repo)
        self.assertEqual(h["last_seen"], shas[0])
        self.assertEqual(h["seen_state"], "ancestor")
        self.assertEqual(h["unseen"], 2)
        self.assertTrue(h["head"].startswith(shas[2][:7]) or shas[2].startswith(h["head"]))
        self.assertEqual(h["reasons"], ["unseen_commits"])

    def test_head_seen_is_fresh(self):
        repo, shas = self.make_repo("r", commits=2)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `{shas[-1]}`"))
        h = self.by_name(self.report())["alpha"]
        self.assertEqual(h["unseen"], 0)
        self.assertFalse(h["stale"])
        self.assertFalse(h["dirty"])

    def test_old_and_unseen_both_listed(self):
        repo, shas = self.make_repo("r", commits=2)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `{shas[0]}`", as_of="2026-01-01"))
        self.assertEqual(self.by_name(self.report())["alpha"]["reasons"], ["old", "unseen_commits"])

    def test_unknown_sha(self):
        repo, _ = self.make_repo("r", commits=1)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `deadbee`"))
        h = self.by_name(self.report())["alpha"]
        self.assertEqual(h["seen_state"], "unknown")
        self.assertEqual(h["reasons"], ["seen_unknown"])

    def test_missing_last_seen_with_repo(self):
        repo, _ = self.make_repo("r", commits=1)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`."))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["last_seen"])
        self.assertEqual(h["reasons"], ["no_last_seen"])

    def test_last_seen_none_with_empty_repo_is_fresh(self):
        repo, _ = self.make_repo("r", commits=0)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: none"))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["head"])
        self.assertEqual(h["reasons"], [])

    def test_last_seen_none_but_repo_has_commits(self):
        repo, _ = self.make_repo("r", commits=1)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: none"))
        self.assertEqual(self.by_name(self.report())["alpha"]["reasons"], ["no_last_seen"])

    def test_last_seen_line_in_other_format_is_unreadable(self):
        repo, shas = self.make_repo("r", commits=1)
        line = f"**Repo.** `{repo}`. Last seen commits: `feature` `{shas[0][:7]}`, `main` `{shas[0][:7]}`"
        self.write_hub("alpha", hub(line))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["last_seen"])
        self.assertEqual(h["reasons"], ["last_seen_unreadable"])

    def test_last_seen_in_prose_is_not_a_line(self):
        repo, _ = self.make_repo("r", commits=1)
        extra = "\n## Lessons\n- the last seen commit was rewritten by a rebase\n"
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`.", extra=extra))
        self.assertEqual(self.by_name(self.report())["alpha"]["reasons"], ["no_last_seen"])

    def test_repo_folder_missing(self):
        missing = os.path.join(self.tmp.name, "gone").replace("\\", "/")
        self.write_hub("alpha", hub(f"**Repo.** `{missing}`. Last seen commit: `abc1234`"))
        h = self.by_name(self.report())["alpha"]
        self.assertEqual(h["seen_state"], "repo_missing")
        self.assertEqual(h["reasons"], ["repo_missing"])

    def test_folder_that_is_not_a_repo(self):
        folder = os.path.join(self.tmp.name, "plain")
        os.mkdir(folder)
        self.write_hub("alpha", hub(f"**Repo.** `{folder.replace(os.sep, '/')}`. Last seen commit: `abc1234`"))
        h = self.by_name(self.report())["alpha"]
        self.assertEqual(h["seen_state"], "error")
        self.assertEqual(h["reasons"], ["repo_error"])

    def test_url_repo_is_not_checked(self):
        self.write_hub("alpha", hub("**Repo.** `https://github.com/example/demo`. Last seen commit: `abc1234`"))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["repo"])
        self.assertEqual(h["seen_state"], "not_checked")
        self.assertEqual(h["reasons"], [])

    def test_bare_url_before_backticked_sha_is_not_checked(self):  # regression: spec-only SH-12
        self.write_hub("alpha", hub("**Repo.** https://github.com/example/demo. Last seen commit: `abc1234`"))
        h = self.by_name(self.report())["alpha"]
        self.assertIsNone(h["repo"])
        self.assertEqual(h["last_seen"], "abc1234")
        self.assertEqual(h["seen_state"], "not_checked")
        self.assertEqual(h["reasons"], [])

    def test_dirty_is_reported_not_stale(self):
        repo, shas = self.make_repo("r", commits=1)
        with open(os.path.join(repo, "new.txt"), "w", encoding="utf-8") as f:
            f.write("x\n")
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `{shas[0]}`"))
        h = self.by_name(self.report())["alpha"]
        self.assertTrue(h["dirty"])
        self.assertFalse(h["stale"])

    def test_no_git_option_skips_repos(self):
        repo, shas = self.make_repo("r", commits=3)
        self.write_hub("alpha", hub(f"**Repo.** `{repo}`. Last seen commit: `{shas[0]}`"))
        h = self.by_name(self.report("--no-git"))["alpha"]
        self.assertEqual(h["seen_state"], "not_checked")
        self.assertIsNone(h["unseen"])
        self.assertEqual(h["reasons"], [])


class ArgumentTests(Base):
    def test_not_a_vault(self):
        result = run("--vault", os.path.join(self.tmp.name, "nowhere"), "--today", TODAY)
        self.assertEqual(result.returncode, 1)

    def test_bad_today(self):
        for bad in ("20-03-2026", "20260320", "2026-W12-5", "2026-02-30"):
            self.assertEqual(run("--vault", self.vault, "--today", bad).returncode, 2, bad)

    def test_bad_days(self):
        self.assertEqual(run("--vault", self.vault, "--days", "0").returncode, 2)

    def test_no_projects_folder(self):
        os.rmdir(os.path.join(self.vault, "projects"))
        data = self.report()
        self.assertEqual(data["hubs"], [])

    def test_damaged_hub_is_skipped(self):
        path = self.write_hub("bad", "x")
        with open(path, "wb") as f:
            f.write(b"\xff\xfe\x00bad")
        self.write_hub("good", hub("**Repo.** none."))
        data = self.report()
        self.assertEqual([h["name"] for h in data["hubs"]], ["good"])
        self.assertEqual(data["skipped"], [{"name": "bad", "reason": "unreadable"}])


if __name__ == "__main__":
    unittest.main()
