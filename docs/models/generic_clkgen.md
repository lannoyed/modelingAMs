# Strategy — `generic_clkgen`

> **Reconstructed 2026-07-28** from `src/models/converters/generic_clkgen.vams`.
> Alternatives dropped without leaving a trace in the code or CHANGELOG are gone.

## Intent
An enable-gated square wave on a digital net. Every clocked mixed-signal block —
SC converter, ADC sampler, PLL reference, non-overlap generator — needs one, and
`sc_tripler_top` deliberately contains no drive source of its own, so the drive
source has to be a vetted model rather than per-testbench improvisation.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `en` | `input` | `wire` | Digital | Gating is a logic decision. |
| `clk` | `output` | `wire` (`reg`-driven) | Digital | The output is a logic waveform. It is emitted raw, with ideal edges. |

No electrical ports at all, and no `analog` block — which is the model's central
claim, not an omission.

## Analog/digital split
**Entirely digital.** This is the biggest efficiency and convergence decision in
the model: the clock is produced in the event-driven kernel by an `always` block
with `#` delays, never as an analog contribution. An analog square-wave source
would force Newton to integrate a stiff, fast-switching continuous node every
cycle. A digital clock costs the analog solver one breakpoint per edge and
nothing else.

The **translation**: an analog clock makes every cycle a numerical integration
problem; a digital clock makes it a scheduling event. On a long transient that is
the difference between hours and minutes.

## Composition
None below it; composed *above* by pairing with `generic_sr_nonoverlap` to give
`sc_tripler_top` the externally-supplied `phi1`/`phi2` it requires.

## Pattern
None named. The design rule that matters is **edge ownership**: this module owns
period, duty and gating, and nothing else. The finite rise/fall that Newton needs
at an analog boundary is applied by the *consumer* via `transition()`. Shaping
the edge here as well would double-smooth it.

## Connect-rule assumption
Automatic D2A wherever `clk` reaches an analog consumer — which is why edge
shaping belongs to that consumer. `en === 1` case-equality parks the clock at a
clean low on x/z, the same "not a clean 1 means off" failure direction as
`generic_switch`.

## Timing units
`tperiod` is in **nanoseconds**, the repo-wide `` `timescale`` unit, fed straight
to `#`. No seconds-or-Hz parameter and no scale constant: the unit lives on the
`` `timescale`` line, which is mainstream RTL convention. Edge placement quantizes
to the 1 ps precision floor — about 0.1% of the period for a 1 GHz clock, and the
floor on usable clock resolution.

## Rejected alternatives
- **An analog square-wave source.** See the split above; this is the decision the
  model exists to embody.
- **A self-referential net oscillator** (`assign #d clk = ~clk & en;`). Rejected
  with a reproduced reason: a net cannot be seeded, so `clk` latches at `x`
  forever when `en` is high at t=0 (`~x & 1` is `x`). `reg` + `always` with
  `initial clk = 0` is what makes a free-running clock actually start.
- **A seconds-valued period with a `1e-9` scale constant.** Puts the unit in the
  code instead of on the `` `timescale`` line, and is exactly the bug that sat in
  the ADC pattern skeleton until 2026-07-28.
- **Pre-shaped edges on the output.** Double-smoothing; see edge ownership.
- **Disable taking effect mid-period.** The `#` delays are blocking, so a disable
  lands at the end of the current period. The idle state is therefore always a
  clean low and never a truncated pulse — a deliberate trade of promptness for a
  defined output.
