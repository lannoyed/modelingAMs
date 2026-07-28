# Pitfall: Connect rules & discipline resolution (Symphony)

## Rules
- Default to Symphony's built-in **automatic connect modules (A2D/D2A/A2R/R2A)**
  for digital<->analog boundaries. Don't declare a project-specific `connectrules`
  block or hand-roll a connect module unless a boundary needs an edge shape or
  behavior the automatic CM genuinely can't provide — see the 2026-07-01 revision
  the 2026-07-01 entry in `connect_rules.history.md` for why the earlier "always
  state connectrules explicitly" default was superseded.
- Digital control/data signals are plain `wire`, not the `logic` discipline —
  see 2026-07-01 revision.
- Never `<+` contribute from an `always`/`initial` block — event context only.
- `V()` read in an `always` block is a *sampled* value at that event, not continuous.
  Fine for ADCs, wrong for feedback.

## Discipline resolution
- Ground the design in a single disciplines.vams; don't redeclare `electrical`.
- For VHDL-AMS interop, keep boundary port disciplines standard and note the expected
  resolution so the cross-language CM matches.

## Fast check
- Every digital `wire` feeding an analog expression: is it going through
  `transition()` (directly, relying on the automatic D2A conversion) so Newton
  sees a finite edge, not a step? If not, add it.

---
**History:** the dated entries behind these rules — including the corrections,
reversals, and the reproduced Symphony errors — are in
[`connect_rules.history.md`](connect_rules.history.md). Read them when reconsidering a rule,
not when applying one.
