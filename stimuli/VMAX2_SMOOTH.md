# Stimulus Plan — `VMAX2_SMOOTH`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

The model's entire behaviour lives in one curve: path conductance versus
`V(INPUT1,INPUT2)`. Almost everything below is a way of looking at that curve
from a different direction, or of checking that a claimed coefficient is really
the number the model produces.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `INPUT1`, `INPUT2` | electrical (conservative) | the two sources **and their source impedance** — sequence 5 exists entirely because of what happens when that impedance is large |
| `VMAX` | electrical (conservative) | the load. No hold-up capacitance is required here (there is no dead time to ride out), which is itself worth confirming against `VMAX2` |
| `VINT` | electrical (conservative) | the bias rail; `iq` is drawn from whatever the stimulus puts here |
| `GND` | electrical (conservative) | the return for `iq` only. Offset it on purpose in sequence 8 |

No digital ports. Nothing to drive with a clock, nothing to observe as a flag.

Baseline unless a sequence says otherwise: `INPUT1` and `INPUT2` from stiff
sources (≤ 10 mΩ, i.e. well below `ron`), a resistive load on `VMAX`, `VINT` at a
fixed bias, `GND` at 0 V, defaults `ron` = 56 mΩ, `roff` = 100 MΩ,
`vknee` = 1 mV, `iq` = 300 µA.

## Core sequences

1. **The characteristic: dc sweep of the differential across the knee.** Hold
   `INPUT2` at 3.3 V, sweep `INPUT1` from 3.3 − 20 mV to 3.3 + 20 mV — i.e.
   ±20·`vknee` — with a step **finer than `` `VOLTAGE_ABSTOL``** (≤ 1 µV) through
   the middle ±5 mV. This one sweep *is* the model. Extract and check against the
   values the header claims:

   | Quantity | Expected | Where |
   |---|---|---|
   | Peak droop below `max(V1,V2)` | 139 µV, at `dv` = −0.639 mV | 0.1392·`vknee` |
   | Peak input-to-input current | 2.0 mA, at `dv` = 0.772 mV | 0.1119·`vknee`/`ron` |
   | Selected-path R at `dv` = 0 | 112 mΩ (both paths half on) | 2·`ron` |
   | Deselected-path R at 3·`vknee` | 22.7 Ω | — |
   | Deselected-path R at 5·`vknee` | 1.23 kΩ | — |
   | Deselected-path R past 15·`vknee` | 100 MΩ | `roff` |

   Then plot the **derivative** across the corner. A step rather than a ramp is
   the Rule-1 failure (`pitfalls/smoothing.md`): it would mean the knee is not
   being resolved and the model has silently become a hard switch. This is the
   single most important plot in the plan — it is the property the model exists
   for, and it is invisible in every other view.

2. **Dropout is differential-independent.** Repeat the sweep of sequence 1 with a
   constant load current on `VMAX` at 0.1 A, 0.5 A, 1 A and 2 A. Exposes the
   invariance of `g1 + g2`: the drop below the higher input must be exactly
   `Iload·ron` — 5.600 mV, 28.000 mV, 56.000 mV, 112.000 mV — **at every point of
   the sweep, the middle of the knee included**. Any dependence on `dv` means the
   complementary-weight algebra is broken. Compare against `VMAX2` driven through
   the same changeover: there, `VMAX` collapses onto the `roff` divider for
   `tdead_ns`. That contrast is the deliverable of this sequence.

3. **Current provenance.** With the inputs well separated (≥ 15·`vknee`) and a
   load on `VMAX`, integrate the current at each input. All of the load current
   must leave the higher input; the lower one must carry only `dv`/`roff`
   (~10 nA at 1 V of separation). This is requirement 1 of the strategy note
   checked directly, and it is the property the one-line signal-flow
   `max()`-of-probes form cannot deliver at all.

4. **The `vknee` axis — the model's design sweep.** Repeat sequence 1 at
   `vknee` ∈ {10 µV (`VKNEE_MIN`), 100 µV, 1 mV (default), 10 mV, 100 mV}.
   Exposes the Strategy-pattern range described in the strategy note: a
   near-ideal hard selector at one end (1.4 µV droop, 20 µA cross-conduction) and
   a deliberately soft load-sharing OR-ing element at the other (14 mV droop,
   200 mA cross-conduction, a ±0.5 V sharing band). Confirm both coefficients
   track *linearly* over five decades — they are exact constants of `tanh`, so
   any curvature in that plot is a modelling error, not a corner.
   Then override `vknee` **below** `VKNEE_MIN` (say 1 µV) and confirm two things:
   the `$error` prints at t = 0 naming the floor, and the characteristic is the
   clamped 10 µV one, not the 1 µV one. A clamp that does not report, or a report
   that does not clamp, is the failure.

5. **The negative-conductance corner (the model's real hazard).** Drive `INPUT2`
   through a deliberately soft source — sweep its series resistance across
   {10 mΩ, 100 mΩ, 0.6 Ω, 1 Ω, 10 Ω} — and hold `dv` near 1.305·`vknee`, where
   `∂I2/∂V2` reaches its minimum of −0.0866/`ron` = −0.646 Ω. Exposes the one
   documented convergence hazard: below ~0.6 Ω of source impedance the node's
   total conductance stays positive and the solve is unremarkable; above it,
   expect Newton to struggle or to find a second solution. Confirm the depth is
   **independent of `vknee`** by repeating at `vknee` = 100 µV and 10 mV — only
   the *width* of the affected window should move. This is the sequence that
   converts a documented gap into a measured boundary a user can design against.

6. **Every analysis, same answer.** Solve the same three input orderings
   (`INPUT1` higher, `INPUT2` higher, equal) as: a dc operating point, a dc
   sweep, a transient settled to steady state, and an ac small-signal analysis
   about each point. All four must agree on the selection and on the path
   impedances. This is the direct contrast with `VMAX2`, where the dead time
   cannot complete in a dc sweep and the selection latches into its dead state:
   run the same four analyses on `VMAX2` beside this model and put the results
   side by side. Add a `.noise` run for completeness — nothing in this model is a
   noise source, but nothing in it should fail to elaborate one either.

7. **No missed transitions — the point of the model.** Three shapes, all of which
   defeat an event-driven selector, each run on both models for comparison:
   - **Sub-`vtol` crossing.** Cross the inputs by a margin smaller than `VMAX2`'s
     `vtol` (1 mV) and hold. `VMAX2` may never see the event; this model must
     track it continuously.
   - **Sub-`vhys` crossing.** Cross and separate to only 200 mV — inside `VMAX2`'s
     300 mV hysteresis, so it deliberately never hands over and `VMAX` follows the
     **lower** input indefinitely. This model must be on the higher input within
     ~5·`vknee` of the crossing.
   - **Fast double crossing.** Cross and re-cross within 1 µs, i.e. well inside
     `VMAX2`'s 5 µs dead window, which collapses the pair into one event. This
     model must show both excursions in `VMAX`, with no residue and no state.
   Sweep the crossing slew rate over ≥ 4 decades (1 V/s to 10 kV/s) on all three:
   the extracted takeover point must stay at `dv` = 0 with no slew-rate
   dependence. Any dependence would mean a timestep is stepping over the knee —
   the transient counterpart of the sequence-1 derivative check.

8. **Offset ground.** Repeat sequence 1 with `GND` at +1 V relative to the global
   reference. Exposes that the selection is *fully differential*: the
   characteristic must be bit-identical, because `V(INPUT1,INPUT2)` never touches
   `GND`. Only `iq`'s return moves. Contrast with `VMAX2`, which computes the same
   quantity as two `GND`-referred probes and is therefore only *algebraically*
   immune, not structurally.

9. **`iq` and the quiescent budget.** Sweep `VINT` over its plausible range with
   both inputs static. `I(VINT)` must be flat at `iq` and completely independent
   of `VINT`, of the inputs, and of the load — the constant-`iq` limitation made
   visible so nobody reads a supply-dependent quiescent current out of it. Also
   run `iq` = 0 to confirm `VINT`/`GND` then contribute nothing.

## Corners to cross with the sequences

| Parameter | Values | What it is meant to expose |
|---|---|---|
| `vknee` | 10 µV, 100 µV, **1 m**, 10 m, 100 m | the design axis: droop, cross-conduction and sharing band, all linear in it (seq. 4) |
| `vknee` | 1 µV (below floor) | the clamp *and* its diagnostic (seq. 4) |
| `ron` | 5.6 m, **56 m**, 560 m | dropout scaling; also moves the negative-conductance depth, which is 0.0866/`ron` (seq. 2, 5) |
| `roff` | 1 M, **100 M**, 1 G | the far-field leakage floor only — it must not affect the knee at all (seq. 1) |
| `iq` | 0, **300 µ**, 1 m | quiescent budget, and the degenerate zero case (seq. 9) |
| Source impedance on `INPUT2` | 10 m … 10 Ω | the negative-conductance hazard boundary (seq. 5) |
| Load on `VMAX` | 0, 0.1 A, 1 A, 2 A | dropout invariance across the changeover (seq. 2) |
| Input separation | 0, 1×, 3×, 5×, 15×, 300× `vknee` | the whole characteristic (seq. 1) |

## What this plan deliberately does not exercise

- **Chatter.** There is no state to chatter between; two rails inside the knee
  share the load smoothly. That is a documented behavioural difference from a real
  hysteretic part, not something to look for here. `stimuli/VMAX2.md` sequence 4
  is where that study belongs.
- **Break-before-make, cross-conduction spikes, dead-time hold-up.** None exist.
  The interesting measurement is their *absence*, which sequences 2 and 6 capture
  as a side-by-side against `VMAX2` rather than as a sequence of their own.
- **Reverse-current blocking.** Not modelled (a resistor, not a back-to-back FET
  pair). Sequence 3 measures the reverse leakage; it does not test a blocking
  behaviour the model does not claim.
- **Start-up and UVLO.** `VINT` is an independent bias rail here. If it is
  bootstrapped from `VMAX` in the real design, that loop is outside this model and
  no stimulus can reveal it.
