# LRM ground-truth text

Verbatim, greppable per-clause text of the Verilog-AMS Language Reference
Manual. Agents grep these files instead of recalling the standard from memory
(see `.claude/skills/verilog-ams/SKILL.md`, "LRM ground truth — quote-or-grep").

## Status: populated

Source: **`VAMS-LRM-2023.pdf`** (Accellera Std VAMS-2023, dated Feb 14 2024,
442 pages), committed at the repo root by the maintainer — do **not** re-download
it. Converted by `scripts/lrm_convert.py` with `pdftotext -layout`; no LLM is in
the loop, so nothing here can be mis-distilled.

Contents of this directory:

| File | What |
|------|------|
| `INDEX.md` | Topic map: clause -> file + PDF page, generated from the PDF bookmarks |
| `NN_<slug>.txt` | One file per top-level clause/annex, verbatim (22 files, ~1.3 MB) |

The formal-syntax (BNF) annex is additionally copied verbatim to
`.claude/skills/verilog-ams/references/grammar_bnf.txt` — check that first when
the question is "is this construct legal, and where may it appear".

Clause files deliberately **overlap by one page**: a clause can end on the page
carrying the next clause's heading, and duplicated text is preferable to a
grep-invisible tail. `INDEX.md` attributes each subsection to the clause that
actually owns it, so the page map itself has no such overlap.

## Regenerating

Only needed if the PDF is replaced with a different revision:

```sh
pip install pypdf              # bookmarks/outline
apt-get install poppler-utils  # pdftotext
python3 scripts/lrm_convert.py                  # picks up ./VAMS-LRM-2023.pdf
python3 scripts/lrm_convert.py path/to/other.pdf
```

The script splits on top-level bookmarks; given a PDF with no outline it falls
back to fixed 50-page chunks, so the text stays greppable either way.

## Citing

The repo docs elsewhere reference LRM 2.4 (2014); VAMS-2023 is Accellera's newer
revision of the same standard. **Tag every clause citation with the revision it
came from** — e.g. "LRM-2023 §5.6.1" — since clause numbering has moved between
revisions.

Page numbers: `INDEX.md` lists *PDF* pages (1-based position in the file). In the
body of the document these run exactly 13 ahead of the printed page numbers used
by the LRM's own table of contents and cross-references (PDF p. 14 = printed p. 1).
