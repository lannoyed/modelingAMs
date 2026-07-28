# Pitfall history: Connect rules & discipline resolution (Symphony)

The dated entries behind [`connect_rules.md`](connect_rules.md), oldest first — a design
record, **not instructions**. The current rule is the one stated in that file;
everything here is how it got there, including the readings that turned out
wrong. Nothing is ever deleted from this file (a superseded pitfall is marked,
not removed), which is exactly why it does not belong in the agent's hot path:
read it when you are *reconsidering* a rule, not when you are following one.

## 2026-07-01 — REVISE — default to automatic connect modules, not a custom CM
**SUPERSEDES** the earlier "state connectrules explicitly for every boundary /
make the CM explicit when timing-critical" default. Real review feedback on the
`sc_tripler` SC converter model: a hand-declared `connectrules` block plus a
project-specific `l2e_module` (logic->electrical, `transition()`-smoothed) was
built to make the phase-switch boundary "explicit." The reviewer rejected it —
Symphony already provides automatic A2D/D2A/A2R/R2A connect modules for exactly
this boundary, and re-declaring one is redundant surface area, not extra safety.

**New default:**
- Declare digital control/clock/data signals as plain `wire` (not `logic`, not
  `electrical`). Let Symphony's automatic connect module handle the digital<->
  analog resolution.
- Get the finite edge you need for Newton by calling `transition(wire_signal, 0,
  trise, tfall)` **directly inside the analog block of the receiving module**,
  on the digital net itself. The automatic D2A conversion supplies the real value
  `transition()` operates on; no separate connect-module instance is needed to
  own that edge. See `pitfalls/convergence.md`.
- Only reach for an explicit, hand-declared connect module when the boundary
  needs something the automatic CM can't do (e.g., a non-standard resolution
  function across a VHDL-AMS boundary) — and say specifically what that need is,
  rather than declaring one by default "to be explicit."
- This also simplifies parameter flow: `trise`/`tfall` become ordinary switch/
  module parameters (see `pitfalls/parameters.md`) instead of connect-module
  overrides threaded through a `connectrules` mapping.
