#!/usr/bin/env python3
"""Verify every LRM citation in the repo against the text in `docs/lrm/`.

    python3 scripts/lrm_cite_check.py [file ...]   (default: the whole scan set)
    python3 scripts/lrm_cite_check.py --list       show what is checked, and why
    python3 scripts/lrm_cite_check.py --self-test  run the fixtures in testdata/

This is the enforcement half of the skill's quote-or-grep rule
(.claude/skills/verilog-ams/SKILL.md). The rule says never assert an LRM rule
from memory; this script proves the assertions that were written down actually
appear in the standard. Checks (all E = error):

  E unknown-clause        cites a clause the LRM has no such number for
  E quote-not-found       quoted text appears nowhere in the LRM
  E quote-in-wrong-clause quoted text is real but lives in another clause

Design notes, both of which cost a false verdict if ignored:

* **Clause attribution is by citation number, never by filename.** Clause files
  in `docs/lrm/` overlap by one page, so §6.2's text also appears at the tail of
  the clause-5 file. A checker that inferred the clause from the matching file
  would "correct" a right citation into a wrong one. See `lrm_lib`.
* **Quotes are edited in practice, and that is fine.** Repo prose elides with
  "..." and substitutes with "[they]". Those are wildcards; the fragments
  between them still have to be verbatim.

Not checked, deliberately: paraphrase (only quoted spans are verified — an
unquoted claim is unchecked, not wrong), and `CHANGELOG.md`, which is
append-only history that no checker should pressure anyone into rewriting.
"""

import re
import sys
from pathlib import Path

from lrm_lib import CITATION_RE, Lrm, contains, contains_code, quote_fragments

REPO = Path(__file__).resolve().parent.parent
TESTDATA = Path(__file__).resolve().parent / "testdata"

SCAN_GLOBS = ("CLAUDE.md", "README.md", "docs/**/*.md", "stimuli/**/*.md",
              "src/**/*.vams", ".claude/skills/**/*.md")
# CHANGELOG.md is history, not a live claim (see module docstring). docs/lrm/ is
# the ground truth itself — checking it against itself proves nothing.
EXCLUDE_NAMES = {"CHANGELOG.md"}
EXCLUDE_DIRS = {REPO / "docs" / "lrm"}

# Delimiters are paired sequentially (1st with 2nd, 3rd with 4th, ...) rather
# than by regex. A regex pairing lets a *short* span — `from`, "ok" — go
# unmatched and leave its closing delimiter free, so the next match starts
# there and captures the prose between two spans as if it were quoted. In a
# Markdown table row full of backticks that produced a confident, entirely
# fictional "quote" every time.
MIN_QUOTE_CHARS = 12
DQUOTE_RE = re.compile(r'"')
CURLY_RE = re.compile(r"[“”]")


def scan_set() -> list[Path]:
    files = []
    for glob in SCAN_GLOBS:
        for p in sorted(REPO.glob(glob)):
            if p.name in EXCLUDE_NAMES or any(d in p.parents for d in EXCLUDE_DIRS):
                continue
            files.append(p)
    return files


def contexts(path: Path):
    """Yield (first_line_number, text) per paragraph.

    For .vams the leading `//` is stripped first, so a header docstring reads
    like prose. **Markdown table rows are each their own context**: a table has
    no blank lines, so the whole thing would otherwise be one paragraph, and an
    unbalanced scare-quote in one row would pair with a quote three rows down
    and be checked against a citation that has nothing to do with either.
    """
    lines = path.read_text(errors="replace").splitlines()
    if path.suffix == ".vams":
        lines = [re.sub(r"^\s*//\s?", "", l) if l.lstrip().startswith("//") else l
                 for l in lines]
    buf, start = [], 1
    for n, line in enumerate(lines, 1):
        is_row = line.lstrip().startswith("|")
        # A blockquote introduced by a paragraph ("...as LRM-2023 §6.2 says:")
        # is separated from it by a blank line. Keep the two in one context, or
        # the quote can never be matched to the citation that introduces it.
        if not line.strip() and buf:
            nxt = next((l for l in lines[n:] if l.strip()), "")
            if nxt.lstrip().startswith(">"):
                buf.append(line)
                continue
        if is_row or not line.strip():
            if buf:
                yield start, "\n".join(buf)
                buf = []
            if is_row:
                yield n, line
            continue
        if not buf:
            start = n
        buf.append(line)
    if buf:
        yield start, "\n".join(buf)


def _line_span(text: str, start: int, end: int) -> tuple[int, int]:
    """0-based (first, last) line indices covered by a match within `text`."""
    first = text.count("\n", 0, start)
    return first, first + text.count("\n", start, end)


def quotes_in(text: str):
    """Yield (kind, quoted_text, first_line, last_line) for checkable spans.

    Line spans matter: a paragraph — especially a Markdown table, which has no
    blank lines at all — holds many quotes that have nothing to do with any
    citation in it. Only quotes adjacent to the citation are its evidence.
    """
    # Backtick spans are deliberately NOT checked. In this repo backticks mark
    # filenames, identifiers, module names and quoted *tool* error messages far
    # more often than they mark quoted LRM text, and a Symphony error sitting
    # next to an LRM citation is not a claim about the LRM. To have a grammar
    # production verified, put it in a blockquote — `contains_code` handles the
    # re-spacing that BNF picks up when it is pasted into prose.
    for kind, delim in (("prose", DQUOTE_RE), ("prose", CURLY_RE)):
        marks = list(delim.finditer(text))
        for open_m, close_m in zip(marks[::2], marks[1::2]):
            body = text[open_m.end():close_m.start()]
            if len(body) < MIN_QUOTE_CHARS:
                continue
            a, b = _line_span(text, open_m.start(), close_m.end())
            yield kind, body, a, b
    # Consecutive "> " lines are one blockquote. Kind "block" gets a looser
    # adjacency rule than inline quotes: a blockquote is unambiguously a
    # quotation, so it is still this citation's evidence when it sits on the
    # lines just below rather than inside the citation's own line.
    run: list[str] = []
    first = 0
    for i, line in enumerate(text.splitlines() + [""]):
        if line.lstrip().startswith(">"):
            if not run:
                first = i
            run.append(line.lstrip().lstrip(">").strip())
        elif run:
            yield "block", " ".join(run), first, i - 1
            run = []


def check_file(path: Path, lrm: Lrm, listing: bool = False):
    errors = []
    for start, text in contexts(path):
        cites = [(m.group("num"), _line_span(text, m.start(), m.end())[0])
                 for m in CITATION_RE.finditer(text)]
        if not cites:
            continue
        spans = list(quotes_in(text))
        for num, cite_line in sorted(set(cites)):
            lineno = start + cite_line
            clause, section = lrm.resolve(num)
            if clause is None:
                errors.append((lineno, "unknown-clause",
                               f"LRM-2023 §{num} — no clause '{num.split('.')[0]}' in the LRM"))
                continue
            if listing:
                where = f"{section.title} (p. {lrm.printed_page(section.page)})" if section \
                        else f"clause-level only ({clause.title})"
                print(f"{rel(path)}:{lineno}: cites §{num} -> {clause.filename} — {where}")

            haystack = lrm.clause_text(clause)
            # A quote is this citation's evidence only if the citation sits
            # inside the quote's own line span. Anything looser picks up the
            # neighbouring bullet in a dense list — a Symphony error message
            # next to an LRM citation is not a claim about the LRM. The
            # convention this imposes: put the citation on a line the quote
            # spans, which is where people naturally write it anyway.
            adjacent = [(k, q) for k, q, a, b in spans
                        if (a <= cite_line + 2 if k == "block" else a <= cite_line <= b)]
            for kind, quote in adjacent:
                frags = quote_fragments(quote)
                if not frags:
                    continue
                # BNF pasted into prose gets re-spaced; fall back to a
                # whitespace-free comparison before calling it a misquote.
                missing = [f for f in frags
                           if not (contains(haystack, f) or contains_code(haystack, f))]
                if not missing:
                    if listing:
                        print(f"    ok [{kind}] {frags[0][:60]}...")
                    continue
                # Real text in the wrong place is a different bug from invented
                # text, and the fix differs, so say which one it is.
                elsewhere = lrm.find(missing[0]) if kind == "prose" else []
                if elsewhere:
                    owners = ", ".join(sorted({f"§{c.number}" for c, _, _ in elsewhere}))
                    errors.append((lineno, "quote-in-wrong-clause",
                                   f'cited §{num} but "{missing[0][:60]}" is in {owners}'))
                else:
                    errors.append((lineno, "quote-not-found",
                                   f'§{num}: "{missing[0][:60]}" not in {clause.filename}'))
    return errors


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def self_test(lrm: Lrm) -> int:
    """Run the fixtures and assert each is classified as its name promises."""
    expected = {
        "good_citation.md": set(),
        "mangled_quote.md": {"quote-not-found"},
        "wrong_clause.md": {"quote-in-wrong-clause"},
        "bad_clause.md": {"unknown-clause"},
        "bnf_blockquote.md": set(),
    }
    failures = 0
    for name, want in expected.items():
        got = {code for _, code, _ in check_file(TESTDATA / name, lrm)}
        ok = got == want
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'} {name}: expected {want or '{}'}, got {got or '{}'}")
    print(f"lrm_cite_check self-test: {len(expected)} fixture(s), {failures} failure(s)")
    return failures


def main() -> int:
    args = [a for a in sys.argv[1:]]
    listing = "--list" in args
    testing = "--self-test" in args
    args = [a for a in args if not a.startswith("--")]

    lrm = Lrm()
    if testing:
        return min(self_test(lrm), 255)

    targets = [Path(a) for a in args] or scan_set()
    total = 0
    for f in targets:
        errors = check_file(f, lrm, listing)
        total += len(errors)
        for n, code, msg in errors:
            print(f"{rel(f)}:{n}: error [{code}] {msg}")
    print(f"lrm_cite_check: {len(targets)} file(s), {total} error(s)")
    return min(total, 255)


if __name__ == "__main__":
    sys.exit(main())
