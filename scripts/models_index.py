#!/usr/bin/env python3
"""Generate src/models/INDEX.md — what exists, and what it takes to instantiate it.

    python3 scripts/models_index.py            rewrite the index
    python3 scripts/models_index.py --check    fail if it is stale

"Composition over inheritance" asks an agent to build complex blocks by
instantiating vetted sub-models. Until 2026-07-28 that meant listing
`src/models/**` and reading six header docstrings to find out what each one's
ports and parameters were — so the low-friction path was to write a fresh
equation instead, which is the opposite of the intent. This index makes the
composable surface readable in one place.

Generated, never hand-edited: `--check` in `check_all.sh` keeps it that way, the
same contract `docs/lrm/symbols.tsv` has.
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODELS_DIR = REPO / "src" / "models"
INDEX = MODELS_DIR / "INDEX.md"

MODULE_RE = re.compile(r"^\s*module\s+(?P<name>[A-Za-z_]\w*)", re.M)
DIRECTION_DECL_RE = re.compile(
    r"^\s*(?P<dir>input|output|inout)\s+(?:(?P<net>wire|reg)\s+)?(?P<names>[^;]+);")
TYPE_DECL_RE = re.compile(
    r"^\s*(?P<type>electrical|voltage|current|thermal|wire|reg)\s+(?P<names>[^;=]+);")
PARAM_RE = re.compile(
    r"^\s*parameter\s+(?:real|integer)\s+(?P<name>[A-Za-z_]\w*)\s*=\s*(?P<default>[^,;/]+)")
INCLUDE_RE = re.compile(r'`include\s+"(?P<file>[^"]+_PARAM\.vams)"')
PURPOSE_RE = re.compile(r"^//\s*\S+\.vams\s*[-—]+\s*(?P<text>.+)")
SUBPROGRAM_START_RE = re.compile(r"^\s*(?:analog\s+)?(?:function|task)\b")
SUBPROGRAM_END_RE = re.compile(r"^\s*end(?:function|task)\b")


def module_scope_lines(body):
    """Body lines belonging to the module itself, not to a function or task.

    LRM-2023 §4.7 requires a direction on every formal argument of an analog
    function, so `input a, b, eps;` inside a helper is spelled exactly like a
    port declaration. A scanner that does not skip subprogram bodies reports
    those arguments as module ports — which is precisely what happened when
    `generic_vlim_isource` grew `smoothmin`/`smoothmax` helpers and this index
    sprouted three phantom ports named `a`, `b`, and `eps`.
    """
    depth = 0
    for line in body:
        if SUBPROGRAM_START_RE.match(line):
            depth += 1
            continue
        if SUBPROGRAM_END_RE.match(line):
            depth = max(0, depth - 1)
            continue
        if depth == 0:
            yield line


def split_range(match):
    """(name, default, range) — the value_range is a bound, not part of the default."""
    raw = match.group("default").strip()
    m = re.search(r"\b(from|exclude)\b", raw)
    if not m:
        return match.group("name"), raw, ""
    return match.group("name"), raw[:m.start()].strip(), raw[m.start():].strip()


def names_of(chunk: str):
    for raw in chunk.split(","):
        n = raw.strip()
        if re.fullmatch(r"[A-Za-z_]\w*", n):
            yield n


def purpose(lines) -> str:
    """The one-line purpose from the header's first line, continued if it wraps."""
    for i, line in enumerate(lines):
        m = PURPOSE_RE.match(line)
        if not m:
            continue
        text = m.group("text").strip()
        # The opening sentence often wraps onto the next comment line.
        if not text.endswith(".") and i + 1 < len(lines) and lines[i + 1].startswith("//"):
            text += " " + lines[i + 1].lstrip("/ ").strip()
        return text.rstrip(".")
    return "—"


def parse(path: Path):
    text = path.read_text()
    lines = text.splitlines()
    mod = MODULE_RE.search(text)
    if not mod:
        return None

    body = lines[text[:mod.start()].count("\n"):]
    directions, types, params = {}, {}, []
    for line in module_scope_lines(body):
        d = DIRECTION_DECL_RE.match(line)
        if d:
            for n in names_of(d.group("names")):
                directions[n] = d.group("dir")
                if d.group("net"):
                    types.setdefault(n, d.group("net"))
        t = TYPE_DECL_RE.match(line)
        if t:
            for n in names_of(t.group("names")):
                types[n] = t.group("type")
        p = PARAM_RE.match(line)
        if p:
            params.append(split_range(p))

    # A SPICE-facing model keeps its parameters in an included _PARAM.vams.
    inc = INCLUDE_RE.search(text)
    if inc:
        side = path.parent / inc.group("file")
        if side.exists():
            for line in side.read_text().splitlines():
                p = PARAM_RE.match(line)
                if p:
                    params.append(split_range(p))

    ports = [(n, directions.get(n, "?"), types.get(n, "?")) for n in directions]
    return {
        "name": mod.group("name"),
        "path": path.relative_to(REPO),
        "klass": path.parent.name,
        "generic": mod.group("name").startswith("generic_"),
        "purpose": purpose(lines),
        "ports": ports,
        "params": params,
    }


def render(models) -> str:
    out = [
        "# Model index",
        "",
        "**Generated by `scripts/models_index.py` — do not edit by hand.**",
        "`scripts/check_all.sh` fails when this file drifts from the models.",
        "",
        "Reach for one of these before writing a new equation: composing a vetted",
        "sub-model is the repo's first engineering rule, and this table is here so",
        "finding one costs less than re-deriving it.",
        "",
        "`generic_*` models take their values from an instantiating model's overrides;",
        "the rest stand in for a SPICE subcircuit and own a complete parameter set in a",
        "`_PARAM.vams` file. See `pitfalls/parameters.md`.",
        "",
        "| Model | Class | Kind | Purpose |",
        "|-------|-------|------|---------|",
    ]
    for m in models:
        kind = "`generic_*`" if m["generic"] else "SPICE-facing"
        out.append(f"| [`{m['name']}`]({m['path'].name}) | {m['klass']} | {kind} | {m['purpose']} |")
    out.append("")

    for m in models:
        out += [f"## `{m['name']}`", "",
                f"`{m['path']}` — strategy: `docs/models/{m['path'].stem}.md`, "
                f"stimuli: `stimuli/{m['path'].stem}.md`", ""]
        if m["ports"]:
            out += ["| Port | Direction | Discipline / net |",
                    "|------|-----------|------------------|"]
            out += [f"| `{n}` | {d} | `{t}` |" for n, d, t in m["ports"]]
            out.append("")
        if m["params"]:
            out += ["| Parameter | Default | Range |", "|-----------|---------|-------|"]
            out += [f"| `{n}` | `{v}` | {f'`{r}`' if r else '— (runtime guard)'} |"
                    for n, v, r in m["params"]]
            out.append("")
    return "\n".join(out) + "\n"


def main() -> int:
    models = [p for p in (parse(f) for f in sorted(MODELS_DIR.rglob("*.vams"))) if p]
    text = render(models)
    if "--check" in sys.argv:
        current = INDEX.read_text() if INDEX.exists() else ""
        if current != text:
            print("models_index: src/models/INDEX.md is stale — "
                  "run `python3 scripts/models_index.py`")
            return 1
        print(f"models_index: INDEX.md up to date ({len(models)} models)")
        return 0
    INDEX.write_text(text)
    print(f"models_index: wrote {INDEX.relative_to(REPO)} ({len(models)} models)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
