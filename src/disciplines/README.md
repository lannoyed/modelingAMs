# `src/disciplines/` — intentionally empty

This directory holds **project-specific** disciplines and natures. There are
none, so there is no `.vams` file here.

It used to hold a `disciplines.vams` that declared `voltage` and `current`.
Both are **standard** — LRM-2023 Annex D §D.1 defines them with identical
bodies (`potential Voltage;` / `flow Current;`), and every model already picks
them up from the tool-supplied header:

```verilog
`include "disciplines.vams"   // the standard Accellera header
```

Worse, the project file *shared that filename*. Its own first directive was
`` `include "disciplines.vams"``, so on any tool that searches the including
file's directory first it included itself; and had this directory ever been put
on the include path, every model's `` `include "disciplines.vams"`` would have
resolved here — to a file shadowing the standard one — instead of to Annex D's.
Neither failure was ever reproduced (this repo has no compile step), but the
declarations were redundant either way, so the file is gone.

## Adding a genuinely project-specific discipline

1. Check it is not already in Annex D: `python3 scripts/lrm_lookup.py <name>`,
   or grep `docs/lrm/17_annex_d_normative_standard_definitions.txt`.
   `scripts/vams_lint.py`'s `std-discipline` check enforces this.
2. Give it its own file here — **any name except `disciplines.vams`**, so it
   cannot shadow the standard header.
3. Declare and justify its `abstol` (see CLAUDE.md, Symphony ground rules).
   Standard disciplines inherit Annex D's values and need no local override.
