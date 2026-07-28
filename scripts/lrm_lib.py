#!/usr/bin/env python3
"""Shared resolution layer over the converted LRM text in `docs/lrm/`.

Used by `lrm_cite_check.py`, `lrm_symbols.py` and `lrm_lookup.py`. Reads the
committed `docs/lrm/INDEX.md` rather than the PDF, so every consumer runs on
stdlib Python alone — no pypdf, no poppler, no 40 MB PDF.

Two facts about the converted text drive the whole design:

1. **Clause files overlap by one page.** A clause can end on the page carrying
   the next clause's heading, so `07_6_hierarchical_structures.txt`'s opening
   also appears at the tail of `06_5_analog_behavior.txt`. A grep hit's
   *filename* is therefore not its clause. Attribution here goes through the
   citation's own number (`6.2` -> clause `6`) and, for text found by search,
   through the page the text physically sits on.

2. **`pdftotext` marks page breaks with form feeds.** Splitting a clause file
   on "\f" recovers exact PDF page numbers, which is how a search hit is
   mapped back to its owning clause and to a printed page number.
"""

import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LRM_DIR = REPO / "docs" / "lrm"
INDEX_MD = LRM_DIR / "INDEX.md"

# INDEX.md lists PDF pages (1-based position in the file). Inside the document
# body these run exactly 13 ahead of the LRM's own printed page numbers, which
# are what its table of contents and cross-references use.
PAGE_OFFSET = 13

_CLAUSE_RE = re.compile(r"^## `(?P<file>[^`]+)` — (?P<title>.+) \(PDF pp\. (?P<first>\d+)-(?P<last>\d+)\)")
_SECTION_RE = re.compile(r"^- (?P<num>[0-9]+(?:\.[0-9]+)*|[A-Z](?:\.[0-9]+)*) (?P<title>.+) \(p\. (?P<page>\d+)\)")
# "1. Verilog-AMS introduction" -> 1 ; "Annex A (normative) ..." -> A
_CLAUSE_NUM_RE = re.compile(r"^(?:Annex\s+([A-Z])\b|(\d+)\.)")

# Citations as they appear in repo prose: "LRM-2023 §6.2", "LRM-2023 Annex A.2",
# "LRM-2023 Annex D §D.1". A trailing ".x" marks a prose placeholder, not a
# claim about the standard, and is deliberately not matched.
CITATION_RE = re.compile(
    r"LRM-2023\s+(?:Annex\s+[A-Z]\s+§|Annex\s+|§)?\s*"
    r"(?P<num>[0-9]+(?:\.[0-9]+)*|[A-Z](?:\.[0-9]+)*)(?![.\w])"
)


@dataclass
class Clause:
    number: str          # "6", "A", "" for front matter
    title: str
    filename: str
    first_page: int      # PDF page of this clause's heading
    file_last_page: int  # last page in the file, i.e. including the overlap
    owned_last_page: int # last page this clause actually owns (no overlap)

    @property
    def path(self) -> Path:
        return LRM_DIR / self.filename


@dataclass
class Section:
    number: str          # "6.2", "A.2", "D.1"
    title: str
    page: int            # PDF page

    @property
    def clause_number(self) -> str:
        return self.number.split(".")[0]


def _dehyphenate(text: str, join: bool) -> str:
    """Undo the LRM's end-of-line hyphenation ("parame-\\nters")."""
    return re.sub(r"-\s*\n\s*", "" if join else "-", text)


def normalize(text: str, join_hyphens: bool = True) -> str:
    """Fold text to a form that survives PDF layout extraction.

    Collapses whitespace, folds typographic punctuation to ASCII, lowercases.
    `join_hyphens` controls the ambiguous case: a line-end hyphen is either a
    wrapped word ("parame-\\nters" -> "parameters") or a real one ("well-\\nknown"
    -> "well-known"). Callers check a needle against both readings rather than
    guessing, so a genuine hyphen never reads as a failed match.
    """
    text = _dehyphenate(text, join_hyphens)
    # The PDF renders Verilog's backtick as a typographic opening quote, so the
    # standard's own text reads "the ‘timescale directive" where a model header
    # writes `timescale. Same token, different glyph after extraction.
    text = (text.replace("`", "'").replace("’", "'").replace("‘", "'")
                .replace("“", '"').replace("”", '"')
                .replace("—", "-").replace("–", "-")
                .replace("…", "..."))
    return re.sub(r"\s+", " ", text).strip().lower()


class Lrm:
    """The converted LRM: clause/section map plus page-accurate text access."""

    def __init__(self, index_md: Path = INDEX_MD):
        if not index_md.exists():
            raise FileNotFoundError(
                f"{index_md} not found — run scripts/lrm_convert.py first"
            )
        self.clauses: list[Clause] = []
        self.sections: dict[str, Section] = {}
        self._pages_cache: dict[str, list[tuple[int, str]]] = {}
        self._parse(index_md)

    def _parse(self, index_md: Path) -> None:
        current: Clause | None = None
        for line in index_md.read_text().splitlines():
            m = _CLAUSE_RE.match(line)
            if m:
                num = _CLAUSE_NUM_RE.match(m["title"])
                current = Clause(
                    number=(num.group(1) or num.group(2)) if num else "",
                    title=m["title"],
                    filename=m["file"],
                    first_page=int(m["first"]),
                    file_last_page=int(m["last"]),
                    owned_last_page=int(m["last"]),  # tightened below
                )
                self.clauses.append(current)
                continue
            m = _SECTION_RE.match(line)
            if m and current is not None:
                self.sections[m["num"]] = Section(m["num"], m["title"].strip(), int(m["page"]))

        # A clause owns pages up to the page before the next clause's heading;
        # the file itself carries one page more (the deliberate overlap).
        for i, clause in enumerate(self.clauses[:-1]):
            clause.owned_last_page = self.clauses[i + 1].first_page - 1

    # -- lookup ------------------------------------------------------------

    def clause(self, number: str) -> Clause | None:
        return next((c for c in self.clauses if c.number == number), None)

    def section(self, number: str) -> Section | None:
        return self.sections.get(number)

    def resolve(self, citation: str) -> tuple[Clause | None, Section | None]:
        """Map a citation number ("6.2", "A.2", "6") to its owning clause.

        Attribution is by number, never by which file the text turns up in —
        see the module docstring.
        """
        section = self.sections.get(citation)
        clause = self.clause(citation.split(".")[0])
        return clause, section

    def owning_clause(self, pdf_page: int) -> Clause | None:
        """The clause that owns a PDF page, ignoring the one-page file overlap."""
        return next(
            (c for c in self.clauses if c.first_page <= pdf_page <= c.owned_last_page),
            None,
        )

    @staticmethod
    def printed_page(pdf_page: int) -> int:
        return pdf_page - PAGE_OFFSET

    # -- text --------------------------------------------------------------

    def pages(self, clause: Clause) -> list[tuple[int, str]]:
        """[(pdf_page, page_text)] for a clause file, page-accurate via form feeds."""
        if clause.filename not in self._pages_cache:
            chunks = clause.path.read_text(errors="replace").split("\f")
            self._pages_cache[clause.filename] = [
                (clause.first_page + i, text) for i, text in enumerate(chunks)
            ]
        return self._pages_cache[clause.filename]

    def clause_text(self, clause: Clause, owned_only: bool = True) -> str:
        """A clause's text. `owned_only` drops the trailing overlap page."""
        pages = self.pages(clause)
        if owned_only:
            pages = [(p, t) for p, t in pages if p <= clause.owned_last_page]
        return "\f".join(t for _, t in pages)

    def section_for(self, clause: Clause, pdf_page: int) -> Section | None:
        """The deepest indexed subsection that starts at or before `pdf_page`.

        INDEX.md carries two outline levels, so this lands on "4.5" rather than
        "4.5.8" — enough to cite the clause honestly. A caller that needs the
        deeper number reads it off the heading in the text.
        """
        candidates = [s for s in self.sections.values()
                      if s.clause_number == clause.number and s.page <= pdf_page]
        # Two subsections often start on the same page; the later one in
        # document order is the one the text at that point belongs to.
        return candidates[-1] if candidates else None

    def file_line(self, clause: Clause, pdf_page: int, line_in_page: int) -> int:
        """1-based line number within the clause file, for `file:line` output."""
        # A page chunk ends with the newline that terminates its last line (the
        # form feed follows it), so its line count is exactly its newline count
        # — adding one for the final line would drift a page per page.
        before = sum(t.count("\n") for p, t in self.pages(clause) if p < pdf_page)
        return before + line_in_page + 1

    def find(self, needle: str) -> list[tuple[Clause, int, str]]:
        """Search every clause for normalized `needle`.

        Returns [(owning_clause, pdf_page, page_text)]. Pages are attributed by
        physical position, so a hit in a file's overlap page is reported under
        the clause that actually owns it — not the file it was found in.
        """
        hits, seen = [], set()
        for clause in self.clauses:
            if not clause.number:
                continue  # cover pages and the table of contents cite nothing
            for pdf_page, text in self.pages(clause):
                if not contains(text, needle):
                    continue
                owner = self.owning_clause(pdf_page) or clause
                if pdf_page in seen:
                    continue
                seen.add(pdf_page)
                hits.append((owner, pdf_page, text))
        return hits


def contains(haystack: str, needle: str) -> bool:
    """True if `needle` occurs in `haystack` under either hyphen reading."""
    n = normalize(needle)
    return n in normalize(haystack, True) or n in normalize(haystack, False)


def contains_code(haystack: str, needle: str) -> bool:
    """`contains` for quoted code/BNF, ignoring whitespace entirely.

    Grammar productions get re-spaced when they are pasted into repo prose —
    Annex A.2 writes `{ , parameter_declaration }` where `pitfalls/parameters.md`
    writes `{, parameter_declaration}`. That is a formatting difference, not a
    misquote, so code comparison drops whitespace rather than collapsing it.
    """
    squash = lambda s: re.sub(r"\s+", "", normalize(s))
    return squash(needle) in squash(haystack)


_KEYWORD_RE = re.compile(r"^[a-z][a-z0-9_$]*$")


def annex_b_keywords(lrm: "Lrm") -> list[str]:
    """The reserved-keyword list, extracted from Annex B's Table B.1.

    `pdftotext -layout` preserves the annex's three-column table, so a row
    splits on runs of two or more spaces. Everything before the table caption
    is prose and page furniture; identifiers are lowercase by construction,
    which drops the running headers without a hand-maintained denylist.
    """
    clause = next((c for c in lrm.clauses if c.number == "B"), None)
    if clause is None:
        return []
    text = lrm.clause_text(clause)
    started, found = False, set()
    for line in text.splitlines():
        if "Table B.1" in line:
            started = True
            continue
        if not started:
            continue
        for token in re.split(r"\s{2,}", line.strip()):
            if _KEYWORD_RE.match(token):
                found.add(token)
    return sorted(found)


def quote_fragments(quote: str) -> list[str]:
    """Split an edited quote into the fragments that must appear verbatim.

    Repo prose quotes the LRM the way people actually quote: with elisions
    ("...") and bracketed substitutions ("[they]" for "the analog blocks").
    Each surviving fragment is still verbatim text and is checked as such; the
    edits themselves are treated as wildcards. Fragments under three words are
    dropped — they carry no evidential weight and would match anything.
    """
    parts = re.split(r"\.\.\.|…|\[[^\]]*\]", quote)
    return [p for p in (s.strip(" ,;:\"'") for s in parts) if len(p.split()) >= 3]
