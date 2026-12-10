#!/usr/bin/env python3
"""Video transcripts for the ingest skill: clean subtitles, choose a YouTube track. Standard library only.

Usage:
  transcript.py clean <file> --out <out.md>
  transcript.py pick <info.json> [--lang LANG]

clean reads WebVTT, SRT or a pasted transcript (UTF-8, BOM and CRLF accepted) and writes
markdown paragraphs of about 30 seconds, each starting with its time `[hh:mm:ss]`. Markup, cue
settings, NOTE/STYLE/REGION blocks and HTML entities are dropped. Rolling captions (YouTube
automatic subtitles repeat the previous line in every cue) are merged by word overlap; they are
recognised by inline timing tags or by more than half of the cues starting with the previous
cue's tail of two or more words, and then only overlaps of two or more words, or of a whole
cue, are merged. Other
captions lose only a cue that repeats the one before it, so a real "No. No, I said no." stays.
A paragraph ends at a sentence end once it spans 30 s, or anyway at 45 s; when the text has no
sentence punctuation (automatic captions) it ends at 30 s. Pasted text with `m:ss` / `h:mm:ss`
times (own line or line start) is treated the same way; pasted text without times keeps its own
paragraphs and gets no time prefix. Prints JSON: format, rolling, cues, words, paragraphs,
timestamps, est_tokens. Exit 1 when no text is found.

pick reads yt-dlp metadata (`yt-dlp -J --skip-download <url>`) and chooses a track: a manual
track in the spoken language, else the automatic `<lang>-orig` track (the spoken language), else
the automatic `<lang>` track. --lang asks for another language: a manual track if there is one,
else an automatic one marked machine_translated. Prints JSON with ok, track, kind (manual |
automatic), lang, machine_translated, ext, meta (title, channel, upload_date, url, duration) and
available tracks; when nothing fits, ok is false with a reason (no_subtitles,
spoken_language_unknown, no_track_in_spoken_language, language_not_available). This script never
runs yt-dlp and never fetches anything.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

PARA_SECONDS = 30
HARD_SECONDS = 45
TIME_RE = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
# Only inline timing tags mark rolling captions; a `<c.yellow>` class tag alone is styling
# (spec-only test 2026-12-10: it merged manual cues and lost a word).
INLINE_TIME_RE = re.compile(r"<\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}>")
TAG_RE = re.compile(r"<[^>]*>")
PASTED_LINE_RE = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\s*$")
PASTED_START_RE = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\s+(\S.*)$")
SRT_RE = re.compile(r"^\d+\s*\n\s*\d{1,2}:\d{2}:\d{2},\d{1,3}\s*-->", re.MULTILINE)
SENTENCE_END = (".", "?", "!", "…", '."', '?"', '!"')


# --- clean ---------------------------------------------------------------------------------

def seconds(m: re.Match) -> float:
    h, mi, s, frac = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(frac.ljust(3, "0")) / 1000


def clock(sec: float) -> str:
    sec = int(sec)
    return f"[{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}]"


def plain(raw: str) -> str:
    text = html.unescape(TAG_RE.sub("", raw)).replace("\xa0", " ")
    return " ".join(text.split())


def norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def parse_cues(text: str) -> tuple[list[tuple[float, str]], bool]:
    """WebVTT or SRT -> [(start seconds, plain text)] in file order, and whether inline timing
    tags were seen. A cue's text runs from its timing line to the next empty line; a line of
    spaces is cue text (YouTube puts one between the timing line and the words)."""
    cues: list[tuple[float, str]] = []
    tagged = False
    start = None
    lines: list[str] = []
    skipping = False

    def flush():
        nonlocal start, lines
        if start is not None:
            raw = "\n".join(lines)
            t = plain(raw.replace("\n", " "))
            if t:
                cues.append((start, t))
        start, lines = None, []

    for line in text.split("\n"):
        if line == "":
            flush()
            skipping = False
            continue
        if skipping:
            continue
        if start is not None:
            if INLINE_TIME_RE.search(line):
                tagged = True
            lines.append(line)
            continue
        if "-->" in line:
            m = TIME_RE.search(line.split("-->")[0])
            if m:
                start, lines = seconds(m), []
            continue
        if re.match(r"(NOTE|STYLE|REGION)(\s|$)", line):
            skipping = True
        # anything else outside a cue: the header or a cue identifier
    flush()
    return cues, tagged


def overlap(prev: list[str], cur: list[str]) -> int:
    """Largest k with the last k words of prev equal to the first k of cur (case and
    punctuation ignored)."""
    p = [norm(w) for w in prev[-len(cur):]] if cur else []
    c = [norm(w) for w in cur]
    for k in range(min(len(p), len(c)), 0, -1):
        if p[-k:] == c[:k]:
            return k
    return 0


def looks_rolling(cues: list[tuple[float, str]]) -> bool:
    """More than half of neighbouring cues (exact repeats left out) start with the previous
    cue's tail of two or more words. A strict majority: one natural repeat in two pairs
    ("We sit." / "We sit and talk.") is no evidence (2026-12-10)."""
    hits = total = 0
    for (_, a), (_, b) in zip(cues, cues[1:]):
        wa, wb = a.split(), b.split()
        if len(wa) < 2 or len(wb) < 2 or [norm(w) for w in wa] == [norm(w) for w in wb]:
            continue
        total += 1
        k = overlap(wa, wb)
        if k >= 2 and k < len(wb):
            hits += 1
    return hits * 2 > total


def units_from_cues(cues: list[tuple[float, str]], rolling: bool,
                    min_overlap: int = 1) -> list[tuple[float, list[str]]]:
    """min_overlap: shortest overlap merged in rolling captions. 1 when inline timing tags prove
    rolling; 2 when it is only guessed from overlap, so "park." / "Park is green" keeps both.
    An overlap that is a whole cue (this one or the one before) always merges: YouTube repeats a
    one-word line as its own cue (live check 2026-12-10: untagged, 69 words came out doubled)."""
    units: list[tuple[float, list[str]]] = []
    if rolling:
        emitted: list[str] = []
        prev_words: list[str] = []
        for start, t in cues:
            words = t.split()
            k = overlap(emitted, words)
            whole = k > 0 and k == min(len(prev_words), len(words))
            new = words[k if k >= min_overlap or whole else 0:]
            prev_words = words
            if new:
                units.append((start, new))
                emitted.extend(new)
        return units
    prev = None
    for start, t in cues:
        key = [norm(w) for w in t.split()]
        if key != prev:
            units.append((start, t.split()))
        prev = key
    return units


def paragraphs(units: list[tuple[float, list[str]]]) -> list[str]:
    punct = any(w.endswith(SENTENCE_END) for _, ws in units for w in ws)
    out: list[str] = []
    para_start, words = None, []
    for start, ws in units:
        if para_start is not None:
            elapsed = start - para_start
            ends = bool(words) and words[-1].endswith(SENTENCE_END)
            if elapsed >= PARA_SECONDS and (ends or elapsed >= HARD_SECONDS or not punct):
                out.append(f"{clock(para_start)} {' '.join(words)}")
                para_start, words = None, []
        if para_start is None:
            para_start = start
        words.extend(ws)
    if words:
        out.append(f"{clock(para_start)} {' '.join(words)}")
    return out


def parse_pasted(text: str) -> tuple[list[tuple[float, list[str]]], list[str]]:
    """-> (timed units, untimed paragraphs); one of them is empty."""
    units: list[tuple[float, list[str]]] = []
    cur: tuple[float, list[str]] | None = None

    def to_sec(stamp: str) -> float:
        parts = [int(x) for x in stamp.split(":")]
        while len(parts) < 3:
            parts.insert(0, 0)
        return parts[0] * 3600 + parts[1] * 60 + parts[2]

    lines = text.split("\n")
    if any(PASTED_LINE_RE.match(l) or PASTED_START_RE.match(l) for l in lines):
        for line in lines:
            m = PASTED_LINE_RE.match(line)
            n = None if m else PASTED_START_RE.match(line)
            if m or n:
                if cur and cur[1]:
                    units.append(cur)
                cur = (to_sec((m or n).group(1)), [])
                if n:
                    cur[1].extend(plain(n.group(2)).split())
            elif cur is not None:
                cur[1].extend(plain(line).split())
            elif plain(line):
                cur = (0.0, plain(line).split())
        if cur and cur[1]:
            units.append(cur)
        return units, []
    blocks = re.split(r"\n\s*\n", text)
    return [], [p for p in (plain(b) for b in blocks) if p]


def clean(src: Path, out: Path) -> dict:
    try:
        text = src.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        sys.exit(f"error: cannot read {src}: {e.strerror or e}")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    first = text.lstrip().split("\n", 1)[0]
    rolling = False
    if first.startswith("WEBVTT") or SRT_RE.search(text):
        fmt = "vtt" if first.startswith("WEBVTT") else "srt"
        cues, tagged = parse_cues(text)
        rolling = tagged or looks_rolling(cues)
        paras = paragraphs(units_from_cues(cues, rolling, 1 if tagged else 2))
        n_cues, timed = len(cues), True
    else:
        fmt = "pasted"
        units, untimed = parse_pasted(text)
        paras = paragraphs(units) if units else untimed
        n_cues, timed = len(units) or len(untimed), bool(units)
    if not paras:
        sys.exit("error: no text found in " + src.name)
    md = "\n\n".join(paras) + "\n"
    try:
        out.write_text(md, encoding="utf-8", newline="\n")
    except OSError as e:  # e.g. the --out folder does not exist; it is not created
        sys.exit(f"error: cannot write {out}: {e.strerror or e}")
    words = sum(len((p.split("] ", 1)[1] if timed else p).split()) for p in paras)
    return {"out": str(out), "format": fmt, "rolling": rolling, "cues": n_cues, "words": words,
            "paragraphs": len(paras), "timestamps": timed, "est_tokens": len(md) // 4}


# --- pick ----------------------------------------------------------------------------------

def base(lang: str | None) -> str | None:
    return lang.split("-")[0].lower() if lang else None


def pick(info: dict, want: str | None) -> dict:
    def tracks(key):
        d = info.get(key) or {}
        return {k: v for k, v in d.items() if k != "live_chat" and v} if isinstance(d, dict) else {}

    manual, auto = tracks("subtitles"), tracks("automatic_captions")
    date = str(info.get("upload_date") or "")
    meta = {"title": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
            "upload_date": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if re.fullmatch(r"\d{8}", date) else None,
            "url": info.get("webpage_url") or info.get("original_url"), "duration": info.get("duration")}
    available = {"manual": sorted(manual), "automatic": sorted(auto)}
    origs = sorted(k[:-5] for k in auto if k.endswith("-orig"))
    spoken = base(info.get("language")) or (base(origs[0]) if origs else None)

    def result(track, kind, lang, translated):
        formats = (manual if kind == "manual" else auto)[track]
        exts = [f.get("ext") for f in formats if isinstance(f, dict)]
        return {"ok": True, "track": track, "kind": kind, "lang": lang, "machine_translated": translated,
                "ext": "vtt" if "vtt" in exts else (exts[0] if exts else None), "meta": meta,
                "available": available, "spoken": spoken}

    def fail(reason):
        return {"ok": False, "reason": reason, "meta": meta, "available": available, "spoken": spoken}

    def find(pool, lang, extra=()):
        for k in [*extra, lang]:
            if k in pool:
                return k
        return next((k for k in sorted(pool) if base(k) == lang and not k.endswith("-orig")), None)

    if not manual and not auto:
        return fail("no_subtitles")
    target = base(want) if want else spoken
    if target is None:
        return fail("spoken_language_unknown")
    k = find(manual, target)
    if k:
        return result(k, "manual", target, False)
    k = find(auto, target, (f"{target}-orig",) if target == spoken else ())
    if k:
        return result(k, "automatic", target, target != spoken)
    return fail("language_not_available" if want else "no_track_in_spoken_language")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clean", help="VTT / SRT / pasted transcript -> timed markdown paragraphs")
    c.add_argument("file", type=Path)
    c.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("pick", help="choose a subtitle track from yt-dlp -J metadata")
    p.add_argument("info", type=Path)
    p.add_argument("--lang", help="another language than the spoken one (machine-translated if automatic)")
    args = ap.parse_args()
    if args.cmd == "clean":
        report = clean(args.file, args.out)
    else:
        try:
            info = json.loads(args.info.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            sys.exit(f"error: cannot read {args.info.name}: {e}")
        if not isinstance(info, dict):
            sys.exit("error: not yt-dlp metadata (expected a JSON object)")
        report = pick(info, args.lang)
    print(json.dumps(report))  # ASCII-escaped: Windows consoles may not be UTF-8


if __name__ == "__main__":
    main()
