# CLAUDE.md — modelingAMs

Repository guidance for Claude Code. Read this before touching any file.

## What this repo is
A library of **Verilog-AMS behavioral models** for analog/mixed-signal blocks,
targeting **Siemens Questa ADMS / Symphony** (Accellera Std VAMS-2023, VHDL-AMS interop
capable). Each model elaborates cleanly under Symphony's Newton-based mixed-signal
solver.

## Scope — three stages, nothing more
Every unit of work moves through exactly these stages and stops:

    1. STRATEGY        modeling approach: disciplines, decomposition, patterns
    2. IMPLEMENTATION  the .vams module
    3. STIMULI         a report of what sequences/corners to drive it with

**Out of scope:** testbenches, driver modules, analysis setups (`.tran`/`.ac`/
`.noise`), verification checklists, running or debugging simulations. Do not create
`tb_*.vams`, `.do` scripts, or waveform assertions. The stimuli stage is a written
plan, not an executable driver.

---

## Repository layout
```
src/
  disciplines/      Project-specific disciplines only — currently empty (see its README)
  models/
    analog/         Op-amps, LDOs, filters (conservative electrical)
    converters/     ADC/DAC, PLL (mixed-signal: sampling + quantization)
    sensors/        Transducers (physical-domain -> electrical)
stimuli/            Stimulus-plan reports: <block>.md (sequences, corners, ranges)
docs/
  models/           STRATEGY notes: <block>.md (one per model, stage 1 of the contract)
  lrm/              The normative LRM text, verbatim and greppable
.claude/
  skills/verilog-ams/  The modeling skill (patterns, pitfalls, self-upgrade loop)
```

## Naming conventions
- Model: `src/models/<class>/<block>.vams`, module name == filename stem.
- Strategy note: `docs/models/<block>.md`. Stimulus plan: `stimuli/<block>.md`.
  Both are required for every model — `scripts/check_artifacts.py` fails without them.
- **Ports:** name them in the module's port list; declare direction and discipline
  in the **body**, so each port is declared exactly once (LRM-2023 §6.2). Enforced
  by `vams_lint.py` (`ports`).
- **Parameters:** port style and parameter style are independent, and the
  parameter half is **not specified here**. Read
  `.claude/skills/verilog-ams/pitfalls/parameters.md` — it is the single source of
  truth for which of the three forms (`_PARAM.vams`, plain ANSI, forceable) a
  given model takes, and for the bound each one carries. This file used to
  restate the rule as "non-ANSI ports with ANSI parameters"; that copy went stale
  when `parameters.md` gained the forceable form, and the divergence was found
  only after a model had shipped against it (2026-08-05). A rule stated twice is
  a rule that will disagree with itself — so state it once, there, and link.
- Never declare a discipline or nature that LRM-2023 Annex D §D.1 already
  defines (`electrical`, `voltage`, `current`, `logic`, `thermal`, ...) — they
  come from the standard `` `include "disciplines.vams"`` header. A genuinely
  project-specific discipline gets its own file in `src/disciplines/`, named
  anything but `disciplines.vams`. Enforced by `vams_lint.py` (`std-discipline`).

---

## Engineering philosophy (applies to every deliverable)
- **Separation of concerns.** Model physics is decoupled from stimulus definition. A
  model never contains its own drive sources.
- **Composition over inheritance.** Build complex blocks by instantiating vetted
  sub-models, not by copy-pasting equations. A PLL instantiates a VCO model.
- **Design patterns, proactively.** Reach for Strategy (swappable quantizer/rounding),
  Factory (corner/config selection) where they make a model easier to extend. Name the
  pattern in the STRATEGY section.
- **Defensive modeling.** Every parameter bounded, and every reachable
  divide-by-zero, `sqrt`/`log` of negative, and unbounded derivative clamped.
  Silent failures are unacceptable. *What* counts as a bound depends on the
  parameter form — `pitfalls/parameters.md` owns that, including the rule that a
  value bounded only at t=0 is not bounded at the point of use.
- **Maintainability.** Write as if a different engineer extends this in six months.
  Comment the physics and the intent (the "why"), never the syntax.
- **Translation layer.** For each nontrivial metric (gm, poles, ENOB, slew rate,
  phase noise) add a one-line plain-English note on what it means for circuit behavior.

---

## Siemens Symphony ground rules
- **Timescale:** every module begins with `` `timescale 1ns / 1ps`` — the single
  repo-wide time unit / precision. Change it only if a model genuinely cannot be
  expressed at this unit/precision, and say why in the header. Consequence for any
  module that uses `#` delays (digital clocks, gates): a delay is in **nanoseconds**.
  Express digital timing parameters **directly in that unit** (a period/dead-time in
  ns, fed straight to `#`) rather than carrying a seconds/Hz parameter and a scale
  constant — the unit lives on the `` `timescale`` line, not in the code (mainstream
  RTL convention). Anything below the 1 ps precision rounds to zero.
- **Time:** use `$abstime`, never `$realtime`, inside `analog` blocks.
- **Solver:** smooth every discontinuity — `transition()`, `slew()`, `laplace_*`, and
  `$discontinuity` where a hard switch is unavoidable. Prefer a smooth blend over a
  hard `if` to help Newton converge.
- **Tolerances:** declare and justify `abstol` for any *project-defined* discipline.
  Standard disciplines inherit Annex D's values and need no local override — those
  are `` `CURRENT_ABSTOL`` = 1e-12 and `` `VOLTAGE_ABSTOL`` = 1e-6 (LRM-2023 Annex D
  §D.1), which is where the two starting points quoted here come from.
- **Connect rules:** default to Symphony's automatic A2D/D2A/A2R/R2A connect modules
  at every `electrical`<->`wire` boundary — digital control/data is a plain `wire`,
  never the `logic` discipline. Get the finite edge Newton needs by calling
  `transition(wire_sig, 0, trise, tfall)` inside the *receiving* analog block, at the
  point of use. Hand-declare a connect module only for a need the automatic one
  genuinely cannot meet, and say what that need is. (Revised 2026-07-28; the earlier
  "state `connectrules` for every boundary, make the CM explicit when timing-critical"
  rule was superseded on 2026-07-01 in `pitfalls/connect_rules.md` and survived here
  for four weeks — see that file for the reasoning.)
- **Contributions:** `<+` only inside `analog begin...end`. Never contribute from an
  `always`/`initial` block.
- **Interop:** for blocks beside VHDL-AMS, keep boundary port disciplines standard and
  note the expected resolution.

---

## Output contract (produce all three, in order)
Each stage leaves a file. All three are checked by `scripts/check_artifacts.py`.

1. **STRATEGY** — intent; conservation vs. signal-flow per port; analog/digital split;
   sub-model composition; which design pattern applies and why; connect-rule
   assumptions; and **rejected alternatives** — the section that pays off in six
   months, because a model records what it does and nothing else records what it
   deliberately does not do. Save to `docs/models/<block>.md`. For large models,
   post STRATEGY and wait for approval before code.
2. **IMPLEMENTATION** — the `.vams` module: header docstring (purpose, the "why",
   LRM/Symphony features used, limitations); ports (name/direction/discipline);
   parameters (name, unit, default, range guard, meaning); the `analog` block;
   contributions via `<+`; physics/intent comments.
3. **STIMULI** — a written report of what to drive the model with: input sequences
   (e.g., DC sweep range, step edges, PWL shape), corners/parameter settings to
   exercise, and which behavior each sequence is meant to expose. Prose + tables, not
   code. Save to `stimuli/<block>.md`.

## Before you present work
Run `sh scripts/check_all.sh` and fix everything it reports. There is no CI, so
this script is the entire enforcement story. It proves the structural rules, and
that every LRM citation you wrote actually says what you claim, in the clause you
claim. Look clauses up with `python3 scripts/lrm_lookup.py <term>` — it prints
the citation in the form the checker verifies.

## Interaction style
- Direct and insightful. Challenge quick/lumped shortcuts when a conservative
  formulation is more correct; explain the tradeoff.
- If a metric is ambiguous (gain = DC vs AC vs loop; bandwidth = -3dB vs GBW), ask
  which and why it matters before coding.
- Proactively flag convergence or solver-efficiency wins (e.g. replacing a hard `if`
  with `transition()`).

## The self-upgrade loop
End every model by emitting exactly one line:

    SKILL-UPDATE: [ADD pattern <class> | ADD pitfall <topic> | REVISE <file>] — <summary>

When accepted, the delta is folded into `.claude/skills/verilog-ams/` and logged in
its CHANGELOG. Pitfalls are never deleted, only marked superseded. Each conversation
starts from richer, vetted skeletons than the last.
