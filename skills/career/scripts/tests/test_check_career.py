"""Tests for check_career.py. Run: python -m unittest discover skills/career/scripts/tests

All fixtures are fictional.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "check_career.py")

HEADER = (
    "| id | date | project | result | baseline → after | skills | evidence |\n"
    "|---|---|---|---|---|---|---|\n"
)

WINS_OK = (
    "---\ntype: note\nsensitivity: private\n---\n"
    "> [!summary]- For future agent\n> What: wins.\n\n"
    "# Wins\n\n"
    + HEADER
    + "| W1 | 2026-03-02 | demo-app | Cut test run time from 40 s to 12 s | 40 s → 12 s | Python, profiling | [[demo-app]] |\n"
    "| W2 | 2026-03-09 | demo-app | 120 unit tests added, coverage 61% | 35% → 61% | testing | [[demo-app-status]] |\n"
    "| W3 | 2026-04-01 | thesis | Retrieval recall@5 0.82 on 300 questions | - | IR, evaluation | [[thesis\\|my thesis]] |\n"
)


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def check(self, *args, expect_code=None):
        result = run(*args)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        if expect_code is not None:
            self.assertEqual(result.returncode, expect_code, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["ok"], result.returncode == 0)
        return data

    def codes(self, data, level="errors"):
        return sorted(p["code"] for p in data[level])


class WinsTest(Base):
    def test_valid_wins(self):
        wins = self.write("wins.md", WINS_OK)
        data = self.check("--wins", wins, expect_code=0)
        self.assertEqual(data["rows"], 3)
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["last_date"], "2026-04-01")
        self.assertEqual(data["next_id"], "W4")

    def test_empty_table(self):
        wins = self.write("wins.md", "# Wins\n\n" + HEADER)
        data = self.check("--wins", wins, expect_code=0)
        self.assertEqual(data["rows"], 0)
        self.assertIsNone(data["last_date"])
        self.assertEqual(data["next_id"], "W1")

    def test_no_table(self):
        wins = self.write("wins.md", "# Wins\n\nnothing here\n")
        data = self.check("--wins", wins, expect_code=1)
        self.assertEqual(self.codes(data), ["no_wins_table"])

    def test_missing_file(self):
        data = self.check("--wins", os.path.join(self.tmp.name, "nope.md"), expect_code=1)
        self.assertEqual(self.codes(data), ["file_not_found"])

    def test_row_without_evidence_link(self):
        wins = self.write("wins.md", HEADER + "| W1 | 2026-03-02 | demo | 3 bugs fixed | - | debugging | see repo |\n")
        data = self.check("--wins", wins, expect_code=1)
        self.assertEqual(self.codes(data), ["no_evidence"])
        self.assertIn("wins.md:3", data["errors"][0]["where"])

    def test_wrong_column_count(self):
        wins = self.write("wins.md", HEADER + "| W1 | 2026-03-02 | demo | 3 bugs fixed | [[demo]] |\n")
        data = self.check("--wins", wins, expect_code=1)
        self.assertEqual(self.codes(data), ["bad_columns"])

    def test_bad_id_date_and_duplicate(self):
        wins = self.write("wins.md", HEADER
                          + "| W1 | 2026-03-02 | demo | 3 bugs fixed | - | x | [[demo]] |\n"
                          + "| W1 | 2026-03-03 | demo | 4 bugs fixed | - | x | [[demo]] |\n"
                          + "| X9 | 03/04/2026 | demo | 5 bugs fixed | - | x | [[demo]] |\n")
        data = self.check("--wins", wins, expect_code=1)
        self.assertEqual(self.codes(data), ["bad_date", "bad_id", "duplicate_id"])

    def test_no_number_is_warning_only(self):
        wins = self.write("wins.md", HEADER + "| W1 | 2026-03-02 | demo | First PR merged by a teammate | - | git | [[demo]] |\n")
        data = self.check("--wins", wins, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["no_number"])

    def test_baseline_without_arrow_is_warning(self):
        wins = self.write("wins.md", HEADER + "| W1 | 2026-03-02 | demo | Latency 80 ms | 200 ms | perf | [[demo]] |\n")
        data = self.check("--wins", wins, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["bad_baseline"])

    def test_ascii_arrow_baseline_ok(self):
        wins = self.write("wins.md", HEADER + "| W1 | 2026-03-02 | demo | Latency 80 ms | 200 ms -> 80 ms | perf | [[demo]] |\n")
        data = self.check("--wins", wins, expect_code=0)
        self.assertEqual(data["warnings"], [])

    def test_vault_checks_evidence_targets(self):
        vault = os.path.join(self.tmp.name, "vault")
        self.write("vault/projects/demo-app/demo-app.md", "x")
        self.write("vault/projects/demo-app/demo-app-status.md", "x")
        self.write("vault/raw/notes.pdf", "x")
        wins = self.write("wins.md", HEADER
                          + "| W1 | 2026-03-02 | demo | 3 bugs | - | x | [[demo-app]] |\n"
                          + "| W2 | 2026-03-03 | demo | 4 bugs | - | x | [[demo-app-status#Done\\|status]] |\n"
                          + "| W3 | 2026-03-04 | demo | 5 bugs | - | x | [[raw/notes.pdf]] |\n"
                          + "| W4 | 2026-03-05 | demo | 6 bugs | - | x | [[ghost-page]] |\n")
        data = self.check("--wins", wins, "--vault", vault, expect_code=1)
        self.assertEqual(self.codes(data), ["evidence_not_found"])
        self.assertIn("ghost-page", data["errors"][0]["detail"])


class CvTest(Base):
    def setUp(self):
        super().setUp()
        self.wins = self.write("wins.md", WINS_OK)

    def test_valid_cv(self):
        cv = self.write("cv.md", "---\ntype: note\n---\n# CV\n\n## demo-app\n"
                        "- Cut the test suite run time from 40 s to 12 s by profiling slow fixtures [W1]\n"
                        "- Raised coverage from 35% to 61% with 120 unit tests [W2]\n"
                        "* Reached recall@5 of 0.82 on a 300-question set in 2026 [W3]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["bullets"], 3)
        self.assertEqual(data["errors"], [])

    def test_bullet_without_ref(self):
        cv = self.write("cv.md", "- Improved the build pipeline\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["no_ref"])
        self.assertIn("cv.md:1", data["errors"][0]["where"])

    def test_unknown_ref(self):
        cv = self.write("cv.md", "- Shipped a feature [W9]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["unknown_ref"])

    def test_number_not_in_cited_row(self):
        cv = self.write("cv.md", "- Cut test run time by 70% [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["number_not_in_row"])
        self.assertIn("70", data["errors"][0]["detail"])

    def test_number_from_other_row_not_cited(self):
        cv = self.write("cv.md", "- Added 120 unit tests [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["number_not_in_row"])

    def test_multiple_refs_pool_numbers(self):
        cv = self.write("cv.md", "- Cut run time to 12 s and added 120 tests [W1, W2]\n"
                        "- Same, other ref style [W1][W2] with 61% coverage\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["bullets"], 2)

    def test_numbers_inside_words_and_versions_ignored(self):
        cv = self.write("cv.md", "- Built an ABC123 helper in Python3 for v2.1 and cut run time to 12 s [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["errors"], [])

    def test_decimal_must_match_exactly(self):
        cv = self.write("cv.md", "- Reached recall@5 of 0.85 [W3]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["number_not_in_row"])

    def test_frontmatter_callout_and_code_fence_skipped(self):
        cv = self.write("cv.md", "---\ntags:\n  - career\n---\n"
                        "> [!summary]- For future agent\n> - not a bullet\n\n"
                        "```\n- not a bullet either\n```\n"
                        "- Cut run time to 12 s [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["bullets"], 1)

    def test_empty_list_items_are_not_bullets(self):
        cv = self.write("cv.md", "Intro\n-\n-   \n- \t\n-text 99\n- Cut run time to 12 s [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["bullets"], 1)

    def test_cv_needs_wins(self):
        cv = self.write("cv.md", "- Cut run time to 12 s [W1]\n")
        result = run("--cv", cv)
        self.assertEqual(result.returncode, 2)

    def test_broken_wins_still_reports_cv(self):
        wins = self.write("bad.md", HEADER + "| W1 | 2026-03-02 | demo | 3 bugs fixed | - | x | no link |\n")
        cv = self.write("cv.md", "- Fixed 3 bugs [W1]\n- Fixed 9 bugs [W1]\n")
        data = self.check("--wins", wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["no_evidence", "number_not_in_row"])

    def test_valid_cv_has_no_warnings(self):
        cv = self.write("cv.md", "- Cut the test suite run time from 40 s to 12 s [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["warnings"], [])

    def test_strong_verb_not_in_row_warns(self):
        cv = self.write("cv.md", "- Cut run time to 12 s [W1]\n"
                        "- Designed a retrieval benchmark reaching recall@5 of 0.82 [W3]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["strong_verb"])
        warning = data["warnings"][0]
        self.assertIn("cv.md:2", warning["where"])
        self.assertIn("Designed", warning["detail"])
        self.assertIn("W3", warning["detail"])

    def test_strong_verb_mid_bullet_and_case(self):
        cv = self.write("cv.md", "- Cut run time to 12 s and LED the profiling work [W1]\n"
                        "- Raised coverage to 61% and architected the test layout [W2]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["strong_verb", "strong_verb"])

    def test_strong_verb_backed_by_row_in_other_form(self):
        wins = self.write("w.md", HEADER
                          + "| W1 | 2026-03-02 | demo | Designed the cache layer, 3 s → 1 s | 3 s → 1 s | Python | [[demo]] |\n"
                          "| W2 | 2026-03-05 | demo | Leading a team of 4 on the API | - | leadership | [[demo]] |\n")
        cv = self.write("cv.md", "- Design of a cache layer cutting latency from 3 s to 1 s [W1]\n"
                        "- Led a team of 4 on the API [W2]\n")
        data = self.check("--wins", wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["warnings"], [])

    def test_strong_verb_pooled_across_cited_rows(self):
        wins = self.write("w.md", HEADER
                          + "| W1 | 2026-03-02 | demo | Built a parser with 50 tests | - | Python | [[demo]] |\n"
                          "| W2 | 2026-03-05 | demo | Parser speed 2 s → 1 s | 2 s → 1 s | Python | [[demo]] |\n")
        cv = self.write("cv.md", "- Built a parser with 50 tests, 2 s to 1 s [W1, W2]\n"
                        "- Built a faster parser, 2 s to 1 s [W2]\n")
        data = self.check("--wins", wins, "--cv", cv, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["strong_verb"])
        self.assertIn("cv.md:2", data["warnings"][0]["where"])

    def test_strong_verb_inside_other_word_ignored(self):
        cv = self.write("cv.md", "- Cut run time to 12 s by redesigning fixtures for the designer team [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["warnings"], [])

    def test_co_prefixed_verb_is_the_softened_form(self):
        cv = self.write("cv.md", "- Co-designed fixtures that cut run time to 12 s, co-led with a teammate [W1]\n"
                        "- Lead-designed fixtures, 12 s [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=0)
        self.assertEqual(self.codes(data, "warnings"), ["strong_verb"])
        self.assertIn("cv.md:2", data["warnings"][0]["where"])

    def test_strong_verb_bullet_with_error_reports_error_only(self):
        cv = self.write("cv.md", "- Designed a 99-step pipeline [W1]\n")
        data = self.check("--wins", self.wins, "--cv", cv, expect_code=1)
        self.assertEqual(self.codes(data), ["number_not_in_row"])

    def test_utf8_turkish_text(self):
        wins = self.write("tr.md", HEADER + "| W1 | 2026-03-02 | demo | Yanıt süresi 3 sn → 1 sn | 3 sn → 1 sn | ölçüm | [[demo]] |\n")
        cv = self.write("cv.md", "- Yanıt süresini 3 sn'den 1 sn'ye indirdim [W1]\n")
        data = self.check("--wins", wins, "--cv", cv, expect_code=0)
        self.assertEqual(data["errors"], [])


if __name__ == "__main__":
    unittest.main()
