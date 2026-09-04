# Stimulus Plan — `VMAX2_DIODE`

Written plan only — no testbench, no `.do` scripts, no driver module. Sequences,
corners, and what each is meant to expose.

Two things separate this plan from `stimuli/VMAX2_SMOOTH.md`: the reverse
direction is now a first-class subject (sequence 3 is the reason the model
exists), and `vfwd`/`vknee` are a *coupled* pair rather than one knob, so the
sweeps are two-dimensional in places.

## Ports to drive

| Port | Kind | Not supplied by the model |
|---|---|---|
| `INPUT1`, `INPUT2` | electrical (conservative) | the two sources and their source impedance |
| `VMAX` | electrical (conservative) | the load, **and hold-up capacitance — required for sequence 3**, which is the only way to bias `VMAX` above an input |
| `VINT` | electrical (conservative) | the bias rail; `iq` is drawn from whatever the stimulus puts here |
| `GND` | electrical (conservative) | the return for `iq` only |

No digital ports. Baseline unless a sequence says otherwise: stiff sources
(≤ 10 mΩ), a resistive load on `VMAX`, `GND` at 0 V, and the defaults
`ron` = 56 mΩ, `roff` = 100 MΩ, `vfwd` = 25 mV, `vknee` = 1 mV, `iq` = 300 µA.

## Core sequences

1. **The junction characteristic, one branch at a time.** Tie `INPUT2` low enough
   to be permanently blocked, then sweep `V(INPUT1,VMAX)` from −1 V to +200 mV
   with steps below `` `VOLTAGE_ABSTOL`` (≤ 1 µV) through the knee. Plot `I` on a
   **log** axis against `vd`. Expected, and each is a specific claim to falsify:

   | Region | Expectation |
   |---|---|
   | `vd` ≪ `vfwd` | straight line on the log axis, `vknee` volts per e-fold — this is the diode exponential, and its slope is the check that `vknee` really is `n·V_T` |
   | `vd` = 0 | `I` = 0 **exactly** (bit-exact zero, not "small") — the `SP0` subtraction |
   | `vd` ≫ `vfwd` | ohmic, slope `gon`, intercept `vfwd` |
   | `vd` ≪ 0 | `goff·vd − Is`, i.e. `roff` leakage plus the saturation current |

   Extract `Is` from the subthreshold intercept and check it against
   `(gon − goff)·vknee·e^(−vfwd/vknee)` = **248 fA** at the defaults.

2. **Monotonicity — the property the whole formulation exists for.** From the
   same sweep, plot `dI/dvd` and confirm it stays strictly inside
   (`goff`, `gon`) = (10 nS, 17.86 S) with **no negative excursion anywhere**.
   Repeat at `vfwd`/`vknee` ∈ {0, 1, 2, 3, 5, 25} — the integrated form must be
   monotone at *every* ratio, including `vfwd` = 0.

   Then, as a deliberate contrast, build the rejected product form
   `I <+ vd·(goff + (gon−goff)·½(1+tanh((vd−vfwd)/vknee)))` and run the same
   extraction. It must reproduce the fold-back table:

   | `vfwd`/`vknee` | 0 | 1 | 2 | 3 | 5 | ≥ 6 |
   |---|---|---|---|---|---|---|
   | min `dI/dvd` [S] | −1.783 | −0.310 | −0.0439 | −0.0060 | −0.0001 | monotone |

   A rejected alternative that is never measured is an assertion. This is the one
   sequence that turns it into a result.

3. **Back-feed blocking — the reason this model exists.** Put a hold-up capacitor
   on `VMAX`, charge it to 3.3 V, hold `INPUT2` at 3.0 V, then collapse `INPUT1`
   from 3.3 V to 0 V. Measure the current into `INPUT2`.
   - `VMAX2_DIODE`: **~3 nA** (`roff` leakage; path 2 reverse biased by 300 mV).
   - `VMAX2_SMOOTH`, same stimulus: **~5.36 A** — its differential blend sees
     `dv` = −3 V and turns path 2 fully on into the source.

   Run both models side by side; the nine-decade gap *is* the deliverable. Then
   sweep the collapse rate and the hold-up capacitance: this model has no reverse
   recovery, so the blocked current must stay flat at the leakage floor no matter
   how fast the collapse is. That flatness is simultaneously the correct result
   and the documented limitation — a real junction would show a `Qrr` spike here,
   and its absence is what tells you this model cannot be used to size one.

4. **Dropout, and the subthreshold reading hazard.** `INPUT1` = 3.4 V,
   `INPUT2` = 3.3 V, sweep the load on `VMAX` over 0 → 1 A:

   | `Iload` | drop below `V1` | `vfwd + Iload·ron` |
   |---|---|---|
   | 0 | 8.125 mV | — |
   | 1 µA | 15.211 mV | — |
   | 100 mA | 30.596 mV | 30.600 mV |
   | 1 A | 81.000 mV | 81.000 mV |

   The point of the first two rows: **unloaded, the drop is 8.1 mV, not `vfwd` =
   25 mV.** A junction passing only nanoamps sits far below its threshold. Confirm
   it follows `vfwd − vknee·ln(gon·vknee/I_leak)` by varying `roff` (which sets
   the leakage the conducting branch must supply) and watching the unloaded drop
   move logarithmically. If this is read as a bug, the model gets "fixed" into
   something wrong.

5. **Load sharing past the crossover.** Same setup, push the load past
   `(V1 − V2)/ron` = 1.786 A and measure the split:

   | `Iload` | from `INPUT2` |
   |---|---|
   | 1.0 A | 0.00 % |
   | 1.786 A | 0.49 % |
   | 2.0 A | 5.36 % |
   | 3.0 A | 20.24 % |

   Then repeat at `V1 − V2` ∈ {10 mV, 100 mV, 1 V} and confirm the crossover
   tracks `(V1−V2)/ron`. Run `VMAX2_SMOOTH` on the same stimulus for contrast: its
   selection is exclusive, so `VMAX` simply droops further on one input and
   `INPUT2` never contributes. **Decide which behaviour your silicon has before
   reading either result** — this is a genuine behavioural fork, not a modelling
   artefact on either side.

6. **The `vfwd` = 0 corner: where the advantage disappears.** Sweep `vfwd` from
   25 mV down to 0 and, at each value, measure the peak reverse current into the
   lower input while sweeping the differential over ±50 mV unloaded.
   At `vfwd` = 25 mV it is **0.43 nA** (pure `roff` leakage, no peak at all);
   at `vfwd` = 0 it rises to the same order as `VMAX2_SMOOTH`'s **2.0 mA**.
   Exposes that reverse blocking is a property of the **threshold**, not of the
   per-branch topology alone — and confirms the `$warning` fires below
   6·`vknee`, reporting the `Is` that explains why.

7. **`VMAX` ≤ max(`INPUT`) as a structural guarantee.** Sweep both inputs
   independently over a 2-D grid (each 0 → 5 V, 50 mV steps), unloaded and with a
   passive load, and assert `V(VMAX) ≤ max(V1,V2) + `` `VOLTAGE_ABSTOL`` at every
   point. Zero violations expected, at every `vfwd`/`vknee` corner.
   Then remove the `SP0` subtraction and re-run at `vfwd` = 0: `VMAX` must exceed
   `V1` by **+16.41 mV**, reproducing the failure that motivates the term. Again —
   measure the rejected form, don't just assert it.

8. **The configuration axis.** Run sequences 1, 4 and 5 at each of:

   | Configuration | `vfwd` | `vknee` | expected `Is` |
   |---|---|---|---|
   | Ideal-diode controller (default) | 25 mV | 1 mV | 248 fA |
   | Silicon PN | 700 mV | 26 mV | 942 fA |
   | Schottky | 300 mV | 26 mV | 4.53 µA |

   Exposes the Strategy axis: one parameter pair moves the block from an active
   OR-ing controller to a real junction, with `Is` following automatically. The
   Schottky row must show its microamp leakage floor **dominating `roff`** in
   sequence 1's reverse region — that is correct physics, and it is why the guard
   reports `Is` instead of rejecting it.

9. **Every analysis, same answer.** Operating point, dc sweep, transient to steady
   state, and ac about each point, for all three orderings (`INPUT1` higher,
   `INPUT2` higher, equal). All must agree. The ac run is not optional here:
   `limexp()` has no precedent in this repository, and `pitfalls/convergence.md`
   records a construct that passed elaboration, dc and transient and then died in
   ac only. **Run ac before anything is built on this model.**

10. **`iq` and the quiescent budget.** Sweep `VINT`; `I(VINT)` must be flat at
    `iq`, independent of `VINT`, the inputs and the load. Also run `iq` = 0. For
    the silicon/Schottky configurations set `iq` = 0 deliberately — a passive
    diode-OR has no controller supply, and carrying 300 µA there would be wrong.

## Corners to cross with the sequences

| Parameter | Values | What it is meant to expose |
|---|---|---|
| `vfwd` | 0, 5 m, **25 m**, 300 m, 700 m | the configuration axis, and the blocking-vs-threshold result (seq. 6, 8) |
| `vknee` | 10 µ (floor), 100 µ, **1 m**, 26 m | knee resolution; the `$error` and clamp at the floor |
| `vfwd`/`vknee` | 0, 1, 2, 3, 5, 6, 25 | the fold-back table — product form vs. integrated (seq. 2) |
| `ron` | 5.6 m, **56 m**, 560 m | dropout scaling and the load-sharing crossover (seq. 4, 5) |
| `roff` | 1 M, **100 M**, 1 G | the reverse floor, and the unloaded subthreshold drop (seq. 4) |
| `iq` | **0**, 300 µ | passive diode-OR vs. active controller (seq. 10) |
| Hold-up C on `VMAX` | 1 µ … 1 m | back-feed energy available (seq. 3) |
| `Iload` | 0 … 3 A | dropout, then load sharing past `(V1−V2)/ron` (seq. 4, 5) |

## What this plan deliberately does not exercise

- **Reverse recovery / `Qrr`.** Not modelled — there is no junction capacitance
  and no `ddt()` charge term. Sequence 3 measures its *absence* so the limitation
  is a number rather than a sentence; it does not test recovery behaviour.
- **Temperature.** `vknee` is a fixed parameter, not `$vt($temperature)`, and `Is`
  carries no `XTI`/`Eg` law. A thermal sweep would return the same curve and prove
  nothing.
- **Selection state.** There is none, and near the crossover no single input is
  selected. Nothing to observe.
- **Chatter and hysteresis.** No state, as with `VMAX2_SMOOTH`. That study belongs
  to `stimuli/VMAX2.md` sequence 4.
- **UVLO / start-up.** `VINT` is an independent bias rail here.
