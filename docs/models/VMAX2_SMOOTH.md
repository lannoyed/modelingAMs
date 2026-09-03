# Strategy — `VMAX2_SMOOTH`

2:1 maximum-voltage selector ("auctioneering" power-path mux), **continuous
commutation, no control signals**. `VMAX` is fed by whichever of
`INPUT1`/`INPUT2` is higher, through a real conducting path, and the changeover
between the two paths is part of the solved DC characteristic rather than a
scheduled event.

Sibling of [`VMAX2`](VMAX2.md), which solves the same problem with a hysteretic
comparator, a break-before-make sequencer and a published `VMAXSEL_INT` state.
This model is the version to reach for when **no selection flag is needed and no
changeover may be missed**; `VMAX2` is the one to reach for when the flag, the
hysteresis or the dead time is itself the thing under study. Section
"Rejected alternatives" says why they are two models and not one.

## Intent

Two requirements drive the whole shape of this model, and they point the same way:

1. **The current must come out of the inputs.** `VMAX` is a rail feeding a load,
   not a value. The load current has to leave the selected `INPUT`, or dropout
   (`Iload·ron`), source droop, and input-to-input conduction are all
   unobservable. That rules out the one-line signal-flow form
   `V(VMAX) <+ max(V(INPUT1), V(INPUT2))`, which creates the load current out of
   nothing.
2. **No changeover may be missed.** Every mechanism by which `VMAX2` can miss,
   delay, or refuse a changeover is a *discrete* mechanism, and this model has
   none of them because it has no discrete domain at all.

The result: two conductances between the inputs and `VMAX`, weighted by a smooth
function of the input differential, contributed in one `analog` block. No digital
signal, no `always` block, no event, no state.

### What "missing a transition" actually means, and how each case is removed

`VMAX2`'s changeover is an event-driven digital decision. That gives it six
distinct ways to be late, wrong, or absent — all six are structural, not bugs:

| `VMAX2` mechanism | How a changeover is missed | In `VMAX2_SMOOTH` |
|---|---|---|
| `above(..., ttol, vtol)` | The event carries tolerances. A crossing narrower than `vtol` or faster than `ttol` need not produce one. | No event exists. |
| Event scheduling | LRM-2023 §7.3: an analog event detected in a discrete context "shall be scheduled in the digital domain at the nearest digital time tick" — a quantised latency between crossing and command. | Commutation is a continuous function of node voltage, solved at the same iterate as everything else. |
| `vhys` = 300 mV | **Deliberate refusal.** Two rails that cross and then separate by only 200 mV never trigger a takeover, so `VMAX` tracks the *lower* input indefinitely. Correct behaviour, and still a missed transition. | No hysteresis, because there is no state to hold. The weights follow the differential. |
| `tdead_ns` break-before-make | `VMAX` is off both paths, on the `roff` divider, for 5 µs per changeover. | No dead time. Total input→`VMAX` conductance is `gon` at *every* differential (see below), including mid-changeover. |
| dc sweep + dead time | The `#tdead_ns` make step cannot complete when digital time does not advance, so the model latches `2'b00` for the rest of the sweep. | Identical behaviour in dc, ac, noise and transient — there is nothing that needs time to advance. |
| Two crossings inside one dead window | Collapsed into one; the intermediate state never appears. | No window. |

**The headline: a transition cannot be missed because there is no transition to
miss.** There is one continuous conductance surface over `V(INPUT1,INPUT2)`, and
the solver's own Newton and LTE machinery tracks it the way it tracks any other
nonlinear branch. This is the property the model exists for.

## Ports & conservation

| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `INPUT1`, `INPUT2` | `input` | `electrical` | **Conservative** | The load current is drawn from here. Requirement 1. |
| `VMAX` | `output` | `electrical` | **Conservative** | A rail with a real impedance (`ron`), not a value. |
| `VINT` | `input` | `electrical` | **Conservative** | Bias supply: draws `iq`, nothing else. |
| `GND` | `input` | `electrical` | **Conservative** | The return for `iq`, and *only* that — see below. |

**No digital ports.** `VMAX2`'s `VMAXSEL_INT` is gone, and with it every
`electrical`↔`wire` boundary in the module. That is why this model declares no
connect rules and needs no `transition()` anywhere.

**The selection is fully floating.** The blend reads one differential branch
probe, `V(INPUT1,INPUT2)`, so no part of the decision is referred to `GND`.
`GND` is load-bearing only for `iq`. `VMAX2` writes the same quantity as
`V(INPUT1,GND) - V(INPUT2,GND)`, which is algebraically identical but reads a
node that has nothing to do with the comparison; a ground offset or a Kelvin
return cannot perturb this model's selection even in principle.

## The blend

    dv = V(INPUT1, INPUT2)
    w  = ½·(1 + tanh(dv / vknee))                  ∈ (0,1), C^∞, strictly monotone
    g1 = goff + (gon − goff)·w
    g2 = goff + (gon − goff)·(1 − w)

    I(INPUT1, VMAX) <+ V(INPUT1, VMAX) · g1
    I(INPUT2, VMAX) <+ V(INPUT2, VMAX) · g2

Four properties, all of which fall out of the algebra rather than being arranged:

**(a) The total conductance is constant.** `g1 + g2 = gon + goff`, independent of
`dv`. So the dropout is `Iload·ron` at *every* operating point, mid-changeover
included — a hard-switched selector cannot say that, because during its dead time
the path impedance is `roff/2`. Verified: at `ron` = 56 mΩ the drop below the
higher input is 5.600 mV at 100 mA and 112.000 mV at 2 A, exactly `Iload·ron`,
whatever `dv` is.

**(b) Complementary weights make the block a max, with a bounded, quotable
error.** Unloaded, `V(VMAX) = w·V1 + (1−w)·V2`, so the shortfall below the true
max is `e(dv) = (1−w)·|dv|`. It is zero at `dv` = 0 (the two inputs are equal —
the average *is* the max), zero far outside the knee, and peaks in between:

    max droop = 0.1392 · vknee,  at |dv| = 0.639 · vknee

Both coefficients are exact constants of `tanh`, independent of `ron`, `roff` and
the absolute rail voltage. At the 1 mV default: **139 µV**, worst case, ever.

**(c) Input-to-input current is bounded and its bound is a design knob.** In the
knee both paths conduct, so a current flows from the higher input into the lower
one. Series resistance is `ron/(w(1−w))`, giving

    peak cross-conduction = 0.1119 · vknee / ron,  at |dv| = 0.772 · vknee

**2.0 mA** at the defaults (`vknee` = 1 mV, `ron` = 56 mΩ). It scales *linearly*
with `vknee`, which is what makes `vknee` the single meaningful knob here.

**(d) It settles fast.** `tanh` saturates exponentially, so the "off" path is off
in any practical sense within a few `vknee`:

| \|dv\| | off-path R | on-path R | input-to-input I | droop |
|---|---|---|---|---|
| 0 | 0.112 Ω | 0.112 Ω | 0 | 0 |
| 1·`vknee` | 0.470 Ω | 63.6 mΩ | 1.88 mA | 119 µV |
| 3·`vknee` | 22.7 Ω | 56.1 mΩ | 132 µA | 7.4 µV |
| 5·`vknee` | 1.23 kΩ | 56.0 mΩ | 4.05 µA | 0.23 µV |
| 10·`vknee` | 21.4 MΩ | 56.0 mΩ | 0.47 nA | 26 pV |
| ≥ 15·`vknee` | `roff` = 100 MΩ | 56.0 mΩ | `dv`/`roff` | — |

(`ron` = 56 mΩ, `roff` = 100 MΩ, `vknee` = 1 mV.) Past ~15·`vknee` = 15 mV of
separation the deselected path is `roff` and the model is indistinguishable from
a hard selector.

## Why a sigmoid weight and not `smoothmax()`

`pitfalls/smoothing.md` owns the repo's smooth-max machinery, and it is the wrong
tool here — worth saying explicitly, because reaching for it is the reflex.
`smoothmax(a, b, eps)` smooths a **value**; feeding its result to `V(VMAX) <+ ...`
is the signal-flow form requirement 1 forbids. What is smoothed here is a
**weight** on two conductances, so the natural object is a sigmoid, and its
argument is already a voltage — there is no domain conversion to get wrong.

That said, **Rule 1 of `smoothing.md` still applies verbatim**, and it is the one
numerical trap in this model: a knee narrower than `` `VOLTAGE_ABSTOL`` is a knee
no accepted Newton iterate can land inside, and the model degrades silently into
the hard `if` it replaced — losing exactly the property it was built for. Because
`vknee` is already in the solver's domain, the floor needs no conversion factor:

    VKNEE_MIN = 10 · `VOLTAGE_ABSTOL = 1e-5 V

enforced as an elaboration-time clamp *and* reported by the `initial` guard, so a
too-small `vknee` costs a diagnostic rather than a silent hard switch. The default
of 1 mV sits 100× above it.

Rule 2 (min-anchored form, catastrophic cancellation) does not apply: nothing
here subtracts two large operands. Rule 3 (composition order) does not apply:
nothing is composed.

## Analog/digital split
There isn't one. Everything is in a single `analog` block, which is also all
Symphony permits (`symphony_deviations.md` row 2), plus one plain `initial` block
for the parameter guard. Consequences worth stating:

- **No connect module, automatic or hand-written**, because there is no
  `electrical`↔`wire` boundary. `pitfalls/connect_rules.md` does not engage.
- **No `transition()`.** The repo's reflex is to smooth every commutation edge,
  but `transition()`'s domain is *piecewise-constant* waveforms (LRM-2023 §4.5.8),
  and there is no piecewise-constant quantity in this module. `tanh` of a
  continuous node voltage is already C^∞; wrapping it in `transition()` would add
  a spurious time constant to a commutation that has none.
- **Every analysis behaves identically.** `above()`/`cross()` distinctions,
  which are the load-bearing decision in `VMAX2`, are moot.

## Pattern
**Strategy**, on one parameter, with no branching: `vknee` sweeps the block
continuously from a near-ideal hard selector (`vknee` → `VKNEE_MIN`: 1.4 µV of
droop, 20 µA of cross-conduction, a knee at the edge of solver resolution) to a
deliberately soft load-sharing OR-ing element (`vknee` → 100 mV: 14 mV droop,
200 mA cross-conduction, both inputs contributing across a wide band). Same code
path either way. That range is the stimulus plan's main axis.

## Translation layer (what each number means for circuit behaviour)
- **`ron` = 56 mΩ** — `VMAX` sits `Iload·ron` below the higher input: 56 mV at
  1 A. Unlike `VMAX2`, this holds during the changeover too.
- **`vknee` = 1 mV** — the width of the changeover, measured in the input
  differential. Below it the two inputs share the load; above ~5× it, one input
  carries everything. It buys three things at once and they all improve together
  as it shrinks: 139 µV of worst-case droop, 2.0 mA of peak input-to-input
  current, and a ±1 mV window of load sharing. What it costs as it shrinks is
  solver stiffness, and `VKNEE_MIN` is where that cost becomes a wrong answer.
- **`roff` = 100 MΩ** — the floor on the deselected path once the inputs are well
  separated, and the reason `VMAX` always has a DC path (a truly open node is a
  convergence hazard — `pitfalls/convergence.md`).
- **`iq` = 300 µA** — constant draw on `VINT`. The term that matters for a
  battery-backup budget where the block sits quiescent for months.

## Rejected alternatives

- **Keep `VMAX2` and just delete `VMAXSEL_INT`.** The flag is not a decoration
  bolted onto `VMAX2` — it *is* the pair of switch commands, so deleting it means
  deleting the switches, the comparator, the sequencer and the dead time, i.e.
  everything except `iq`. And the six missed-transition mechanisms in the table
  above survive the deletion untouched, since none of them is caused by the flag
  being *published*. Nothing of `VMAX2` is reusable here beyond the port list, so
  a sibling model is the honest packaging: `VMAX2` stays intact for the studies
  that need hysteresis and dead time, and neither model grows a mode switch.
- **Composing `generic_switch` ×2 with continuous real controls.**
  `generic_switch` takes a `wire` and does `(ctrl === 1) ? gon : goff` — a
  two-valued conductance smoothed in *time* by `transition()`. What this model
  needs is a conductance smooth in *voltage*, which is a different object;
  `transition()` cannot express it, and the `===` comparison discards any
  intermediate value. Widening `generic_switch` to take a real weight would give
  it two incompatible control modes and one more branch in a primitive whose
  value is that it has none. The two contributions here are three lines; the
  composition rule is not a reason to bend a vetted primitive out of shape.
- **Ideal-diode OR-ing** — gate each path on `V(INPUTk) − V(VMAX)` instead of on
  the input differential. Structurally guarantees current only ever flows
  input→`VMAX` and has *zero* cross-conduction, which is strictly better on
  requirement 1. Rejected on scope: it is a different block (an OR-ing
  controller, not an auctioneering selector — it compares against the output, not
  against the other input), and it closes a solver loop through `V(VMAX)` whose
  operating point self-biases inside the knee. Worth building as its own model if
  reverse blocking is ever the requirement; **explicitly considered and declined
  for this one** (user decision, 2026-09-03).
- **A blend on `V(INPUT1,INPUT2)` multiplied by a forward-only factor on
  `V(INPUTk,VMAX)`.** Both properties at once, at the cost of two knees to size
  against each other and a partial loop through `VMAX`. Same decision, same date.
- **A rational blend, `w = 1/(1 + (dv/vknee))`, to kill the negative incremental
  input conductance** (see Known gaps). It genuinely works — the negative region
  requires `|d ln g/d ln dv| > 1`, which a first-order rolloff cannot reach — but
  a power-law tail never turns off: at 1 V of separation with `vknee` = 1 mV the
  "off" path would still be 56 Ω, carrying 18 mA forever. Sharp turn-off and a
  strictly positive input conductance are mutually exclusive for **any** memoryless
  differential-controlled blend; this model takes the sharp turn-off and documents
  the consequence.
- **Hysteresis.** Cannot exist here: hysteresis is memory, memory is state, and
  state is the thing that gets sampled and therefore missed. Refusing it is the
  whole point of the model, not an omission — but it is also the reason `VMAX2`
  should not be retired. See Known gaps.

## Known gaps (deliberate, not oversights)

- **A small negative incremental conductance looking into the deselected input.**
  In the knee the lower input *sinks* current, and raising it does two opposing
  things: it reduces the reverse drive `(V(VMAX) − V(INPUTk))` and it increases
  that path's conductance. The second wins over part of the range:

      min ∂I2/∂V2 = −0.0866 / ron  = −0.646 Ω at ron = 56 mΩ,  at |dv| = 1.305·vknee

  **The depth is set by `ron` alone and is completely independent of `vknee`** —
  shrinking `vknee` narrows the region without making it shallower. Consequences:
  harmless when the inputs are driven by stiff sources (two supply rails, the
  intended use), because the source conductance dominates and the node's total
  stays positive; a genuine convergence hazard when an input is driven through
  more than ~0.6 Ω of source impedance *and* sits within a couple of `vknee` of
  the other one. This is intrinsic to the topology, not to `tanh` — see the
  rational-blend entry above. `stimuli/VMAX2_SMOOTH.md` sequence 5 drives it
  deliberately.
- **No chatter suppression, by construction.** Two rails hovering within `vknee`
  of each other share the load smoothly instead of oscillating between paths —
  arguably better than chattering, but it is *not* the same behaviour as a real
  hysteretic part, and this model will not reproduce the oscillation a real 2:1
  mux exhibits when its inputs sit inside its comparator band. Use `VMAX2` for
  that study; it exists for it.
- **The near-band deselected path is softer than `VMAX2`'s.** Between roughly 2×
  and 12× `vknee` of separation the off path is an exponentially rising impedance
  rather than a flat `roff` — 22.7 Ω at 3·`vknee`, 1.23 kΩ at 5·`vknee`. That is
  more physical (a MOSFET leaving conduction), and it is more leakage than
  `VMAX2`'s hard `roff`. It matters only if the deselected source is
  high-impedance or the separation is deliberately held small.
- **No reverse-current blocking.** Inherited from `VMAX2`, and reaffirmed above:
  the deselected path is a resistor, not a back-to-back FET pair.
- **No UVLO, no supply sequencing, no `VINT`-dependence.** `VINT` draws `iq` and
  nothing else; the block keeps selecting however low `VINT` goes. If `VINT` is
  bootstrapped from `VMAX` in your design there is a start-up loop here that this
  model does not represent — flagged rather than guessed, exactly as in `VMAX2`.
- **`iq` is constant.** No active/standby split, no temperature dependence.
- **No comparator offset.** The changeover is centred on `dv` = 0 exactly. An
  offset would be a constant added to the `tanh` argument — one line, if it is
  ever wanted.
