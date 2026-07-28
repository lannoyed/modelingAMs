# Symphony deviations from the LRM

Where Siemens Questa ADMS / Symphony behaves differently from the standard.
These are **tool nonconformances to route around, not spec rules to cite as
justification** — the distinction matters, because a workaround justified by an
imagined spec rule spreads to places that never needed it.

## The evidence rule

Every row names the module that reproduced the failure and quotes the tool's
actual error text.

> **A row without reproduced evidence is not a deviation, it is a hypothesis —
> and a hypothesis does not get to justify a code change.**

This is not bureaucracy. On 2026-07-03 a single reproduced failure on
`generic_switch` was generalised to every ANSI header in the repo, including
`sc_tripler`'s, which had never been shown to fail. It took two further
corrections to unwind (see `pitfalls/parameters.md`, and the CHANGELOG entries
for that date). An Evidence column makes "we never actually saw this fail here"
visible at a glance instead of three revisions later.

If you hit something new, add a row **only** once you have the error text. If
you suspect a deviation but cannot reproduce it, write it in the Suspected
section at the bottom, where it cannot be mistaken for grounds to act.

---

## Confirmed deviations

| # | Construct | LRM says | Symphony does | Workaround | Evidence |
|---|-----------|----------|---------------|------------|----------|
| 1 | `from`/`exclude` (a `value_range`) inside an ANSI `#( ... )` parameter port list | Legal. LRM-2023 Annex A.2 attaches `value_range` to `param_assignment` itself — `param_assignment ::= parameter_identifier = constant_mintypmax_expression { value_range }` — and that same production is reached from both the ANSI header and a body-level declaration, so the grammar draws no distinction between the two positions | Rejects it at elaboration | `generic_*` modules keep **bare** ANSI headers and range-guard at runtime in a plain `initial` block with `$error`. Non-`generic_*` modules declare parameters in the body from a `_PARAM.vams` file and are unaffected — a body declaration is not this construct (see note below) | `generic_switch` (as `sc_switch`), 2026-07-03: `[Failure] Syntax error : received keyword 'from' while expecting ')'` |
| 2 | More than one `analog` block per module | Legal. LRM-2023 §6.2: "A module definition may have multiple analog blocks... internally combine into a single analog block in the order that [they] appear" | Accepts exactly one | One `initial` block for parameter guards, one `analog` block for the physics — never merged, and never a second `analog` block to hold more guards | `generic_switch`, 2026-07-03, during the parameter-guard work |

### Row 1: the grammar it contradicts

Quoted in blockquote form so `scripts/lrm_cite_check.py` verifies it — the
range clause hangs off `param_assignment`, which both the ANSI header and a
body-level declaration reach through the same chain (LRM-2023 Annex A.2):

> param_assignment ::= parameter_identifier = constant_mintypmax_expression { value_range }

### Note on row 1's scope

The failure was reproduced on a `generic_*` module with a hand-written ANSI
header — a `value_range` sitting inside a `#( ... )` list. It was *not*
reproduced on any body-level declaration, and under the current convention
(`pitfalls/parameters.md`, 2026-07-28 later entry) it cannot be:

- **non-`generic_*`** (SPICE-facing) — parameters live in `<BLOCK>_PARAM.vams`
  as `;`-terminated declarations `` `include``d in the **module body**, `from
  (...)` and all. A body declaration is not the construct this row is about, so
  the row does not apply to them.
- **`generic_*`** — ANSI `#( ... )` header, instantiated with per-instance
  overrides. This is where the failure was seen, and where headers stay bare
  and the range moves into the runtime guard.

Do not widen this row past a `value_range` inside `#( ... )`. Stripping `from`
from body declarations on the strength of it is the exact over-generalisation
the evidence rule exists to prevent. If a body-level `from` ever does fail,
reproduce it and add a row.

*(Historical note: this row was originally scoped in `_top` vs. sub-module
terms. `_top` is retired; the split is now `generic_*` vs. not, and it lands in
the same place for the same reason.)*

---

## Suspected, not reproduced

Kept separate on purpose: nothing here justifies a change.

| Construct | Suspicion | Why unproven |
|-----------|-----------|--------------|
| A project file named `disciplines.vams` that `` `include``s `"disciplines.vams"`` | Self-include, or shadowing of the standard Annex D header if its directory reaches the include path | Found by inspection on 2026-07-28, never compiled. The file was removed because its declarations were redundant against LRM-2023 Annex D §D.1 regardless — not because this was demonstrated. See `src/disciplines/README.md`. |
| Body-declared `parameter` statements (non-ANSI) vs. an ANSI `#( ... )` header, for *binding named instantiation overrides* | That `foo #(.ron(2.0)) u1 (...)` binds unreliably against a body-declared parameter, so the ANSI header is required | Asserted in `pitfalls/parameters.md` on 2026-07-01, never reproduced — no error text, no module named. The LRM points the other way: §6.3.3 overrides body-declared parameters by name in its own example (`vco #(.centerFreq(5000), .convGain(1000)) vco1(lo_out, rf_in);`). Demoted here 2026-07-28. The repo still standardises on ANSI headers — as a readability convention, not on this. |

---

## Tool supersets

The opposite direction: constructs the LRM does **not** provide, that Symphony
accepts anyway. They belong here for the same reason the deviations do — so the
next person does not "fix" working code after reading a table that simply does
not cover it.

| # | Construct | LRM says | Symphony does | Evidence |
|---|-----------|----------|---------------|----------|
| S1 | `$error` (and the other severity tasks) called from a plain digital `initial` block | Does not cover it. LRM-2023 §9.7 introduces them "in the analog context only", and Table 9-4 (LRM-2023 §9.2) puts a **No** under *Supported in digital context* for all four — they are IEEE 1800 severity tasks with no IEEE 1364 Verilog counterpart, adopted by VAMS-2023 for the analog side only | Accepts and executes it; a SystemVerilog-capable digital engine has these tasks independently of what VAMS-2023 covers | `generic_switch`, in use — its parameter guard is a digital `initial` block calling `$error`, confirmed working by the maintainer 2026-07-28 |

### Row S1: why it matters which direction this runs

A deviation is a reason to change code; a superset is a reason **not** to. Row
S1 exists because Table 9-4 reads like a prohibition and is not one — the LRM
is silent on a digital-context construct it never inherited. Reading it as a
ban leads to swapping the guard into an `analog initial` block, which would
change behavior for the worse: `$error` there means "the simulation shall not
proceed past initialization" (LRM-2023 §9.7.3), and this repo deliberately
wants the guard to print and let the run continue. See
`pitfalls/parameters.md`, 2026-07-28 entry.

---

## When you find a new one

1. **Check the spec first.** `python3 scripts/lrm_lookup.py <construct>`, then
   `references/grammar_bnf.txt` for "may this appear here at all". If the LRM
   forbids it, this is not a deviation — it is a bug in the model.
2. **Capture the error text verbatim.** Paraphrased tool errors are unusable
   later; the exact string is what the next person greps for.
3. **Name the module that reproduced it**, and check whether a *different* kind
   of module reproduces it too before widening the workaround by one word.
4. Add the row, then log a `SKILL-UPDATE` per `SKILL.md`.
