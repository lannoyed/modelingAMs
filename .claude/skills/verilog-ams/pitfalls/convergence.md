# Pitfall: Convergence (Symphony Newton solver)

## Symptoms
"No convergence at time X", timestep collapsing to abstol, oscillating iterations.

## Root causes & fixes
- **Hard `if`/discontinuous contributions** -> replace branch selection with
  `transition(sel, td, tr)` or a smooth tanh blend. Newton hates step changes.
- **Unbounded derivatives** (1/x near 0, sqrt of a going-negative arg) -> clamp the
  argument with a smooth floor before the operation.
- **Missing `$discontinuity`** when a switch is unavoidable (diode regions) ->
  announce it with `$discontinuity(0)` so the solver re-evaluates.
- **abstol too tight/loose** -> the standard disciplines inherit Annex D's values
  (`` `CURRENT_ABSTOL`` 1e-12, `` `VOLTAGE_ABSTOL`` 1e-6) and need no local override.
  Setting one means *declaring a project-specific discipline* in `src/disciplines/`,
  with the number justified there. **Never redeclare a standard discipline to retune
  its abstol** — that is a lint error (`std-discipline`), and the repo-local
  `disciplines.vams` that used to do it was deleted on 2026-07-28.
- **Instant transitions on logic->analog** -> call `transition(wire_signal, 0, trise,
  tfall)` directly on the digital `wire` inside the receiving analog block (relying
  on Symphony's automatic D2A conversion) rather than a hard 0/1 step. See the
  2026-07-01 entry in `convergence.history.md` and `pitfalls/connect_rules.md`.

- **A smooth min/max whose knee is narrower than `` `VOLTAGE_ABSTOL``** -> the
  solver steps over it and sees a conductance jump, so the model behaves as the
  hard `min()` it replaced. `eps` is specified in your domain and resolved in the
  solver's; floor it accordingly. This has its own file — `pitfalls/smoothing.md`.
- **An enable that gates the source term but not the rest of the branch** -> a
  "disabled" instance is still whatever else you contributed. Gate the *composed*
  characteristic and the shunt conductance, not just the drive. `generic_vlim_isource`
  gated `isrc` while leaving `gout` wired, so a disabled instance shunted its
  `rout` across the terminals: harmless at a uniform 1 MOhm, a 3e7x collapse of a
  live neighbour once instances on different ranges shared a node.
- **Gating a shunt to zero** -> strands the node with no DC path, which is the one
  job that shunt usually exists to do. Blend to an off-state leakage instead
  (`rout_off`, defaulting well above `rout`): physically it is an open *relay*, a
  higher impedance than the enabled value rather than an infinite one. Both
  endpoints are positive conductances and the blend factor is in [0,1], so
  monotonicity is untouched.
- **A forceable value reaching a contribution unsmoothed** -> a `force` is a step,
  and a step inside `ddt()`'s charge argument differentiates into an impulse
  (1 pF -> 2 pF at 1 V is ~1 A at a 1 ps step). Route every forceable value
  through `transition()` first; they are piecewise constant by construction, which
  is exactly `transition()`'s domain. See `pitfalls/parameters.md`, forceable form.
- **A bound checked only where a value is seeded** -> a `force` at t=5us never
  passes a t=0 guard. Bound divisors and array indices **at the point of use**,
  falling back on the elaboration-time default, so a bad force costs a diagnostic
  and a wrong answer rather than an `Inf` in the Jacobian.

## Elaboration is not evidence
A construct that compiles can still be unusable. A parameter-array lookup moved
into an `analog` block to satisfy one Symphony restriction elaborated cleanly, ran
DC and transient, and then died with an internal error **in AC only**
(`symphony_deviations.md` row 3). Any construct with no precedent in this repo
needs an AC run before you build on it.

## Quick triage order
1. Grep the module for `if (` inside `analog` -> smooth or `$discontinuity` each.
2. Check every division/sqrt/log argument for a reachable zero/negative.
3. Confirm slew/transition on all edges crossing the AMS boundary — and on every
   forceable value that reaches a contribution.
4. Compute each smooth knee's width in volts and compare it to
   `` `VOLTAGE_ABSTOL`` (`pitfalls/smoothing.md`).
5. Check that whatever the enable is meant to disable is *all* gated, and that a
   gated shunt still leaves a DC path.

---
**History:** the dated entries behind these rules — including the corrections,
reversals, and the reproduced Symphony errors — are in
[`convergence.history.md`](convergence.history.md). Read them when reconsidering a rule,
not when applying one.
