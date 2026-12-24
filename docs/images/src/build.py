"""Build the README figures: subset fonts to the glyphs each SVG uses and embed them as data URIs.

Maintainer tool, not part of the plugin. Needs: pip install fonttools brotli
Usage: python docs/images/src/build.py <fonts_dir> [out_dir]   (out_dir defaults to docs/images)

<fonts_dir> holds the WOFF2 files named in SPEC below (Google Fonts' latin and latin-ext subsets of
Newsreader, roman and italic variable fonts, and IBM Plex Mono 400), both under the SIL OFL 1.1.
Each source SVG names its fonts in a first-line comment: <!--fonts: display,text,semi,italic,mono-->
and holds /*FONTS*/ inside its <style>.
"""
import base64, html, io, re, sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools import subset

HERE = Path(__file__).parent
if len(sys.argv) < 2:
    sys.exit(__doc__)
FONTS = Path(sys.argv[1])
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent

# family name -> (files [latin, latin-ext], axis location)
SPEC = {
    "display": (["newsreader-latin.woff2", "newsreader-latin-ext.woff2"], {"wght": 480, "opsz": 72}, "normal"),
    "text":    (["newsreader-latin.woff2", "newsreader-latin-ext.woff2"], {"wght": 400, "opsz": 16}, "normal"),
    "semi":    (["newsreader-latin.woff2", "newsreader-latin-ext.woff2"], {"wght": 600, "opsz": 16}, "normal"),
    "italic":  (["newsreader-italic-latin.woff2", "newsreader-italic-latin-ext.woff2"], {"wght": 400, "opsz": 16}, "italic"),
    "dispital":(["newsreader-italic-latin.woff2", "newsreader-italic-latin-ext.woff2"], {"wght": 400, "opsz": 72}, "italic"),
    "mono":    (["ibm-plex-mono-400-latin.woff2", "ibm-plex-mono-400-latin-ext.woff2"], None, "normal"),
}

_cache = {}

def instance(file, loc):
    key = (file, tuple(sorted((loc or {}).items())))
    if key not in _cache:
        f = TTFont(FONTS / file)
        if loc and "fvar" in f:
            axes = {a.axisTag for a in f["fvar"].axes}
            f = instancer.instantiateVariableFont(f, {k: v for k, v in loc.items() if k in axes})
        buf = io.BytesIO(); f.flavor = None; f.save(buf)
        _cache[key] = buf.getvalue()
    return _cache[key]

def subset_face(raw, chars):
    f = TTFont(io.BytesIO(raw))
    cmap = f.getBestCmap()
    have = sorted(c for c in chars if ord(c) in cmap)
    if not have:
        return None, []
    opts = subset.Options(); opts.flavor = "woff"; opts.layout_features = ["kern", "liga", "tnum", "lnum", "onum"]
    opts.name_IDs = ["*"]; opts.notdef_outline = True
    s = subset.Subsetter(opts); s.populate(text="".join(have)); s.subset(f)
    buf = io.BytesIO(); f.flavor = "woff"; f.save(buf)
    return buf.getvalue(), have

def text_of(svg):
    parts = re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S)
    t = "".join(re.sub(r"<[^>]+>", "", p) for p in parts)
    t += "".join(re.findall(r"<title[^>]*>(.*?)</title>", svg, re.S))
    return set(html.unescape(t)) | set(" 0123456789")

def urange(chars):
    return ",".join(f"U+{ord(c):04X}" for c in chars)

for src in sorted(HERE.glob("*.svg")):
    svg = src.read_text(encoding="utf-8")
    m = re.match(r"<!--fonts:\s*([a-z, ]+)-->\n", svg)
    names = [n.strip() for n in m.group(1).split(",")] if m else []
    svg = svg[m.end():] if m else svg
    chars = text_of(svg)
    rules = []
    for n in names:
        files, loc, style = SPEC[n]
        for fl in files:
            data, have = subset_face(instance(fl, loc), chars)
            if data is None:
                continue
            b64 = base64.b64encode(data).decode()
            rules.append(f'@font-face{{font-family:"bh-{n}";font-style:{style};src:url(data:font/woff;base64,{b64}) format("woff");unicode-range:{urange(have)};}}')
    svg = svg.replace("/*FONTS*/", "\n    ".join(rules))
    (OUT / src.name).write_text(svg, encoding="utf-8", newline="\n")
    print(f"{src.name}: {len(svg)//1024} KiB, fonts {names}")
