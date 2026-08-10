# Pitfall history: Parameter declaration & override (Symphony)

The dated entries behind [`parameters.md`](parameters.md), oldest first — a design
record, **not instructions**. The current rule is the one stated in that file;
everything here is how it got there, including the readings that turned out
wrong. Nothing is ever deleted from this file (a superseded pitfall is marked,
not removed), which is exactly why it does not belong in the agent's hot path:
read it when you are *reconsidering* a rule, not when you are following one.

## 2026-08-05 — the forceable form's three unpaid costs, and parent-drives-child

`generic_vlim_isource` adopted the forceable form and skipped every mitigation the
form comes with. All three were found by a five-reviewer audit.

**The two-`initial`-block race.** The model seeded ten `real` mirrors in one
`initial` block and validated them in another. Verilog orders neither. Reals
initialise to 0.0, so if the guard block won the coin flip it emitted spurious
`$error`s on **six of eight guards** for a perfectly valid instance — and then the
real parameters loaded and were never validated, so `rout = -5` would have passed
silently. Both failure directions in one bug, and simulator-dependent, which is
why it ran fine for the author. Fixed by putting the validate call at the end of
the seeding block and repeating it from `always @(*)`.

**Unbounded divisors at the point of use.** `1.0/rout` and `1.0/rcomp` were bare.
The t=0 guard cannot see a value forced at t=5us, and `always @(*)` reports such a
value but cannot un-schedule an analog evaluation already in flight. Measured with
no guard: `vreg = 0` gave NaN in the residual; `vreg < 0` gave a swept slope of
**−9.999e-3 S**, i.e. negative incremental conductance and multiple DC solutions.
Fixed by bounding at the point of use with a fallback to the elaboration default.

**Forced steps reaching contributions.** `iset` multiplied the enable's
`transition()` output rather than passing through one, so a forced setpoint change
was a bare step in the residual. Worst case was `cout` inside `ddt()`'s charge
argument, where a step differentiates into an impulse — 1 pF → 2 pF at 1 V is
~1 A at a 1 ps step. Fixed by routing every forceable value through
`transition()`, with a dedicated `tsmooth` for the edge.

**`always @(*)` self-triggering.** The first fix passed `ROW_*` variables as
arguments to a check task called from a block that also *wrote* them. `@(*)`
infers sensitivity from call-site reads, so the block retriggered itself. Fixed by
having the task look the values up itself, then — after a later restructure — by
using explicit sensitivity lists.

**`$abs` vs `abs`.** The validate task used bare `abs()`, which LRM-2023 §4.4
lists as the *analog* spelling. Compiles, wrong context. Same class as the
`$error`-in-digital habit already noted in `symphony_deviations.md`.

**Parent-drives-child, added.** A wrapper (`generic_vlim_isource_wrapper`) needed
to own a range index and push a whole row of values into the leaf. The first
attempt declared the index static, reasoning correctly that an instantiation
override resolves at elaboration and cannot change later — and then wrongly
concluding the range must therefore be frozen. The forceable form's whole point is
that `force` from the parent moves values at runtime; `parameters.md` had shown a
parent doing exactly that since the form was documented. The tell was in the
wrapper's own header: a comment instructing the caller to
`force u_core.rcomp = ...` by hand. If the caller must reach into the child, the
wrapper encapsulates nothing.

The related trap, found immediately after: with array elements rejected in
override expressions, the wrapper had **no** overrides, so the two values it
forgot to force silently kept the leaf's defaults — `ismooth_rel` at `1e-3`
instead of `0` (5x too much smoothing, and it reintroduced the setpoint dependence
the range table existed to remove) and `cout` at 1 pF instead of 200 pF.

**Also settled here:** a body-declared `generic_*` `param_<x>` *can* carry
`from`, because row 1 of `symphony_deviations.md` is specific to a `value_range`
inside `#( ... )`. `from [-inf:inf]` is the idiomatic way to say "any real" and it
satisfies `param-guard` without the `unbounded` comment opt-out.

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
> **SUPERSEDED in full by the last entry in this file** — the 2026-07-28 (later)
> one, where the split becomes `generic_*` vs. not. Everything below about `_top`
> deciding the parameter strategy is retired: the axis is `generic_*` vs. not,
> the `_top` suffix decides nothing, and the override-binding rationale was never
> reproduced (see that entry for the LRM clause that contradicts its premise).
> The `_PARAM.vams` placement stated below — inside `#( ... )`, comma-chained —
> is reversed there too. Kept for the grammar research and because this file
> never deletes; do not follow it. This banner was added 2026-07-28: the entry
> sat unmarked for the whole day it was wrong, 140 lines above its own
> retraction, which is what the rule/history split exists to stop.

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
