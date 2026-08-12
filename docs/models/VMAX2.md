# Strategy — `VMAX2`

2:1 maximum-voltage selector ("auctioneering" power-path mux). `VMAX` is fed by
whichever of `INPUT1`/`INPUT2` is higher, and `VMAXSEL_INT` publishes which path
is closed.

## Intent
Model the **topology**, not the arithmetic. The one-line form of this block —
contribute the larger of two probes onto the output — is an algebraic identity
that happens to have conservative ports. It gets the steady-state answer right
and every interesting failure wrong, because all of them live in the switch
network:

| What you want to see | Needs |
|---|---|
| Dropout under load (`Iload · ron`) | a real series path, and the load current drawn *from the selected input* |
| Source droop feeding back into the decision | the same |
| Cross-conduction between two supplies during changeover | two independently commanded switches that *can* be closed at once |
| Chatter when the two rails are within a comparator's hysteresis | a comparator with hysteresis, and a decision that is allowed to change |
| A downstream sequencer knowing a changeover is in progress | a published selection state with a dead code point |

So: two conducting branches, an event-driven hysteretic decision on top, and a
break-before-make sequence between them.

`VMAXSEL_INT` is a first-class deliverable here, not a debug probe. It **is** the
pair of switch commands — the two `generic_switch` instances are driven from its
bits — so the flag cannot drift from the analog state. There is no second copy of
the decision to disagree with.

Encoding (two bits earn their place because of the third state):

| Code | Meaning |
|---|---|
| `2'b01` | `INPUT1` conducting |
| `2'b10` | `INPUT2` conducting |
| `2'b00` | break-before-make dead time, or comparator not yet resolved |
| `2'b11` | unreachable — no code path writes it |

## Ports & conservation

| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `INPUT1`, `INPUT2` | `input` | `electrical` | **Conservative** | The load current has to come out of the selected source, or dropout and droop are invisible. Signal-flow probes would create it from nothing — the defect that made the first draft of this model unusable. |
| `VMAX` | `output` | `electrical` | **Conservative** | It is a rail feeding a load, not a value. Its impedance (`ron`, or the `roff` divider during the dead time) is the point. |
| `VINT` | `input` | `electrical` | **Conservative** | Bias supply: draws `iq`. A port that never enters a contribution is decoration; this one is load-bearing, if modestly. |
| `GND` | `input` | `electrical` | **Conservative** | The reference for every probe and the return for `iq`. Not implicit ground — see below. |
| `VMAXSEL_INT` | `output` | `wire` (`reg`-driven) | Digital | A selection command is a logic decision. Plain `wire` at the boundary, per the repo's connect-rule default. |

**Every probe is referred to the `GND` port**, never written as `V(VMAX)`.
LRM-2023 §1.3 makes a single-net access a branch to "the global reference node",
so the short form silently ignores this block's own return path and mis-models
any Kelvin sense or offset ground.

## Analog/digital split
The line falls where the physics falls:

- **Digital.** The comparator state (`sel_req`), the break-before-make sequence,
  and `VMAXSEL_INT`. A dead time is *open, wait, close* — a timed sequence of
  commands, which is what the event kernel is for. `tdead_ns` is in `` `timescale``
  units and goes straight to `#`, the same convention as
  `generic_sr_nonoverlap`'s `tnov`.
- **Analog.** The two conducting branches (inside `generic_switch`) and `iq`.
  One `analog` block in this module — Symphony accepts exactly one
  (`symphony_deviations.md` row 2) — plus one plain `initial` block that seeds
  the state and validates, in that order.

**The crossing is `above()`, not `cross()`, and that is the load-bearing
decision.** `cross()` produces no event before time advances or in a
non-transient analysis (LRM-2023 §5.10): "The cross() function will not generate events for non-transient analyses, such as ac,"
— so a `cross()`-driven selector holds its power-up default through the
operating point and through every dc sweep point, however wrong that default is.
A max selector that does not select at the operating point poisons the initial
condition of every transient that follows. `above()` fires during initialization
and during a dc sweep, which is the entire reason it is here.

Detecting an analog event in a digital `always` block is LRM-2023 §7.3 —
"In Verilog-AMS HDL, monitored continuous events can be detected in a discrete context. The arguments to"
these events being in the continuous context — and the grammar puts
`analog_event_functions` directly in `event_expression`
(`references/grammar_bnf.txt`), which is what makes `always @(above(...))` legal
at all.

**Hysteresis falls out of the event pair rather than being bolted on.** `above()`
triggers only on a rising crossing, so `above(dV - vhys)` and `above(-dV - vhys)`
are both inert inside a ±`vhys` band and the last decision holds. No
state-dependent threshold, no latch.

**The events are triggers, not decisions.** They wake a *single* writer, which
samples both inputs, takes the arg-max, and accepts it only if it beats the
incumbent by `vhys`. At N = 2 a pair of one-line writer blocks is equally safe —
their guards are mutually exclusive, since both firing would require `dV` to
exceed `+vhys` and `−vhys` at once — and that is what this model did first. It
was rewritten to the single-writer form when `VMAX3` arrived, because the
exclusivity identity is an accident of N = 2: at three inputs two events fire
together the moment one input passes both others, and pairwise hysteretic
preference stops being transitive. The single writer is **idempotent** instead —
several triggers at one instant produce several identical evaluations — and that
property does not care how many inputs there are. See `docs/models/VMAX3.md`.

## Composition
- `generic_switch` ×2 — the conducting paths. No conductance equation is
  re-derived; `transition()` stays where it is already vetted, at the point of
  use inside the switch. Its `ctrl === 1` case-equality is also what makes the
  `2'b00` state and any unresolved control read as **open**, so nothing in this
  model can hand an `x` to the analog kernel, which LRM-2023 §7.3 makes an
  error.
- Nothing else. `generic_sr_nonoverlap` and `generic_latch` were both candidates
  and both rejected below.

## Pattern
**Strategy**, twice over, on two parameters that select behaviour without
branching:

- `tdead_ns = 0` collapses the break-before-make into make-before-break, i.e.
  the cross-conduction corner where both inputs are shorted through `2·ron`.
  Same code path, no `if`.
- `ron` sweeps the block from an ideal selector (`ron → 0`, dropout-free) to a
  lossy one, exactly as `generic_switch`'s `ron` does for a converter.

## Connect-rule assumption
Symphony's **automatic D2A/A2D** connect modules resolve both boundaries; no
project-specific connect module is declared (`pitfalls/connect_rules.md`).
`VMAXSEL_INT[0]`/`[1]` cross into each `generic_switch`, which owns
`transition()` on the conductance target at its point of use. Outward,
`VMAXSEL_INT` is a plain `wire` for whatever consumes it; this model does not
shape that edge, because double-smoothing a control that a consumer will smooth
again is how a commutation edge stops meaning anything.

## Translation layer (what each number means for circuit behaviour)
- **`ron` = 56 mΩ** — at 1 A of load, `VMAX` sits 56 mV below the selected input.
  That is the dropout, and it is also the amount by which conduction pushes the
  selected rail *toward* the other one, which is why hysteresis has to exceed it.
- **`vhys` = 300 mV** — the two rails must differ by more than this for a
  takeover. Below it the block deliberately refuses to decide. Real 2:1 power
  muxes of this class document oscillation when the inputs sit within a few
  hundred mV, for exactly the droop reason above.
- **`tdead_ns` = 5000 ns** — `VMAX` is unpowered (both switches open, held only
  by the `roff` divider) for 5 µs per changeover. Whatever hangs on `VMAX` needs
  enough hold-up capacitance to ride that out; this model makes the requirement
  measurable rather than assumed.
- **`iq` = 300 µA** — a constant drain on `VINT`, the term that matters for a
  battery-backup budget where the block is quiescent for months.
- **`roff` = 100 MΩ** — not "off". It is what keeps `VMAX` from floating during
  the dead time; a truly open node has no DC path and is a convergence hazard
  (`pitfalls/convergence.md`).

## Rejected alternatives
- **`V(VMAX) <+ V(INPUT1)·w1 + V(INPUT2)·w2` with one-hot `transition()`
  weights** (the first draft). Rejected on three counts. It is a signal-flow
  buffer with conservative ports: the load current never leaves the selected
  input, so dropout, droop and cross-conduction are all unmodellable. The
  normalisation `w1 + w2 = 1` is a convention, not a structure — `2'b00` puts
  the output at 0 V and `2'b11` at `V1 + V2`, and nothing in the equation
  prevents either. And an ideal 0 Ω source cannot express the one fault the
  dead time exists to prevent.
- **`cross()` for the decision.** See above: no event at initialization, none in
  dc/ac/noise. This is the defect that motivated the rewrite.
- **A pure-analog `smoothmax(V1, V2, eps)`** (`pitfalls/smoothing.md`). Genuinely
  attractive: no domain crossing, no chatter, correct in every analysis for free.
  Rejected because `VMAXSEL_INT` is a required deliverable and a smooth max has
  no selection state to publish — and because the knee would have to be wider
  than `` `VOLTAGE_ABSTOL`` in the *solver's* domain, which at these impedances
  means an error band comparable to the hysteresis anyway. If the digital flag
  is ever dropped from the requirements, revisit this first.
- **Ideal-diode ORing: compare each input against `VMAX` instead of against the
  other input.** That is a different block (ORing controller, not auctioneering
  selector), and it closes a feedback loop through the switch — `V(VMAX)`
  depends on which switch is on, and `pitfalls/connect_rules.md` is explicit
  that a `V()` read in an `always` block is a sampled value, "wrong for
  feedback". Input-to-input comparison has no such loop.
- **Owning the decision in the `analog` block** (`@(initial_step or above(...))`,
  publishing `VMAXSEL_INT` through a continuous assign from an analog variable,
  which LRM-2023 §7.3 permits). Kept in reserve as the fallback if Symphony
  rejects `always @(above(...))`. Not chosen as primary because the dead time
  would then need an analog timer to express something that is natively a
  digital sequence.
- **Composing `generic_sr_nonoverlap` for the break-before-make.** The
  temptation is real — its two phases are exactly this encoding, and the
  forbidden both-on state is unreachable by construction. Rejected because its
  outputs come out of `assign #(tnov)` cross-coupled NORs and are therefore
  undefined until the delays have propagated. `VMAXSEL_INT` must be valid at
  t = 0 by a zero-delay path, which an inertial-delay latch cannot promise.
- **`generic_latch` for the comparator state.** The `above()` pair already
  latches: inside the dead band neither event fires and the state holds. Adding
  an SR latch would create a second copy of the same state, with the two free to
  disagree.
- **Hysteresis as a state-dependent threshold in a single event**
  (`above(dV − (sel ? −vhys : +vhys))`). Works, but reads the digital state back
  into a continuous event argument, so the threshold itself jumps at every
  changeover and one then has to reason about what `above()` does when its own
  zero moves under it. Fixed-threshold triggers plus a decision block have no
  such question, and they are what `VMAX3` needs anyway.

## Known gaps (deliberate, not oversights)
- **No UVLO.** `VINT` draws `iq` and provides the reference; the block keeps
  selecting however low `VINT` goes. Adding UVLO means a third `above()` event
  and a hold/default mode, and it needs a decision first: **is `VINT` an
  independent bias rail, or is it derived from `VMAX`?** If it is bootstrapped
  off `VMAX`, there is a start-up loop here that this model does not represent
  at all. Flagged rather than guessed.
- **No reverse-current blocking.** The deselected path is a plain `roff`
  resistor, not a back-to-back FET pair; a small reverse current flows when the
  deselected input is higher.
- **No comparator offset, propagation delay or deglitch/blanking timer.** The
  only latency modelled is the digital tick the event is scheduled onto.
- **dc sweeps and the dead time do not mix.** A switchover entered during a dc
  sweep cannot complete its `#tdead_ns` make step, because digital time does not
  advance; the model then reports `2'b00`. It fails to the safe state, never to
  cross-conduction. Characterise selection in transient, or set `tdead_ns = 0`
  for a dc sweep.
