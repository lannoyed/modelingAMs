# Stimulus Plan — `generic_vlim_isource`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `p`, `n` | electrical (conservative) | the load itself — resistive, capacitive, or a forcing voltage source. The model has no internal load and no ground reference of its own; `n` needs a DC path to ground in the enclosing circuit |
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
   compliance (e.g. `RL` an order of magnitude below the knee), and measure the
   residual `vlim_hi − V(p,n)`. Expected: `iset·rcomp` — 10 µV at the defaults
   (1 mA × 10 mΩ). This is the number that says whether `rcomp` is set
   realistically for the circuit being modeled; it is the model's *regulation*
   spec, and it is the only thing `rcomp` controls in DC.

4. **Load step through the knee, in both directions.** With `en` at `1`, step
   `RL` (or a load current) so the block crosses from constant-current into
   compliance and, after settling, back out. Exposes: the transition is
   continuous in current and voltage; there is no kink, no timestep collapse at
   the crossing, and the settling is governed by `rcomp·cout` on the way in and
   `rout·cout` on the way out — two very different time constants, which is the
   physically correct asymmetry and worth confirming explicitly.

5. **Enable on/off into a live load.** Step `en` 0→1 then 1→0 with a
   representative load attached. Exposes: `trise`/`tfall` shape the current
   ramp (not a step); with `en = 0` the block collapses to `rout ∥ cout` across
   the terminals rather than to an open circuit — confirm that residual shunt
   is what the surrounding circuit expects. Also confirm turn-on is governed by
   `trise` and turn-off by `tfall`, not swapped.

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

9. **Bad-parameter overrides.** Instantiate with `vlim_hi ≤ vlim_lo`, and
   separately with `rout`, `rcomp`, `trise`, `tfall` = 0 or negative, and
   `cout` < 0. Exposes: the `initial` guard's `$error` fires at `t = 0` with the
   offending value and the instance path, halting the run instead of letting
   an infinite `gout`/`gcomp` propagate into the contributions.

## Corners / parameter settings to exercise

| Parameter | Corner values | Why |
|---|---|---|
| `iset` | 1 nA, 1 µA, 1 mA, 1 A — and 0 | the model's central claim is decade-independence via `|iset|`-scaled smoothing. Run sequence 1 at each: the *fractional* knee sharpness must look identical on a normalized plot. `iset = 0` checks the `ismooth_abs` floor keeps the sqrt differentiable |
| `ismooth_rel` | 1e-1 (deliberately sloppy), 1e-3 (default), 1e-6 | shows the corner rounding directly, and shows the cost: too small and the knee approaches a hard `min` with the convergence behavior to match; too large and the constant-current plateau sags by `≈ismooth/2` before the knee. Sequence 1 makes both visible |
| `rcomp` | 1 mΩ, 10 mΩ (default), 1 Ω | trades compliance regulation error (sequence 3) against solver stiffness. `gcomp = 1/rcomp` is the steepest conductance in the model — this corner is where to look if convergence degrades |
| `rout` | 100 kΩ, 1 MΩ (default), 1 GΩ | plateau flatness in sequence 1 and the open-circuit terminal voltage in sequence 8 |
| `cout` | 0, 1 pF (default), 1 nF | 0 checks the `ddt` term degenerates cleanly; large values check the two settling time constants in sequence 4 are what they should be |
| `vlim_hi`, `vlim_lo` | symmetric (default), asymmetric (e.g. 0 / 3.3 for a rail-referenced bias source), and a narrow window (100 mV apart) | the narrow window is the stress case: both envelopes are active near the same voltage and the smoothing corners nearly overlap |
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
  is." It is a numerical knob, not a physical one — the honest way to set it is
  as small as convergence allows, and to confirm on sequence 1 that the
  constant-current plateau has not sagged.
- **Monotonicity (sequence 2):** "the block never responds to more voltage by
  supplying more current." That is what guarantees one operating point per
  load. If a future extension (foldback current limiting, for instance) breaks
  it deliberately, sequence 2 is the test that will show the multiple solutions
  arriving.
