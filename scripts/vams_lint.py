#!/usr/bin/env python3
"""Deterministic structural lint for the repo's Verilog-AMS models.

    python3 scripts/vams_lint.py [file.vams ...]      (default: all of src/models)
    python3 scripts/vams_lint.py --docs [file.md ...] (default: the skill + CLAUDE.md)

This is not a parser — it is a line-scanner encoding the structural rules from
CLAUDE.md and .claude/skills/verilog-ams/pitfalls/ that a behavioral model must
never violate. Every check is mechanical on purpose: a reference document tells
an agent what is right, this script proves the emitted module is not wrong.
Checks (E = error, W = warning):

  E timescale     module file must start with the repo-wide `timescale 1ns / 1ps
  E realtime      $realtime inside an analog block ($abstime is the analog clock)
  E contrib-ctx   `<+` contribution outside an analog block (e.g. always/initial)
  E delay-analog  `#` delay inside an analog block (delays are digital-only)
  E discipline    discipline/nature declared inside a model (they belong in
                  src/disciplines/, and only if not already standard)
  E modname       module name != filename stem
  E ports         direction keyword in the module's port list (ANSI ports). This
                  repo declares ports by name in the list and gives direction and
                  discipline in the body, so a port is declared exactly once
                  (LRM-2023 §6.2). The ANSI *parameter* list #( ... ) is fine.
  E ansi-value-range  `from`/`exclude` inside the #( ... ) parameter list, which
                  Symphony rejects (symphony_deviations.md row 1)
  E seconds-to-delay  a `#` delay carrying a seconds-valued quantity: under the
                  repo-wide 1ns/1ps it means that many *nanoseconds*, so 1e-9
                  rounds to zero rather than meaning 1 ns
  E provenance    model header does not say whether Symphony ever elaborated it
  W param-guard   a generic_* parameter with no bound at all: no `from`/`exclude`
                  on the declaration, no comparison in an initial/always/task
                  guard, and not a pure passthrough into a sub-module
                  instantiation. A mere assignment is not a guard.
  E keyword       declared identifier collides with a reserved keyword (Annex B)
  E std-discipline redeclares a nature/discipline the standard defines (Annex D)
  W no-analog     V()/I() used outside every analog and procedural block (a
                  sampled read inside always/initial is legitimate — an ADC)

`--docs` mode runs the same checks over the ```verilog blocks embedded in
`.claude/skills/**/*.md` and CLAUDE.md. Those blocks are the skeletons every new
model is copied from, so they are exactly the code that must not be wrong — and
until 2026-07-28 they were the only Verilog in the repo nothing checked. Two
checks are suppressed there because they cannot apply: `modname` (a fence has no
filename) and, for excerpts, `timescale`. An excerpt declares itself by tagging
the fence ```verilog fragment; a fence with neither a `module` nor that tag is
itself an error (`untagged-fragment`), so the tag cannot be forgotten quietly.
A fence that *does* declare a module keeps the `timescale` check: a skeleton a
reader will copy whole should carry the line this repo requires.

The annex-derived checks are derived from the LRM's own annexes rather than typed from
memory — see scripts/lrm_annex_data.py and scripts/data/. Both are regression
guards: neither catches anything on the tree today, which is the intent. The
`std-discipline` rule exists because the repo *did* carry a local redeclaration
of the standard `voltage` and `current` disciplines until 2026-07-28, and the
next person reaching for `discipline voltage` should be stopped at lint time
rather than three models later.

Exit status: number of errors (0 = clean).
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODELS_DIR = REPO / "src" / "models"
TESTDATA = Path(__file__).resolve().parent / "testdata"
DATA = Path(__file__).resolve().parent / "data"

TIMESCALE_RE = re.compile(r"`timescale\s+1\s*ns\s*/\s*1\s*ps")
CONTRIB_RE = re.compile(r"<\+")
DELAY_RE = re.compile(r"(^|\s)#\s*[\w(]")
DISCIPLINE_RE = re.compile(r"^\s*(discipline|nature)\b")
DISCIPLINE_DECL_RE = re.compile(r"^\s*(discipline|nature)\s+\\?(\w+)")
# Identifier-introducing positions. Not a parser: these are the declaration
# forms this library actually uses, and a missed form costs a missed warning,
# never a false one.
DECL_NAME_RE = re.compile(
    r"^\s*(?:parameter|localparam|input|output|inout|electrical|wire|reg|real|"
    r"integer|genvar|voltage|current|thermal)\b"
    r"(?:\s+(?:real|integer|signed|string))?\s+(?P<names>[^;=)]+)"
)
MODULE_RE = re.compile(r"^\s*module\s+([A-Za-z_]\w*)")
ANALOG_START_RE = re.compile(r"^\s*analog\b(?!\s+function)")
PROC_START_RE = re.compile(r"^\s*(always|initial)\b")
DIRECTION_RE = re.compile(r"\b(input|output|inout)\b")
INITIAL_START_RE = re.compile(r"^\s*initial\b")
ALWAYS_START_RE = re.compile(r"^\s*always\b")
TASK_START_RE = re.compile(r"^\s*task\b")
VALUE_RANGE_RE = re.compile(r"\b(from|exclude)\b")
# A guard is a comparison. A bare `=` is an assignment and bounds nothing — see
# param_guard_findings' docstring for the false negative that taught us this.
GUARD_COMPARE_RE = re.compile(r"(===|!==|==|!=|<=|>=|<|>)")
PARAM_DECL_RE = re.compile(
    r"^\s*parameter\s+(?:real|integer)\s+(?P<name>[A-Za-z_]\w*)")
INSTANCE_OVERRIDE_RE = re.compile(r"\.\w+\s*\(\s*(?P<name>[A-Za-z_]\w*)\s*\)")
# A `#` delay: `#(expr)` or `#ident` / `#12.5`.
DELAY_ARG_RE = re.compile(r"#\s*(?:\(\s*(?P<paren>[^)]*?)\s*\)|(?P<bare>[\w.]+))")
UNIT_SECONDS_RE = re.compile(r"\[s\]")
NAMED_DECL_RE = re.compile(r"^\s*(?:parameter|localparam)\s+(?:real|integer)\s+"
                           r"(?P<name>[A-Za-z_]\w*)")
PROVENANCE_RE = re.compile(
    r"^\s*//\s*Symphony:\s*(not yet elaborated|elaborated\s+\d{4}-\d{2}-\d{2})\b")
# Below this, a `#` argument cannot be a count of `timescale units (ns) — it is a
# seconds-valued number that will round to zero.
DELAY_MIN_PLAUSIBLE = 1e-3
GENERIC_PREFIX = "generic_"
QUANTITY_RE = re.compile(r"\b[VI]\s*\(")

# --docs mode: Verilog embedded in Markdown.
DOC_GLOBS = (".claude/skills/**/*.md", "CLAUDE.md")
FENCE_OPEN_RE = re.compile(r"^\s*```verilog\b(?P<tag>[^`]*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*```\s*$")
FRAGMENT_TAG = "fragment"
RULE_DIRS = ("pitfalls", "patterns")
RULE_FILE_MAX_LINES = 250


def load_data(name: str) -> list[str]:
    """Read a generated annex extract; missing file disables its check."""
    path = DATA / name
    if not path.exists():
        return []
    return [l for l in path.read_text().splitlines() if l and not l.startswith("#")]


KEYWORDS = set(load_data("vams_keywords.txt"))
STD_NAMES = {row.split("\t")[1]: row.split("\t")[0]
             for row in load_data("vams_std_disciplines.txt") if "\t" in row}


def declared_names(line: str):
    """Identifiers a declaration line introduces, best-effort."""
    m = DECL_NAME_RE.match(line)
    if not m:
        return
    for chunk in m.group("names").split(","):
        chunk = re.sub(r"\[[^\]]*\]", "", chunk).strip()
        if re.fullmatch(r"[A-Za-z_]\w*", chunk):
            yield chunk


def paren_groups(text: str):
    """Top-level balanced (...) groups as (open_index, inner_text)."""
    groups, depth, start = [], 0, None
    for i, ch in enumerate(text):
        if ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and start is not None:
                groups.append((start, text[start + 1:i]))
                start = None
    return groups


def port_list(lines, module_idx: int):
    """The module's port-list text, or None.

    The header runs from `module` to the `;` that closes it at paren depth 0.
    Within it, a group preceded by `#` is the parameter port list; the other one
    is the ports. Separating them by that `#` is what lets this repo keep ANSI
    parameters while rejecting ANSI ports.
    """
    buf, depth = [], 0
    for line in lines[module_idx:]:
        buf.append(line)
        depth += line.count("(") - line.count(")")
        if depth == 0 and ";" in line:
            break
    header = "\n".join(buf)
    for start, inner in paren_groups(header):
        if header[:start].rstrip().endswith("#"):
            continue
        return inner
    return None


def param_port_list(lines, module_idx: int):
    """The `#( ... )` parameter port list text, or None."""
    buf, depth = [], 0
    for line in lines[module_idx:]:
        buf.append(line)
        depth += line.count("(") - line.count(")")
        if depth == 0 and ";" in line:
            break
    header = "\n".join(buf)
    for start, inner in paren_groups(header):
        if header[:start].rstrip().endswith("#"):
            return inner
    return None


def seconds_valued_names(raw_lines) -> set:
    """Parameters/localparams whose unit comment says seconds.

    Read from the *raw* lines: the unit lives in the trailing `//` comment, which
    every other check deliberately strips. A name is only collected when the
    comment says `[s]` exactly — `[ns]` is the correct unit here and must not match.
    """
    names = set()
    for line in raw_lines:
        m = NAMED_DECL_RE.match(line)
        if not m:
            continue
        comment = line.split("//", 1)[1] if "//" in line else ""
        if UNIT_SECONDS_RE.search(comment):
            names.add(m.group("name"))
    return names


def delay_findings(lines, raw_lines):
    """`#` delays carrying a seconds-valued quantity instead of `timescale units.

    Under the repo-wide 1ns/1ps, a `#` argument is a count of nanoseconds. A
    seconds-valued one silently rounds to zero: 1e-9 means 1e-9 ns. This is the
    bug that sat in the ADC pattern skeleton from its writing until 2026-07-28.
    """
    seconds = seconds_valued_names(raw_lines)
    out = []
    for idx, line in enumerate(lines):
        for m in DELAY_ARG_RE.finditer(line):
            arg = (m.group("paren") or m.group("bare") or "").strip()
            if not arg:
                continue
            try:
                value = float(arg)
            except ValueError:
                if arg in seconds:
                    out.append((idx + 1, "seconds-to-delay",
                                f"`#` delay uses '{arg}', declared in seconds — a `#` "
                                f"argument is a count of `timescale units (ns)"))
                continue
            if 0.0 < value < DELAY_MIN_PLAUSIBLE:
                out.append((idx + 1, "seconds-to-delay",
                            f"`#` delay of {arg} looks seconds-valued — under "
                            f"`timescale 1ns/1ps this is {arg} ns and rounds to zero"))
    return out


def param_guard_findings(lines, raw_lines, module_name: str):
    """generic_* parameters that are neither range-guarded nor pure passthrough.

    Heuristic, and a *warning* for that reason. A `generic_*` module receives its
    values as overrides, so every parameter it reads in its own equations needs a
    bound. Three things count as one, and nothing else does:

      - a `from`/`exclude` value range on the declaration itself, which bounds
        the value at elaboration (the strongest of the three, and available on a
        body-level declaration — symphony_deviations.md row 1 is specific to a
        `value_range` inside `#( ... )`);
      - the parameter appearing in a COMPARISON inside an `initial`, `always`, or
        `task` block — the runtime `$error` guard;
      - forwarding into a sub-module instantiation, where the sub-module guards
        its own inputs (pitfalls/parameters.md).

    Requiring a comparison, not merely a mention, is the point. Until 2026-08-05
    this harvested every identifier appearing anywhere in an `initial` block, so
    a block that only *copied* parameters into variables —

        initial begin iset = param_iset; ... end

    — marked all of them guarded while bounding none of them, and
    `generic_vlim_isource` passed with ten unbounded parameters and a guard block
    that never named one of them. A guard is a comparison; scanning for the name
    was scanning for the wrong thing.

    A parameter with no meaningful range at all (a programmed current where any
    real value is valid, sign included) opts out by saying `unbounded` in its
    declaration comment. That keeps the intent in the model rather than leaving a
    warning to be scrolled past forever, which is how a warning stops being read.
    """
    if not module_name.startswith(GENERIC_PREFIX):
        return []
    guarded, passthrough, declared = set(), set(), []
    for start_re in (INITIAL_START_RE, ALWAYS_START_RE, TASK_START_RE):
        for a, b in block_regions(lines, start_re):
            for line in lines[a:b + 1]:
                if not GUARD_COMPARE_RE.search(line):
                    continue
                for word in re.findall(r"[A-Za-z_]\w*", line):
                    guarded.add(word)
    for line in lines:
        for m in INSTANCE_OVERRIDE_RE.finditer(line):
            passthrough.add(m.group("name"))
    for idx, line in enumerate(lines):
        m = PARAM_DECL_RE.match(line)
        if not m:
            continue
        comment = raw_lines[idx].split("//", 1)[1] if "//" in raw_lines[idx] else ""
        if "unbounded" in comment.lower():
            continue
        if VALUE_RANGE_RE.search(line):
            continue          # bounded at elaboration — stronger than any print
        declared.append((idx, m.group("name")))
    return [(idx + 1, "param-guard",
             f"parameter '{name}' has no bound — no `from`/`exclude` on the "
             f"declaration, no comparison in an initial/always/task guard, and "
             f"not a passthrough override")
            for idx, name in declared
            if name not in guarded and name not in passthrough]


def in_models(path: Path) -> bool:
    """True for files under src/models/ (where no discipline may be declared)."""
    try:
        path.resolve().relative_to(MODELS_DIR)
        return True
    except ValueError:
        return False


def strip_comments(lines):
    """Remove // and /* */ comments so keywords in prose don't trigger checks."""
    out, in_block = [], False
    for raw in lines:
        line = raw
        if in_block:
            end = line.find("*/")
            if end < 0:
                out.append("")
                continue
            line, in_block = line[end + 2:], False
        while True:
            start = line.find("/*")
            if start < 0:
                break
            end = line.find("*/", start + 2)
            if end < 0:
                line, in_block = line[:start], True
                break
            line = line[:start] + line[end + 2:]
        out.append(line.split("//")[0])
    return out


def block_regions(lines, start_re=ANALOG_START_RE):
    """Approximate the line ranges of blocks opened by `start_re` via begin/end nesting."""
    regions, i = [], 0
    while i < len(lines):
        if start_re.search(lines[i]):
            depth, j, seen_begin = 0, i, False
            while j < len(lines):
                depth += len(re.findall(r"\bbegin\b", lines[j]))
                n_end = len(re.findall(r"\bend\b(?!case|module|function)", lines[j]))
                depth -= n_end
                seen_begin = seen_begin or depth > 0
                if seen_begin and depth <= 0:
                    break
                if not seen_begin and lines[j].rstrip().endswith(";"):
                    break  # single-statement analog block
                j += 1
            regions.append((i, j))
            i = j
        i += 1
    return regions


def lint(path: Path, raw: list[str] | None = None, suppress: frozenset = frozenset()):
    """Lint `raw` (default: the file at `path`), skipping any check named in `suppress`.

    `raw` lets --docs mode reuse every check on a Markdown-embedded snippet;
    `suppress` covers the checks a snippet cannot satisfy (see module docstring).
    """
    errors, warnings = [], []
    if raw is None:
        raw = path.read_text().splitlines()
    lines = strip_comments(raw)

    module_line = next((i for i, l in enumerate(lines) if MODULE_RE.match(l)), None)
    if module_line is not None:
        # `timescale must precede the module (header comments before it are fine);
        # include files without a module (e.g. *_PARAM.vams) carry no timescale.
        if "timescale" not in suppress and not any(
                TIMESCALE_RE.search(l) for l in lines[: module_line + 1]):
            errors.append((1, "timescale", "no `timescale 1ns / 1ps before module declaration"))
        ports = port_list(lines, module_line)
        if ports and DIRECTION_RE.search(ports):
            errors.append((module_line + 1, "ports",
                           "direction keyword in the port list — name the ports here "
                           "and declare direction/discipline in the body (LRM-2023 §6.2)"))
        params = param_port_list(lines, module_line)
        if params and VALUE_RANGE_RE.search(params):
            errors.append((module_line + 1, "ansi-value-range",
                           "`from`/`exclude` inside the #( ... ) parameter list — "
                           "Symphony rejects it (symphony_deviations.md row 1); "
                           "range-guard at runtime instead"))
        name = MODULE_RE.match(lines[module_line]).group(1)
        if "modname" not in suppress and name != path.stem:
            errors.append((module_line + 1, "modname", f"module '{name}' != filename stem '{path.stem}'"))
        if "provenance" not in suppress and in_models(path) and not any(
                PROVENANCE_RE.match(l) for l in raw[:module_line + 1]):
            errors.append((1, "provenance",
                           "no `// Symphony: ...` line in the header — every model "
                           "states whether it has ever been elaborated"))
        errors += delay_findings(lines, raw)
        if "param-guard" not in suppress:
            warnings += param_guard_findings(lines, raw, name)

    regions = block_regions(lines)

    def in_analog(idx):
        return any(a <= idx <= b for a, b in regions)

    for idx, line in enumerate(lines):
        n = idx + 1
        if "$realtime" in line and in_analog(idx):
            errors.append((n, "realtime", "$realtime inside analog block — use $abstime"))
        if CONTRIB_RE.search(line) and not in_analog(idx):
            errors.append((n, "contrib-ctx", "`<+` contribution outside analog block"))
        if DELAY_RE.search(line) and in_analog(idx):
            errors.append((n, "delay-analog", "`#` delay inside analog block"))
        if DISCIPLINE_RE.match(line) and in_models(path):
            errors.append((n, "discipline", "discipline/nature declared inside a model — put it in src/disciplines/"))
        decl = DISCIPLINE_DECL_RE.match(line)
        if decl and decl.group(2) in STD_NAMES:
            errors.append((n, "std-discipline",
                           f"'{decl.group(2)}' is a standard {STD_NAMES[decl.group(2)]} "
                           f"(LRM-2023 Annex D §D.1) — do not redeclare it"))
        for name in declared_names(line):
            if name in KEYWORDS:
                errors.append((n, "keyword",
                               f"'{name}' is a reserved keyword (LRM-2023 Annex B)"))

    if not regions:
        # A V()/I() read inside an always/initial block is a *sampled* value at
        # that event — legal, and exactly what a converter does
        # (pitfalls/connect_rules.md). Only a quantity sitting outside every
        # procedural block is orphaned, which is the case worth a warning.
        proc = block_regions(lines, PROC_START_RE)
        orphan = next((i for i, l in enumerate(lines)
                       if QUANTITY_RE.search(l)
                       and not any(a <= i <= b for a, b in proc)), None)
        if orphan is not None:
            warnings.append((orphan + 1, "no-analog",
                             "V()/I() used outside any analog or procedural block"))

    return errors, warnings


def fenced_verilog(path: Path):
    """Yield (fence_line_index, tag, code_lines) per ```verilog block in a .md file."""
    lines = path.read_text().splitlines()
    i = 0
    while i < len(lines):
        m = FENCE_OPEN_RE.match(lines[i])
        if not m:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not FENCE_CLOSE_RE.match(lines[j]):
            j += 1
        yield i, m.group("tag").strip(), lines[i + 1: j]
        i = j + 1


def lint_doc(path: Path):
    """Lint every ```verilog block in a Markdown file, reporting real .md line numbers."""
    errors, warnings = [], []
    if path.parent.name in RULE_DIRS:
        warnings += lint_rule_file(path)
    for start, tag, code in fenced_verilog(path):
        is_fragment = tag == FRAGMENT_TAG
        has_module = any(MODULE_RE.match(l) for l in strip_comments(code))
        if not has_module:
            if not is_fragment:
                errors.append((start + 1, "untagged-fragment",
                               "```verilog block declares no module — tag the fence "
                               "```verilog fragment if that is deliberate"))
            continue
        # A fragment is an excerpt: it cannot be judged on what it does not show,
        # so the whole-module checks are off for it.
        suppress = frozenset({"modname", "timescale", "param-guard"}
                             if is_fragment else {"modname"})
        e, w = lint(path, raw=code, suppress=suppress)
        # +1 for the fence line itself: block line n is file line start+1+n.
        errors += [(start + 1 + n, c, m) for n, c, m in e]
        warnings += [(start + 1 + n, c, m) for n, c, m in w]
    return errors, warnings


def lint_rule_file(path: Path):
    """Warn when a pitfall/pattern rule file outgrows what an agent will read.

    Advisory by design — it cannot judge whether the length is earned. What it
    can do is make the *next* 486-line file visible while it is still 250, which
    is the length pitfalls/parameters.md reached before roughly 60% of it was
    superseded guidance a reader had to sequence chronologically to discount.
    Dated history belongs in <topic>.history.md, which is exempt.
    """
    if path.name.endswith(".history.md"):
        return []
    n = len(path.read_text().splitlines())
    if n > RULE_FILE_MAX_LINES:
        return [(1, "rule-file-length",
                 f"{n} lines (soft cap {RULE_FILE_MAX_LINES}) — move dated entries to "
                 f"{path.stem}.history.md, or say why the rule needs this much room")]
    return []


def doc_targets() -> list[Path]:
    out: list[Path] = []
    for pattern in DOC_GLOBS:
        out += sorted(REPO.glob(pattern))
    return out


def rel(path: Path) -> str:
    """Repo-relative where possible; a path outside the repo prints as-is."""
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def self_test() -> int:
    """Lint the fixtures and assert each is classified as its name promises.

    The annex-derived checks catch nothing on the real tree by design, so
    without fixtures they would be untested code that silently stops working.
    """
    expected = {
        "lint_std_discipline.vams": {"std-discipline"},
        "lint_keyword.vams": {"keyword", "ansi-value-range"},
        "lint_ports.vams": {"ports"},
        "lint_ansi_range.vams": {"ansi-value-range"},
        "lint_delay_units.vams": {"seconds-to-delay"},
        "generic_lint_param_guard.vams": {"param-guard"},
        "generic_lint_param_copy.vams": {"param-guard"},
    }
    doc_expected = {
        "lint_doc_fence.md": {"untagged-fragment", "realtime"},
    }
    failures = 0
    # Codes are compared as errors|warnings: param-guard is deliberately a
    # warning, and a fixture that could not assert it would leave the rule
    # untested — which is the whole reason these fixtures exist.
    for name, want in expected.items():
        errors, warns = lint(TESTDATA / name)
        got = {code for _, code, _ in errors} | {code for _, code, _ in warns}
        ok = got == want
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'} {name}: expected {want}, got {got or '{}'}")
    for name, want in doc_expected.items():
        errors, _ = lint_doc(TESTDATA / name)
        got = {code for _, code, _ in errors}
        ok = got == want
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'} {name}: expected {want}, got {got or '{}'}")
    total = len(expected) + len(doc_expected)
    print(f"vams_lint self-test: {total} fixture(s), {failures} failure(s)")
    return failures


def main() -> int:
    if "--self-test" in sys.argv:
        return min(self_test(), 255)
    docs_mode = "--docs" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if docs_mode:
        targets = [Path(a) for a in args] or doc_targets()
    else:
        targets = [Path(a) for a in args] or sorted((REPO / "src" / "models").rglob("*.vams"))
    total_errors = 0
    for f in targets:
        errors, warnings = lint_doc(f) if docs_mode else lint(f)
        total_errors += len(errors)
        for n, code, msg in errors:
            print(f"{rel(f)}:{n}: error [{code}] {msg}")
        for n, code, msg in warnings:
            print(f"{rel(f)}:{n}: warning [{code}] {msg}")
    scope = "doc file(s)" if docs_mode else "file(s)"
    print(f"vams_lint: {len(targets)} {scope}, {total_errors} error(s)")
    return min(total_errors, 255)


if __name__ == "__main__":
    sys.exit(main())
