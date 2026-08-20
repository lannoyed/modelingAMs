# Strategy — `generic_comparator`

> **Two open questions were asked and not answered before this was written**
> (output form; which non-idealities). The assumptions taken are stated in
> "Assumptions taken" below, each with the one-line change that reverses it.

## Intent
The library's analog→digital boundary primitive: a differential pair of
`electrical` inputs, a hysteretic threshold decision, and a **digital** output
net carrying that decision after a propagation delay. Every block that has to
turn a continuous voltage into a one-bit fact — a 1-bit ADC/quantizer, a
zero-crossing detector, a PWM ramp comparator, an over-voltage flag, the front
half of a clocked latch — needs exactly this, and the repo currently open-codes
the decision inside whatever model needs it (`VMAX2`/`VMAX3` each carry their
own auctioneering comparator inline).

This model is deliberately the *level-sensitive* comparator only. Clocking it
is composition: feed `out` into `generic_latch`'s `s`/`r`, or gate it with
`generic_clkgen`, rather than growing a `clk` port here.

## Assumptions taken

| Question | Assumption | How to reverse it |
|---|---|---|
| Output form | Digital net (`out`, `outb`), not a driven `electrical` node | Add `voh`/`vol`/`rout` parameters and a Thevenin contribution `I(out,gnd) <+ (V(out,gnd) - transition(...))*gout`; the decision logic below is unchanged |
| Non-idealities | Hysteresis, input-referred offset, propagation delay, finite input loading | Each is one parameter; setting `vhys`/`voffset`/`tpd_ns`/`cin` to 0 and `rin` high recovers the ideal comparator |
| Linear region | **None** — this is an ideal decision, not a finite-gain amplifier | Not reversible by parameter. See "Rejected alternatives" |

The digital-output choice follows the repo's own boundary rule rather than
taste: the standing convention is that Symphony's automatic D2A resolves an
`electrical`↔`wire` boundary and the **receiving** analog block smooths at its
point of use (`pitfalls/connect_rules.md`, 2026-07-01). Every existing consumer
in this library is already shaped for that — `generic_switch` takes `wire ctrl`,
`generic_latch` takes `wire s, r`. A comparator emitting an `electrical` node
would hand those consumers a rail voltage they would immediately have to
re-threshold, i.e. a second comparator inside the automatic A2D.

## Ports & conservation

| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `vp`, `vn` | `input` | `electrical` | **Conservative** | A comparator input is a real pin: it draws bias current and presents capacitance to whatever drives it. Conservative ports let that loading be modelled (`rin`, `cin`) instead of asserted away, and they give both input nodes a DC path so a driven-then-released input cannot strand the matrix. |
| `gnd` | `input` | `electrical` | **Conservative** | The explicit reference for every probe and every contribution. Never implicit ground — LRM-2023 §1.3 makes a single-net access a branch to "the global reference node", so `V(vp)` would silently ignore this block's own return path and mis-model any offset or Kelvin ground. |
| `out` | `output` | digital `reg` | Digital | The decision is a one-bit fact, and it is *produced* in the discrete domain (see the split below), so publishing it as a digital net costs nothing and needs no connect module inside this model. |
| `outb` | `output` | digital `wire` | Digital | Strict complement, `~out`. Unlike `generic_latch`'s `qn` there is no state where it can diverge, so it is a one-line convenience — but a real one: a differentially-clocked consumer otherwise instantiates an inverter and inherits its skew. |

## Analog/digital split
The split is the whole design, and it is the opposite of the naive one.

- **Digital owns the decision.** Two `above()` monitored analog events wake a
  single `always` block, which samples `V(vp,gnd) - V(vn,gnd)`, applies the
  hysteresis window and writes `state`. Detecting a continuous event in a
  discrete context is LRM-2023 §7.3; the arguments stay in the continuous
  context, the block body is ordinary digital code.
- **Analog owns only the loading.** One `analog` block, two contributions:
  `rin` and `cin` per input. That is what makes the analog block earn its place
  (`patterns/converter.md` flags "no input loading" as the first limitation to
  remove on any boundary model) — without it, `vp`/`vn` are read-only probes
  and the module is a pure digital block wearing electrical ports.
- **No variable is written from both contexts.** `state`, `out` and the sampled
  `vd` are digital-only; the analog block reads none of them. LRM-2023 §7.2.2:
  "shall be an error to assign to a given variable in both contexts."
- Symphony accepts exactly one `analog` block per module
  (`symphony_deviations.md` row 2), so the parameter guard lives in the same
  plain `initial` block as the power-up seed — seed first, validate last, one
  block (`pitfalls/parameters.md`).

### Why `above()` and not `cross()`
`cross()` is the function everyone reaches for, and it is wrong for this block
for the reason `VMAX2` already recorded — LRM-2023 §5.10:

> The cross() function will not generate events for non-transient analyses, such as ac,
> dc, or noise analyses of SPICE (see 4.6.1), but the above() function can.

A comparator whose output is stuck at its power-up seed through the entire
operating point and every DC sweep point is not a comparator. LRM-2023 §5.10,
stated positively:

> The above() function is almost identical to the cross() function, except that it also triggers during initialization or dc analysis.

So the operating point lands on the correct decision.

### Hysteresis falls out of the event pair
Two events, thresholds at ±`vhys`/2 of the offset-corrected difference:

```
above( +(V(vp,gnd) - V(vn,gnd) + voffset) - vhys/2 )   ->  out goes high
above( -(V(vp,gnd) - V(vn,gnd) + voffset) - vhys/2 )   ->  out goes low
```

Inside the window neither expression is rising through zero, so the last
decision simply holds. No state-dependent threshold expression, no second
comparator, no latch — the same construction `VMAX2` uses, and it degenerates
correctly at `vhys = 0` (the two events become `+vd` and `−vd`).

**Triggers, not decisions.** Following `VMAX2`'s single-writer rule, the events
only wake the block; one writer then samples and applies the window. With two
outcomes the two guards happen to be mutually exclusive for any `vhys > 0`, so
a pair of one-line writers would also work here — but the single writer is
*idempotent*, which is the property that survives when the dead band is entered
from an unexpected direction or when `vhys = 0` lets both events land in the
same digital tick.

## Composition
Consumes nothing; it *is* a primitive. Intended consumers, all already in the
library: `generic_latch` (clock/capture the decision), `generic_switch`
(`out` drives `ctrl` directly — same digital-net contract), `generic_clkgen`
(gate it). Intended to replace the inline comparators in `VMAX2`/`VMAX3`
eventually, though not in this change (see Backlog note below).

## Pattern
**Strategy**, on `vhys` — the same shape as `generic_switch`'s Strategy on
`ron`. `vhys = 0` isolates the ideal-comparator asymptote (instantaneous
threshold, no memory); raising it brings in Schmitt behavior and noise
immunity. One equation, no branching, no second code path: the corner is
explored by parameter, not by `if`.

A second, weaker Strategy hook sits on `tpd_ns`: 0 makes the model
combinational (and is what a DC characterisation sweep must use — see the
limitation below), non-zero makes it a delayed transport element.

## Connect-rule assumption
None declared, and none needed **inside** this model: the analog block reads no
digital signal, so there is no D2A edge here to smooth. That is the deliberate
consequence of the digital-output choice — this module owns no `transition()`
at all, and the smoothing obligation sits with whoever consumes `out` in an
analog context, at their point of use (`generic_switch` already does exactly
this for its `ctrl`). At the *consumer's* boundary Symphony's automatic connect
module applies — LRM-2023 §7.8: "Automatic insertion of connect modules is
performed when signals and ports with continuous time domain and discrete time
domain disciplines are connected together."

## Defensive-modelling notes
- `gin = 1/rin` is clamped **at elaboration**, not merely reported at t=0:
  `localparam real gin = 1.0 / ((rin > 0.0) ? rin : 1.0e12);`. An `initial`
  guard runs after elaboration has already evaluated the `localparam`, so on
  `#(.rin(0))` `generic_switch`'s form prints a diagnostic *and* divides by
  zero. The ternary makes the same override cost a diagnostic and a wrong-but-
  finite conductance. This is the one place this model deviates from the
  shipped skeleton, and it is the SKILL-UPDATE candidate.
- `vtol >= vhys/2` is a relation, so `from` cannot express it: it is checked at
  runtime. It matters because an event tolerance wider than the half-window
  makes the threshold unresolvable — the same guard `VMAX2` carries.
- `vhys = 0` is legal (it is the ideal-comparator corner) but emits a
  `$warning`, because with no dead band any input noise within `vtol` of the
  threshold produces chatter.

## Rejected alternatives
- **`cross()` for the threshold events.** Silent at the operating point and in
  DC sweeps; see above. This is the single decision most likely to be
  "corrected" back by a future reader, which is why it is quoted here.
- **A state-dependent threshold expression** (`vth = state ? -vhys/2 :
  +vhys/2`, one event on `vd - vth`). Works, but the event expression then
  changes discontinuously at the moment the event fires, which is a
  self-referential trigger the event pair avoids entirely.
- **An `electrical` rail-to-rail output** driven between `voh`/`vol` through
  `rout`. Rejected as the default for the boundary-rule reason above, and
  because it forces two more decisions on every instantiation (what the rails
  are, how hard it drives) that the digital form does not. Reversible — see
  "Assumptions taken".
- **A finite-gain linear transfer** (`tanh`-style, so the model has a linear
  region and can sit inside a feedback loop). Rejected as a different block:
  that is an op-amp/OTA (`patterns/opamp.md`), and giving this one a linear
  region would make it converge like an amplifier while still being called a
  comparator. A user who needs it should instantiate an OTA and threshold its
  output.
- **A `clk` port for a clocked/latched comparator.** Rejected as composition:
  `generic_latch` already exists and does exactly that job, and folding it in
  here would duplicate its illegal-state and power-up policy.
- **An `en` (enable) port.** Considered — `generic_vlim_isource` carries one —
  and dropped: a disabled comparator has to define what `out` does (hold? force
  low? go high-Z?), which is a policy decision with no obvious default, and it
  can be had for free downstream by gating `out`. Left out rather than guessed.
- **Supply ports (`vdd`/`vss`) with a quiescent draw**, as `VMAX2` has on
  `VINT`. Rejected here because a `generic_*` primitive with no output driver
  has no supply-dependent behavior to model — `iq` would be decoration on a
  block that does not use it. It becomes correct the moment the electrical
  output stage above is added.

## Backlog note
`VMAX2` and `VMAX3` each contain an inline hysteretic comparator that this
model now generalises. Replacing them is *not* done here: their comparators are
fused with an arg-max over N inputs and a break-before-make sequencer, so the
substitution is a rewrite of those models rather than a drop-in. Recorded as
B13 in `docs/BACKLOG.md`.
