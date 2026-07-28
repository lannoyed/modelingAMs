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

### The axis: `generic_*` or not — who supplies the values
Every model is one of two kinds, and the parameter strategy follows from
**what sits on the other side of its interface**:

| | **non-`generic_*`** | **`generic_*`** |
|---|---|---|
| Interfaces with | **SPICE** — stands in for a subcircuit | **other models** in this repo |
| Values come from | nowhere — the subcircuit hands over none | the instantiating model's overrides |
| So the module | owns a complete set in `<BLOCK>_PARAM.vams` | declares bare defaults, no PARAM file |
| Header style | non-ANSI ports, `` `include`` in the body | non-ANSI ports, ANSI `#( ... )` parameters |
| `from (...)` | **yes** — body declarations, no tool problem | **no** — stripped, runtime-guarded |

Nothing in the LRM distinguishes the two; this is a *substitution boundary*.
Pull a SPICE subcircuit out and drop a model in its place, and the values it
needs come from nowhere — so a SPICE-facing model has to carry its own
complete, self-sufficient parameter set. A `generic_*` model has the opposite
problem: its values always arrive from the parent's overrides, so owning a
defaults file would only duplicate them.

The `_top` suffix **no longer decides anything**. It described only the terminal
block, but a SPICE-facing model's own sub-blocks face the same substitution
boundary and follow the same rules — so the useful line is `generic_*` vs.
everything else. Keeping `_top` on a block that genuinely is the top of its
model is fine as documentation (`sc_tripler_top` still carries it); just never
read a strategy out of it. Only the `generic_` prefix does that.

### Non-`generic_*` (SPICE-facing): `_PARAM.vams`, `;`-terminated, in the body
```verilog fragment
// MY_MODEL_PARAM.vams — one complete declaration per line, each `;`-terminated
parameter real ron = 50e-3 from (0:inf);
```
```verilog fragment
// MY_MODEL.vams
module MY_MODEL (
    p, n
);
  inout p, n;
  electrical p, n;

`include "MY_MODEL_PARAM.vams"

  ...
endmodule
```
- The `;` and the body placement go together: a body-level parameter arrives
  through `non_port_module_item` (LRM-2023 §A.1.4), which supplies the `;`
  itself —

  > | { attribute_instance } parameter_declaration ;

- **Keep `from (...)` here.** Range-bounding at elaboration is the stronger
  guard, and the Symphony failure that forced bare headers elsewhere
  (`../symphony_deviations.md` row 1) is specific to a `value_range` inside a
  `#( ... )` list. A body declaration is not that construct, so this side of
  the split never had the problem.
- **Reversal of the previous convention, on purpose.** This file used to say
  "`` `include`` a `_PARAM.vams` file *only* inside `#( ... )`, never the
  body". That was correct **for the file shape it described** — a comma-chained
  run of `parameter_declaration`s with no `;`, which is legal only in
  `module_parameter_port_list` (LRM-2023 §A.1.3):

  > module_parameter_port_list ::= # ( parameter_declaration { , parameter_declaration } )

  The shape changed, so the placement flips with it. `;`-terminated
  declarations belong in the body and *only* the body; comma-chained ones
  belong in `#( ... )` and only there. Mixing a shape with the wrong site does
  not parse either way.

### `generic_*`, plain form: ANSI header, no `from`, runtime guard
```verilog fragment
module generic_foo #(
    parameter real ron = 50e-3    // comma-separated, no `;` inside #( ... )
)(
    p, n
);
  inout p, n;
  electrical p, n;
  ...
endmodule
```
- **No `;` between (or after) declarations inside `#( ... )`** — §A.1.3 above
  chains them with commas. A `;` there is a syntax error, and it is an easy one
  to write when a single-parameter header looks like a body statement.
- **No `from`/`exclude`** — row 1 of `../symphony_deviations.md`, the one place
  the failure actually reproduced. The range moves into the `initial`-block
  `$error` guard (see the 2026-07-03 entries below).

### `generic_*`, forceable form: when a value must change *during* the run
A parameter is fixed at elaboration; nothing can move it mid-simulation. When a
value has to sweep or step within a single run, split it into a parameter that
carries the default and a variable that carries the live value:
```verilog fragment
module generic_foo (
    p, n
);
  inout p, n;
  electrical p, n;

  parameter real param_ron = 50e-3;   // default, still overridable per instance
  real ron;                           // live value, forceable from outside

  initial begin
    ron = param_ron;
  end
  ...
endmodule
```
and drive it hierarchically from whatever module owns the experiment:
```verilog fragment
module MY_TOP ();
  electrical p, n;

  initial begin
    force ifoo.ron = 10e-3;
  end

  generic_foo ifoo ( .p(p), .n(n) );
endmodule
```
`force` on a variable is a procedural continuous assignment — LRM-2023 §8.5:

> A procedural continuous assignment (which is the assign or force statement; see 9.3 of IEEE Std 1364

and the grammar carries the variable form directly (LRM-2023 §A.6.2):

> | force variable_assignment

Three things this costs, all of them real:
- **`ron` becomes a digital-domain variable, and must stay one.** Its domain is
  set by where it is assigned — the `initial` block, i.e. the discrete context
  (LRM-2023 §7.2.2). The analog block may **read** it freely, but must never
  assign it:

  > It shall be an error to assign to a given variable in both contexts.

- **No `localparam` derived constants.** `localparam real gon = 1.0/ron;` is
  impossible once `ron` is a variable — the analog block computes `1.0/ron`
  every evaluation, and the t=0 `initial` guard cannot see a value forced at
  t=5µs. If a division, `sqrt`, or `log` reads a forceable variable, bound it
  where it is *used*, not only where it is seeded.
- **A forced change is a step, and steps hurt Newton.** LRM-2023 §7.2.1:

  > the derivative with respect to time of a digital value is always

  zero — so a `force` lands on the analog side as an instantaneous jump. Feed
  it through `transition()` (or announce it with `$discontinuity`) before it
  reaches a contribution, exactly as a digital control signal would be.

Use the plain form unless the value genuinely has to move mid-run: a parameter
is bounded at elaboration, costs nothing per timestep, and cannot be changed
behind the model's back.

### Derived constants
Compute derived, parameter-only constants (a conductance `1/ron`, a corner
frequency from other parameters) as `localparam`, not as a `real` variable
recomputed inside `analog` every evaluation:
```verilog fragment
localparam real gon = 1.0 / ron;   // once, at elaboration
```
not
```verilog fragment
analog begin
  gon = 1.0 / ron;                // recomputed every timestep for nothing
```
This applies to the two fixed-parameter forms above; the forceable form rules
it out by construction, as noted there.

## Fast check
- Is the module `generic_*` or not? That single question picks the strategy —
  PARAM file + `from (...)` + body `` `include`` for non-`generic_*`, bare ANSI
  header + runtime guard for `generic_*`.
- A `<BLOCK>_PARAM.vams` file: `;`-terminated declarations, `` `include``d in
  the **body** of its own module, after the port and discipline declarations?
  Never inside `#( ... )` in this shape, never by a `generic_*` module.
- A `generic_*` ANSI header: comma-separated, **no `;`**, no `from`/`exclude`,
  and every parameter it actually reads in a contribution range-guarded in the
  `initial` block?
- Any `real` computed from parameters alone and never reassigned inside
  `analog`? Make it a `localparam`.
- A `localparam` derived from a runtime-guarded parameter (`1.0/ron`,
  `sqrt(x)`, `log(x)`): is the expression defined over the *whole* range an
  override can reach? The `initial`-block guard prints at t=0, after
  elaboration has already evaluated it — it reports the bad value, it does not
  prevent it.
- A forceable `real`: assigned in exactly one context, bounded where it is
  *used*, and smoothed before it reaches a contribution?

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
```verilog fragment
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
```verilog fragment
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

## 2026-07-28 (later) — REVISE — the split is `generic_*` vs. not; `_PARAM.vams` moves into the body; forceable parameters
Maintainer-stated convention, superseding the naming and the include placement
in every entry above. The *philosophy* is unchanged — it is still the
substitution boundary from the entry above that decides everything — but three
mechanics change, and the Rules section is rewritten around them.

**1. `generic_*` vs. non-`generic_*` replaces `_top` vs. sub-module.** `_top`
named only the terminal block, which was too narrow: a SPICE-facing model's own
sub-blocks sit on the same substitution boundary and need the same complete
parameter set. The line that actually matters is what is on the other side of
the interface — SPICE (non-`generic_*`, owns a `_PARAM.vams`) or another model
in this repo (`generic_*`, receives overrides). The `_top` suffix is retired;
`generic_*` carries the distinction.

**2. `_PARAM.vams` is `;`-terminated and `` `include``d in the module body**,
after the port and discipline declarations — the reverse of what this file said
before. Both statements are correct about their own file shape: comma-chained
declarations are legal only inside `#( ... )` (§A.1.3), `;`-terminated ones only
in the body (§A.1.4). The shape changed, so the site flips with it. Two things
fall out, both good: the module keeps a plain non-ANSI header, and `from (...)`
comes back for SPICE-facing models — the reproduced Symphony failure is a
`value_range` inside a `#( ... )` list, which a body declaration simply is not.
So `../symphony_deviations.md` row 1 now bites only on `generic_*` headers,
which carry no `from` anyway. The workaround and the convention stopped
fighting each other.

**3. New third form: the forceable parameter.** A parameter cannot move during
a run. Where a value must (a swept `ron`, a stepped gain), a `generic_*` module
splits it: `parameter real param_ron` holds the default, `real ron` holds the
live value, a digital `initial` block seeds one from the other, and an external
module drives it with `force ifoo.ron = 10e-3;`. LRM-grounded in the Rules
section: `force` on a variable is a procedural continuous assignment (§8.5,
deferring to IEEE 1364 §9.3; `force variable_assignment` in §A.6.2), and `ron`
is then a **discrete-context** variable — the analog block may read it but
never assign it, since "It shall be an error to assign to a given variable in
both contexts" (§7.2.2).

Three costs recorded with it, because this form is strictly more dangerous than
a parameter: no `localparam` can be derived from `ron` (so bound it where it is
*used* — the t=0 guard cannot see a value forced at t=5µs); a `force` arrives
on the analog side as an instantaneous step (§7.2.1 — a digital value's time
derivative is zero), so it needs `transition()` or `$discontinuity` before
reaching a contribution; and the value can change behind the model's back.
Plain parameters stay the default.

**Repo state after this entry.** `sc_tripler_top` and
`sc_tripler_top_PARAM.vams` are converted: non-ANSI port list with `inout`/
`input`/`electrical` declarations in the body, `;`-terminated PARAM file
`` `include``d after them, `from (0:inf)` kept on every line. Its name keeps the
`_top` suffix — harmless, and it is the top of that model; what decides its
strategy is that it is not `generic_*`. The conversion also removed an
ANSI-ports-plus-body-`electrical` mix that sat awkwardly against LRM-2023 §6.2
("Ports declared in the list of port declarations shall not be redeclared within
the body of the module") — non-ANSI ports make the body declarations the
required form rather than a second declaration. `generic_switch` still declares
its ports that way and is worth the same treatment; its parameter handling
already matches the `generic_*` rules and its guard is deliberately untouched.
