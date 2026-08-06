# Strategy — `generic_vlim_isource_wrapper`

Full design record, including the rejected formula-based version and the
three-reviewer argument against it:
[`docs/superpowers/specs/2026-08-05-smu-isource-range-table-design.md`](../superpowers/specs/2026-08-05-smu-isource-range-table-design.md).

## Intent
Make a compliance-limited current source usable from **1 nA to 9 A** — just under
ten decades — by supplying, per decade range, the parameter set that range needs.
One row is selected by index; one unmodified `generic_vlim_isource` is
instantiated with that row's values.

## The problem, which is numerical and not physical
The knee between the constant-current line and the rail-regulator line has a
width **in volts** of `ismooth·rcomp`. Newton stops moving at roughly
`` `VOLTAGE_ABSTOL``, so a narrower knee is one the solver steps clean over —
seeing an abrupt `0 → gcomp` conductance jump. The core therefore floors
`ismooth ≥ VKNEE_MIN·gcomp`, and with a single fixed `rcomp` that floor destroys
low-current operation:

| `iset` | `rcomp` | `ismooth` | binds | `ismooth`/`iset` | knee usable? |
|---|---|---|---|---|---|
| 9 A | 1 Ω | 9e-3 | `ismooth_rel` | 0.001 | yes |
| 1 mA | 1 Ω | 1e-5 | `VKNEE_MIN·gcomp` | 0.01 | yes |
| 1 µA | 1 Ω | 1e-5 | `VKNEE_MIN·gcomp` | 10 | **no** |
| 1 nA | 1 Ω | 1e-5 | `VKNEE_MIN·gcomp` | **1e4** | **no** |
| 1 nA | 5e7 Ω | 2e-13 | `ismooth_abs` | 0.01 | yes |

The *flat* region still delivers correctly (−5.5e-12 relative), which is exactly
why this was invisible: only the knee — the entire point of the block — is
destroyed. **`rcomp` must rise as the range falls.** That is the whole case for a
range abstraction.

## Ports & conservation
All five ports pass straight through to the core; this module contributes
nothing.

| Port | Direction | Discipline | Why |
|------|-----------|------------|-----|
| `p`, `n` | `inout` | `electrical` | conservative, as the core requires |
| `vlim_hi`, `vlim_lo` | `input` | `electrical` | read, never loaded — must be driven by the enclosing circuit |
| `en` | `input` | `wire` | enable is a logic decision |

## Analog/digital split
**No `analog` block and no contributions.** Pure composition: all physics is in
the core.

On the digital side, the same shape as the core: one `initial` block seeds the
live values, calls `select_row()` and then `check_range()` — in that order,
inside one block, which is what orders them rather than racing (Verilog does not
order two `initial` blocks, LRM-2023 §8.5) — and an `always @(*)` repeats both so
a forced `range_idx` or `iset` is followed and re-checked.

The row reaches the core two ways, deliberately. `#( ... )` overrides resolve at
elaboration so the core starts on the selected row with its `from` ranges checked
against real values; `force` is a procedural continuous assignment (§8.5) so the
core's live values **track** `ROW_*` for the whole run. Without the second, a
forced `range_idx` would never reach the physics and the `ROW_*` variables would
be decoration.

`select_row()` bounds the index at the point of use, not only where it is seeded
— the same rule the core applies to its divisors, and for the same reason: a
`force` at t=5 µs never passes the t=0 guard, and an out-of-bounds array read is
undefined rather than merely wrong.

## Composition
One `generic_vlim_isource`, unmodified, with named parameter overrides drawn from
the selected row. The core's parameters are body-declared, and LRM-2023 §6.3
makes those overridable by name — nothing requires an ANSI header.

## Pattern
**Factory** — an index selects a coherent parameter set. Placing it here rather
than in the leaf follows a call this repo already made and wrote down:
[`generic_switch`](generic_switch.md) rejected a `tier` parameter because it
"never fed an equation" and belongs in the caller's parameter names. A range
index is `tier` with arithmetic attached.

**Translation:** a *range* is what a bench instrument's rotary switch selects. It
does not change what the source is asked to deliver (`iset`); it changes the
hardware doing the delivering — and therefore its output impedance, its ceiling,
and its resolution floor, all at once. That "all at once" is what makes it one
index rather than four parameters.

## The table, and how each column was generated
One constant per column, applied to all eleven rows:

| Column | Rule | Constant |
|---|---|---|
| `rcomp` | `vreg / FS` | `vreg` = 50 mV |
| `rout` | `min(vdroop/FS, rout_max)` | `vdroop` = 1e5 V, `rout_max` = 1e11 Ω |
| `imax` | `1.05 · FS` | the literal Keithley/Keysight overrange convention |
| `ismooth_abs` | `2e-4 · FS` | — |
| `cout` | constant | 200 pF (~100 pF/m of triax) |
| `ismooth_rel` | 0 | smoothing is a pure range property |

Every row lands at **knee = 1e-5 V = 10× `` `VOLTAGE_ABSTOL``** and **0.010%
corner error at full scale** — verified against the literals, not just asserted.

`rout_max` = 1e11 Ω is where FR4 surface resistance caps an unguarded build;
1e14 needs triax with a driven guard.

### Why `vreg` = 50 mV rather than the ~6 mV datasheets imply
`knee_V = (ismooth/FS)·vreg`, and both are absolute voltages, so this trade is
**identical on every row** — chosen once, and a table gives the same answer a
formula would.

| `vreg` | `ismooth`/FS | corner err @FS |
|---|---|---|
| 6 mV (Keysight B2902B ±(0.015%+2.4 mV) → 5.4 mV; Keithley 2400 → 9.0 mV) | 1.67e-3 | 0.083% |
| **50 mV (chosen)** | 2e-4 | **0.010%** |
| 100 mV | 1e-4 | 0.005% |

A real SMU's *source* accuracy is 0.02–0.05% of setting on mid ranges. At 6 mV
the model's own corner artifact would exceed the accuracy of the instrument being
modelled. 50 mV puts it an order of magnitude underneath. Since `rcomp` here is a
modelling device (below), inflating it ~9× to protect the **primary** spec
(delivered current near the knee) at the expense of a **secondary** one
(compliance regulation, visible only once the block has given up on current
regulation) is the right way round.

### Why 1:10 between ranges
Three independent arguments converge:
1. **Corner error** at the bottom of a range is `(ismooth/FS)·R/2` — *linear* in
   R: 0.10% at R=10, 1.0% at R=100, 10% at R=1000.
2. **Resolution** under 0.1% at the bottom of a range needs `R ≤ 1e-3·2^N`:
   14 bit for 1:10, 17 for 1:100, 20 for 1:1000. Real SMU DACs are 18–20 bit, so
   1:100 is barely feasible with no margin.
3. **Precedent** — Keithley 2400/2600 and Keysight B2900 are all decade ladders.

## Connect-rule assumption
None of its own: `en` is forwarded as a `wire` and the core does the
`transition()` at its point of use.

## Validation performed
- **Both requirement endpoints.** 1 nA on row 0 delivers 9.99995122e-10 A
  (−4.88e-6 relative); 9 A on row 10 delivers 8.99999938 A (−6.84e-8).
- **Knee resolvable on every row.** Derivative swept across the corner on row 6
  moves from 0.25% to 99.75% of `−gcomp` over ±1e-4 V, through 50% at the corner,
  with the bulk inside ±1e-5 V — samplable against a 1 µV `abstol`.
- **Monotonicity.** 200 001 points over ±40 V on rows 0, 6, 10: worst increment
  in `I(p,n)` is **+0.000e+00** on all three, so the unique-DC-solution property
  holds.
- **Overrange.** `1.05` costs the 9 A case 1.71 ppm, full scale 4.88 ppm.

## Rejected alternatives
- **Deriving `rout`/`rcomp`/`imax` from an `irange` parameter by formula.** The
  reparametrisation is a **bijection** (`irange = imax/1.05`,
  `vreg = rcomp·irange`, `vdroop = rout·irange`, `ismooth_rel = ismooth/irange`),
  so its central claim — that it made every reachable combination physical — was
  structurally unavailable: a change of coordinates cannot shrink a reachable
  set. Counterexample that passed every check the design proposed:
  `irange=1e-3, vreg=1e3, vdroop=1e-6` → `rcomp` = 1 MΩ against `rout` = 1 mΩ, a
  compliance regulator 1e9× softer than the Norton shunt. **Anyone re-proposing
  this should read that argument first.** A table stores `rout` and `rcomp` as
  independent numbers and cannot manufacture such a pair.
- **`vdroop` as a parameter at all.** Not a measurable quantity of anything — a
  100%-droop extrapolation spanning 1e-4 to 1e13 V across the ladder, which can
  carry no meaningful `from` range. `rout` comes off a datasheet or a DC sweep,
  so the table stores `rout`.
- **Presenting `rcomp ∝ 1/irange` as physics.** It is not. `rcomp` is a
  closed-loop output impedance, `≈ r_o/(1+T)` with T~1e5 → 0.1–1 mΩ, and
  range-*independent*: the sense resistor sits inside the voltage loop, so range
  switching divides out. A real SMU on its 1 nA range still holds 20 V into a
  dead short. The coupling is a modelling device the solver requires, and the
  header says so in those words.
- **The `rout/rcomp = vdroop/vreg` "invariant".** A tautology — both were written
  as `1/irange`, so constancy was forced. The real ratio spans 4e6 at 10 A to
  1e17 at a guarded 1 nA, varying *monotonically* with range.
- **`knee = ismooth_rel·vreg` as a load-bearing invariant.** Holds only while
  `rcomp ≡ vreg/irange`, and failed on the 1 nA row regardless because
  `ISMOOTH_MIN` bound instead — 1 mV, not the claimed 100 µV. Using it to replace
  the core's `@(initial_step)` net-referencing checks with a t=0 parameter
  relation would trade a live check for one that holds by accident.
- **`ismooth_rel = 1e-5` to match real 5.5-digit resolution** (Keithley 6221:
  100 fA on 2 nA, 5 µA on 100 mA, both 5e-5 of FS). It would force `vreg > 1 V`.
  `ismooth` is a *numerical* knob, not the instrument's resolution; the core
  header already says so, and conflating them is an error.
- **A *static* `range_idx`, with the caller forcing `u_core.*` by hand.** What
  the first revision of this file did, and it was wrong. The reasoning that led
  there was sound as far as it went — an instantiation override resolves at
  elaboration (LRM-2023 §6.3) and cannot change later — but it treated the
  override as the *only* channel to the core, so the range came out frozen. The
  repo's forceable form exists precisely to move values at runtime by
  hierarchical `force`, and `parameters.md` shows a **parent** doing it. The tell
  was in the file itself: a header comment instructing the caller to
  `force u_core.rcomp = ...`. If the caller must reach into the child's
  internals, the wrapper encapsulates nothing. Now the wrapper does the forcing,
  and `range_idx` is forceable like every other knob. Corrected 2026-08-05.
- **`parameter` rather than `localparam` for the table.** Overridable array
  parameters are legal (§3.4.4) but a ladder is the instrument's definition, not
  a per-instance knob — and an array cannot carry a per-element `from`, so making
  it overridable would forfeit bounding for no gain.
- **`paramset`** (LRM-2023 §6.4) as the range ladder. The LRM-native spelling,
  but there is no Symphony evidence for it anywhere in
  `.claude/skills/verilog-ams/` — no `symphony_deviations.md` row, no reproduced
  acceptance — and it is elaboration-time only, so it cannot do mid-run
  autorange. Additive later if wanted.
- **Splitting the ladder by front-end class now.** No single real SMU stage spans
  1 nA to 10 A; a B1500A does it by swapping plug-in modules with physically
  incompatible connectors. A `front_end` selector carrying its own `rout_max`,
  `ismooth` floor and `cout` would be honest about that, and is the most likely
  next extension — deferred to keep this change to one index.
