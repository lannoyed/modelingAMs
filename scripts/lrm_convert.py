#!/usr/bin/env python3
"""Convert the Verilog-AMS LRM PDF into greppable per-clause text files.

One-shot, token-free pipeline (no LLM involved):

    python3 scripts/lrm_convert.py [path/to/VAMS-LRM.pdf]
    python3 scripts/lrm_convert.py --check     regenerate to a temp dir and
                                               diff against the committed tree

`--check` exists because the value of docs/lrm/ is that it is a pure function
of the PDF. A hand-edited "clarification" inside a ground-truth file would be
invisible to review and would poison every citation downstream — including
lrm_cite_check.py's, which would then happily verify against the tampered text.

Produces:
  docs/lrm/<NN>_<slug>.txt          one file per top-level clause/annex,
                                    extracted verbatim with `pdftotext -layout`
  docs/lrm/INDEX.md                 two-level outline -> file + PDF page map,
                                    generated from the PDF bookmarks
  .claude/skills/verilog-ams/references/grammar_bnf.txt
                                    the formal-syntax annex, verbatim

Rationale (see .claude/skills/verilog-ams/SKILL.md, "LRM ground truth"):
agents grep the normative text instead of recalling it, so the conversion
must be verbatim — no summarization step is allowed in this pipeline.

Requires: pypdf (outline/bookmarks), poppler-utils (pdftotext).
"""

import re
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader

REPO = Path(__file__).resolve().parent.parent
# The LRM PDF is committed at the repo root; docs/ is kept as a fallback for
# anyone who dropped their own copy there.
DEFAULT_PDFS = (REPO / "VAMS-LRM-2023.pdf", REPO / "docs" / "VAMS-LRM-2023.pdf")
OUT_DIR = REPO / "docs" / "lrm"
GRAMMAR_OUT = REPO / ".claude" / "skills" / "verilog-ams" / "references" / "grammar_bnf.txt"

# Bookmark titles that mark the formal-syntax annex across LRM revisions.
GRAMMAR_ANNEX_RE = re.compile(r"formal\s+syntax|syntax\s+definition", re.IGNORECASE)


def slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return s[:60]


def flat_outline(reader: PdfReader):
    """Return [(level, title, zero_based_page)] for the first two outline levels.

    pypdf outlines interleave Destination objects and nested lists (children
    follow their parent as a list), hence the manual walk.
    """
    out = []

    def collect(items, level):
        for item in items:
            if isinstance(item, list):
                collect(item, level + 1)
            elif level <= 1:
                try:
                    page = reader.get_destination_page_number(item)
                except Exception:
                    continue
                out.append((level, item.title.strip(), page))

    collect(reader.outline, 0)
    return out


def pdftotext(pdf: Path, first: int, last: int, dest: Path) -> None:
    subprocess.run(
        ["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(pdf), str(dest)],
        check=True,
    )


def convert(pdf: Path, out_dir: Path, grammar_out: Path) -> int:
    """Convert `pdf` into `out_dir`. Split out of main() so --check can aim it
    at a temp directory and compare, rather than overwriting the real tree."""
    if not pdf.exists():
        print(f"error: {pdf} not found.")
        print("Place the Verilog-AMS LRM PDF at that path (it is normally committed")
        print("at the repo root as VAMS-LRM-2023.pdf) or pass its path as an argument.")
        return 1

    reader = PdfReader(str(pdf))
    n_pages = len(reader.pages)
    outline = flat_outline(reader)
    top = [(t, p) for lvl, t, p in outline if lvl == 0]

    out_dir.mkdir(parents=True, exist_ok=True)
    grammar_out.parent.mkdir(parents=True, exist_ok=True)

    index_lines = [
        "# Verilog-AMS LRM — greppable text index",
        "",
        f"Source: `{pdf.name}` ({n_pages} pages), converted verbatim by",
        "`scripts/lrm_convert.py` (pdftotext -layout). Grep these files instead of",
        "recalling the standard from memory; page numbers below are PDF pages.",
        "",
    ]

    if not top:
        # No bookmarks: fall back to fixed 50-page chunks so the text is still greppable.
        print("warning: PDF has no outline; falling back to 50-page chunks")
        for start in range(1, n_pages + 1, 50):
            end = min(start + 49, n_pages)
            dest = out_dir / f"pages_{start:04d}_{end:04d}.txt"
            pdftotext(pdf, start, end, dest)
            index_lines.append(f"- `{dest.name}` — PDF pages {start}-{end}")
    else:
        for i, (title, page0) in enumerate(top):
            first = page0 + 1
            next_page0 = top[i + 1][1] if i + 1 < len(top) else n_pages
            # Include the boundary page on both sides: a clause can end on the
            # page where the next one's heading sits. Slight duplication is
            # preferable to grep-invisible tail text.
            last = next_page0 + 1 if i + 1 < len(top) else n_pages
            dest = out_dir / f"{i:02d}_{slugify(title)}.txt"
            pdftotext(pdf, first, last, dest)
            index_lines.append(f"\n## `{dest.name}` — {title} (PDF pp. {first}-{last})")
            # Subsections are listed up to (not including) the next clause's
            # start page, so the shared boundary page's headings are attributed
            # to the clause that owns them even though its text appears in both.
            for lvl, t, p in outline:
                if lvl == 1 and page0 <= p < next_page0:
                    index_lines.append(f"- {t} (p. {p + 1})")
            if GRAMMAR_ANNEX_RE.search(title):
                grammar_out.write_bytes(dest.read_bytes())
                print(f"grammar annex '{title}' -> {grammar_out}")

    (out_dir / "INDEX.md").write_text("\n".join(index_lines) + "\n")
    print(f"wrote {len(list(out_dir.glob('*.txt')))} text files + INDEX.md to {out_dir}")
    if top and not grammar_out.exists():
        print("warning: no bookmark matched the formal-syntax annex; extract it manually")
    return 0


def check() -> int:
    """Regenerate into a temp dir and diff against the committed tree."""
    import filecmp
    import tempfile

    pdf = next((p for p in DEFAULT_PDFS if p.exists()), DEFAULT_PDFS[0])
    with tempfile.TemporaryDirectory() as tmp:
        tmp_out = Path(tmp) / "lrm"
        tmp_grammar = Path(tmp) / "grammar_bnf.txt"
        rc = convert(pdf, tmp_out, tmp_grammar)
        if rc:
            return rc

        # Only compare what this script produces. docs/lrm/symbols.tsv is
        # generated by lrm_symbols.py and has its own --check.
        produced = sorted(p.name for p in tmp_out.iterdir())
        committed = sorted(p.name for p in OUT_DIR.iterdir()
                           if p.name != "symbols.tsv" and p.name != "README.md")
        problems = []
        if produced != committed:
            problems.append(f"file list differs: only committed "
                            f"{sorted(set(committed) - set(produced))}, only regenerated "
                            f"{sorted(set(produced) - set(committed))}")
        for name in sorted(set(produced) & set(committed)):
            if not filecmp.cmp(tmp_out / name, OUT_DIR / name, shallow=False):
                problems.append(f"docs/lrm/{name} differs from the PDF-derived text")
        if tmp_grammar.exists() and not filecmp.cmp(tmp_grammar, GRAMMAR_OUT, shallow=False):
            problems.append(f"{GRAMMAR_OUT.relative_to(REPO)} differs from the PDF-derived text")

        for p in problems:
            print(f"error: {p}")
        if not problems:
            print("lrm_convert: docs/lrm/ matches the PDF")
        return len(problems)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--check" in sys.argv:
        return min(check(), 255)
    pdf = Path(args[0]) if args else next(
        (p for p in DEFAULT_PDFS if p.exists()), DEFAULT_PDFS[0])
    return convert(pdf, OUT_DIR, GRAMMAR_OUT)


if __name__ == "__main__":
    sys.exit(main())
