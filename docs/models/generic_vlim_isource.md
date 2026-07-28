# Strategy — `generic_vlim_isource`

> **Reconstructed 2026-07-28** from `src/models/analog/generic_vlim_isource.vams`.
> This model is the one case where little was lost: its header docstring was
> already a strategy note living in the wrong file, and most of what follows is
> that reasoning moved to where the contract says it belongs.

## Intent
A compliance-limited current source: deliver `iset` out of `p` while the terminal
voltage stays inside `[vlim_lo : vlim_hi]`, and behave as a voltage source at the
rail with output resistance `rcomp` once the load would push it past. The
standard SMU / bias-source / stimulator output-stage behavior.

## Ports & conservation
| Port | Direction | Discipline | Conservation | Why |
|------|-----------|------------|--------------|-----|
| `p`, `n` | `inout` | `electrical` | **Conservative** | The whole point is what happens when an external load fights the source. That negotiation is KCL at the terminal; a signal-flow output could not express compliance at all. |
| `en` | `input` | `wire` | Digital | Enable is a logic decision. |

## Analog/digital split
One `analog` block, one `initial` guard block — same forced split as
`generic_switch`. Everything physical is continuous-time: there is no sampling,
no clock, and no event-domain behavior in this model.

## Composition
None. It is a leaf primitive. `rout`, `rcomp` and `cout` are lumped elements
contributed directly rather than instantiated sub-models — a one-line resistor
does not earn a module.

## Pattern
Not a named software pattern; the governing idea is **envelope selection**. The
characteristic is the lower envelope of the flat current-source line and the
upper-rail regulator line, then the upper envelope of that with the lower-rail
line. Selecting an envelope rather than clipping a value is what makes the
compliance region a real regulator with finite output impedance instead of a
numerically flat ceiling.

The **translation**: `rcomp` is how stiff the source is once it hits its
compliance limit. Small `rcomp` means the rail holds firm as load increases;
large `rcomp` means the output sags as soon as compliance engages.

## Connect-rule assumption
Automatic D2A on `en`, smoothed with `transition()` at the point of use.
`en === 1` falls through to off on x/z — an unresolved digital side must never
silently energize an output stage.

## Rejected alternatives
- **Compute the current, then clip it with an `if`.** The single most common
  cause of "no convergence at time X" in this class of model, and the reason the
  envelope formulation exists.
- **`min()`/`max()` instead of smooth min/max.** Same discontinuity in the
  derivative, just spelled differently.
- **A softplus or log-sum-exp blend.** Smooth, but brings `exp()` overflow. The
  `0.5*(a + b ± sqrt((a-b)² + ε²))` form has a bounded first derivative
  everywhere and a radicand that is strictly positive by construction.
- **Folding the delivered current back toward zero above the limit.** Tempting —
  it looks like protection — but it creates a negative-conductance segment, hence
  multiple DC solutions and a Newton iteration that ping-pongs between them. The
  chosen characteristic is monotone non-increasing, so there is exactly one
  solution for any load. **This is the single most important decision in the
  model.**
- **A voltage-domain knee** (`tanh((V-vlim)/vknee)`, the usual idiom). Leaks a
  current into the constant-current region that has nothing to do with the
  programmed current — tolerable at 1 A, fatal at 1 nA. Smoothing is specified in
  the *current* domain and scaled to `|iset|`, so the model behaves identically
  across ten decades.
- **`$discontinuity`.** Deliberately absent: nothing in this model steps, so
  announcing one would only cost the solver a pointless re-evaluation.
