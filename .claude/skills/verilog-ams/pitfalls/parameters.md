# Pitfall: Parameter declaration & override (Symphony)

> Two findings below are **tool nonconformances, not LRM rules** — `from` in an
> ANSI header, and one `analog` block per module. Both now have rows in
> `../symphony_deviations.md` with their reproduced error text. Read that first;
> the dated entries here keep the full reasoning and the correction history.
>
> A third, in the *opposite* direction: the parameter guard calls `$error` from a
> plain digital `initial` block, which the LRM's own table does not cover — it is
> a tool superset, not a deviation, and it works. See the 2026-07-28 entry before
> "correcting" it back on the strength of that table.

## Rules
- Declare parameters in the **ANSI-style module header**, not as body statements:
  ```verilog
  module foo #(
      parameter real ron = 50m from (0:inf)
  ) (
      inout p, n
  );
  ```
  not
  ```verilog
  module foo(p, n);
    inout p, n;
    parameter real ron = 50m from (0:inf);
  ```
  This is a **house convention**, not a mechanism: the LRM overrides
  body-declared parameters by name just as happily (LRM-2023 §6.3.3's own
  example is `vco #(.centerFreq(5000), .convGain(1000)) vco1(lo_out, rf_in);`
  against a body-declared `vco`). The reason to standardise on it is
  readability — one place to read a module's whole interface — so default to it
  for every new module. *The earlier justification here ("named overrides need
  the ANSI header to bind reliably during Symphony elaboration") was never
  reproduced and is **SUPERSEDED** — see the 2026-07-28 entry and
  `../symphony_deviations.md`'s "Suspected" table.*
- Compute derived, parameter-only constants (a conductance `1/ron`, a corner
  frequency from other parameters, etc.) as `localparam`, not as a `real`
  variable recomputed inside `analog` every evaluation:
  ```verilog
  localparam real gon = 1.0 / ron;   // once, at elaboration
  ```
  not
  ```verilog
  analog begin
    gon = 1.0 / ron;                // recomputed every timestep for nothing
  ```
- **Naming convention: `_top` vs. sub-module.** The split is a *substitution
  boundary*, not a language rule — nothing in the LRM distinguishes the two.
  A `_top` model exists to **stand in for a SPICE subcircuit**, and that
  subcircuit brings no parameters with it: swap the netlist for the model and
  the values it needs come from nowhere. So a `_top` module has to carry its
  own complete, self-sufficient parameter set, which is exactly what an
  external `<MODULE_NAME>_PARAM.vams` file is for. A sub-module has the
  opposite problem — its values always arrive from the parent's instantiation
  overrides, so owning a defaults file would just duplicate them. Every model
  is one of the two kinds, named and written accordingly:
  - **`<block>_top`** — the terminal module a testbench (or a SPICE deck)
    instantiates in place of a subcircuit; nothing else in the repo
    instantiates it with overrides. Its parameter set is the *whole* interface
    the replaced subcircuit lost, so it lives in `<MODULE_NAME>_PARAM.vams`
    per the convention below, `from (...)` and all, for elaboration-time
    range checking.
  - **sub-module** — instantiated inside another module with per-instance
    named overrides (`#(.ron(ron_tier1), ...)`). Declare its own standalone
    ANSI parameters with sensible defaults, **no `from`/`exclude`** (row 1 of
    `../symphony_deviations.md` — the one place the failure reproduced), and
    range-guard them at runtime instead (see the second 2026-07-03 entry).
- For a `_top` module with more than a handful of parameters, put the
  defaults in a sibling `<MODULE_NAME>_PARAM.vams` file and `` `include`` it
  **directly inside that module's `#( ... )` list**, so each default keeps its
  own `from (...)` range guard instead of losing it behind a `` `define``:
  ```verilog
  // sc_tripler_top_PARAM.vams
      parameter real c1 = 100n from (0:inf),   // note: comma-separated, no
      parameter real c2 = 100n from (0:inf)    // trailing comma on the last line
  ```
  ```verilog
  // sc_tripler_top.vams
  module sc_tripler_top #(
  `include "sc_tripler_top_PARAM.vams"
  ) ( ... );
  ```
  **Only `` `include`` a `_PARAM.vams` file inside `#( ... )`, never inside the
  module body.** Its content is a comma-chained run of complete
  `parameter_declaration`s with no terminating `;`, and that shape is legal
  *only* inside `module_parameter_port_list` — LRM-2023 §A.1.3:

  > module_parameter_port_list ::= # ( parameter_declaration { , parameter_declaration } )

  The module body reaches parameter declarations through a different
  production, which supplies the `;` itself — LRM-2023 §A.1.4,
  `non_port_module_item`:

  > | { attribute_instance } parameter_declaration ;

  So splicing the same file into the body will not parse. (The `from`/`exclude`
  clause those declarations carry hangs off `param_assignment` in §A.2.4 — that
  is the part that lives in Annex A.2, and the only part; earlier revisions of
  this file mis-cited both productions above as "Annex A.2".)

  Sub-modules instantiated inside the top block (e.g. `generic_switch`) do
  **not** include that file themselves — they declare their own standalone
  ANSI parameters with sensible defaults, and receive the top block's actual
  values purely through instantiation overrides (`#(.ron(ron_tier1), ...)`).
  This keeps the parameter-file convention scoped to "one file per `_top`
  model" rather than a shared global constants file that every module reaches
  into directly.

## Fast check
- Every module meant to be instantiated with per-instance parameter overrides:
  ANSI-style `#( ... )` header, not body-declared `parameter` statements, and
  no `from`/`exclude` on it (runtime-guarded instead)?
- `_top` module: named `<block>_top`, parameters sourced from
  `<block>_top_PARAM.vams` spliced inside `#( ... )` (never the body), each
  with a `from (...)` guard?
- Any `real` computed from parameters alone and never reassigned inside
  `analog`? Make it a `localparam`.
- A `<MODULE_NAME>_PARAM.vams` file: is it included only inside its own top
  module's `#( ... )` list — never inside a module body, never by a
  sub-module it instantiates?
- A `localparam` derived from a runtime-guarded parameter (`1.0/ron`,
  `sqrt(x)`, `log(x)`): is the expression defined over the *whole* range an
  override can reach? The `initial`-block guard prints at t=0, after
  elaboration has already evaluated it — it reports the bad value, it does not
  prevent it.

## 2026-07-01 — ADD — first stated from `sc_tripler`/`sc_switch` review
Prior pattern skeletons in this skill (`opamp.md`, `converter.md`, `sensor.md`)
still use body-declared `parameter` statements. That's not wrong Verilog-AMS,
but it's not the convention this repo's reviewer wants going forward — new
models should follow the ANSI-header + PARAM-file convention above. Existing
skeletons are left as-is (never delete a pitfall/pattern, only supersede) but
any model derived from them should be written the new way.

## 2026-07-03 — REVISE — `from`/`exclude` inside the ANSI header: Symphony nonconformance, not an LRM rule
**SUPERSEDED by the entry below** — this entry's fix over-generalized from a
single failing case (`generic_switch`, a bare standalone module) to *every*
ANSI header in the repo, including `sc_tripler`'s `` `include``-spliced
`_PARAM.vams` header, which was never actually shown to fail and was changed
without evidence. Kept for the grammar research, which still stands; the
"strip `from` from every ANSI header" conclusion below it does not.
`sc_switch.vams`/`sc_tripler_PARAM.vams` (per the ADD above) put `from (0:inf)`
range clauses directly inside the ANSI `#( ... )` parameter port list. Real
Symphony elaboration of that exact pattern (generic_switch, the sc_switch
rebrand) fails:
```
[Failure] Syntax error : received keyword 'from' while expecting ')'
```
Traced against the Annex A grammar before concluding anything:
`module_parameter_port_list ::= # ( parameter_declaration {, parameter_declaration} )`
(LRM-2023 §A.1.3) and body-level `non_port_module_item ::= ... |
parameter_declaration ;` (LRM-2023 §A.1.4) both resolve through the *same*
`parameter_declaration -> list_of_param_assignments -> param_assignment` chain
(§A.2.1.1 / §A.2.3 / §A.2.4), and `value_range` (`from`/`exclude`) attaches to
`param_assignment` itself (§A.2.4/§A.2.5). The grammar draws no distinction
between the ANSI-header and body-level positions — so `from`/`exclude` in the
ANSI header is legal per spec. Symphony's ADMS front end rejects it anyway.
**Treat this as a tool nonconformance to route around, not an LRM restriction
to cite as justification.**

Fix, superseding the SUPERSEDED-but-not-deleted examples above that show
`from (...)` inside `#( ... )`:
- ANSI header parameters stay **bare** — no `from`/`exclude` — to keep
  reliable per-instance override binding (the reason ANSI was adopted in the
  first place, see the ADD entry above).
- Guard the range at **runtime** instead, inside the module's own `analog`
  block: `@(initial_step) begin if (out of range) $display("WARNING ..."); end`,
  and a `localparam` clamp (`(x > 0.0) ? x : x_default`) used everywhere the
  raw parameter would otherwise be read. This is *more* defensive than
  elaboration-time rejection, not less — it reports a clear message and keeps
  the sim running on a defined value instead of a possibly opaque elaboration
  failure.
- A parameter that's purely a passthrough override into a sub-module (e.g. a
  top block forwarding `ron_tier1` straight into a `generic_switch` instance)
  does not need its own duplicate guard — the sub-module guards its own
  inputs. Only guard parameters a module actually reads in its own `<+`
  contributions.

See `src/models/converters/generic_switch.vams` for the reference
implementation of this pattern.

## 2026-07-03 — REVISE — narrowed: `_top` vs. sub-module, not "no `from` anywhere"
Correction to the entry above. `generic_switch`'s bare, self-authored ANSI
header (`parameter real ron = 50e-3 from (0:inf), ...` typed directly, no
`` `include``) is the *only* construct with an actual reproduced Symphony
failure. `sc_tripler`'s original header — `` `include``-splicing
`_PARAM.vams`'s `from (0:inf)`-bearing content inside `#( ... )` — was never
shown to fail and was reverted back to that original form (module renamed
`sc_tripler_top` per the naming convention below).

The two constructs differ in a way that matters regardless of the unexplained
Symphony error: **override-binding reliability is a sub-module concern, not a
`_top`-module concern.** `generic_switch` gets instantiated with `#(.ron(...),
...)` overrides repeatedly (by `sc_tripler_top`); a `_top` module is the
terminal block a testbench instantiates, never itself overridden by anything
else in this repo. So:
- **`_top` modules** keep the ANSI-header + `_PARAM.vams` + `from (...)`
  convention as originally written — elaboration-time bounding, and
  override-binding reliability isn't in play since nothing overrides a `_top`
  module's parameters.
- **Sub-modules** (instantiated with per-instance overrides) keep bare ANSI
  headers with **runtime** guards (`@(initial_step)` + `localparam` clamp, per
  the entry above) — this is where the one confirmed `from`-in-ANSI-header
  failure actually lives, and where override-binding reliability is the
  reason the header can't be reshuffled to work around it.

Naming convention: `<block>` → `<block>_top` signals "PARAM.vams + `from`,
elaboration-time bounding, never instantiated-with-overrides." No suffix on a
module signals "bare ANSI header, runtime-guarded, gets instantiated with
overrides." `sc_tripler` → `sc_tripler_top`; `generic_switch` needed no rename
(already a sub-module, already runtime-guarded).

Also confirmed (LRM-grounded, not just empirical): a `_PARAM.vams` file's
comma-chained, semicolon-free `parameter_declaration` list is *only* legal
spliced inside `#( ... )`. Moving that same `` `include`` into a module body —
tried as an intermediate fix — does not parse; body-level parameter
declarations each need their own terminating `;`. See the "Rules" section
above for the corrected, precise statement of both conventions.

## 2026-07-03 (later still) — REVISE — sub-module runtime guard: `$error`, not clamp-and-warn
Refines the runtime-guard mechanism from the two entries above (the
`_top`-vs-sub-module split itself is unchanged). Original version clamped an
out-of-range override to the module's own default (`(x > 0.0) ? x :
x_default`) and reported it with `$display`, so the sim kept running on a
substituted value. Simpler and more honest: `$error` at `@(initial_step)` on
the raw parameter, no clamp, no substituted default:
```verilog
if (tfall <= 0.0)
  $error("generic_switch %m: tfall=%g out of range (0:inf)", tfall);
```
A bad override is a configuration mistake, not a recoverable runtime
condition — silently continuing on a value the caller didn't ask for hides
the mistake instead of surfacing it. `$error` reports it with the offending
value and instance path (`%m`) instead. No `_default` localparams, no
`_g`-suffixed clamped variables — `gon`/`goff` (and anywhere else a guarded
parameter is used) read the raw parameter directly. See
`src/models/converters/generic_switch.vams` for the current reference
implementation.

> **Two sentences in this entry were wrong and are SUPERSEDED by the 2026-07-28
> entry below** (the guard mechanism itself is unchanged and stays as written):
> "`$error` halts the run" — it does not, it prints and the run continues,
> which is the intended behavior; and "`$error` has already stopped elaboration
> before those values matter" — an `initial` block runs at t=0, *after*
> elaboration, so the `localparam`s derived from a guarded parameter are
> evaluated before the guard ever prints. The guard is a diagnostic, not a
> shield. Corrected text above.

## 2026-07-03 (final) — REVISE — guard block: plain `initial`, not `analog`/`@(initial_step)`
Further refines the same guard, same conclusion elsewhere unchanged. Symphony
accepts exactly **one `analog` block per module** — note this sits in tension
with LRM-2023 §6.2's own text ("A module definition may have multiple analog
blocks... internally combine into a single analog block in the order that
[they] appear"), so, same pattern as the ANSI-header `from` finding, treat it
as a tool restriction to design around, not a spec rule. Nesting the guard
inside the main `analog` block via `@(initial_step)` (or giving it its own
`analog initial` block, which not all tools support as a separate top-level
construct either) both risk colliding with that one-block limit or the
guard's own syntax. A plain digital `initial` block has no such
restriction — Verilog allows any number of them — and `$error`/parameter
reads work identically there since parameters are elaboration-time constants
regardless of domain:
```verilog
initial begin
  if (tfall <= 0.0)
    $error("generic_switch %m: tfall=%g out of range (0:inf)", tfall);
end

analog begin
  I(p, n) <+ ...;
end
```
One `initial` block for guards, one `analog` block for the physics — never
merge the two, and never add a second `analog` block to hold more guards.

**Standing, with one correction:** the "not all tools support `analog initial`"
aside is unreproduced hand-waving — but the construct is the wrong choice here
anyway, for a reason worth knowing. See the 2026-07-28 entry.

## 2026-07-28 — REVISE — `_top` rationale, `$error` semantics, Annex A clause numbers
Audit of this whole file against the now-populated `docs/lrm/`. The guard in
`generic_switch.vams` is **unchanged and correct** — three claims *about* it
were not.

**1. Why `_top` modules own a `_PARAM.vams` file (replaces the old rationale).**
The old reason — "named overrides need the ANSI header to bind reliably during
Symphony elaboration" — was never reproduced, and the LRM contradicts the
premise: LRM-2023 §6.3.3 overrides body-declared parameters by name without
ceremony,

> vco #(.centerFreq(5000), .convGain(1000)) vco1(lo_out, rf_in);

The actual reason is a **substitution boundary**, and it is not in the LRM
because it is not a language question: a `_top` model replaces a SPICE
subcircuit, and the subcircuit hands over no parameters — pull the netlist out
and the values have to come from somewhere. An external `_PARAM.vams` is that
somewhere, which is why only `_top` modules have one. Sub-modules always
receive their values from the parent's overrides, so a defaults file would only
duplicate them. Rules section updated; the ANSI-binding claim moves to
`../symphony_deviations.md`'s "Suspected, not reproduced" table.

**2. `$error` prints — it does not halt, and that is the intent.** LRM-2023
§9.7.3:

> $error shall be a run-time error.

Only `$fatal` terminates ("Calling `$fatal` results in an implicit call to
`$finish`"). **`$fatal` is deliberately not used here** — a maintainer
decision, 2026-07-28: an out-of-range parameter should be loud, not fatal, so
the run continues and the engineer sees the diagnostic alongside whatever the
waveform does. Note the same reasoning rules out the LRM's own idiomatic home
for this guard: `$error` inside an `analog initial` block (LRM-2023 §7.8 shows
exactly that shape) carries the extra semantics that "the simulation shall not
proceed past initialization" (§9.7.3) — i.e. it *does* stop the run, which is
not what this repo wants. The plain digital `initial` block is the right
choice, for a better reason than the one originally given.

Consequence to keep in view: an `initial` block runs at **t=0, after
elaboration**, while a `localparam` derived from a parameter
(`localparam real gon = 1.0 / ron;`) is evaluated **at** elaboration. A
`#(.ron(0))` override therefore divides by zero before the guard ever prints.
The guard is a **diagnostic, not a shield** — do not lean on it to make a
derived constant safe. Where a derived constant must be protected, the
protection is the `from (...)` range clause (`_top` modules) or writing the
derived expression to be defined over the whole reachable range.

**3. `$error` from a digital `initial` block is a tool superset, not a
deviation.** LRM-2023 §9.7:

> Verilog AMS HDL also supports three new simulation control tasks in the analog context only; $fatal,

and Table 9-4 (LRM-2023 §9.2) puts a **No** under *Supported in digital
context* — because
`$fatal`/`$error`/`$warning`/`$info` are IEEE 1800 severity tasks with no
IEEE 1364 Verilog counterpart; VAMS-2023 adopted them for the analog context
only. A SystemVerilog-capable digital engine (Questa's) has them regardless,
and Symphony runs this guard today. So the table is *silence*, not a
prohibition, and this is Symphony offering **more** than the LRM — the
opposite direction from `symphony_deviations.md`'s rows. Recorded there under
"Tool supersets". Do not "fix" the guard on the strength of Table 9-4.

**4. Annex A clause numbers.** Earlier entries cited "Annex A.2" for the two
productions that bracket the `_PARAM.vams` rule. Corrected throughout:
`module_parameter_port_list` is **§A.1.3**, `non_port_module_item` is
**§A.1.4**; only the `parameter_declaration -> list_of_param_assignments ->
param_assignment -> value_range` chain (§A.2.1.1 / §A.2.3 / §A.2.4 / §A.2.5)
lives in Annex A.2. The grammar conclusions drawn from them were right; the
addresses were not. Also fixed in `sc_tripler_top_PARAM.vams` and
`sc_tripler_top.vams`. Why `scripts/lrm_cite_check.py` passed anyway: it
verifies a quote against its cited clause, and these grammar lines were written
as inline code, not blockquotes — a bare clause number with nothing quoted next
to it is invisible to the checker. Quote the production, and the clause number
gets checked too.
