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

## The reverse case: where Symphony is MORE permissive than the LRM

Not deviations to route around — traps to avoid *relying* on. The tool accepts
these, the standard does not, and a model that leans on them is not portable.

| Construct | LRM says | Why it is accepted anyway | What to do |
|---|---|---|---|
| `$error` / `$warning` / `$info` / `$fatal` in a **digital** block | Analog context only. LRM-2023 §9.7: "Verilog AMS HDL also supports three new simulation control tasks in the analog context only" — and Table 9-4 marks all four *not supported* in the digital context | Questa also implements IEEE 1800, which defines them as digital severity tasks | Every `generic_*` model in this repo calls `$error` from a plain `initial` block or task, so this is repo-wide habit, not one file's bug. Prefer `analog initial` where the check does not need digital values: §9.7 gives it defined semantics — "If $error is executed within an analog initial block, then the message is issued and the initialization continues. However, the simulation shall not proceed past initialization." Where a check genuinely must be digital (it reads a forceable variable, or a `case` table), keep `$error` and note the caveat in the header |
| bare `abs()`, `min()`, `max()`, `pow()`, `hypot()` in a **digital** block | Those are the **analog** spellings. LRM-2023 §9.15: "Verilog-AMS HDL extends the IEEE Std 1364-2005 Verilog HDL math functions so that they can be used from the analog context" — and the math-function table pairs each analog name with a system-task form (`$abs(x)` / `abs(x)`, `$pow(x,y)` / `pow(x,y)`) | The `$`-forms are marked supported in **both** contexts, and tools tend not to police the bare form | In a digital task or `initial` block write `$abs`, `$min`, `$max`, `$pow`, `$hypot`. In an `analog` block write the bare names. Getting this backwards compiles and is still wrong |

---

## Confirmed deviations

| # | Construct | LRM says | Symphony does | Workaround | Evidence |
|---|-----------|----------|---------------|------------|----------|
| 1 | `from`/`exclude` (a `value_range`) inside an ANSI `#( ... )` parameter port list | Legal. LRM-2023 Annex A.2 attaches `value_range` to `param_assignment` itself — `param_assignment ::= parameter_identifier = constant_mintypmax_expression { value_range }` — and that same production is reached from both the ANSI header and a body-level declaration, so the grammar draws no distinction between the two positions | Rejects it at elaboration | `generic_*` modules keep **bare** ANSI headers and range-guard at runtime in a plain `initial` block with `$error`. Non-`generic_*` modules declare parameters in the body from a `_PARAM.vams` file and are unaffected — a body declaration is not this construct (see note below) | `generic_switch` (as `sc_switch`), 2026-07-03: `[Failure] Syntax error : received keyword 'from' while expecting ')'` |
| 2 | More than one `analog` block per module | Legal. LRM-2023 §6.2: "A module definition may have multiple analog blocks... internally combine into a single analog block in the order that [they] appear" | Accepts exactly one | One `initial` block for parameter guards, one `analog` block for the physics — never merged, and never a second `analog` block to hold more guards | `generic_switch`, 2026-07-03, during the parameter-guard work |
| 3 | **Parameter arrays** (`parameter real T[0:10] = { ... };`) — declaration, indexing, and use in an override | Legal. LRM-2023 §3.4.4: "Verilog-AMS HDL includes behavioral extensions which utilize arrays." The clause's own example is `parameter real poles[0:3] = '{ 1.0, 3.198, 4.554, 2.00 };` | Three separate failures, escalating. **(a)** indexing from any digital block is rejected. **(b)** an array element is rejected inside an instantiation parameter override. **(c)** with the indexing moved into `analog begin` to satisfy (a) and (b), the module *elaborates* and then dies during AC | Do not use parameter arrays as a lookup table. Write the table as a `case` on the index inside a digital task — plain IEEE 1364, nothing for the tool to interpret. See `patterns/range_table.md` | `generic_vlim_isource_wrapper`, 2026-08-05. (a) `[Error] Parameter arrays are not supported in digital block`; (b) rejected as `module_name #(.param_name(ARRAY_NAME[index])) ucore (...)`, maintainer report; (c) `** Error: (vasim-4224) Internal Error while executing Tcl "run" command (analog AC computation in progress)` |
| 4 | Calling a user-defined `function` from an `analog` block | Legal for an `analog function` (LRM-2023 §4.7: "An analog user-defined function declaration shall begin with the keywords analog function"), which may be called from the analog context | A plain `function` may be called **only** from the digital domain | Inline the expression in the analog block, or make it an `analog function` if it is pure arithmetic (no access functions, no filters, no contributions). An index clamp used on both sides of the domain boundary has to be written twice — inline in `analog`, and as a function or task in digital | `generic_vlim_isource_wrapper`, 2026-08-05, hit while moving a `bound_idx()` clamp into the analog block to satisfy row 3(a). Maintainer report; **error text not captured** — see the caveat below |

### Row 4: the evidence gap, stated plainly

Row 4 is the one row in this file whose tool error text was **not** captured — it
was reported by the maintainer while reworking a module, and the rework moved past
it before the text was saved. It stays in Confirmed rather than Suspected because
the failure was observed and acted on, not inferred. But treat it as the weakest
row here: if you have the chance to reproduce it, paste the text in.

### Row 3: why it is three failures and not one

Worth reading as a sequence, because each workaround uncovered the next:

1. The table was `parameter real` arrays indexed in a digital task → **(a)**.
2. Moving the indexing to `analog begin` fixed (a), so the row lookup and the
   range checks ended up in different domains — and the checks, unable to read
   the table, had to restate the ladder arithmetically (`FS = 10^(idx-9)`) with an
   `@(initial_step)` assertion policing the two statements against each other.
3. Passing a row into the child by override hit **(b)**, so every value had to
   arrive by `force` instead.
4. The result compiled, ran DC and transient, and then died in AC → **(c)**.

The lesson generalises past parameter arrays: **elaborating is not evidence a
construct is usable.** (c) survived compilation and two analysis types. Any new
construct with no precedent in this repo needs an AC run before you build on it.

Rewriting the table as a `case` removed all three failures *and* the machinery
that only existed to work around them — the analog block, the duplicated
arithmetic ladder, and the assertion tying them together.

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
