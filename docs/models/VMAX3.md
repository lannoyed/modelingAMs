# Strategy — `VMAX3`

3:1 maximum-voltage selector ("auctioneering" power-path mux). `VMAX` is fed by
whichever of `INPUT1`/`INPUT2`/`INPUT3` is highest, and `VMAXSEL_INT[2:0]`
publishes which path is closed.

## Intent
Same intent as `VMAX2` — model the topology, not the arithmetic, so that
dropout, source droop, cross-conduction and chatter are all reachable — with one
addition that is not a matter of degree:

> **Three inputs break both structural arguments that made `VMAX2` safe.**

Neither break is visible in a waveform until it bites, so both are answered by
architecture rather than by a wider copy of the same block.

### Break 1 — mutual exclusion is an accident of N = 2
`VMAX2` was free to write its comparator state from two separate `always`
blocks, because their guards were provably exclusive: both firing would require
`V1 − V2` to exceed `+vhys` and `−vhys` at once. At three inputs that identity
evaporates. `INPUT1` rising past `INPUT2` and `INPUT3` in the same instant fires
two events at the same simulation time, and two blocks writing one variable at
one time is a race with no defined order.

### Break 2 — pairwise hysteretic preference is not transitive
Give every pairwise comparison its own `vhys` margin and a **cycle** becomes
reachable: 1 beats 2, 2 beats 3, 3 beats 1, all simultaneously true when the
three sit inside a band of width `vhys`. A selector assembled from pairwise
winners can then rotate forever. Nothing reports it — the solver converges
happily at every step, and the answer is simply wrong. This is a Condorcet cycle
in a power mux, and it is the reason a 3-input selector is not a 2-input
selector with an extra `else if`.

### The answer to both: events become triggers, one writer decides

| | `VMAX2` (original) | `VMAX2` (now) and `VMAX3` |
|---|---|---|
| `above()` events | the decision | a **trigger**: "the ordering may have changed by more than `vhys`" |
| Writers of the state | one per event | **exactly one**, for any N |
| Safety argument | guards are mutually exclusive | the writer is **idempotent** |
| Ordering rule | a single comparison | **arg-max**, which has a total order and cannot cycle |
| Hysteresis applied | per comparison | **once**, against the incumbent |

Idempotency is what replaces the exclusivity identity, and it is the better
property: several triggers firing at one instant wake the block several times,
each evaluation reads the same three voltages, and each reaches the same answer.
It does not care how many inputs there are.

`VMAX2` was rewritten to this shape in the same change, so the two models read
identically and the library carries one idiom instead of two.

### The decision rule, in full
```
  v1,v2,v3 <- sample all three inputs, GND-referred, at the trigger instant
  stage 1:  best <- arg-max(v1,v2,v3)          strict >, so exact ties keep the lowest index
  stage 2:  if best != incumbent and v[best] > v[incumbent] + vhys  then  incumbent <- best
```
Two properties worth naming:

- **Stage 1 is order-independent** (a max is), so the winner does not depend on
  the order the comparisons happen to be written in. Doing it the other way —
  accepting each challenger in turn and letting it become the reference for the
  next — is deterministic but arbitrary, and it makes the outcome depend on
  input numbering whenever two challengers sit within `vhys` of each other.
- **Stage 2 protects the new incumbent immediately.** After a switchover the
  winner carries the `vhys` advantage, so two nearly-equal challengers cannot
  trade the output back and forth.

### Trigger coverage
The six ordered pairwise events `above(Vi − Vj − vhys)` have **fixed** thresholds
— no digital state inside any event argument, so nothing has to reason about
what `above()` does when its own zero jumps at a changeover. They cover the
outcome exactly: the decision changes only when some `Vk − V_incumbent − vhys`
crosses zero upward, and that is one of the six. The other five are surplus, and
surplus is free because the writer is idempotent.

## Ports & conservation

| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `INPUT1..3` | `input` | `electrical` | **Conservative** | The load current must come out of the selected source, or dropout and droop are invisible. |
| `VMAX` | `output` | `electrical` | **Conservative** | A rail feeding a load. Its impedance — `ron`, or now a **two-path** `roff` divider during the dead time — is the point. |
| `VINT` | `input` | `electrical` | **Conservative** | Bias supply: draws `iq`. |
| `GND` | `input` | `electrical` | **Conservative** | Reference for every probe, return for `iq`. Not implicit ground. |
| `VMAXSEL_INT[2:0]` | `output` | `wire` (`reg`-driven) | Digital | The switch commands themselves. |

Encoding — `3'b001`/`3'b010`/`3'b100` = `INPUT1`/`2`/`3`, `3'b000` = dead time or
comparator unresolved. The other four codes are unreachable: no code path writes
a non-one-hot, non-zero value, so a consumer may treat one as a fault.

`VMAXSEL_INT` drives the three `generic_switch` instances directly, so the
published flag and the analog state are the same signal — there is no second
copy of the decision to disagree with.

## Analog/digital split
- **Digital.** Comparator state, decision rule, break-before-make sequence,
  `VMAXSEL_INT`. `tdead_ns` is in `` `timescale`` units and goes straight to `#`.
- **Analog.** Three conducting branches (inside `generic_switch`) and `iq`. One
  `analog` block — Symphony accepts exactly one (`symphony_deviations.md` row 2)
  — plus one plain `initial` block that seeds then validates.

`above()` rather than `cross()`, for the reason spelled out in
`docs/models/VMAX2.md`: LRM-2023 §5.10, "The cross() function will not generate events for non-transient analyses, such as ac,"
— a `cross()`-driven selector holds its power-up default through the operating
point and every dc sweep point. Detecting the events in a digital `always` block
and sampling the three inputs there are both LRM-2023 §7.3:
"All continuous nets can be probed from a discrete context using access functions. All probes which are legal"
in a continuous context are legal in the discrete one. Those samples are
decision inputs, never feedback — nothing compared here depends on `VMAX` — so
`pitfalls/connect_rules.md`'s "sampled, not continuous" warning costs nothing.

## Composition
`generic_switch` ×3. Its `ctrl === 1` case-equality is also what makes `3'b000`
and any unresolved control read as **open**, so nothing here can hand an `x` to
the analog kernel, which LRM-2023 §7.3 makes an error.

## Pattern
**Strategy** on `tdead_ns` (`0` collapses to the make-before-break
cross-conduction corner) and on `ron` (ideal ↔ lossy selector), same as `VMAX2`.
The decision rule adds a third: `vhys` sweeps the block from twitchy to sluggish
without a second code path.

## Connect-rule assumption
Symphony's automatic D2A/A2D connect modules resolve both boundaries; no
project-specific connect module is declared. Each `VMAXSEL_INT` bit crosses into
its `generic_switch`, which owns `transition()` at its point of use.

## Translation layer (what each number means for circuit behaviour)
- **`ron` = 56 mΩ** — at 1 A, `VMAX` sits 56 mV below the selected input. That
  dropout is also how much conduction pushes the winner *toward* the others.
- **`vhys` = 300 mV** — margin a challenger must beat the **incumbent** by. Note
  what it is not: there is no guaranteed margin between two *challengers*, and
  none is needed, because stage 2 only ever compares against the incumbent.
- **`tdead_ns` = 5000 ns** — `VMAX` is held only by a two-path `roff` divider for
  5 µs per changeover. With three inputs there are more changeovers in a busy
  system, so hold-up capacitance matters more here than at two.
- **`roff` = 100 MΩ** — not "off": it is what keeps `VMAX` from floating during
  the dead window (`pitfalls/convergence.md`). Two such paths now sit on `VMAX`,
  so both the divider and the total reverse leakage are worse than at N = 2.
- **`iq` = 300 µA** — constant, and deliberately *not* scaled by the number of
  comparators; see the gaps below.

## Rejected alternatives
- **`VMAX2` instantiated twice, tree-style** (`max(max(1,2),3)`). Tempting, and
  wrong twice over: the intermediate node carries a second `ron` in series, so
  dropout depends on which input wins, and the two stages' hysteresis compose
  into a band that is neither `vhys` nor `2·vhys` but depends on the path — the
  composition-order problem `pitfalls/smoothing.md` documents for smooth
  min/max, arriving here through a different door.
- **Six pairwise comparisons, one writer block per event.** The direct
  translation of the original `VMAX2`, and the source of both breaks above:
  simultaneous writers, and a preference relation that can cycle.
- **Chained challengers** (accept each challenger in turn, letting it become the
  reference for the next within one evaluation). Deterministic, but the outcome
  then depends on input numbering whenever two challengers sit within `vhys` of
  each other. A single arg-max has no such dependence.
- **Incumbent-referred event arguments**
  (`above(Vk − V(incumbent) − vhys)`, three events instead of six). Fewer events,
  but the thresholds move whenever the incumbent changes, so one must reason
  about `above()` firing — or failing to fire — across its own discontinuity.
  Fixed thresholds plus an idempotent writer avoid the question entirely.
- **A pure-analog `smoothmax` of three** (`pitfalls/smoothing.md`). No domain
  crossing, no chatter, correct in every analysis — but no selection state to
  publish, which is the deliverable, and composed smooth maxima are
  order-dependent, which at three operands is no longer a footnote.
- **Ideal-diode ORing (compare each input to `VMAX`).** A different block, and
  it closes a feedback loop through the switch that the input-to-input
  comparison does not have.
- **A parameterised N-input `generic_vmaxsel`.** The honest generalisation, and
  deferred on purpose: it needs a parameterised port width (which inverts the
  `` `include`` placement rule — `pitfalls/parameters.md`) and a `generate` loop
  over the switch instances, a construct with no precedent anywhere in
  `src/models/`. Two explicit blocks that a netlist can substitute are worth
  more today than one clever one that has never elaborated. Logged in
  `docs/BACKLOG.md`.

## Known gaps (deliberate, not oversights)
- **No UVLO**, and the "is `VINT` an independent bias rail or bootstrapped off
  `VMAX`?" question is still open — same as `VMAX2`, and the answer changes the
  model.
- **No reverse-current blocking**, and it scales badly: `VMAX` now sees *two*
  leakage paths.
- **`iq` does not grow with the input count.** A real 3:1 part has more
  comparators than a 2:1 one; this model's `iq` is a single flat number and will
  understate the quiescent budget if it is copied across from a `VMAX2` bench.
- **Ties break by index, not by `prio`.** Among inputs within a hair of each
  other the lowest-numbered wins the arg-max; `prio` only picks the power-up
  state and the state while nothing clears `vhys`.
- **dc sweeps and the dead time do not mix** — a switchover entered during a dc
  sweep cannot complete its `#tdead_ns` make step, so the model reports `3'b000`
  from that point on. It fails to the safe state, never to cross-conduction. Set
  `tdead_ns = 0` for a dc characterisation sweep.
