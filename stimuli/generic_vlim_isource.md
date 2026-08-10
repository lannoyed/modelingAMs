# Stimulus Plan — `generic_vlim_isource`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `p`, `n` | electrical (conservative) | the load itself — resistive, capacitive, or a forcing voltage source. The model has no internal load and no ground reference of its own; `n` needs a DC path to ground in the enclosing circuit |
| `vlim_hi`, `vlim_lo` | electrical (read, never loaded) | **the rails themselves.** These are nets, not parameters, so the plan must now drive them — two DC sources for a fixed window, or ramps/sweeps to exercise a moving one. A floating rail net is a singular node; the model cannot absorb that and will not pretend to |
| `en` | digital `wire` | edge generation — the model only smooths the edge it is handed |

The entire point of this block is the **boundary between two regimes**, so every
sequence below is designed to sit on, cross, or dwell at that boundary. A
sequence that never approaches the compliance limit tests nothing this model
does that a plain `I(p,n) <+ -iset` would not.

## Core sequences

1. **Load-resistance sweep (the defining measurement).** `en` held at `1`,
   `p`/`n` loaded with a resistor `RL` swept logarithmically from far below to
   far above `vlim_hi/iset` — say four decades centered on it. Exposes the whole
   V–I characteristic in one sweep: a flat `I = iset` plateau while
   `RL·iset < vlim_hi`, a knee, then a `V(p,n) = vlim_hi` plateau where current
   falls as `vlim_hi/RL`. This is the sequence to plot as I-vs-V, not
   I-vs-`RL` — the two operating lines and the smoothed corner between them
   should be directly visible. **Check the plateau is flat to within
   `V/rout`,** not sagging: a sagging plateau means `ismooth` is too large for
   the chosen `iset` (see corner table).

2. **DC voltage sweep across the terminals, both rails.** Force `V(p,n)` with an
   ideal voltage source swept from well below `vlim_lo` to well above
   `vlim_hi`. Exposes: (a) the lower-rail regulator line, which sequence 1 never
   reaches; (b) the sign convention — the block must *sink* current above
   `vlim_hi` and *source* current below `vlim_lo`; (c) **monotonicity**, the
   property the whole formulation is built on. Differentiate the swept current
   numerically: `dI/dV` must be ≥ 0 at every point. Any negative segment is a
   modeling bug, not a convergence tuning issue.

3. **Compliance-error measurement.** Hold a load that puts the block firmly in
   compliance — `RL` an order of magnitude **above** the knee resistance
   `vlim_hi/iset` (3 kΩ at the defaults, so use ~30 kΩ). *Above*, not below:
   below the knee is the constant-current region, where there is no compliance
   error to measure. Then measure the residual `V(vlim_hi) − V(p,n)`.
   Expected: **`rcomp·isrc`, where `isrc` is the current actually delivered** —
   not `iset·rcomp`. In compliance the block by definition delivers *less* than
   `iset`, so `iset·rcomp` is an upper bound reached only exactly at the knee.
   At the defaults with `RL` = 30 kΩ that is ~103 µA × 1 Ω ≈ 103 µV; open-circuit
   it falls to `vlim_hi·rcomp/rout` = 3.0 µV. Confirm the *formula*, sweeping
   `RL`, rather than a single number — a plan that checks one number against
   `iset·rcomp` will "pass" only where the model is wrong.

4. **Load step through the knee, in both directions.** With `en` at `1`, step
   `RL` (or a load current) so the block crosses from constant-current into
   compliance and, after settling, back out. Exposes: the transition is
   continuous in current and voltage; there is no kink, no timestep collapse at
   the crossing, and the settling is governed by `rcomp·cout` on the way in and
   `rout·cout` on the way out — two very different time constants, which is the
   physically correct asymmetry and worth confirming explicitly.

5. **Enable on/off into a live load.** Step `en` 0→1 then 1→0 with a
   representative load attached. Exposes: `trise`/`tfall` shape the current
   ramp (not a step); with `en = 0` the block collapses to `rout_off ∥ cout`
   across the terminals — **`rout_off`, not `rout`, since 2026-08-05** — rather
   than to an open circuit. At the 1 TΩ default that residual shunt is 1e6×
   weaker than the enabled `rout`; confirm it is what the surrounding circuit
   expects. Also confirm turn-on is governed by `trise` and turn-off by `tfall`,
   not swapped.

   **Test this off-rail, not just mid-window.** Until 2026-08-05 the enable
   gated only `iset`, leaving the rail regulators live, so a *disabled* instance
   was still a stiff bidirectional clamp — hundreds of amps a rail-width past the
   window, while looking perfectly high-Z anywhere inside it. Drive `V(p,n)` to
   `V(vlim_hi) + 2 V` with `en = 0` and confirm the current is now `V(p,n)/rout`
   and nothing more. The mid-window measurement cannot see this failure.

6. **`en` = x/z.** Drive `en` to `x` mid-sequence, or leave it undriven behind
   the automatic D2A boundary. Exposes: the `en === 1` case-equality falls
   through to *off*. An output stage that energizes because the digital side
   has not resolved yet is the dangerous failure mode; this confirms the safe
   one.

7. **Negative `iset` (sinking source).** Repeat sequences 1 and 2 with
   `iset < 0`. Exposes: the block sinks a constant current and now runs into
   the **lower** rail, `vlim_lo`, under load. The upper/lower envelope logic and
   the `|iset|`-scaled smoothing must both work unchanged — this is the
   cheapest way to catch a sign error in the `smoothmax` branch, which
   sequence 1 alone never exercises.

8. **Floating / open-circuit output.** Leave `p` unloaded (only `rout` and
   `cout` to `n`). Exposes: the classic Verilog-A current-source failure — an
   unloaded ideal source has no DC solution. Here `rout` provides one and the
   terminal should sit at `iset·rout`, clamped by `vlim_hi`. Confirm the run
   converges at `t = 0` rather than reporting a singular matrix; if it does
   not, the problem is the enclosing circuit's missing ground reference on `n`,
   not this model.

9. **Current-limit saturation (`imax`).** Force `V(p,n)` far past a rail — 100 V
   against a ±3 V window — and confirm the delivered current saturates at `imax`
   instead of growing as `(vlim − V)/rcomp` without bound. Sweep out to 1 kV: the
   current must stay flat at `imax`. Exposes the third envelope. Rationale worth
   keeping in view: an unbounded rail line puts kiloamp residuals in the same
   matrix as picoamp ones, so this shows up as an apparent *solver* failure
   rather than as the netlist error it usually is.

10. **Crossed rails.** Drive `V(vlim_hi)` *below* `V(vlim_lo)` — statically, and
    then as two ramps that cross mid-run. Exposes the rail pre-ordering: the model
    must degrade to a narrow window at the crossing point and keep converging,
    not invert its characteristic. This is the sequence that justifies the
    pre-ordering existing at all, and it has no analogue in the
    parameter-windowed version of this model.

11. **Bad-value overrides, in two classes now.**
    - *Live values*, forced out of range mid-run: `rout`, `rcomp`, `trise`,
      `tfall`, `tsmooth` ≤ 0, `cout` < 0, `imax` ≤ `|iset|`. Exposes
      `check_params()` firing from `always @(*)` at the moment of the force, not
      only at `t = 0`, and the point-of-use bounds keeping `1/rout` finite so the
      run continues with a diagnostic rather than an `Inf` in the Jacobian.
      Note `$error` *reports and continues*; it does not halt. Do not write a
      sequence that expects the run to stop.
    - *Rail relations*, which no digital guard can see: a knee wider than 10 % of
      the window (`iset` = 1 A, `rcomp` = 1 kΩ, default `ismooth_rel` reaches it),
      and `|iset|·rcomp` over 10 % of the window. Exposes the `@(initial_step)`
      checks inside the analog block. Also confirm the `$warning` when `ismooth`
      exceeds 10 % of `|iset|`, which is what a too-stiff `rcomp` produces.

## Corners / parameter settings to exercise

| Parameter | Corner values | Why |
|---|---|---|
| `iset` | 1 pA, 1 nA, 1 µA, 1 mA, 1 A — and 0 | the model's central claim is decade-independence via `\|iset\|`-scaled smoothing. Run sequence 1 at each. `iset = 0` checks the `ismooth_abs` floor keeps the correction term's denominator nonzero. **1 pA is the regression case for the min-anchored smoothing**: the older direct `0.5*(a+b−sqrt(...))` form returned 1 pA 2.3 % high at ±3 V rails and *exactly zero* at ±300 V rails, because it extracted a picoamp answer by subtracting two rail-sized currents. Run it at both rail settings and check the delivered current is the setpoint to within `ismooth`-scale error, not zero |
| `ismooth_rel` | 1e-1 (deliberately sloppy), 1e-3 (default), 1e-6 | shows the corner rounding directly, and shows the cost: too large and the constant-current plateau sags by `≈ismooth/2` before the knee. Note the *small* end is now floored: `ismooth` can never fall below `VKNEE_MIN·gcomp`, because a knee narrower than `` `VOLTAGE_ABSTOL`` is one Newton cannot sample — so `1e-6` and `1e-3` may produce the *same* knee, and that is the floor working, not the sweep failing |
| `rcomp` | 10 mΩ, 1 Ω (default), 10 Ω | trades compliance regulation error (sequence 3) against corner resolvability. The knee's width in volts is `ismooth·rcomp`, so a *stiffer* `rcomp` makes the corner harder for the solver to see, and the `VKNEE_MIN` floor then forces a coarser `ismooth`: at 10 mΩ the floor is 100 % of a 1 mA `iset`, which is why 10 mΩ is a corner now and not the default. Expect the `$warning` from sequence 11 at 10 mΩ |
| `imax` | 2·\|iset\|, 100 mA (default), 10 A | sequence 9. The low end checks the clamp engages just outside the window; `imax ≤ \|iset\|` is a `check_params()` error, not a corner |
| `rout` | 100 kΩ, 1 MΩ (default), 1 GΩ | plateau flatness in sequence 1 and the open-circuit terminal voltage in sequence 8 |
| `cout` | 0, 1 pF (default), 1 nF | 0 checks the `ddt` term degenerates cleanly; large values check the two settling time constants in sequence 4 are what they should be |
| `V(vlim_hi)`, `V(vlim_lo)` | symmetric ±3 V, asymmetric (0 / 3.3 for a rail-referenced bias source), narrow window (100 mV apart), **crossed** (sequence 10), and **moving** — a rail that ramps or droops during the run | now that these are nets, the moving-rail cases are the new coverage and the reason for the change: a supply that sags must drag the compliance limit with it. The narrow window is still the stress case — both envelopes active near the same voltage — and it is also where the `@(initial_step)` knee-vs-window check earns its keep |
| `trise`, `tfall` | 0.1 ns vs. a value comparable to the load time constant | edge speed must not change the steady-state delivered current, only the ramp shape |
| `en` | clean 0/1, and `x` | sequence 6 |

## Translation notes (plain-English, next to the relevant sequence)

- **Compliance limit (sequences 1–2):** "the highest voltage this source can
  push to while still delivering its programmed current." Past it, the source
  gives up on current and holds voltage instead. Every real current source has
  one; a model without it will happily deliver 1 mA into an open circuit at a
  million volts and quietly invalidate whatever it feeds.
- **`rcomp` (sequence 3):** "how good a voltage source it becomes once it hits
  the wall." Small `rcomp` = a stiff rail with a tiny regulation error, but a
  steep conductance for Newton to handle. This is the model's one real
  accuracy-vs-convergence dial.
- **`rout` (sequences 1, 8):** "how much the delivered current droops as the
  output voltage rises." Finite by construction — an infinite `rout` has no DC
  solution when the output is unloaded, which is exactly the convergence
  failure this parameter exists to prevent.
- **`ismooth` (corner table):** "how sharp the corner between the two regimes
  is." It is a numerical knob, not a physical one — but it is *not* free to make
  arbitrarily small, and that is the counter-intuitive part. Its width in volts
  is `ismooth·rcomp`; below `` `VOLTAGE_ABSTOL`` the solver's iterates step clean
  over the corner and see a conductance jump, so the model becomes the hard
  `min()` it was written to avoid. Set it as small as *resolvability* allows, not
  as small as convergence appears to tolerate — the two are different, and the
  second one lies.
- **`imax` (sequence 9):** "the most current the output stage can push or pull,
  no matter what the outside world does." Distinct from `iset`, which is what it
  is *asked* to deliver, and from `rcomp`, which is how stiffly it holds a rail.
  A real SMU has both a voltage compliance and a current limit; a model with only
  the first will absorb kiloamps from a mis-wired node and blame the solver.
- **Monotonicity (sequence 2):** "the block never responds to more voltage by
  supplying more current." That is what guarantees one operating point per
  load. If a future extension (foldback current limiting, for instance) breaks
  it deliberately, sequence 2 is the test that will show the multiple solutions
  arriving.
