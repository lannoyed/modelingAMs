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

## Quick triage order
1. Grep the module for `if (` inside `analog` -> smooth or `$discontinuity` each.
2. Check every division/sqrt/log argument for a reachable zero/negative.
3. Confirm slew/transition on all edges crossing the AMS boundary.

---
**History:** the dated entries behind these rules — including the corrections,
reversals, and the reproduced Symphony errors — are in
[`convergence.history.md`](convergence.history.md). Read them when reconsidering a rule,
not when applying one.
