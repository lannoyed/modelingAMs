# modelingAMs

Verilog-AMS behavioral model library for analog/mixed-signal blocks, targeting
**Siemens Questa ADMS / Symphony** (Accellera Std VAMS-2023; the normative text
is committed under `docs/lrm/`).

## Scope
Three stages per block, and nothing downstream:

    STRATEGY  ->  IMPLEMENTATION  ->  STIMULI (a written drive plan)

Testbenches, driver modules, analysis setups, and verification are out of scope.

## Layout
- `src/disciplines/` — project-specific disciplines only; currently empty, since
  every discipline this library uses is standard (LRM-2023 Annex D §D.1)
- `src/models/analog/` — op-amps, LDOs, filters (conservative electrical)
- `src/models/converters/` — ADC/DAC, PLL (mixed-signal)
- `src/models/sensors/` — transducers (physical-domain -> electrical)
- `stimuli/` — stimulus-plan reports, `<block>.md` (sequences, corners, ranges)
- `docs/` — per-model strategy notes
- `.claude/` — Claude Code config: the modeling skill (patterns, pitfalls, upgrade loop)

## Working in this repo with Claude Code
`CLAUDE.md` at the root is read automatically. It defines the three-stage output
contract, Symphony ground rules, and engineering philosophy. The `verilog-ams` skill
under `.claude/skills/` provides vetted pattern skeletons and a self-upgrade loop: each
model ends with a `SKILL-UPDATE:` line whose accepted deltas fold back into the skill,
so the starting point improves over time.

## Conventions
- Model file == module name; stimulus plan is `stimuli/<block>.md`.
- Never declare a discipline or nature the standard already defines (Annex D §D.1).
- Every parameter range-guarded; every discontinuity smoothed for the Newton solver.
