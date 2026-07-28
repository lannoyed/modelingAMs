# Strategy — `generic_switch`

> **Reconstructed 2026-07-28** from `src/models/converters/generic_switch.vams`
> and the skill's dated entries, not from the original modelling session. The
> Rejected-alternatives section is the part that cannot be honestly rebuilt: what
> is recorded there was recovered from decisions visible in the code and the
> CHANGELOG. Alternatives considered and dropped without leaving a trace are gone.

## Intent
One reusable controlled switch: a digital control net selects between an on and
an off **conductance**, and the commutation edge is owned by `transition()`.
Every controlled switch in an SC converter, mux, or sample gate needs exactly
this, so the library carries one primitive instead of per-site copy-pasted
conductance equations.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `p`, `n` | `inout` | `electrical` | **Conservative** | The switch carries real current and loads both nodes; KCL has to hold through it. A signal-flow port would let charge appear from nowhere, which is fatal in an SC network whose whole behavior is charge redistribution. |
| `ctrl` | `input` | `wire` | Digital | A gate drive is a logic decision, not a continuous quantity. |

## Analog/digital split
One `analog` block for the contribution, one plain `initial` block for the
parameter guard. Nothing else. The split is forced: Symphony accepts exactly one
`analog` block per module (`symphony_deviations.md` row 2), so the guard cannot
live in a second one, and `@(initial_step)` inside the single block would
entangle a diagnostic with the physics.

## Composition
None — this *is* the primitive other models compose. `sc_tripler_top` instantiates
it eight times. It deliberately carries no knowledge of what instantiates it: the
`tier` field that once existed for traceability against a converter's
switch-stress table never reached an `<+` contribution and was dropped as dead
weight on every instance.

## Pattern
**Strategy**, on `ron`. Setting `ron` to a very small value isolates the
slow-switching-limit (SSL) asymptote of a converter built from these; raising it
brings in the fast-switching limit (FSL). Same equation, no branching, no second
code path — the corner is explored by parameter, not by `if`.

## Connect-rule assumption
Symphony's **automatic D2A** connect module resolves `ctrl` at the boundary; no
project-specific connect module is declared. `transition()` is called at the
point of use, inside this module's analog block, on the conductance target
rather than on the raw digital signal — so the smoothed quantity is the value
that actually enters the contribution. `ctrl === 1` case-equality means an
unresolved x/z reads as off, which is the safe failure direction for a switch.

## Rejected alternatives
- **Hard `if (ctrl) ... else ...` on the conductance.** The obvious form, and the
  reason this class of model fails to converge: Newton sees a step. `transition()`
  gives it a bounded derivative instead.
- **Smoothing the digital signal, then choosing conductance from it.** Puts the
  smoothing one step too early — the quantity entering the contribution still
  jumps. Smooth the value you contribute.
- **A hand-declared connect module owning the edge.** Built once for the
  `sc_tripler` review and rejected: Symphony's automatic CM already covers this
  boundary, so a project-specific one is redundant surface area, not extra
  safety (`connect_rules.history.md`, 2026-07-01).
- **A `tier` parameter for switch-stress traceability.** Never fed an equation.
  Tier naming lives in the *caller's* parameter names (`ron_tier1/2/3`) instead.
