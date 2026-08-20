# Stimulus Plan — `generic_comparator`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `vp`, `vn` | electrical (conservative) | both sources, and their impedance. The model presents a load (`rin`, `cin`); it drives nothing |
| `gnd` | electrical (conservative) | the reference itself — tie it to the driver's return, and deliberately offset it in sequence 8 |
| `out`, `outb` | digital nets | nothing to drive; observe. In an analog consumer, the D2A boundary and its `transition()` belong to that consumer |

**Read this first:** two of these sequences exist to catch a known-wrong result
rather than to characterise a right one — sequence 2 (DC) and sequence 6
(runt pulse). Both are documented limitations, not bugs, and both are invisible
unless driven deliberately.

## Core sequences

1. **DC sweep of `vp` with `vn` fixed, `tpd_ns = 0`** — sweep `vp` slowly
   across `vn ± 2·vhys` at a fixed source impedance, up then down. Exposes: the
   **whole transfer characteristic** — both switching thresholds, therefore
   the measured hysteresis width, therefore the measured offset. Read them as:
   `vhys_meas = vth_rising − vth_falling` and
   `voffset_meas = −(vth_rising + vth_falling)/2` (with `vn` at 0).
   `tpd_ns` **must** be 0 here, per sequence 2. This is the single sequence that
   proves the `above()`-not-`cross()` decision: with `cross()` the output would
   never move at all in this analysis.

2. **The same sweep with `tpd_ns > 0`** — deliberately re-run sequence 1 at the
   default delay. Exposes: the documented DC limitation — digital time does not
   advance in a dc sweep, so the `#(tpd_ns)` update never lands and `out` holds
   `outinit` from the first point on, while the internal decision is correct.
   Drive this on purpose once, so the failure is recognised as the known one
   rather than rediscovered as a model bug six months from now.

3. **Slow triangle across the threshold (transient)** — a triangle or slow ramp
   on `vp`, `vn` fixed, peak-to-peak several times `vhys`, period long compared
   to `tpd_ns`. Exposes: hysteresis in the time domain (the output toggles at
   two different input levels, and exactly once per direction), and that no
   chatter appears at either crossing. This is the sequence that *fails loudly*
   if `vtol` is too coarse relative to `vhys/2`.

4. **Fast step through the threshold** — a step (or a fast ramp, edge much
   shorter than `tpd_ns`) from well below `vn − vhys/2` to well above
   `vn + vhys/2`. Exposes: the propagation delay in isolation — measure
   `out`'s edge against the input crossing and confirm it is `tpd_ns`
   nanoseconds, not `tpd_ns` seconds. That unit is the repo's most-repeated
   past bug (`patterns/converter.md`'s `tap`), and this measurement is what
   catches it.

5. **Input noise inside the dead band** — hold `vp − vn` at the midpoint and
   superimpose a small dither (amplitude below `vhys/2`, then above it).
   Exposes: the hysteresis actually suppressing chatter below the window, and
   the output tracking once the dither exceeds it. Run the same sequence at
   `vhys = 0` to see the ideal-comparator corner chatter, and confirm the t=0
   `$warning` fired.

6. **Runt pulse — narrower than `tpd_ns`** — a pulse across the threshold whose
   width is a fraction of `tpd_ns`, then one comfortably wider. Exposes: the
   documented **transport** (not inertial) delay — the narrow pulse still
   appears at `out` at full width, where a real comparator would swallow it.
   If a future revision adds inertial rejection, this is the sequence that
   changes.

7. **Common-mode sweep** — hold `vp − vn` at a fixed small differential
   (say `vhys`) and sweep the common mode over the intended supply range.
   Exposes: the model's **lack** of a common-mode input range — the decision is
   invariant, which is correct for this model and wrong for real silicon. Worth
   driving once so the limitation is measured rather than assumed.

8. **Offset ground** — lift `gnd` to a non-zero potential (a resistive return
   path carrying another block's current is the realistic version). Exposes:
   that every probe and contribution is referred to the `gnd` **port**, not to
   implicit ground — the decision must depend only on `V(vp,gnd) − V(vn,gnd)`
   and shift with the reference. A model that had used `V(vp)` would ignore
   this entirely, and this is the only sequence that shows it.

9. **Input loading** — drive `vp` from a deliberately high source impedance
   (comparable to `rin`, e.g. 1 GΩ against the 1 TΩ default) and, separately,
   from a fast edge into the default `cin`. Exposes: the divider `rin` forms
   with the source (a DC error that shifts the apparent threshold), and the RC
   the input presents to a fast driver. Then **release** `vp` (open circuit)
   mid-run: exposes that `rin` gives the node a DC path, so the input settles
   at `gnd` instead of stranding the matrix.

10. **Bad-parameter overrides**, one at a time: `vhys` negative; `rin` = 0;
    `cin` negative; `tpd_ns` negative; `vtol ≥ vhys/2`; `vhys` = 0. Exposes:
    each `$error`/`$warning` firing exactly once at t=0 naming the offending
    value and the instance path, with the run continuing. `rin = 0` is the one
    worth watching in the waveform, not just the log: the elaboration-time
    clamp means the run continues on a 1 pS conductance instead of putting an
    `Inf` in the Jacobian.

11. **AC run** — an AC analysis at any bias, however uninteresting the result.
    Exposes: nothing about comparator behavior; it is there because
    `always @(above(...))` has no elaborated precedent in this repo, and
    `symphony_deviations.md` row 3 is the standing reminder that a construct can
    survive compilation, DC and transient and then die in AC. The only AC-visible
    content here is the `rin`/`cin` input admittance.

## Corners / parameter settings to exercise

| Parameter | Corner values | Why |
|---|---|---|
| `vhys` | 0, default (1 mV), and large (≫ expected input excursion) | 0 is the ideal-comparator asymptote (Strategy pattern) and the chatter case; a window wider than the input swing must leave the output **stuck** — a comparator that never fires is the correct, and surprising, answer |
| `voffset` | 0, ±several `vhys` | offset shifts both thresholds together; sequence 1 separates it from `vhys` (mean vs. difference). A `voffset` larger than the input swing also sticks the output |
| `tpd_ns` | 0 (required for DC), default, and comparable to the input period | 0 makes the model combinational; large exposes sequence 6 and any consumer that assumed a fast decision |
| `vtol` | ≪ `vhys/2`, and ≥ `vhys/2` | the second is a guard trip, and sequence 3 is where an almost-too-coarse value shows up as a missed or late crossing |
| `ttol` | default, 0 (simulator's choice) | 0 is legal and delegates to the tool; confirms the model does not depend on a hand-picked value |
| `rin`, `cin` | default (≈ideal), and deliberately loading (1 GΩ / 1 pF) | sequence 9; also the pair that decides whether this model perturbs the circuit it is measuring |
| `outinit` | 0 and 1 | the power-up value before the first `above()` resolves. Under sequence 2 it is the value that persists, which is why it is a parameter and not a hardcoded 0 |

## Composition sequences (what this block is for)

12. **Into `generic_latch`** — `out` to `s`, an externally generated reset to
    `r`. Exposes: the digital-net output contract end to end, with no connect
    module in between, and that a decision can be captured and held.
13. **Into `generic_switch`** — `out` straight onto `ctrl`. Exposes: the
    electrical↔digital round trip — an analog threshold decides, and an analog
    conductance follows, with `transition()` owned entirely by the *consumer*.
    This is the sequence that validates the digital-output design choice; if it
    is awkward here, the choice was wrong.

## Translation notes (plain-English, next to the relevant sequence)

- **`vhys` (sequences 1, 3, 5):** "how far the input has to come back before the
  comparator will change its mind." It buys noise immunity and costs threshold
  accuracy — the transfer curve is now two curves, one per direction, and the
  block remembers which one it is on.
- **`voffset` (sequence 1):** "the input difference at which the comparator
  actually trips, rather than zero." In silicon it is device mismatch; here it
  is one number you sweep to ask how much mismatch the surrounding circuit can
  tolerate.
- **`tpd_ns` (sequences 4, 6):** "how long after the input crosses before the
  world hears about it." In a control loop this is dead time, and dead time is
  phase margin spent.
- **`rin`/`cin` (sequence 9):** "how much the act of comparing disturbs the
  thing being compared." A comparator with too little input impedance measures
  its own loading.
- **The DC/`tpd_ns` interaction (sequence 2):** "in a DC sweep the clock never
  ticks, so a delayed digital output never arrives." The decision is right and
  the published output is stale — set `tpd_ns = 0` to characterise, restore it
  to simulate.
