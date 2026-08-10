# Stimulus Plan — `VMAX3`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

The `VMAX2` plan (`stimuli/VMAX2.md`) applies almost verbatim and is not
repeated: operating point per ordering, hysteresis loop, changeover under load,
chatter, cross-conduction at `tdead_ns = 0`, offset ground, start-up, quiescent
budget, bad-parameter overrides. Run all of those first, with the third input
parked far below the other two so the block behaves as a 2:1 selector.

**What follows is what only three inputs can expose.** These are the sequences
that justify a separate model rather than a wider one.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `INPUT1`, `INPUT2`, `INPUT3` | electrical (conservative) | the three sources **and their series impedance** — droop feeding back into the decision needs non-ideal sources |
| `VMAX` | electrical (conservative) | the load, and the hold-up capacitance that rides out the dead time |
| `VINT`, `GND` | electrical (conservative) | bias rail and return |
| `VMAXSEL_INT[2:0]` | digital `wire` out | nothing — observe it, never drive it |

## The three-input sequences

1. **The cycle attempt (the reason this model exists).** Park all three inputs
   inside one band of width `vhys` and stir them: slow, mutually out-of-phase
   sines of amplitude ≈ `vhys/2` on all three at once, several periods. Exposes
   the failure a pairwise-preference selector would show and this one must not:
   `VMAXSEL_INT` rotating 001 → 010 → 100 → 001 indefinitely, or changing at all
   without any input having beaten the incumbent by `vhys`. **Pass criterion:**
   every transition in the log is preceded by `V(winner) > V(previous winner) +
   vhys` at the trigger instant. Log the three voltages at every change and check
   it mechanically, not by eye — a slow rotation looks plausible on a waveform.

2. **Simultaneous double overtake (the race that would have been).** Hold
   `INPUT2` and `INPUT3` equal and step `INPUT1` from below both to above both
   in one edge, so two pairwise events fire at the same simulation time. Repeat
   with the roles rotated (three variants), and again with `INPUT2`/`INPUT3`
   offset by a few µV so the two events fire at *almost* the same time.
   Exposes: the single-writer block is idempotent — the outcome is `INPUT1`
   selected, once, with one break-before-make sequence, no double sequence and
   no dependence on which event was listed first.

3. **Leapfrog: the winner is not the challenger that triggered.** With `INPUT1`
   selected, raise `INPUT2` to just over `V1 + vhys` and `INPUT3` to well over
   `V2`, in that order, close together in time. Exposes stage 1: the block must
   land directly on `INPUT3`, not walk 1 → 2 → 3 through two dead windows. Two
   changeovers here means the decision is being taken by the event instead of by
   the arg-max.

4. **Two challengers within `vhys` of each other.** With `INPUT1` selected, raise
   `INPUT2` and `INPUT3` together to `V1 + 2·vhys`, keeping them within
   `vhys/10` of one another and slowly exchanging which is higher. Exposes: the
   block picks one, and then **stays** — the new incumbent's `vhys` advantage is
   what stops the output trading back and forth between two near-equal sources.
   There is deliberately no guaranteed margin *between* challengers, so confirm
   the tie-break went to the lower index at the moment of the decision.

5. **Exact tie.** Drive two inputs to bit-identical values above the third.
   Exposes the documented tie-break (strict `>` keeps the lowest index) and, more
   importantly, that an exact tie produces exactly one decision rather than a
   toggle.

6. **Dead-window challenge.** During a changeover's `#tdead_ns` window, move a
   *third* input above the one being switched to. Exposes: the incumbent used by
   stage 2 is the current **request**, not the open switch, so the block measures
   the newcomer against where it is heading. Confirm the sequencer does not
   re-enter mid-window, and that the state applied at the end of the window is
   the request as it stands then — never a stale one, and never `3'b111`.

7. **Rotating source, sustained.** Three sources taking turns as the highest,
   with a clean `2·vhys` separation, cycling for many periods under load.
   Exposes the accumulated cost of changeovers: total time spent in `3'b000`,
   the `VMAX` sag per window, and whether the hold-up capacitance sized in
   `VMAX2` sequence 3 still holds when changeovers are three times as frequent.

8. **Two leakage paths.** Select one input; hold the other two at very different
   voltages. Exposes what N = 3 changes about `roff`: `VMAX` now sees two
   leakage paths, so measure the reverse current into *each* deselected source
   and the dead-window divider voltage, which is no longer a simple two-resistor
   split. Sweep `roff` down to 1 MΩ to make it visible.

9. **Non-one-hot watch (a property, not a sequence).** Across every run above,
   assert continuously that `VMAXSEL_INT` only ever takes the values
   `3'b000`, `3'b001`, `3'b010`, `3'b100`. The other four are unreachable by
   construction; seeing one means the model, not the stimulus, is wrong.

## Corners / parameter settings to exercise

Everything in `stimuli/VMAX2.md`'s corner table applies. Additions:

| Parameter | Corner | What it exposes |
|---|---|---|
| `vhys` | 10 mV / 300 mV / 1 V | at 10 mV, sequence 1's stirring band is comparable to the tolerances — chatter and the trigger-coverage argument get stressed together. At 1 V the block can sit on a source that is a volt below the best available one, which is a *correctness* cost, not just sluggishness |
| `prio` | 1 / 2 / 3 | power-up state and the state while nothing clears `vhys`. Confirm it does **not** influence tie-breaks (those go by index) |
| `roff` | 1 MΩ / 100 MΩ / 1 GΩ | with two leakage paths on `VMAX`, the dead-window divider and reverse leakage are both worse than at N = 2 — quantify by how much |
| `tdead_ns` | 0 / 5 000 / 100 000 | at 0, sequence 7 becomes a sustained cross-conduction test between three sources: check every *pair* for shoot-through, not just the pair that changed |
| Input count in use | park one input at 0 V | degenerate check: the model must behave exactly like `VMAX2` with the same parameters. Any difference is a bug in one of the two |

## Analyses, and one that must be run

Transient carries most of this plan, but **run the operating point and a dc
sweep as well** — sequence 1 of `stimuli/VMAX2.md` is meaningless in transient
alone, and the whole `above()`-over-`cross()` decision is about non-transient
analyses. Run an **ac** analysis too, on a settled operating point:
`always @(above(...))` has no precedent in `src/models/` outside `VMAX2`, and
this repo has already lost a construct that elaborated, ran dc and transient,
and then died in ac (`symphony_deviations.md` row 3). For the dc *sweep*, set
`tdead_ns = 0` or expect `3'b000` past the first crossing — digital time does
not advance, so the make step cannot complete.
