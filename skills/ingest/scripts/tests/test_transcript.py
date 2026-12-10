"""Tests for transcript.py (WP3). Run: python -m unittest discover skills/ingest/scripts/tests

All fixtures are synthetic. Contract under test:
  clean <file> --out <md>  VTT / SRT / pasted text -> paragraphs of about 30 s, each starting with
                           [hh:mm:ss]; prints JSON (format, rolling, cues, words, paragraphs,
                           timestamps, est_tokens).
  pick <info.json> [--lang L]  chooses a subtitle track from yt-dlp metadata and prints JSON.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "transcript.py")


def ts(sec, sep="."):
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    whole = int(s)
    ms = int(round((s - whole) * 1000))
    return f"{int(h):02d}:{int(m):02d}:{whole:02d}{sep}{ms:03d}"


def vtt(cues, header="WEBVTT\n\n"):
    """cues: (start, end, text) -> WebVTT text."""
    return header + "".join(f"{ts(a)} --> {ts(b)} align:start position:0%\n{t}\n\n" for a, b, t in cues)


def rolling_vtt(chunks):
    """YouTube-style automatic captions: chunks of (start, [words]). Each chunk's cue repeats the
    previous line, then the new words carry inline timing tags; a 10 ms flash cue follows."""
    cues, prev = [], " "
    for i, (start, words) in enumerate(chunks):
        end = chunks[i + 1][0] if i + 1 < len(chunks) else start + 3
        tagged = words[0] + "".join(f"<{ts(start + 0.4 * (j + 1))}><c> {w}</c>" for j, w in enumerate(words[1:]))
        cues.append((start, end - 0.01, f"{prev}\n{tagged}"))
        prev = " ".join(words)
        cues.append((end - 0.01, end, f"{prev}\n "))
    return vtt(cues, header="WEBVTT\nKind: captions\nLanguage: en\n\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text, newline="\n", bom=False):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline=newline) as f:
            f.write(text)
        return path

    def run_script(self, *args, ok=True):
        res = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        if ok:
            self.assertEqual(res.returncode, 0, res.stderr)
        return res

    def clean(self, name, text, **kw):
        src = self.write(name, text, **kw)
        out = os.path.join(self.dir, "out.md")
        res = self.run_script("clean", src, "--out", out)
        with open(out, "rb") as f:
            raw = f.read()
        self.assertNotIn(b"\r", raw)                      # LF only
        body = raw.decode("utf-8")
        paras = [p for p in body.strip().split("\n\n") if p.strip()]
        return json.loads(res.stdout), paras


class CleanTest(Base):
    def test_rolling_automatic_vtt_keeps_each_word_once(self):
        text = rolling_vtt([(0, ["welcome", "to", "the", "course"]),
                            (2.5, ["today", "we", "talk", "about"]),
                            (5, ["gradient", "descent"])])
        info, paras = self.clean("a.vtt", text)
        self.assertEqual(paras, ["[00:00:00] welcome to the course today we talk about gradient descent"])
        self.assertEqual((info["format"], info["rolling"], info["words"], info["paragraphs"]), ("vtt", True, 10, 1))
        self.assertTrue(info["timestamps"])
        self.assertIn("est_tokens", info)

    def test_rolling_paragraphs_break_every_30_seconds_without_punctuation(self):
        chunks = [(5 * i, [f"w{i}a", f"w{i}b"]) for i in range(14)]      # 0..65 s, no punctuation
        info, paras = self.clean("b.vtt", rolling_vtt(chunks))
        self.assertEqual([p[:10] for p in paras], ["[00:00:00]", "[00:00:30]", "[00:01:00]"])
        self.assertTrue(paras[0].endswith("w5b"))
        self.assertTrue(paras[1].startswith("[00:00:30] w6a"))
        self.assertEqual(info["words"], 28)

    def test_rolling_detected_from_overlap_without_tags(self):
        # e.g. an SRT exported from rolling captions: cues repeat the previous tail, no tags
        srt = ("1\n00:00:00,000 --> 00:00:02,000\none two three\n\n"
               "2\n00:00:02,000 --> 00:00:04,000\none two three four five\n\n"
               "3\n00:00:04,000 --> 00:00:06,000\nfour five six seven\n\n"
               "4\n00:00:06,000 --> 00:00:08,000\nsix seven eight\n")
        info, paras = self.clean("c.srt", srt)
        self.assertTrue(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] one two three four five six seven eight"])

    def test_overlap_ignores_case_and_punctuation(self):
        srt = ("1\n00:00:00,000 --> 00:00:02,000\nHello, my friends\n\n"
               "2\n00:00:02,000 --> 00:00:04,000\nhello my friends and welcome\n\n"
               "3\n00:00:04,000 --> 00:00:06,000\nAnd welcome back\n")
        info, paras = self.clean("d.srt", srt)
        self.assertTrue(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] Hello, my friends and welcome back"])

    def test_manual_vtt_strips_markup_and_keeps_real_repeats(self):
        text = ("﻿WEBVTT - lecture\n\nSTYLE\n::cue { color: yellow }\n\n"
                "NOTE written by hand\nsecond note line\n\n"
                "intro\n00:01.000 --> 00:03.000 line:90%\n<v Ana>Rock &amp; roll,\n<i>said she</i>.\n\n"
                "00:03.000 --> 00:04.000\nNo.\n\n"
                "00:04.000 --> 00:06.000\nNo, I said no.\n\n"
                "00:06.000 --> 00:07.000\nThank you.\n\n"
                "00:07.000 --> 00:08.000\nThank you.\n\n")
        info, paras = self.clean("e.vtt", text)
        self.assertFalse(info["rolling"])
        self.assertEqual(paras, ["[00:00:01] Rock & roll, said she. No. No, I said no. Thank you."])
        self.assertEqual(info["cues"], 5)

    def test_sentence_end_is_preferred_after_30_seconds(self):
        text = vtt([(0, 5, "Alpha beta."), (20, 25, "Gamma delta"), (31, 35, "epsilon zeta."),
                    (38, 40, "Eta theta.")])
        _, paras = self.clean("f.vtt", text)
        self.assertEqual(paras, ["[00:00:00] Alpha beta. Gamma delta epsilon zeta.", "[00:00:38] Eta theta."])

    def test_hard_break_after_45_seconds_without_sentence_end(self):
        text = vtt([(0, 5, "A b."), (20, 25, "c d"), (46, 50, "e f")])
        _, paras = self.clean("g.vtt", text)
        self.assertEqual(paras, ["[00:00:00] A b. c d", "[00:00:46] e f"])

    def test_srt_with_bom_crlf_hours_and_tags(self):
        srt = ("1\n01:02:03,400 --> 01:02:05,000\n<i>Late</i> in the talk\n\n"
               "2\n01:02:05,000 --> 01:02:07,000\n<b>we</b> stop.\n")
        info, paras = self.clean("h.srt", srt, newline="\r\n", bom=True)
        self.assertEqual(info["format"], "srt")
        self.assertEqual(paras, ["[01:02:03] Late in the talk we stop."])

    def test_pasted_transcript_with_timestamp_lines(self):
        text = "0:00\nhello everyone\n0:04\nthis is a test\n1:02:05\nlate line\n"
        info, paras = self.clean("i.txt", text)
        self.assertEqual((info["format"], info["timestamps"]), ("pasted", True))
        self.assertEqual(paras, ["[00:00:00] hello everyone this is a test", "[01:02:05] late line"])

    def test_pasted_transcript_with_timestamp_at_line_start(self):
        text = "0:00 hello everyone\n0:04 this is a test\n0:40 next part\n"
        _, paras = self.clean("j.txt", text)
        self.assertEqual(paras, ["[00:00:00] hello everyone this is a test", "[00:00:40] next part"])

    def test_pasted_text_without_timestamps_keeps_its_paragraphs(self):
        text = "First paragraph line one\nline two.\n\n\nSecond paragraph.\n"
        info, paras = self.clean("k.txt", text)
        self.assertEqual((info["format"], info["timestamps"]), ("pasted", False))
        self.assertEqual(paras, ["First paragraph line one line two.", "Second paragraph."])

    def test_class_tags_alone_are_not_rolling(self):
        # Spec-only test 2026-12-10: a colour class tag made manual captions rolling and lost "No,".
        text = vtt([(0, 1, "<c.yellow>No.</c>"), (1, 3, "<c.yellow>No, I said no.</c>"),
                    (3, 5, "<c.yellow>I said it twice.</c>")])
        info, paras = self.clean("ctag.vtt", text)
        self.assertFalse(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] No. No, I said no. I said it twice."])

    def test_natural_repeats_without_tags_are_not_rolling(self):
        # 2026-12-10: one of two pairs overlapping is no majority, and a one-word overlap
        # ("park." / "Park") is never merged in untagged captions; no word may be lost.
        srt = ("1\n00:00:00,000 --> 00:00:02,000\nWe walk to the park.\n\n"
               "2\n00:00:02,000 --> 00:00:04,000\nPark is green. We sit.\n\n"
               "3\n00:00:04,000 --> 00:00:06,000\nWe sit and talk.\n")
        info, paras = self.clean("nat.srt", srt)
        self.assertFalse(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] We walk to the park. Park is green. We sit. We sit and talk."])

    def test_untagged_rolling_keeps_a_one_word_overlap(self):
        # Rolling found by overlap alone: only overlaps of two or more words are merged.
        srt = ("1\n00:00:00,000 --> 00:00:02,000\none two three\n\n"
               "2\n00:00:02,000 --> 00:00:04,000\ntwo three four five\n\n"
               "3\n00:00:04,000 --> 00:00:06,000\nfour five six\n\n"
               "4\n00:00:06,000 --> 00:00:08,000\nsix is a number\n")
        info, paras = self.clean("one.srt", srt)
        self.assertTrue(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] one two three four five six six is a number"])

    def test_untagged_rolling_merges_a_one_word_line(self):
        # Live check 2026-12-10: YouTube automatic captions with the timing tags removed. A line
        # of one new word carries no tag and returns as a whole cue; it must appear once.
        text = vtt([(0, 2, "so let's start by\ntalking"), (2, 2.01, "so let's start by talking"),
                    (2.01, 3, "so let's start by talking\nabout"), (3, 3.01, "about"),
                    (3.01, 5, "about\nknowledge and facts"), (5, 5.01, "knowledge and facts"),
                    (5.01, 7, "knowledge and facts\nfor today")])
        info, paras = self.clean("one-word.vtt", text)
        self.assertTrue(info["rolling"])
        self.assertEqual(paras, ["[00:00:00] so let's start by talking about knowledge and facts for today"])

    def test_missing_input_or_output_folder_is_a_clean_error(self):
        src = self.write("ok.vtt", vtt([(0, 1, "Hello.")]))
        for args in (["clean", os.path.join(self.dir, "missing.vtt"), "--out", os.path.join(self.dir, "o.md")],
                     ["clean", src, "--out", os.path.join(self.dir, "no", "such", "o.md")]):
            with self.subTest(args=args[1][-11:] + " " + args[3][-11:]):
                res = self.run_script(*args, ok=False)
                self.assertEqual(res.returncode, 1)
                self.assertIn("error:", res.stderr)
                self.assertNotIn("Traceback", res.stderr)

    def test_input_without_text_fails(self):
        src = self.write("empty.vtt", "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\n \n\n")
        res = self.run_script("clean", src, "--out", os.path.join(self.dir, "o.md"), ok=False)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("no text", res.stderr.lower())


class PickTest(Base):
    @staticmethod
    def track():
        return [{"ext": "json3", "url": "https://example.invalid/a"}, {"ext": "vtt", "url": "https://example.invalid/b"}]

    def info(self, language, subs, auto, **extra):
        data = {"id": "abc123", "title": "Synthetic lecture", "channel": "Demo Channel",
                "upload_date": "20261113", "webpage_url": "https://www.youtube.com/watch?v=abc123",
                "duration": 3600, "language": language,
                "subtitles": {k: self.track() for k in subs},
                "automatic_captions": {k: self.track() for k in auto}}
        data.update(extra)
        return self.write("info.json", json.dumps(data))

    def pick(self, path, *args):
        return json.loads(self.run_script("pick", path, *args).stdout)

    def test_manual_track_in_spoken_language_first(self):
        r = self.pick(self.info("en", ["en", "live_chat"], ["en-orig", "en", "de"]))
        self.assertEqual((r["ok"], r["track"], r["kind"], r["machine_translated"]), (True, "en", "manual", False))
        self.assertEqual(r["lang"], "en")

    def test_metadata_for_provenance(self):
        r = self.pick(self.info("en", ["en"], []))
        self.assertEqual(r["meta"], {"title": "Synthetic lecture", "channel": "Demo Channel",
                                     "upload_date": "2026-11-13", "url": "https://www.youtube.com/watch?v=abc123",
                                     "duration": 3600})

    def test_channel_falls_back_to_uploader(self):
        path = self.info("en", ["en"], [])
        data = json.load(open(path, encoding="utf-8"))
        del data["channel"]
        data["uploader"] = "Uploader Name"
        path = self.write("info.json", json.dumps(data))
        self.assertEqual(self.pick(path)["meta"]["channel"], "Uploader Name")

    def test_regional_manual_track_matches_base_language(self):
        r = self.pick(self.info("en", ["en-US"], ["en-orig"]))
        self.assertEqual((r["track"], r["kind"]), ("en-US", "manual"))

    def test_manual_in_another_language_loses_to_spoken_automatic(self):
        r = self.pick(self.info("tr", ["en"], ["tr-orig", "tr", "en"]))
        self.assertEqual((r["track"], r["kind"], r["lang"], r["machine_translated"]),
                         ("tr-orig", "automatic", "tr", False))

    def test_spoken_language_from_orig_track_when_unknown(self):
        r = self.pick(self.info(None, [], ["de-orig", "de", "en"]))
        self.assertEqual((r["track"], r["lang"], r["kind"]), ("de-orig", "de", "automatic"))

    def test_automatic_without_orig_suffix(self):
        r = self.pick(self.info("en", [], ["en", "fr"]))
        self.assertEqual((r["track"], r["kind"]), ("en", "automatic"))

    def test_requested_language_translated_automatically(self):
        r = self.pick(self.info("tr", [], ["tr-orig", "en"]), "--lang", "en")
        self.assertEqual((r["track"], r["kind"], r["lang"], r["machine_translated"]),
                         ("en", "automatic", "en", True))

    def test_requested_language_with_manual_track_is_not_machine_translated(self):
        r = self.pick(self.info("tr", ["en"], ["tr-orig", "en"]), "--lang", "en")
        self.assertEqual((r["track"], r["kind"], r["machine_translated"]), ("en", "manual", False))

    def test_no_subtitles(self):
        r = self.pick(self.info("en", ["live_chat"], []))
        self.assertEqual((r["ok"], r["reason"]), (False, "no_subtitles"))

    def test_spoken_language_unknown_and_ambiguous(self):
        r = self.pick(self.info(None, ["en", "fr"], []))
        self.assertEqual((r["ok"], r["reason"]), (False, "spoken_language_unknown"))
        self.assertEqual(sorted(r["available"]["manual"]), ["en", "fr"])

    def test_requested_language_missing(self):
        r = self.pick(self.info("en", ["en"], ["en-orig"]), "--lang", "ja")
        self.assertEqual((r["ok"], r["reason"]), (False, "language_not_available"))


if __name__ == "__main__":
    unittest.main()
