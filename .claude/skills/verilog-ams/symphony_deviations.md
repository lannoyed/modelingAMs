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
| 1 | `from`/`exclude` (a `value_range`) inside an ANSI `#( ... )` parameter port list | Legal. LRM-2023 Annex A.2 attaches `value_range` to `param_assignment` itself — `param_assignment ::= parameter_identifier = constant_mintypmax_expression { value_range }` — and that same production is reached from both the ANSI header and a body-level declaration, so the grammar draws no distinction between the two positions | Rejects it at elaboration | Sub-modules keep **bare** ANSI headers and range-guard at runtime in a plain `initial` block with `$error`. `_top` modules are unaffected in practice (see note below) | `generic_switch` (as `sc_switch`), 2026-07-03: `[Failure] Syntax error : received keyword 'from' while expecting ')'` |
| 2 | More than one `analog` block per module | Legal. LRM-2023 §6.2: "A module definition may have multiple analog blocks... internally combine into a single analog block in the order that [they] appear" | Accepts exactly one | One `initial` block for parameter guards, one `analog` block for the physics — never merged, and never a second `analog` block to hold more guards | `generic_switch`, 2026-07-03, during the parameter-guard work |

### Row 1: the grammar it contradicts

Quoted in blockquote form so `scripts/lrm_cite_check.py` verifies it — the
range clause hangs off `param_assignment`, which both the ANSI header and a
body-level declaration reach through the same chain (LRM-2023 Annex A.2):

> param_assignment ::= parameter_identifier = constant_mintypmax_expression { value_range }

### Note on row 1's scope

The failure was reproduced on a **sub-module** with a hand-written ANSI header.
It was *not* reproduced on a `_top` module whose header is spliced in from a
`_PARAM.vams` file, and `sc_tripler_top` still carries `from (0:inf)` that way
today. The two are kept apart deliberately:

- **`_top`** — terminal, never instantiated with overrides. Keeps
  `_PARAM.vams` + `from (...)` for elaboration-time bounding.
- **sub-module** — instantiated with per-instance overrides, which is both
  where the failure was seen and why the header cannot simply be reshuffled.

Do not "fix" `_top` modules on the strength of row 1. That is the exact
over-generalisation the evidence rule exists to prevent. If a `_top` module ever
does fail this way, reproduce it and add a row.

---

## Suspected, not reproduced

Kept separate on purpose: nothing here justifies a change.

| Construct | Suspicion | Why unproven |
|-----------|-----------|--------------|
| A project file named `disciplines.vams` that `` `include``s `"disciplines.vams"`` | Self-include, or shadowing of the standard Annex D header if its directory reaches the include path | Found by inspection on 2026-07-28, never compiled. The file was removed because its declarations were redundant against LRM-2023 Annex D §D.1 regardless — not because this was demonstrated. See `src/disciplines/README.md`. |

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
