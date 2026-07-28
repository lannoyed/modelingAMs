# Strategy — `generic_latch`

> **Reconstructed 2026-07-28** from `src/models/converters/generic_latch.vams`.

## Intent
A level-sensitive SR bistable with a **selectable policy for the illegal S=R=1
input**. The policy is the reason the model exists: S=R=1 is implementation-
defined in real hardware, and a behavioral model that silently picks one
resolution hides the fact that the input was illegal at all.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `s`, `r` | `input` | `wire` | Digital | Set/reset are logic inputs. |
| `q`, `qn` | `output` | `wire` | Digital | Two independent outputs — see below. |

## Analog/digital split
Entirely digital: one `always @(s or r)` for the bistable, one `initial` block
for the guard and the defined power-up state. No `analog` block.

## Composition
None below; intended to be composed *into* a flip-flop or a larger sequential
model.

## Pattern
**Strategy**, on `sr11`: the illegal-state resolution is a swappable policy
(reset-dominant, set-dominant, both-low/NOR, both-high/NAND, hold) selected by
parameter rather than by editing the model. One module covers every latch flavor
a caller might need to stand in for.

## Key structural decision
`q` and `qn` are **two independent registers, not `qn = ~q`**. In every legal
state they are exact complements, but the NOR and NAND illegal states
(`sr11` 2 and 3) are non-complementary by definition — both outputs low, or both
high. Deriving one from the other would make those two policies unrepresentable,
so both outputs are first-class.

## Connect-rule assumption
Automatic A2D at any analog boundary. **Input thresholds and hysteresis are owned
by the A2D connect module, not by this model** — that is a boundary property, and
duplicating it here would put the same decision in two places.

`=== 1` case-equality on both inputs means an unresolved `s` or `r` reads as "not
asserted" and the latch holds. The failure mode is "remember", the safest one for
a memory element.

## Rejected alternatives
- **`qn = ~q`.** See above — it cannot express the non-complementary illegal
  states, which are the whole point of `sr11`.
- **Making S=R=1 an error rather than a policy.** The illegal input is always
  flagged with `$warning` regardless of `sr11`; the parameter picks a *defined*
  value, it does not make the input legal. Refusing to produce any value would
  make the model useless for exploring what a downstream block does when it
  happens.
- **Indeterminate power-up.** A real NOR SR latch powers up indeterminate, but a
  simulator needs a defined start, so `qinit` pins the t=0 state rather than
  propagating `x` through everything downstream. Reset-state is the default as
  the safer of the two.
- **Modelling the S=R=1 → 0,0 deassertion race.** A real latch resolves that
  release through a gate-delay race. This model holds the illegal-state value
  instead — an explicit limitation, not an oversight, since reproducing the race
  needs per-gate delays this behavioral model does not carry.
