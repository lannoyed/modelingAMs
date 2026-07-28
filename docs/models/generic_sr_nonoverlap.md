# Strategy — `generic_sr_nonoverlap`

> **Reconstructed 2026-07-28** from
> `src/models/converters/generic_sr_nonoverlap.vams`.

## Intent
Turn one reference clock into two non-overlapping phases with a controlled dead
time. `sc_tripler_top` requires `phi1`/`phi2` that never overlap — an overlap
shorts its flying-cap charge paths — and deliberately does not generate them
itself.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `clk` | `input` | `wire` | Digital | Reference clock. |
| `phi1`, `phi2` | `output` | `wire` | Digital | Logic phases; the consumer shapes their edges. |

No electrical ports, no `analog` block — same reasoning as `generic_clkgen`.

## Analog/digital split
Entirely digital: a cross-coupled NOR SR latch built from two delayed continuous
assignments, plus one `initial` block for the parameter guard. The dead time is
the feedback delay itself — a phase asserts only after the other has de-asserted
and propagated.

## Composition
Pairs with `generic_clkgen` above it. Nothing below.

## Pattern
None named. The structural choice is to **realize dead time as a delay in a
feedback path** rather than compute two waveforms and subtract an overlap
window. The latch topology makes non-overlap a structural property: there is no
parameter combination that produces overlapping outputs, because the cross
coupling forbids it. Correct by construction beats correct by arithmetic.

The **translation**: `tnov` is how long both phases are off together. Too small
and the converter shoots through; too large and it wastes conduction time each
cycle.

## Connect-rule assumption
Automatic D2A at whatever analog consumer receives the phases; edge shaping is
the consumer's job (`generic_switch` does it with `transition()`).

## Timing units
`tnov` is in **nanoseconds**, fed straight to `#`. Delays below the 1 ps
precision round toward zero, which is the floor on a usable `tnov`.

## Rejected alternatives
- **Generating the phases analogically.** Same reasoning as `generic_clkgen`: an
  event is cheaper than an integration.
- **Two independently-computed phase waveforms with a subtracted overlap
  window.** Makes non-overlap an arithmetic result that a bad parameter can
  violate. The latch cannot violate it.
- **Separate rise and fall dead times.** One symmetric `tnov` was chosen for
  simplicity; the asymmetric case is a stated limitation rather than a
  parameter nobody would tune.

## Known consequence worth keeping in view
The `#(tnov)` on each continuous assign is an **inertial** delay, so it also
filters any input pulse shorter than `tnov`. Correct for a dead-time element,
but it means `tnov` must stay well below the clock's high/low time — at half a
period it would swallow the clock entirely. The gross case is guarded; the
"comfortably smaller" margin is a stimulus concern
(`stimuli/generic_sr_nonoverlap.md`).
