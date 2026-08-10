# Design — `smu_isource`: an SMU range ladder as a table over `generic_vlim_isource`

Date: 2026-08-05. Status: **design, not implemented.**

## Requirement

`iset` must be usable from **1 nA to 9 A** — just under 10 decades — on a
compliance-limited current source.

## The problem this solves

`generic_vlim_isource` does not meet that requirement today, and the reason is
numerical rather than physical.

The knee between the constant-current line and the rail-regulator line has a
width **in volts** of `ismooth * rcomp`. Newton's iterates stop moving at
roughly `` `VOLTAGE_ABSTOL`` (1e-6 V), so a knee narrower than that is one the
solver steps clean over — it then sees an abrupt `0 -> gcomp` conductance jump
and behaves as the hard `min()` the model exists to avoid. The model therefore
floors `ismooth >= VKNEE_MIN * gcomp`, with `VKNEE_MIN` = 10·`` `VOLTAGE_ABSTOL``.

With a single fixed `rcomp`, that floor destroys low-current operation:

| `iset` | `rcomp` | `ismooth` | which floor binds | `ismooth`/`iset` | knee usable? |
|---|---|---|---|---|---|
| 9 A | 1 Ω | 9e-3 | `ismooth_rel` | 0.001 | yes |
| 1 mA | 1 Ω | 1e-5 | `VKNEE_MIN*gcomp` | 0.01 | yes |
| 1 µA | 1 Ω | 1e-5 | `VKNEE_MIN*gcomp` | 10 | **no** |
| 1 nA | 1 Ω | 1e-5 | `VKNEE_MIN*gcomp` | **1e4** | **no** |
| 1 nA | 5e7 Ω | 2e-13 | `ismooth_abs` | 0.01 | yes |

At 1 nA the corner smoothing is 10 000× the setpoint. The *flat* region still
delivers correctly — the two envelope errors cancel to −5.5e-12 — so the failure
is invisible unless you look at the knee, which is the entire point of the block.

**`rcomp` must rise as the current range falls.** That is what the last row
shows, and it is the whole justification for a range abstraction.

## What this design is

A new SPICE-facing wrapper, `smu_isource`, that owns a **table of precomputed
parameter values, one row per range**, and instantiates exactly one unmodified
`generic_vlim_isource` with named overrides from the selected row.

`generic_vlim_isource` changes by **zero lines**. Its parameters keep their
names, meanings, and `from` ranges.

### Why a table and not derivation laws

An earlier draft replaced `rout`/`rcomp`/`imax` with `irange`/`vreg`/`vdroop`
and derived the three by formula. Three reviewers rejected it. The table form
answers every one of those objections because **there is no formula to defend** —
each row is a set of numbers justifiable individually against a datasheet or a
measurement:

- **The reparametrization was a bijection.** `irange = imax/1.05`,
  `vreg = rcomp*irange`, `vdroop = rout*irange`, `ismooth_rel = ismooth/irange`
  invert exactly, so the claim "every reachable combination is physical" was
  structurally unavailable — a change of coordinates cannot shrink a reachable
  set. Counterexample that passed every proposed check: `irange=1e-3, vreg=1e3,
  vdroop=1e-6` gives `rcomp` = 1 MΩ against `rout` = 1 mΩ, a compliance
  regulator 1e9× softer than the Norton shunt. A table stores `rout` and `rcomp`
  as independent numbers and never manufactures such a pair.
- **`vdroop` was not a measurable quantity of anything** — a 100 %-droop
  extrapolation spanning 1e-4 to 1e13 V across the ladder, which cannot carry a
  meaningful `from` range. `rout` comes off a datasheet or a DC sweep. The table
  stores `rout`.
- **`ismooth_rel` would have kept its name while changing meaning** (fraction of
  `|iset|` → fraction of full scale), a silent up-to-10-decade change in
  smoothing. The table sets `ismooth_rel = 0` and carries `ismooth_abs` per row,
  so no existing identifier changes meaning.
- **The new parameters were divisors with no point-of-use guard.** Forcing
  `vreg = 0` gave NaN in the residual; `vreg < 0` gave a measured slope of
  −9.999e-3 S, i.e. negative incremental conductance and multiple DC solutions.
  The table introduces no new divisors.
- **`rcomp ∝ 1/irange` is not physics.** `rcomp` is a closed-loop output
  impedance, `≈ r_o/(1+T)` with T ~1e5, so 0.1–1 mΩ and range-*independent*: the
  sense resistor sits inside the voltage loop, so range switching divides out. A
  real SMU on its 1 nA range still holds 20 V into a dead short. Presenting the
  coupling as a physical law was wrong. In the table it is what it actually is —
  **a modelling device the solver requires**, stated as such.

### Pattern

**Factory** in CLAUDE.md's sense: a row index selects a coherent parameter set.
The wrapper is where an instrument-level concept belongs; the repo already made
this call once and wrote it down — `docs/models/generic_switch.md` rejected a
`tier` parameter because it "never fed an equation" and belongs in the caller's
parameter names. `irange` is `tier` with arithmetic attached.

## The table

Generating constants, applied uniformly to every row:

| Constant | Value | Meaning |
|---|---|---|
| `vreg` | 50 mV | compliance regulation error at full scale; `rcomp = vreg/FS` |
| `ismooth/FS` | 2e-4 | smoothing as a fraction of full scale; `ismooth_abs = 2e-4*FS` |
| `vdroop` | 1e5 V | `rout = vdroop/FS`, capped below |
| `rout_max` | 1e11 Ω | ceiling: FR4 surface resistance caps an unguarded build here |
| overrange | 1.05 | `imax = 1.05*FS` — the literal Keithley/Keysight convention |
| `cout` | 200 pF | ~100 pF/m of triax or coax; range-independent |

Resulting rows:

| # | FS (A) | `imax` | `rcomp` (Ω) | `rout` (Ω) | `ismooth_abs` (A) | knee (V) | ×VABSTOL | err@FS |
|---|---|---|---|---|---|---|---|---|
| 0 | 1e-9 | 1.05e-9 | 5e7 | 1e11 | 2e-13 | 1e-5 | 10 | 0.010 % |
| 1 | 1e-8 | 1.05e-8 | 5e6 | 1e11 | 2e-12 | 1e-5 | 10 | 0.010 % |
| 2 | 1e-7 | 1.05e-7 | 5e5 | 1e11 | 2e-11 | 1e-5 | 10 | 0.010 % |
| 3 | 1e-6 | 1.05e-6 | 5e4 | 1e11 | 2e-10 | 1e-5 | 10 | 0.010 % |
| 4 | 1e-5 | 1.05e-5 | 5e3 | 1e10 | 2e-9 | 1e-5 | 10 | 0.010 % |
| 5 | 1e-4 | 1.05e-4 | 5e2 | 1e9 | 2e-8 | 1e-5 | 10 | 0.010 % |
| 6 | 1e-3 | 1.05e-3 | 5e1 | 1e8 | 2e-7 | 1e-5 | 10 | 0.010 % |
| 7 | 1e-2 | 1.05e-2 | 5e0 | 1e7 | 2e-6 | 1e-5 | 10 | 0.010 % |
| 8 | 1e-1 | 1.05e-1 | 5e-1 | 1e6 | 2e-5 | 1e-5 | 10 | 0.010 % |
| 9 | 1e0 | 1.05e0 | 5e-2 | 1e5 | 2e-4 | 1e-5 | 10 | 0.010 % |
| 10 | 1e1 | 1.05e1 | 5e-3 | 1e4 | 2e-3 | 1e-5 | 10 | 0.010 % |

Eleven rows, 1 nA to 10 A, covering the required 1 nA–9 A span (9 A sits at 90 %
of row 10).

### Why 1:10 between ranges

Three independent arguments converge:

1. **Corner error.** With smoothing scaled to full scale, the worst case is the
   bottom of a range where `iset = FS/R`, giving a fractional corner error of
   `(ismooth/FS)·R/2` — **linear in R**. At `ismooth/FS` = 2e-4: R=10 → 0.10 %,
   R=100 → 1.0 %, R=1000 → 10 %.
2. **Resolution.** Keeping relative resolution at the bottom of a range under
   0.1 % needs `R ≤ 1e-3·2^N`: 1:10 needs 14 bit, 1:100 needs 17, 1:1000 needs
   20. Real SMU DACs are 18–20 bit, so 1:100 is barely feasible with no margin.
3. **Precedent.** Keithley 2400/2600 and Keysight B2900 are all decade ladders.

### Why `vreg` = 50 mV and not the datasheet's ~6 mV

`knee_V = (ismooth/FS) · vreg`, and `knee_V` must exceed `` `VOLTAGE_ABSTOL``.
Both are absolute voltages, so this trade is **identical on every row** — it is
chosen once, and a table gives the same answer a formula would:

| `vreg` | `ismooth`/FS | err@FS |
|---|---|---|
| 6 mV (Keysight B2902B ±(0.015 %+2.4 mV) → 5.4 mV; Keithley 2400 → 9.0 mV) | 1.67e-3 | 0.083 % |
| 50 mV (**chosen**) | 2e-4 | 0.010 % |
| 100 mV | 1e-4 | 0.005 % |

A real SMU's *source* accuracy is 0.02–0.05 % of setting on mid ranges. At
`vreg` = 6 mV the model's corner artifact (0.083 %) would exceed the accuracy of
the instrument being modelled. 50 mV puts it at 0.010 %, an order of magnitude
underneath. Since `rcomp` is a modelling device, inflating it ~9× to protect the
**primary** spec (delivered current near the knee) at the expense of a
**secondary** one (compliance regulation, visible only once the block has given
up on current regulation) is the right trade. Recorded as deliberately
pessimistic, with the 6 mV figure noted beside it.

`ismooth_rel = 1e-5` — "real 5.5-digit resolution", from Keithley 6221's 100 fA
on 2 nA and 5 µA on 100 mA, both 5e-5 of FS — is a trap: it would force
`vreg > 1 V`. `ismooth` is a **numerical** knob, not the instrument's
resolution, as the model header already states. Conflating them is an error.

## Validation performed

Against the shipped envelope algebra, with the table above:

- **Both requirement endpoints.** 1 nA on row 0 delivers 9.99995122e-10 A
  (−4.88e-6 relative); 9 A on row 10 delivers 8.99999938 A (−6.84e-8).
- **Knee resolvable on every row.** Derivative swept across the corner on row 6:
  `dIsrc/dV` moves from 0.25 % to 99.75 % of `−gcomp` over ±1e-4 V, passing
  through 50 % at the corner, with the bulk of the transition inside ±1e-5 V —
  i.e. ±10× `` `VOLTAGE_ABSTOL``, samplable.
- **Monotonicity.** 200 001 points over ±40 V on rows 0, 6 and 10: worst
  increment in `I(p,n)` is **+0.000e+00** on all three. No negative-conductance
  segment, so the unique-DC-solution property holds.
- **Overrange factor.** `1.05` costs the 9 A case **1.71 ppm** and full scale
  4.88 ppm. Raising it is the wrong lever for low-range error (reaching 5 ppm at
  row 0 would need ≈6×); keep 1.05.

## Structure

```
smu_isource                          NEW, SPICE-facing wrapper
  parameter real RANGE_FS[0:10]      = '{ ... };   LRM-2023 3.4.4 parameter arrays
  parameter real RANGE_RCOMP[0:10]   = '{ ... };
  parameter real RANGE_ROUT[0:10]    = '{ ... };
  parameter real RANGE_IMAX[0:10]    = '{ ... };
  parameter real RANGE_ISMOOTH[0:10] = '{ ... };
  parameter integer range_idx = 6 from [0:10];     // 1 mA range

  generic_vlim_isource u_core ( .p(p), .n(n),
                                .vlim_hi(vlim_hi), .vlim_lo(vlim_lo), .en(en) );
```

Parameter arrays are standard — LRM-2023 §3.4.4, *"Parameter arrays of basic
integer and real data types can be specified"*, e.g.
`parameter real poles[0:3] = '{ 1.0, 3.198, 4.554, 2.00 };`.

Row values reach the core by overriding its `param_*` elaboration defaults.
Because the core uses the forceable form, **mid-run range switching is free**:
force the core's live reals from the wrapper, and the existing `transition()`
layer smooths the change. That needs its own edge — a range change is
relay-timed, µs–ms, not the core's 1 ns `tsmooth`.

As a SPICE-facing model the wrapper takes the `_PARAM.vams` + `from (...)` form
per `pitfalls/parameters.md`, so the whole table gets **elaboration-time
bounding** and real `localparam` derived constants — both of which the core's
forceable form gives up by construction.

### Checks the wrapper owns

- `|iset| <= 1.05*RANGE_FS[range_idx]` — error. Overrange exists precisely so a
  setpoint may exceed nominal full scale, so the bound is `imax`, not FS.
- `|iset| >= RANGE_FS[range_idx]/10`, exempting `iset == 0` — warning. Below a
  decade of full scale a real instrument would downrange; here the corner error
  reaches 0.10 % at FS/10 and 1.0 % at FS/100.
- `|iset| >= ` `` `CURRENT_ABSTOL``/reltol — error. This evaluates to **1 nA**,
  exactly the requirement floor, so there is zero margin. It cannot be relaxed
  by tightening `abstol`: `abstol` is a *nature* attribute (LRM-2023 §3.6) and
  a node takes the smallest `abstol` of all natures it is associated with, so a
  tight-abstol low-range port propagates to every node it touches. And 1e-15 A
  is unmeetable regardless — ulp(10 A) is 1.776e-15 A.

## Open decisions

1. **The ungated Norton shunt.** In the core,
   `I(p,n) <+ -isrc + vpn*gout_s + ddt(cout_s*vpn)` — `ken` gates `isrc` but not
   `gout_s`, so a disabled instance still shunts `rout`. With a uniform
   `rout` = 1e6 that is a 2× interaction; under this table a disabled row-10
   instance (`rout` = 1e4) across a live row-0 instance (`rout` = 1e11) collapses
   it by **3e7×**. The core header claims "a disabled instance sharing a node
   with a live one must not fight it", which is not what the code does.
   Options: (a) gate `gout_s` too, making a disabled instance a true open circuit
   — physically right, but it removes the DC path `rout` exists to provide, so
   the caller must supply one; (b) add an off-state leakage `rout_off` (default
   ≫ `rout`) and blend on `ken` — more faithful, since a real disabled output is
   *higher* impedance than its enabled `rout`, but it adds a core parameter.
   Note `stimuli/generic_vlim_isource.md` sequence 5 currently instructs the
   reader to confirm the `rout ∥ cout` residual, so either option is a
   documented behaviour change.
2. **`ISMOOTH_MIN`.** Currently 10·`` `CURRENT_ABSTOL``. Resolvability lives in
   the voltage domain and `VKNEE_MIN*gcomp` already guarantees it, so
   `ISMOOTH_MIN` = `` `CURRENT_ABSTOL`` would be the better criterion. Under the
   shipped core it changes nothing (the `VKNEE_MIN` term dominates at every low
   setting); it matters only under this table, where `rcomp` is large, and there
   it is what keeps the bottom row at 0.010 % instead of 0.544 %.
3. **Whether the ladder should be split by front-end class.** No single SMU
   output stage spans 1 nA to 10 A: a Keysight B1500A covers it by swapping
   plug-in modules (HRSMU vs HPSMU) with physically incompatible connectors —
   triax with a driven guard at the bottom, binding posts at the top, feedback
   transimpedance vs a mΩ shunt, small-signal vs heatsinked power devices. The
   table silently interpolates across that boundary. A `front_end` selector
   (`ELECTROMETER` / `GENERAL` / `POWER`) carrying its own `rout_max`,
   `ismooth_abs` floor and `cout` would be honest about it, at the cost of a
   second index.
4. **A power envelope.** Real stages limit on `P`, not `I`: a Keithley 2450 is a
   ~21 W hyperbola (1 A to 21 V, 105 mA at 200 V). The core clamps `|isrc|` at a
   constant `imax`. Adding `imax_abs = min(istage, pmax/max(|vpn|, vfloor))`
   would be the faithful form, and since the clamp becomes V-dependent its effect
   on monotonicity must be re-derived on both polarities before shipping.

## Rejected alternatives

- **Deriving `rout`/`rcomp`/`imax` from `irange` by formula.** The bijection
  argument above: it constrains nothing, and it required defending physical laws
  that do not hold. Anyone re-proposing it should read that section first.
- **The `rout/rcomp = vdroop/vreg` "invariant".** A tautology — both were
  written as `1/irange`, so constancy was forced by construction. The real ratio
  spans 4e6 at 10 A to 1e17 at a guarded 1 nA, varying *monotonically* with
  range, i.e. the opposite of constant.
- **`knee = ismooth_rel·vreg` as a design invariant.** It holds only while
  `rcomp ≡ vreg/irange`, and it failed on the 1 nA row anyway because
  `ISMOOTH_MIN` bound instead — 1 mV, not the claimed 100 µV. Leaning on it to
  replace the `@(initial_step)` net-referencing checks with a t=0 parameter
  relation would trade a live check for one that holds by accident.
- **Making the knee width a direct parameter** with `ismooth` derived from it.
  Reintroduces exactly what the core header rejects: a knee fixed in volts leaks
  a fixed *absolute* current into the constant-current region, tolerable at 1 A
  and fatal at 1 nA.
- **Quantising `irange` inside the core.** Would make a forceable variable a step
  function of another, needing smoothing for no benefit. Range selection is an
  index in the wrapper.
- **Raising the overrange factor to fix bottom-row error.** Needs ≈6× to reach
  5 ppm; the actual cause is the `ISMOOTH_MIN` criterion (open decision 2).
- **`paramset`** (LRM-2023 §6.4) as the range ladder. The LRM-native spelling,
  but there is no Symphony evidence for it anywhere in
  `.claude/skills/verilog-ams/` — no `symphony_deviations.md` row, no reproduced
  acceptance — and it is elaboration-time only, so it cannot do mid-run
  autorange. Additive later if wanted.
