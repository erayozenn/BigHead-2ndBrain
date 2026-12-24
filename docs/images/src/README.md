# README figure sources

The SVGs in `docs/images/` are built from the sources here. Edit a source, then rebuild:

```
pip install fonttools brotli
python docs/images/src/build.py <fonts folder>
```

`build.py` subsets the fonts to the characters each figure uses and embeds them, because an SVG
shown as an image on GitHub cannot load outside fonts. The fonts folder holds the WOFF2 files named
in `SPEC` inside `build.py`: Google Fonts' latin and latin-ext subsets of Newsreader (roman and
italic, variable) and IBM Plex Mono 400. Both are under the SIL Open Font License 1.1.

This is a maintainer tool, not part of the plugin; the plugin's hooks and scripts stay on the
Python standard library.

Look: a type specimen. Paper ground, one spot colour (`--spot`), hairline rules, no rounded
cards; serif for headings and prose, mono only for code, file names and measurements. States are
marked with italics and footnote numerals, not colour. Every figure has a light and a dark
palette through `prefers-color-scheme`.
