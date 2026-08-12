# Stimulus Plan — `VMAX2`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `INPUT1`, `INPUT2` | electrical (conservative) | the two sources themselves, **and their source impedance** — the droop that feeds back into the decision only exists if the sources are not ideal |
| `VMAX` | electrical (conservative) | the load, and the hold-up capacitance that has to ride out the dead time |
| `VINT` | electrical (conservative) | the bias rail; `iq` is drawn from whatever the stimulus puts here |
| `GND` | electrical (conservative) | the return; drive it away from 0 V in one corner on purpose (see sequence 7) |
| `VMAXSEL_INT` | digital `wire` out | nothing — it is an output. Observe it; do not drive it |

Baseline unless a sequence says otherwise: `INPUT1` and `INPUT2` from sources
with a realistic series resistance (e.g. 100 mΩ, comparable to `ron`), a
resistive load on `VMAX`, `VINT` at a fixed bias, `GND` at 0 V.

## Core sequences

1. **Operating point, each ordering** — solve the dc operating point three ways:
   `V(INPUT1) − V(INPUT2)` well above `+vhys`, well below `−vhys`, and inside the
   band. Exposes the whole reason this model uses `above()` instead of `cross()`:
   the first two must come out on the *correct* input regardless of `prio`, and
   only the third may fall back on `prio`. Repeat with `prio = 2` — a wrong
   default must self-correct within `tdead_ns` of t = 0, not persist.

2. **Slow dc-like ramp through the band, both directions** — ramp `INPUT1` from
   well below `INPUT2` to well above and back, slowly enough that the model is
   quasi-static (`tdead_ns` ≪ ramp time). Exposes: the hysteresis loop. Measure
   the takeover points in both directions; the separation must be `2·vhys`, and
   the loop must be closed (no drift in the takeover thresholds between cycles).
   Sweep `vtol` up toward `vhys` here to watch the threshold blur — that is the
   relational guard's failure mode made visible.

3. **Step changeover under load** — with a constant load current on `VMAX`, step
   the loser above the winner by ≫ `vhys`. Exposes, in one waveform: the break
   (`VMAXSEL_INT` → `2'b00`), the `tdead_ns` dead window with `VMAX` held only
   by the `roff` divider and whatever hold-up cap the stimulus provides, the
   make, and the `trise`-shaped conductance edge. Confirm the load current in
   steady state comes out of the *selected* input and not the other — the single
   property the naive weighted-probe model could not deliver.
   Then sweep the hold-up capacitance down until `VMAX` collapses during the
   window: that value is the design requirement `tdead_ns` imposes.

4. **The chatter case: inputs within the hysteresis band, under load** — hold
   `V(INPUT1) − V(INPUT2)` just inside `±vhys` and apply a load step large
   enough that `Iload · (ron + rsource)` moves the selected rail by a comparable
   amount. Exposes the oscillation this class of part is documented to suffer:
   conducting droops the winner toward the loser. With correct hysteresis
   (`vhys` > total droop) the selection must hold. Then *reduce* `vhys` below
   the droop and confirm the model reproduces the chatter — the failure has to
   be reachable, or the guard band means nothing.

5. **Cross-conduction corner (`tdead_ns = 0`)** — repeat sequence 3 with the
   dead time collapsed. Exposes: both switches briefly on, the two sources
   shorted through `2·ron`, and the resulting current spike between `INPUT1` and
   `INPUT2`. This is the fault the dead time exists to prevent; measure the peak
   so `tdead_ns` can be argued for rather than assumed.

6. **Fast double changeover inside the dead window** — force the comparator
   state to flip and flip back within `tdead_ns` (a fast transient on one input
   that leaves and re-enters the band). Exposes the sequencer's re-entry
   behaviour: the blocked `always` block does not restart, and the state applied
   at the end of the window is the request as it stands *then*. Confirm the run
   never lands on a stale command, and never on `2'b11`.

7. **Offset ground** — repeat sequence 1 with `GND` held at, say, +1 V relative
   to the global reference. Exposes: every probe is `GND`-referred, so the
   selection must be unchanged. A model written with `V(VMAX)`-style implicit
   ground fails this one, which is exactly why it is here.

8. **Unresolved control / start-up** — begin the run with `VINT` and both inputs
   ramping from 0 V. Exposes: `VMAXSEL_INT` is defined at t = 0 by the seed (not
   `x`), the analog side never receives an `x` (the switches' `===` comparison
   reads anything unresolved as open), and the first genuine decision arrives
   when the inputs separate by `vhys`.

9. **Quiescent budget** — hold everything static in each selection state and
   integrate `I(VINT)`. Exposes: `iq` is drawn regardless of state (this model
   has no active/standby split), which is the number a battery-backup budget
   needs and a limitation worth seeing directly.

10. **Bad-parameter overrides** — instantiate with `ron ≥ roff`, then with
    `vtol ≥ vhys`. Exposes: the `initial` guard's `$error` prints once at t = 0
    naming the offending pair, and the run continues. Then a value `from (...)`
    already rejects at elaboration (e.g. `vhys = 0`), to confirm the two layers
    of bounding are doing different jobs.

## Corners / parameter settings to exercise

| Parameter | Corner | What it exposes |
|---|---|---|
| `ron` | 1 mΩ / 56 mΩ / 1 Ω | dropout scaling with load; at 1 Ω the droop itself starts competing with `vhys` (link to sequence 4) |
| `roff` | 1 MΩ / 100 MΩ / 1 GΩ | how fast `VMAX` sags during the dead window with no hold-up cap; also reverse leakage into the deselected source |
| `vhys` | 10 mV / 300 mV / 1 V | the guard-band sweep: below the droop → chatter, far above it → sluggish takeover that lets `VMAX` follow the *loser* for longer than expected |
| `tdead_ns` | 0 / 5 000 / 100 000 | cross-conduction ↔ hold-up requirement, the two ends of the same trade |
| `prio` | 1 / 2 | tie-break inside the band, and wrong-default self-correction at t = 0 |
| `ttol`, `vtol` | 0 (tool default) / nominal / near `vhys` | event-resolution accuracy against simulation speed; `0` hands the choice to the simulator, which is the LRM-sanctioned meaning of a zero tolerance |
| `trise`, `tfall` | 100 ps / 1 ns / 100 ns | the analog commutation edge; at 100 ns it starts overlapping `tdead_ns` and the dead window stops being clean |
| `iq` | 0 / 300 µA / 10 mA | sanity: `VINT` loading, and that `iq = 0` is legal (an ideal, unpowered selector) |

## Analyses, and one that must be run

Transient carries most of this plan, but **run the operating point and a dc
sweep as well** — sequence 1 is meaningless in transient alone, and the whole
`above()`-over-`cross()` decision is about non-transient analyses. Run an ac
analysis too, on the operating point of sequence 1: `always @(above(...))` has no
precedent anywhere in `src/models/`, and this repo has already lost a construct
that elaborated, ran dc and transient, and then died in ac
(`symphony_deviations.md` row 3). Note when running the dc *sweep*: a changeover
entered mid-sweep cannot finish its `#tdead_ns` make step, so set `tdead_ns = 0`
for that sweep or expect `2'b00` past the first crossing.
