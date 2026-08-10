# Pitfall: Parameter declaration & override (Symphony)

> Two findings behind these rules are **tool nonconformances, not LRM rules** —
> `from` in an ANSI header, and one `analog` block per module. Both have rows in
> `../symphony_deviations.md` with their reproduced error text. Read that first;
> `parameters.history.md` keeps the full reasoning and the correction history.
>
> A third, in the *opposite* direction: the parameter guard calls `$error` from a
> plain digital `initial` block, which the LRM's own table does not cover — it is
> a tool superset, not a deviation, and it works. See the 2026-07-28 entry in the
> history file before "correcting" it back on the strength of that table.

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
  `#( ... )` list. A body declaration is not that construct — **including a
  body-declared `generic_*` `param_<x>`**, which is why the forceable form above
  carries `from` too. For an open end, LRM-2023 §3.4.2: "The keyword inf can be
  used to indicate infinity." So an unbounded real is `from [-inf:inf]`, which
  states the intent and satisfies `param-guard` without a comment opt-out.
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
  `$error` guard (see the 2026-07-03 entries in `parameters.history.md`).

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

Four more rules the form carries (evidence for each: history, 2026-08-05):

- **Seed and validate in ONE `initial` block, validate last.** Two `initial`
  blocks have no defined order — LRM-2023 §8.5 lists time-zero events as ones that
  "can be processed in any order" — so a separate guard block is a race that fails
  both ways: spurious errors on valid values, or values loading unvalidated.
- **Re-validate from `always @(*)`, values passed as arguments.** `@(*)` infers
  sensitivity from *call-site* reads; a task's internal reads do not count. Never
  pass a variable the same block writes — it self-triggers. Use an explicit
  sensitivity list where a block both writes and reads.
- **A digital task uses the `$`-spellings.** `abs`/`min`/`max`/`pow`/`hypot` are
  the *analog* names; the `$`-forms work in both contexts. Bare `abs()` in an
  `initial` block compiles and is still wrong (`symphony_deviations.md`).
- **A `from` range cannot express a relation** (`imax > |iset|`) or bound an array
  element. Those are runtime checks by necessity.

**Parent drives child.** `force child.x = expr;` is a procedural continuous
assignment, so `child.x` *tracks* `expr` all run — the only way to move a value an
override would freeze at elaboration (§6.3). With no overrides available, force
*everything*: anything unforced silently keeps the child's default, so adding a
parameter to the child obliges adding it here. And the wrapper does the forcing —
a header telling the caller to `force u_core.<x> = ...` means it encapsulates
nothing (`patterns/range_table.md`).

Use the plain form unless the value genuinely has to move mid-run: a parameter
is bounded at elaboration, costs nothing per timestep, and cannot be changed
behind the model's back.

### Declaration order — and the one case that inverts it
Ports and disciplines first, then the parameters (or the `` `include`` of the
PARAM file). **Unless a port's width depends on a parameter**, in which case that
parameter has to be declared *above* the port declaration that references it:
```verilog fragment
module adc_ideal(vin, dout);
  parameter integer nbits = 12 from [1:32];   // must precede dout's width
  input  vin;
  output [nbits-1:0] dout;
```
Worth knowing before you meet it: a non-`generic_*` model whose port width is
parameterised needs its whole `` `include "<BLOCK>_PARAM.vams"`` moved above the
port declarations, which is the opposite of the placement rule above. The rule is
not "the include goes after the ports" — it is "a declaration goes after the
things it does not depend on, and before the things that depend on it".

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

---
**History:** the dated entries behind these rules — including the corrections,
reversals, and the reproduced Symphony errors — are in
[`parameters.history.md`](parameters.history.md). Read them when reconsidering a rule,
not when applying one.
