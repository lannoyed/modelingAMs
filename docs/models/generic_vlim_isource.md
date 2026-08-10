# Strategy — `generic_vlim_isource`

> **Reconstructed 2026-07-28** from `src/models/analog/generic_vlim_isource.vams`.
> This model is the one case where little was lost: its header docstring was
> already a strategy note living in the wrong file, and most of what follows is
> that reasoning moved to where the contract says it belongs.

## Intent
A compliance-limited current source: deliver `iset` out of `p` while the terminal
voltage stays inside `[V(vlim_lo) : V(vlim_hi)]`, and behave as a voltage source
at the rail with output resistance `rcomp` — saturating at `imax` — once the load
would push it past. The standard SMU / bias-source / stimulator output-stage
behavior.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `p`, `n` | `inout` | `electrical` | **Conservative** | The whole point is what happens when an external load fights the source. That negotiation is KCL at the terminal; a signal-flow output could not express compliance at all. |
| `vlim_hi`, `vlim_lo` | `input` | `electrical` | **Read, never loaded** | A compliance window is set by the output stage's supplies, so it has to be able to droop, ramp, or be swept. As parameters it could not. No branch is contributed to either, so the block presents infinite impedance to whatever drives them — the enclosing circuit owns the rails. |
| `en` | `input` | `wire` | Digital | Enable is a logic decision. |

**Rail-net convergence cost.** Two parameters could be checked once for
`vlim_hi > vlim_lo`; two node voltages cannot — and the ordering can fail
*transiently*, since a Newton iterate may put `V(vlim_lo)` above `V(vlim_hi)`
even when the converged solution is well ordered. An inverted window makes the
lower-rail `smoothmax` fight the upper-rail `smoothmin`, which is a sign-inverted
characteristic and a diverging solve. The rails are therefore **pre-ordered**
with the same smooth max/min before use, making `vhi_e >= vlo_e` an identity at
every iterate rather than a hypothesis about the solution. It also makes the
window width `hypot(dv, VKNEE_MIN) >= VKNEE_MIN > 0`, so nothing downstream
divides by a zero window, and a crossed pair of rails degrades to a narrow window
at their crossing point instead of diverging.

## Analog/digital split
One `analog` block. On the digital side: one `initial` block that seeds the
forceable live values and then calls `check_params()`, plus an `always @(*)` that
calls the same task so a mid-run `force` out of range is reported when it
happens. The relations involving the rail *nets* cannot be seen from a digital
guard, so they live in `@(initial_step)` inside the analog block, where `$error`
is the LRM-sanctioned form (Table 9-4). Everything physical is continuous-time:
there is no sampling, no clock, and no event-domain behavior.

## Composition
No sub-modules — it is a leaf primitive, and `rout`, `rcomp`, `cout` are lumped
elements contributed directly rather than instantiated (a one-line resistor does
not earn a module). Internally the reuse that does exist is two `analog function`
helpers, `smoothmin`/`smoothmax`, which every envelope in the model goes through:
the rail pre-ordering, the two compliance envelopes, and the `±imax` clamp. Six
call sites, one definition — the alternative was six hand-inlined copies of the
same radical, which is how the `d`-variable reuse bug class starts.

## Pattern
Not a named software pattern; the governing idea is **envelope selection**. The
characteristic is the lower envelope of the flat current-source line and the
upper-rail regulator line, then the upper envelope of that with the lower-rail
line. Selecting an envelope rather than clipping a value is what makes the
compliance region a real regulator with finite output impedance instead of a
numerically flat ceiling.

The **translation**: `rcomp` is how stiff the source is once it hits its
compliance limit. Small `rcomp` means the rail holds firm as load increases;
large `rcomp` means the output sags as soon as compliance engages. `imax` is the
output stage's current ceiling — what the regulator can push when the external
circuit fights it hardest — and is what stops a node parked far off-rail from
drawing kiloamps.

**Why `rcomp` defaults to 1 Ω and not 10 mΩ.** The knee's width *in volts* is
`ismooth*rcomp`, and the solver works in volts: below `` `VOLTAGE_ABSTOL`` Newton
stops moving before it can resolve the corner, so every accepted iterate lands on
one straight segment or the other and the model behaves as the hard `min()` it
was written to avoid. Flooring `ismooth >= VKNEE_MIN*gcomp` fixes that, but the
floor implies a fractional corner error of at least
`VKNEE_MIN/(2*rcomp*|iset|)` — **50 % of a 1 mA setpoint at 10 mΩ**, where an
accurate clamp and a convergent one were mutually exclusive. At 1 Ω it is 0.5 %,
and 0.1–10 Ω is what a real compliance regulator looks like. 10 mΩ was never a
physical number.

## Connect-rule assumption
Automatic D2A on `en`, smoothed with `transition()` at the point of use.
`en === 1` falls through to off on x/z — an unresolved digital side must never
silently energize an output stage.

## Rejected alternatives
- **Compute the current, then clip it with an `if`.** The single most common
  cause of "no convergence at time X" in this class of model, and the reason the
  envelope formulation exists.
- **`min()`/`max()` instead of smooth min/max.** Same discontinuity in the
  derivative, just spelled differently.
- **A softplus or log-sum-exp blend.** Smooth, but brings `exp()` overflow. The
  `0.5*(a + b ± sqrt((a-b)² + ε²))` form has a bounded first derivative
  everywhere and a radicand that is strictly positive by construction.
- **The *direct* `0.5*(a + b ± sqrt(...))` spelling of that same form.**
  Algebraically right, numerically wrong here: it extracts a milliamp answer by
  subtracting two quantities the size of the rail-regulator current, so its error
  floor is one ulp of the *large* operand. At ±3 V rails a 1 pA setpoint came out
  2.3 % high; at ±300 V rails — an ordinary HV-SMU spec — it came out as exactly
  zero. Replaced by the algebraically identical **min-anchored** form
  `min(a,b) − ½ε²/(|d| + hypot(d,ε))`, which computes only the small correction
  and returns 1 pA bit-exact. The hard `min()` inside does *not* reintroduce a
  derivative discontinuity: the correction term carries an equal and opposite
  kink in `|d|` at `d = 0`, so the sum is C¹ even though neither term is. `hypot`
  rather than `sqrt(d*d+ε*ε)` removes the last overflow-to-NaN path, since `d*d`
  halves the usable exponent range.
- **Gating only `iset` with the enable.** What the model did until 2026-08-05,
  and it left the rail regulators live: a *disabled* instance was still an
  `rcomp`-stiff bidirectional voltage clamp, sinking hundreds of amps a rail-width
  past its window. A disabled instance sharing a node with a live one silently
  clamped it. The enable now gates the composed envelope, which is high-Z by
  construction and still monotone (the multiplier is non-negative).
- **Gating the envelope but leaving the Norton shunt connected.** The other half
  of the same bug, found the same day and fixed second: `ken` scaled `isrc` while
  `gout` stayed wired, so a disabled instance still presented `rout` across the
  terminals. With a uniform `rout` = 1 MΩ that is a 2× interaction nobody
  notices — but the moment instances on different current ranges share a node
  (which is exactly what `generic_vlim_isource_wrapper` makes possible), a
  disabled instance with `rout` = 1e4 Ω across a live one with `rout` = 1e11 Ω
  collapses it by **3e7×**. The shunt is now blended on `ken` too.
- **Blending that shunt to zero rather than to `rout_off`.** An ideal open is
  what a disabled output "should" be, and it is wrong twice: a real disabled
  output is an open *relay*, i.e. a higher impedance than the enabled `rout`
  rather than an infinite one; and zero conductance strands the node with no DC
  path at all, which is the single job `rout` exists to do. Hence `rout_off`,
  defaulting to 1 TΩ, with a `$warning` if it is set below `rout` — a disabled
  state stiffer than the enabled one is nonsense.
- **Leaving the rail lines unbounded.** An ideal Thevenin rail does not saturate;
  a real output stage does. Beyond the physical wrongness, an unbounded line puts
  kiloamp residuals in the same matrix as picoamp ones, which reads as a solver
  failure rather than the netlist error it usually is. Hence `imax`, applied to
  the composed characteristic so it is inert inside the window.
- **Capping `ismooth` against the window instead of erroring.** A cap would make
  `ismooth` depend on the rail *nets*, injecting V-dependence and a hard switch
  into the smoothing width. The relation is instead checked once in
  `@(initial_step)`: too wide a knee for the window is a configuration error with
  a real diagnostic, not something to silently paper over.
- **Folding the delivered current back toward zero above the limit.** Tempting —
  it looks like protection — but it creates a negative-conductance segment, hence
  multiple DC solutions and a Newton iteration that ping-pongs between them. The
  chosen characteristic is monotone non-increasing, so there is exactly one
  solution for any load. **This is the single most important decision in the
  model.**
- **A voltage-domain knee** (`tanh((V-vlim)/vknee)`, the usual idiom). Leaks a
  current into the constant-current region that has nothing to do with the
  programmed current — tolerable at 1 A, fatal at 1 nA. Smoothing is specified in
  the *current* domain and scaled to `|iset|`, so the model behaves identically
  across ten decades.
- **Range-derived parameters (`irange`/`vreg`/`vdroop`) replacing `rout`,
  `rcomp` and `imax` in this model.** Proposed and rejected 2026-08-05. The
  reparametrisation is a **bijection** — `irange = imax/1.05`,
  `vreg = rcomp·irange`, `vdroop = rout·irange`, `ismooth_rel = ismooth/irange`
  invert exactly — so its central claim, that it made every reachable combination
  physical, was structurally unavailable: a change of coordinates cannot shrink a
  reachable set. `irange=1e-3, vreg=1e3, vdroop=1e-6` yields `rcomp` = 1 MΩ
  against `rout` = 1 mΩ and passes every check the proposal defined. Record this
  before re-proposing it. A range ladder instead lives in
  [`generic_vlim_isource_wrapper`](generic_vlim_isource_wrapper.md) as a table of
  values, where each row is justifiable individually and no formula needs
  defending — and where an instrument-level concept belongs, per the `tier`
  precedent in [`generic_switch`](generic_switch.md).
- **`$discontinuity`.** Deliberately absent, but for a narrower reason than
  before: in the forceable parameter form *every* live value can step, so instead
  each one reaches the contribution through a `transition()` (`param_tsmooth`
  sets the edge) and nothing downstream steps. A forced change inside `ddt()`'s
  charge argument is the sharp case — it differentiates into an impulse, and 1 pF
  → 2 pF at 1 V is ~1 A at a 1 ps step. The rail *nets* are deliberately not
  smoothed: they are genuine continuous-time signals, meant to be swept.
- **Bounding the divisors only where they are seeded.** The t=0 guard cannot see
  a value forced at t=5 µs, and `always @(*)` reports such a value but cannot
  un-schedule the analog evaluation already in flight. `1/rout` and `1/rcomp`
  are therefore bounded at the *point of use*, falling back on the
  elaboration-time default, so a bad force costs an `$error` and a wrong answer
  rather than an `Inf` in the Jacobian and a dead operating point.
