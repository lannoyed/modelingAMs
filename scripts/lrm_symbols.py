#!/usr/bin/env python3
"""Build `docs/lrm/symbols.tsv` — a symbol -> clause/page index over the LRM.

    python3 scripts/lrm_symbols.py            regenerate the index
    python3 scripts/lrm_symbols.py --check    fail if the committed index is stale

`INDEX.md` answers "which file is analog behavior in". It does not answer
"where is `$mfactor`, `laplace_zd`, `paramset`, `driver_update`" — and 1.3 MB
across 22 files is too much to grep by hand for every such question. This index
makes that lookup one command (`lrm_lookup.py`), which is what keeps the
quote-or-grep rule cheap enough to actually follow.

Deterministic, like `lrm_convert.py`: no LLM, no judgement, same output every
run. Symbols come from Annex B's reserved-keyword table (which includes every
analog operator) and from the `$`-prefixed system tasks and functions found in
the text.

Occurrences are ranked so the *defining* mention sorts first:

    0  a numbered section heading naming the symbol ("4.5.8 Transition filter")
    1  a grammar production, or normative "shall" prose, mentioning it
    2  everything else

Only the top few occurrences per symbol are kept — the point is to land the
reader on the right page, not to be a concordance.
"""

import re
import sys
from pathlib import Path

from lrm_lib import LRM_DIR, Lrm, annex_b_keywords

OUT = LRM_DIR / "symbols.tsv"
KEEP_PER_SYMBOL = 4

HEADING_RE = re.compile(r"^\s*(?:[0-9]+(?:\.[0-9]+)*|[A-Z]\.[0-9]+)\s+\S")
SYSTF_RE = re.compile(r"\$[a-z_][a-z0-9_]*")

# Annex G is the change history and Annex H the glossary — both informative, and
# both full of headings that name a symbol ("$abstime", "paramset") without
# defining it. Left alone they outrank the normative clause that does, so a
# lookup for `transition` would land in a list of changes since the 2014 LRM.
INFORMATIVE = {"G", "H"}
INFORMATIVE_PENALTY = 3


def rank(line: str, symbol: str, clause_number: str) -> int:
    if HEADING_RE.match(line) and symbol.lower() in line.lower():
        base = 0
    elif "::=" in line or " shall " in line:
        base = 1
    else:
        base = 2
    return base + (INFORMATIVE_PENALTY if clause_number in INFORMATIVE else 0)


def build(lrm: Lrm) -> str:
    keywords = set(annex_b_keywords(lrm))
    # Word-boundary match per keyword would mean 200+ regex passes per line;
    # tokenize once and look up instead.
    token_re = re.compile(r"\$?[A-Za-z_][A-Za-z0-9_]*")

    hits: dict[str, list[tuple[int, int, str, int, int]]] = {}
    for clause in lrm.clauses:
        if not clause.number:
            continue  # front matter / contents: never the defining location
        for pdf_page, page_text in lrm.pages(clause):
            if pdf_page > clause.owned_last_page:
                continue  # the overlap page belongs to the next clause
            for line in page_text.splitlines():
                tokens = token_re.findall(line)
                names = {t for t in tokens
                         if t in keywords or (t.startswith("$") and SYSTF_RE.fullmatch(t))}
                # Section headings title-case their subject ("4.5.8 Transition
                # filter"), so an exact-case scan misses the one line that most
                # reliably marks where a symbol is defined.
                if HEADING_RE.match(line):
                    names |= {t.lower() for t in tokens if t.lower() in keywords}
                for name in names:
                    hits.setdefault(name, []).append(
                        (rank(line, name, clause.number), pdf_page, clause.number)
                    )

    rows = ["symbol\tclause\tprinted_page\tfile\tpdf_page\trank"]
    for symbol in sorted(hits):
        # One row per page: several mentions on a page are one place to look.
        by_page: dict[int, tuple[int, int, str]] = {}
        for r, pdf_page, clause_num in hits[symbol]:
            if pdf_page not in by_page or r < by_page[pdf_page][0]:
                by_page[pdf_page] = (r, pdf_page, clause_num)
        best = sorted(by_page.values())[:KEEP_PER_SYMBOL]
        for r, pdf_page, clause_num in best:
            clause = lrm.clause(clause_num)
            rows.append(f"{symbol}\t{clause_num}\t{lrm.printed_page(pdf_page)}\t"
                        f"{clause.filename}\t{pdf_page}\t{r}")
    return "\n".join(rows) + "\n"


def main() -> int:
    lrm = Lrm()
    content = build(lrm)
    if "--check" in sys.argv:
        if not OUT.exists():
            print(f"error: {OUT} missing — run scripts/lrm_symbols.py")
            return 1
        if OUT.read_text() != content:
            print(f"error: {OUT} is stale — re-run scripts/lrm_symbols.py")
            return 1
        print(f"lrm_symbols: {OUT.name} up to date")
        return 0
    OUT.write_text(content)
    print(f"wrote {content.count(chr(10))} rows to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
