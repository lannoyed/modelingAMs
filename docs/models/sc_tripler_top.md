# Strategy — `sc_tripler_top`

> **Reconstructed 2026-07-28** from `src/models/converters/sc_tripler_top.vams`
> and `sc_tripler_top_PARAM.vams`. Like `generic_vlim_isource`, most of this was
> already written in the header docstring; what follows moves it to where the
> output contract says it belongs.

## Intent
A two-flying-capacitor series-parallel switched-capacitor converter, 1:3 step-up
(ideal `Vout = 3*Vin`). Built as the **physical netlist**, not as an algebraic
transfer function.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `vin`, `vout`, `gnd` | `inout` | `electrical` | **Conservative** | Charge redistribution *is* the behavior. Every node in the charge-transfer path has to obey KCL or the converter's output impedance is meaningless. |
| `phi1`, `phi2` | `input` | `wire` | Digital | Clock phases, driven entirely externally. |

Internal `electrical` nodes `c1_top`, `c1_bot`, `c2_top`, `c2_bot`, `n2` complete
the netlist.

## Analog/digital split
One `analog` block holding only the two flying-cap contributions
(`I <+ C*ddt(V)`). Everything switching lives inside the eight `generic_switch`
instances. A one-line capacitor primitive does not earn its own sub-module; a
switch, instantiated eight times with three distinct parameterisations, does.

## Composition
Eight `generic_switch` instances — the composition-over-copy-paste rule in its
strongest form. The alternative was eight copy-pasted conductance equations, each
of which would need the same convergence treatment applied consistently by hand.

## Pattern
- **Strategy**, inherited from `generic_switch`'s `ron`: a small `ron` isolates
  the SSL asymptote, a larger one brings in FSL. Same equation, no branching.
- **Factory-style tier selection**: one `ron_tier1/2/3` parameter per
  voltage-stress tier rather than eight independent per-switch parameters,
  mirroring the netlist's own three-tier structure. The tiering lives in *this*
  module's parameter naming and instantiation choices; `generic_switch` carries
  no tier concept.

Stress tiers, worst case in phi2: tier 1 (≤ Vin) S1a/S1b/S2a/S2b; tier 2 (≤ 2Vin)
S3a/S3b/S4a; tier 3 (≤ 3Vin) S4b.

## Parameter strategy
This module is **not** `generic_*`, so it is the SPICE-facing side of the
substitution boundary: it stands in for a subcircuit that hands over no
parameters, and therefore owns a complete set in `sc_tripler_top_PARAM.vams`,
`` `include``d in the body with `from (0:inf)` on every line. `c1`/`c2` — the only
parameters this module reads in its own contributions — get elaboration-time
bounding that way. The `ron_tier*`, `roff`, `trise`, `tfall` parameters are pure
passthrough into `generic_switch`, which guards them itself at runtime.

## Connect-rule assumption
Automatic D2A, resolved inside each `generic_switch` instance rather than here.
No project-specific connect module anywhere in this hierarchy.

## Rejected alternatives
- **An averaged model** (`Vout = N*Vin - Iout*R_out`, with `R_out` from SSL/FSL
  formulas). Rejected as the central design decision: it is a second,
  independently-maintained expression of the same physics, and it drifts from the
  netlist the moment a cap size or an `ron` changes without someone re-deriving
  the formula by hand. Output impedance and its SSL/FSL corner should **emerge**
  from a transient `fsw` × `Iload` sweep in the STIMULI stage. The model stays
  correct by construction when the topology changes.
- **An internal non-overlap generator.** Separation of concerns — a model
  contains no drive source — and it keeps a deliberate phase-overlap
  (shoot-through) corner *reachable* from the stimulus stage instead of
  architected away.
- **A convenience output reservoir cap and load.** Both live outside this model.
  `vout` here is the series-stack summing node, not a regulated rail; adding a
  cap because a real board usually has one nearby would quietly change what the
  model means.
- **Eight per-switch `ron` parameters.** Rejected in favour of three tier
  parameters, which is what the topology actually has.
