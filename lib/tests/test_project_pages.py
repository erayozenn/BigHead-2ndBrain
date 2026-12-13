"""Tests for lib/project_pages.py. Run: python -m unittest discover lib/tests"""

import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import project_pages as pp  # noqa: E402

TODAY = date(2026, 11, 10)

HUB = """---
type: project
---
# demo

## Current state
As of 2026-11-01: 📅 2026-11-09 in another section is not a step.

## Next step
1. Ship the release 📅 2026-11-12
2. Review PR #4 📅 2026-11-08
3. Plan v2 📅 2026-12-30

## Decisions
- 2026-11-01: x. Why: y.
"""


class SectionTest(unittest.TestCase):
    def test_returns_body_until_next_heading(self):
        body = pp.section(HUB, "Next step")
        self.assertIn("Ship the release", body)
        self.assertNotIn("Why:", body)

    def test_missing_section_is_none(self):
        self.assertIsNone(pp.section(HUB, "Procedures"))

    def test_heading_inside_code_fence_is_ignored(self):
        text = "# x\n\n```\n## Procedures\n- fake\n```\n"
        self.assertIsNone(pp.section(text, "Procedures"))

    def test_trailing_spaces_and_crlf(self):
        text = "# x\r\n\r\n## People  \r\n- Ana merges\r\n"
        self.assertIn("Ana merges", pp.section(text, "People"))

    def test_deeper_heading_stays_in_section(self):
        text = "## Procedures\n### Before PR\n- run tests\n## Related\n"
        body = pp.section(text, "Procedures")
        self.assertIn("run tests", body)
        self.assertNotIn("Related", body)


class DueItemsTest(unittest.TestCase):
    def test_overdue_and_near_only_sorted_by_date(self):
        items = pp.due_items(HUB, TODAY)
        self.assertEqual([i["date"] for i in items], ["2026-11-08", "2026-11-12"])
        self.assertEqual(items[0]["days"], -2)
        self.assertEqual(items[1]["days"], 2)
        self.assertEqual(items[0]["step"], "Review PR #4")

    def test_window_is_seven_days_inclusive(self):
        text = "## Next step\n1. a 📅 2026-11-17\n2. b 📅 2026-11-18\n"
        self.assertEqual([i["step"] for i in pp.due_items(text, TODAY)], ["a"])

    def test_due_today(self):
        items = pp.due_items("## Next step\n- [ ] demo 📅 2026-11-10\n", TODAY)
        self.assertEqual(items[0]["days"], 0)
        self.assertEqual(items[0]["step"], "demo")

    def test_only_next_step_section(self):
        self.assertNotIn("2026-11-09", [i["date"] for i in pp.due_items(HUB, TODAY)])

    def test_invalid_date_is_ignored(self):
        self.assertEqual(pp.due_items("## Next step\n1. x 📅 2026-02-30\n2. y 📅 soon\n", TODAY), [])

    def test_done_task_is_ignored(self):
        self.assertEqual(pp.due_items("## Next step\n- [x] done 📅 2026-11-09\n", TODAY), [])

    def test_no_next_step(self):
        self.assertEqual(pp.due_items("# x\n", TODAY), [])

    def test_long_step_is_shortened(self):
        text = "## Next step\n1. " + "w" * 200 + " 📅 2026-11-11\n"
        step = pp.due_items(text, TODAY)[0]["step"]
        self.assertLessEqual(len(step), pp.MAX_STEP)
        self.assertTrue(step.endswith("..."))

    def test_variation_selector_is_accepted(self):  # some editors add U+FE0F after the emoji
        items = pp.due_items("## Next step\n1. x \U0001F4C5️ 2026-11-11\n", TODAY)
        self.assertEqual(items[0]["step"], "x")


OVERVIEW = """# demo overview

## People
- Ana merges.

## Procedures
Checklists. The repo's CLAUDE.md wins.

### Before a PR
- Own branch.
- Tests green.

### Before a measurement
- Preregister first.

### Before a Release or browser check
- Check stale JS.

## Related
- ### Before a push (not a heading here)
"""


class ChecklistTest(unittest.TestCase):
    def test_pr_picks_before_a_pr(self):
        heading, body = pp.checklist(OVERVIEW, "pr")
        self.assertEqual(heading, "Before a PR")
        self.assertEqual(body, "- Own branch.\n- Tests green.")

    def test_push_falls_back_to_pr(self):
        self.assertEqual(pp.checklist(OVERVIEW, "push")[0], "Before a PR")

    def test_push_prefers_its_own_section(self):
        text = OVERVIEW.replace("### Before a measurement", "### Before a push\n- Rebase.\n\n### Before a measurement")
        self.assertEqual(pp.checklist(text, "push"), ("Before a push", "- Rebase."))

    def test_merge_uses_release_case_insensitive(self):
        self.assertEqual(pp.checklist(OVERVIEW, "merge"), ("Before a Release or browser check", "- Check stale JS."))

    def test_merge_prefers_merge_section(self):
        text = OVERVIEW.replace("### Before a measurement", "### Before merging\n- Squash.\n\n### Before a measurement")
        self.assertEqual(pp.checklist(text, "merge")[0], "Before merging")

    def test_merge_without_section_is_none(self):
        text = OVERVIEW.replace("### Before a Release or browser check\n- Check stale JS.\n", "")
        self.assertIsNone(pp.checklist(text, "merge"))

    def test_no_procedures_section_is_none(self):
        self.assertIsNone(pp.checklist("# x\n\n### Before a PR\n- a\n", "pr"))

    def test_empty_body_is_none(self):
        self.assertIsNone(pp.checklist("## Procedures\n### Before a PR\n\n### Before a push\n- a\n", "pr"))

    def test_pull_request_wording_and_unknown_kind(self):
        text = "## Procedures\n### Before a pull request\n- a\n"
        self.assertEqual(pp.checklist(text, "pr")[0], "Before a pull request")
        self.assertIsNone(pp.checklist(text, "deploy"))

    def test_word_must_be_whole(self):
        self.assertIsNone(pp.checklist("## Procedures\n### Before a preview\n- a\n", "pr"))


class KindsInTest(unittest.TestCase):
    def test_kinds_in_order_without_repeats(self):
        self.assertEqual(pp.kinds_in("git push && gh pr create --fill; git push"), ["push", "pr"])
        self.assertEqual(pp.kinds_in("gh -R a/b pr merge 3"), ["merge"])

    def test_quoted_and_lookalike_text_is_not_a_kind(self):
        for cmd in ["echo 'git push'", "git commit -m \"git push later\"", "git pushd", "gh pr view 3"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(pp.kinds_in(cmd), [])

    def test_answer_comment_is_not_a_kind(self):
        self.assertEqual(pp.kinds_in("git push\n# bighead-checklist: 1 done; 2 done"), ["push"])

    # Real use 2026-11-12/13: an apostrophe in a commit-message heredoc and one in the answer
    # line paired up as a quoted span that hid `git push`, so the hook stayed silent.
    def test_apostrophes_in_heredoc_body_and_comment_do_not_hide_a_kind(self):
        base = "git commit -q -F - <<'EOF'\nAdd to the owner's list\nEOF\ngit push -q"
        self.assertEqual(pp.kinds_in(base), ["push"])
        self.assertEqual(pp.kinds_in(base + "\n# bighead-checklist: 1 done; 2 n/a: the repo's file has no rule"),
                         ["push"])

    def test_apostrophes_in_two_comments_do_not_hide_a_kind(self):
        self.assertEqual(pp.kinds_in("# don't skip\ngit push\n# it's fine"), ["push"])

    def test_heredoc_body_is_data(self):
        cmd = "git commit -F - <<EOF\nNote\ngit push\nEOF\ngit status"
        self.assertEqual(pp.kinds_in(cmd), [])
        self.assertEqual(pp.kinds_in("cat <<-\"END\" > notes.txt\n\tgh pr create --fill\n\tEND\ngit push"),
                         ["push"])

    def test_heredoc_fed_to_a_shell_is_code(self):
        for shell in ("bash", "sh", "/usr/bin/bash", "zsh -s"):
            with self.subTest(shell=shell):
                self.assertEqual(pp.kinds_in(f"{shell} <<'EOF'\ngit push\nEOF"), ["push"])

    def test_heredoc_behind_a_wrapper_or_piped_to_a_shell_is_code(self):
        for cmd in ("sudo bash <<'EOF'\ngit push\nEOF", "env A=1 sh -s <<EOF\ngit push\nEOF",
                    "sudo -u me bash <<EOF\ngit push\nEOF", "cat <<'EOF' | bash\ngit push\nEOF",
                    "cat <<'EOF' | sudo sh -s\ngit push\nEOF"):
            with self.subTest(cmd=cmd):
                self.assertEqual(pp.kinds_in(cmd), ["push"])
        self.assertEqual(pp.kinds_in("cat <<'EOF' | grep x\ngit push\nEOF"), [])

    def test_powershell_here_string_is_quoted_text(self):
        # In a here-string an apostrophe is plain text; pairing it would hide the push.
        cmd = "$m = @'\nit's done\n'@\ngit push\nWrite-Output 'x'"
        self.assertEqual(pp.kinds_in(cmd), ["push"])
        self.assertEqual(pp.kinds_in('$m = @"\nit\'s done\n"@\ngit push\necho \'x\''), ["push"])
        self.assertEqual(pp.kinds_in("$m = @'\ngit push\n'@\ngit status"), [])

    def test_commented_out_command_is_not_a_kind(self):
        self.assertEqual(pp.kinds_in("echo hi # && git push"), [])
        self.assertEqual(pp.kinds_in("# git push\ngit status"), [])

    def test_hash_inside_a_word_or_quotes_is_not_a_comment(self):
        self.assertEqual(pp.kinds_in('git commit -m "fix #12" && git push'), ["push"])
        self.assertEqual(pp.kinds_in("echo a#b && git push"), ["push"])

    def test_here_string_and_unclosed_quote_keep_later_commands_visible(self):
        self.assertEqual(pp.kinds_in('cat <<< "x" && git push'), ["push"])
        self.assertEqual(pp.kinds_in("echo it's && git push"), ["push"])
        self.assertEqual(pp.kinds_in("echo it\\'s && git push && echo isn\\'t"), ["push"])


class CountItemsTest(unittest.TestCase):
    def test_top_level_list_lines(self):
        body = "Intro line.\n- a\n  - nested, not counted\n* b\n+ c\n1. d\n2) e\n- [ ] f\n"
        self.assertEqual(pp.count_items(body), 6)

    def test_prose_and_fenced_lines_are_not_items(self):
        self.assertEqual(pp.count_items("Just check the tests.\n```\n- not an item\n```\n"), 0)


class ParseAnswerTest(unittest.TestCase):
    def check(self, command, expected):
        return pp.parse_answer(command, expected)

    def test_valid_line_with_all_entry_kinds(self):
        a = self.check("git push\n# bighead-checklist: 1 done; 2 n/a: no CSS; 3 user ok: push anyway",
                       3)
        self.assertTrue(a["ok"], a)
        self.assertEqual((a["done"], a["n_a"], a["user_ok"]), (1, 1, 1))

    def test_numbers_optional_case_and_spaces_free(self):
        self.assertTrue(self.check("git push   #bighead-checklist:Done ;N/A : x", 2)["ok"])

    def test_missing_line(self):
        self.assertEqual(self.check("git push", 2)["problem"], "missing")

    def test_wrong_count(self):
        self.assertEqual(self.check("git push # bighead-checklist: 1 done", 2)["problem"], "count")

    def test_bare_not_done_is_refused(self):
        a = self.check("git push # bighead-checklist: 1 done; 2 not done", 2)
        self.assertFalse(a["ok"])
        self.assertEqual(a["problem"], "not done")

    def test_reason_required(self):
        for entry in ("n/a", "n/a:", "user ok", "user ok:  "):
            with self.subTest(entry=entry):
                a = self.check(f"git push # bighead-checklist: 1 done; 2 {entry}", 2)
                self.assertEqual(a["problem"], "entry")

    def test_unknown_entry(self):
        self.assertEqual(self.check("git push # bighead-checklist: 1 ok; 2 done", 2)["problem"], "entry")

    # Real use 2026-11-13: Claude wrote evidence after `done` in parentheses and was refused twice.
    def test_note_in_parentheses_is_allowed(self):
        a = self.check("git push\n# bighead-checklist: 1 done (own branch, message ok); "
                       "2 n/a (dry run); 3 user ok (push without the screenshot)", 3)
        self.assertTrue(a["ok"], a)
        self.assertEqual((a["done"], a["n_a"], a["user_ok"]), (1, 1, 1))
        self.assertTrue(self.check("git push # bighead-checklist: done(tests pass)", 1)["ok"])

    def test_note_in_parentheses_does_not_soften_the_rules(self):
        self.assertEqual(self.check("git push # bighead-checklist: 1 not done (later)", 1)["problem"], "not done")
        for entry in ("n/a ()", "user ok ( )", "done (open", "done tests pass"):
            with self.subTest(entry=entry):
                self.assertEqual(self.check(f"git push # bighead-checklist: 1 {entry}", 1)["problem"], "entry")

    def test_comma_separated_entries_are_refused(self):
        a = self.check("git push # bighead-checklist: 1 done (a, b), 2 n/a: no PR, 3 n/a: none", 3)
        self.assertFalse(a["ok"])

    def test_zero_items_needs_one_entry(self):
        self.assertTrue(self.check("git push # bighead-checklist: done", 0)["ok"])
        self.assertEqual(self.check("git push # bighead-checklist:", 0)["problem"], "count")

    # WP8 finding 4 (real use 2026-11-17..12-10): 2 of 8 answers were refused once for a `;`
    # inside a parenthesised note.
    def test_semicolon_inside_parentheses_stays_in_the_note(self):
        a = self.check("git push # bighead-checklist: 1 done (tests pass; lint ok); "
                       "2 n/a (no PR; dry run)", 2)
        self.assertTrue(a["ok"], a)
        self.assertEqual((a["entries"], a["done"], a["n_a"]), (2, 1, 1))

    def test_semicolon_outside_parentheses_still_separates(self):
        a = self.check("git push # bighead-checklist: 1 done; 2 n/a: a; b", 2)
        self.assertFalse(a["ok"])
        self.assertEqual(a["entries"], 3)

    def test_unclosed_parenthesis_does_not_swallow_later_entries(self):
        a = self.check("git push # bighead-checklist: 1 done (open; 2 done", 2)
        self.assertFalse(a["ok"])
        self.assertEqual(a["problem"], "entry")


class KindTargetsTest(unittest.TestCase):
    """WP8 finding 3: the folder each push or PR runs in, so a vault push is not reminded."""

    BASE = os.path.abspath("/work/proj")

    def targets(self, command):
        return pp.kind_targets(command, self.BASE)

    def p(self, path):
        return os.path.normpath(os.path.join(self.BASE, path))

    def test_plain_command_runs_in_the_base_folder(self):
        self.assertEqual(self.targets("git push"), [("push", self.BASE)])
        self.assertEqual(self.targets("gh pr create --fill"), [("pr", self.BASE)])

    def test_git_dash_c(self):
        self.assertEqual(self.targets('git -C "/data/vault" push'), [("push", self.p("/data/vault"))])
        self.assertEqual(self.targets("git -C '/data/my vault' push -q"),
                         [("push", self.p("/data/my vault"))])
        self.assertEqual(self.targets("git -C ../other push"), [("push", self.p("../other"))])
        self.assertEqual(self.targets("git -C /top -C b push"), [("push", self.p("/top/b"))])

    def test_change_folder_before_the_command(self):
        for cmd in ('cd "/data/vault" && git push', "cd /data/vault; git push",
                    "cd /data/vault\ngit status\ngit push", "Set-Location -Path '/data/vault'; git push",
                    "Set-Location /data/vault; git push", "pushd /data/vault && git push",
                    "sl /data/vault; git push", "(cd /data/vault && git push)"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.targets(cmd), [("push", self.p("/data/vault"))])

    def test_folder_changes_add_up_and_combine_with_dash_c(self):
        self.assertEqual(self.targets("cd /data && cd vault && git push"), [("push", self.p("/data/vault"))])
        self.assertEqual(self.targets("cd /data && git -C vault push"), [("push", self.p("/data/vault"))])
        self.assertEqual(self.targets("cd /data && git -C /xdir push"), [("push", self.p("/xdir"))])

    @unittest.skipUnless(os.name == "nt", "Git Bash drive paths exist only on Windows")
    def test_bare_git_bash_drive_is_the_drive_root(self):
        # Spec-only test 2026-12-14: `/c` became `c:` (drive-relative), so `cd sub` joined the base.
        target = self.targets("cd /c && cd sub && git push")[0][1]
        self.assertEqual(os.path.normcase(target), os.path.normcase("C:/sub"))
        self.assertEqual(os.path.normcase(self.targets("cd /c && git push")[0][1]), "c:\\")

    def test_each_occurrence_has_its_own_target(self):
        self.assertEqual(self.targets("git -C /data/vault push && git push && cd /work2 && gh pr create --fill"),
                         [("push", self.p("/data/vault")), ("push", self.BASE), ("pr", self.p("/work2"))])

    def test_unknown_folder_is_none(self):
        for cmd in ('git -C "$VAULT" push', "cd $env:VAULT; git push", "cd - && git push",
                    'cd "$(git rev-parse --show-toplevel)" && git push', "cd `pwd` && git push"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.targets(cmd), [("push", None)])
        self.assertEqual(self.targets("cd ~/vault && git push"),
                         [("push", os.path.normpath(os.path.expanduser("~/vault")))])

    def test_quoted_and_commented_text_is_not_a_folder_change(self):
        self.assertEqual(self.targets("echo 'cd /data/vault' && git push"), [("push", self.BASE)])
        self.assertEqual(self.targets("# cd /data/vault\ngit push"), [("push", self.BASE)])
        self.assertEqual(self.targets("git commit -m \"cd /x; it's\" && git push"), [("push", self.BASE)])

    def test_same_kinds_as_kinds_in(self):
        for cmd in ("git push && gh pr create --fill; git push", "gh -R a/b pr merge 3",
                    "echo 'git push'", "git commit -F - <<'EOF'\nowner's\nEOF\ngit push -q"):
            with self.subTest(cmd=cmd):
                kinds = []
                for kind, _ in self.targets(cmd):
                    if kind not in kinds:
                        kinds.append(kind)
                self.assertEqual(kinds, pp.kinds_in(cmd))


if __name__ == "__main__":
    unittest.main()
