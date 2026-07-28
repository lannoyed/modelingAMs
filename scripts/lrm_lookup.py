#!/usr/bin/env python3
"""Look a term up in the LRM and print a paste-ready citation.

    python3 scripts/lrm_lookup.py transition
    python3 scripts/lrm_lookup.py '$mfactor' --all
    python3 scripts/lrm_lookup.py "shall not be treated as a keyword"

Consults `docs/lrm/symbols.tsv` first (built by `lrm_symbols.py`, ranked so the
defining mention comes first) and falls back to a full-text search for anything
that is not an indexed symbol — a phrase, a partial name, a sentence.

Output is formatted as the citation itself, not as grep output:

    LRM-2023 §4.5 (p. 72) — docs/lrm/05_4_expressions.txt:1441
    > 4.5.8 Transition filter

The formatting is the point. Repo rules require a verbatim quote plus a clause
number for every LRM claim (see SKILL.md, "quote-or-grep"), and
`lrm_cite_check.py` enforces it. If producing that costs one command, the rule
is cheap to follow; if it costs a manual page-number conversion every time, it
gets skipped. Paste the blockquote directly under a citation line and the
checker will verify it.
"""

import signal
import sys

from lrm_lib import LRM_DIR, Lrm, normalize

# This gets piped into head/less constantly; die quietly when the reader leaves.
signal.signal(signal.SIGPIPE, signal.SIG_DFL)

SYMBOLS = LRM_DIR / "symbols.tsv"
CONTEXT_LINES = 3


def symbol_rows(term: str):
    """Index rows for `term`: exact match, else case-insensitive."""
    if not SYMBOLS.exists():
        return []
    rows = [l.split("\t") for l in SYMBOLS.read_text().splitlines()[1:]]
    exact = [r for r in rows if r[0] == term]
    return exact or [r for r in rows if r[0].lower() == term.lower()]


def show(lrm: Lrm, clause, pdf_page: int, needle: str, page_text: str) -> None:
    """Print one hit as a citation plus the matching lines as a blockquote."""
    section = lrm.section_for(clause, pdf_page)
    cite = f"§{section.number}" if section else f"clause {clause.number}"
    lines = page_text.splitlines()
    n = normalize(needle)
    idx = next((i for i, l in enumerate(lines) if n in normalize(l)), None)
    if idx is None:  # matched across a line break; fall back to the page top
        idx = next((i for i, l in enumerate(lines) if l.strip()), 0)

    file_line = lrm.file_line(clause, pdf_page, idx)
    print(f"LRM-2023 {cite} (p. {lrm.printed_page(pdf_page)}) — "
          f"docs/lrm/{clause.filename}:{file_line}")
    for line in lines[idx:idx + CONTEXT_LINES]:
        if line.strip():
            print(f"> {line.strip()}")
    print()


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    show_all = "--all" in sys.argv
    if not args:
        print(__doc__.split("\n\n")[1].strip())
        return 2
    term = " ".join(args)

    lrm = Lrm()
    limit = 99 if show_all else 3

    rows = symbol_rows(term)
    if rows:
        for row in rows[:limit]:
            clause = lrm.clause(row[1])
            pdf_page = int(row[4])
            page_text = next(t for p, t in lrm.pages(clause) if p == pdf_page)
            show(lrm, clause, pdf_page, term, page_text)
        if len(rows) > limit:
            print(f"({len(rows) - limit} more — pass --all)")
        return 0

    hits = lrm.find(term)
    if not hits:
        print(f"no match for {term!r} in docs/lrm/")
        return 1
    for clause, pdf_page, page_text in hits[:limit]:
        show(lrm, clause, pdf_page, term, page_text)
    if len(hits) > limit:
        print(f"({len(hits) - limit} more — pass --all)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
