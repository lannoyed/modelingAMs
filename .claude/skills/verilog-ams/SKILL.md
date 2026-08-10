---
name: verilog-ams-modeling
description: Use when defining a modeling strategy, implementing a Verilog-AMS (.vams)
  behavioral model, or writing a stimulus plan for an analog/mixed-signal block
  targeting Siemens Questa ADMS / Symphony. Triggers on Verilog-AMS, AMS model,
  electrical discipline, `<+` contributions, connectrules, transition/slew/laplace,
  disciplines.vams, or any request to model an analog or mixed-signal block.
version: 2.4
---

# Verilog-AMS Modeling (Siemens Symphony)

## Scope
Three stages only: STRATEGY -> IMPLEMENTATION -> STIMULI (a written drive plan).
No testbenches, no driver modules, no analysis setups, no verification. See CLAUDE.md.

## When triggered, do this in order
1. Read the repo CLAUDE.md (three-stage output contract + Siemens ground rules).
2. Identify the block class -> read the matching file in `patterns/`.
3. Skim `pitfalls/` for anything relevant (always check `convergence.md`,
   `connect_rules.md`, and `parameters.md`), plus `symphony_deviations.md` if
   the model uses parameter ranges or more than one procedural block. Read the
   rule files, **not** the `*.history.md` files beside them — those are a design
   record, and following a superseded entry out of one is how four model headers
   ended up citing a convention that had been retired for weeks.
4. **Grammar-first trigger.** If the model uses a construct that appears
   nowhere in `src/models/` or `patterns/`, check `references/grammar_bnf.txt`
   before emitting it. "Not in a vetted skeleton" is an objective test;
   "when uncertain" is not, and uncertainty is exactly the signal that fails
   quietly.
5. Produce STRATEGY (`docs/models/<block>.md`), IMPLEMENTATION
   (`src/models/<class>/<block>.vams`), STIMULI (`stimuli/<block>.md`). All three
   are files, and `scripts/check_artifacts.py` fails if any is missing — the
   strategy note was the stage that used to evaporate into the chat transcript.
6. Check what you emitted and fix every error before presenting:
   - `python3 scripts/vams_lint.py <file>.vams` — structural rules
   - `python3 scripts/lrm_cite_check.py <file>.vams` — every LRM citation and
     quote you wrote actually says that, in that clause
   - `python3 scripts/vams_lint.py --docs` — if you touched a skeleton in this
     skill, the same structural rules apply to it
   - `sh scripts/check_all.sh` before handing the work over — there is no CI,
     so this is the whole enforcement story
7. Emit a SKILL-UPDATE candidate (protocol below).

## LRM ground truth — quote-or-grep rule
The normative LRM text lives as verbatim greppable files in `docs/lrm/`
(`INDEX.md` maps topics -> file + PDF page; the formal-syntax BNF annex is at
`references/grammar_bnf.txt`). Populated 2026-07-28 from Accellera Std
**VAMS-2023** (`VAMS-LRM-2023.pdf` at the repo root, 442 pp.) — the text is
there, so there is no excuse for an unverified LRM claim.

- **Never assert an LRM rule from memory.** Either look it up this session, or
  cite a rule in this skill that carries a verbatim LRM quote.
- **Look it up with one command:** `python3 scripts/lrm_lookup.py <term>`. It
  prints a paste-ready citation — clause, printed page, and the text as a
  blockquote — for any keyword, `$task`, or phrase. Paste that under your claim
  and it is already in the form the checker verifies.
- Uncertain whether a construct is legal or where it may appear (analog block
  vs. digital process, contribution context, analog events)? Check
  `references/grammar_bnf.txt` first — the grammar is the compact structural
  truth — then the relevant clause file.
- Distilled notes in this skill are a *map*, not an authority: any
  LRM-derived claim added here must carry the verbatim quote plus clause
  number and revision (e.g. "LRM-2023 §5.6.1"). Quotes can be spot-checked;
  paraphrases can't.
- **The rule is enforced, not trusted.** `python3 scripts/lrm_cite_check.py`
  re-reads every citation in the repo and fails on invented text, on a quote
  that belongs to a different clause, and on a clause number that does not
  exist. What it checks: double-quoted spans on the citation's own line, and
  blockquotes just below it. What it cannot check: paraphrase — so quote when
  the exact wording carries the argument.
- **Spec vs. tool.** If Symphony disagrees with the text, that belongs in
  `symphony_deviations.md`, with the reproduced error and the module that
  produced it — never in a pitfall dressed up as an LRM rule.

## Discipline decision table
**All of these are standard** — LRM-2023 Annex D §D.1 defines them, and they
arrive via `` `include "disciplines.vams"``. None is a house addition; never
redeclare one. `src/disciplines/` is for project-specific disciplines only and
is currently empty (see its README).

| Domain            | Discipline/type | Access    | Use when                              |
|-------------------|-----------------|-----------|---------------------------------------|
| Electrical node   | `electrical`    | V, I      | Conservative KCL/KVL nodes, real pins |
| Digital control   | `wire`          | —         | Clocks, enables, digital codes        |
| Abstract voltage  | `voltage`       | pot V     | Signal-flow, no current loading       |
| Abstract current  | `current`       | flow I    | Signal-flow current sources           |
| Thermal (opt.)    | `thermal`       | Temp,Pwr  | Self-heating / electro-thermal        |

Boundary rule (revised 2026-07-01): default to Symphony's automatic A2D/D2A/A2R/R2A
connect modules for any `electrical`<->`wire` boundary; smooth with `transition(wire_sig,
0, trise, tfall)` directly inside the receiving analog block. Only hand-declare a
project-specific connect module when the boundary needs something the automatic CM
can't provide. See `pitfalls/connect_rules.md`.

## Reusable patterns (`patterns/`)
- `opamp.md`     — op-amps, LDOs, filters (conservative electrical)
- `converter.md` — ADC/DAC, PLL (mixed-signal, sampling, quantization)
- `sensor.md`    — sensors/transducers (physical-domain -> electrical)
- `range_table.md` — one leaf, many decades: an SMU-style range ladder as a
  `case` in a `<leaf>_wrapper` (Factory), driving the leaf by `force`. Read it
  before *reparameterising* a leaf to widen its range — it carries the bijection
  argument for why that cannot work.
Each = strategy notes + vetted module skeleton + stimulus-plan notes.

## Tool nonconformance (`symphony_deviations.md`)
Where Symphony disagrees with the LRM: four confirmed rows today (`from` in an
ANSI header; one `analog` block per module; parameter arrays; calling a plain
`function` from `analog`). Every row carries the reproduced error text and the
module that produced it — **a row without evidence is a hypothesis and does not
justify a code change.** Read it before working around anything that "should" be
legal.

The file also carries a **reverse** table: constructs Symphony accepts that the
LRM does not (`$error` in a digital block; bare `abs`/`min`/`max` outside
`analog`). Those are not workarounds — they are things not to *rely* on.

And one rule that generalises past any row: **elaborating is not evidence a
construct is usable.** Row 3's third failure survived compilation, DC and
transient, then died in AC. A construct with no precedent here needs an AC run.

## Known pitfalls (`pitfalls/`)
Each file states **the current rule only**. Its dated entries — corrections,
reversals, reproduced Symphony errors — live beside it in `<topic>.history.md`.
Read a rule file to follow a rule; read its history only when *reconsidering*
one, which is when that cost is worth paying.

- `convergence.md`  — discontinuity smoothing, abstol, timestep control, gating a
  branch completely, and why elaboration proves nothing
- `smoothing.md`    — smooth min/max: the knee must be resolvable in the
  **solver's** domain (volts), not the one you specified it in; the min-anchored
  form that avoids cancellation; and why composed smooth min/max is
  order-dependent. Read this before writing any limiter or envelope.
- `connect_rules.md`— Symphony CM insertion, discipline resolution, interop
- `units.md`        — dimensional balance in `<+` contributions
- `parameters.md`   — the `generic_*`-vs-not axis that picks a parameter
  strategy, ANSI parameter headers vs. `<BLOCK>_PARAM.vams`, declaration order,
  `localparam` for derived constants, the forceable-parameter form and the four
  rules it carries (seed-and-validate ordering, `always @(*)` sensitivity, the
  `$`-spelled math functions, parent-drives-child by `force`), and why
  `from`/`exclude` belongs in a runtime guard rather than a `#( ... )` list

Rule files carry a soft 250-line cap (`vams_lint.py --docs`, `rule-file-length`).
`parameters.md` hit 486 before the split, roughly 60% of it superseded guidance a
reader had to sequence by date to discount — the warning exists to make the next
one visible while it is still fixable.

## SKILL-UPDATE protocol (the self-upgrade loop)
End every model with exactly one line:

    SKILL-UPDATE: [ADD pattern <class> | ADD pitfall <topic> | REVISE <file>] — <summary>

When the user accepts it:
1. Append the change to the target file under a dated `##` subsection.
2. Add a dated entry to CHANGELOG.md.
3. Never delete a pitfall — mark it `SUPERSEDED (see <ref>)` if it no longer applies.
4. If the delta states an LRM rule, it must include the verbatim quote and
   clause/revision (quote-or-grep rule above); if it is mechanically
   checkable, also propose the check for `scripts/vams_lint.py`.
5. **Sweep the supersession.** A rule does not live in one file. If the delta
   retires a rule, grep the whole repo for the retired wording and update every
   site, then list the files touched on a `SUPERSEDES:` line in the CHANGELOG
   entry. Check these three explicitly, because the 2026-07-28 round missed all
   of them:
   - `CLAUDE.md` — it is in context on *every* turn, so a stale rule here
     outranks the corrected one in a pitfall file that is only read at step 3.
   - `README.md` — the repo's outward-facing statement of the same rules.
   - `src/models/**` **header docstrings** — model headers paraphrase the rules
     they follow, and `lrm_cite_check.py` cannot see paraphrase. Four headers
     were still citing the retired `_top`-vs-sub-module convention, and four
     still claimed `$error` halts the run, weeks after both were corrected.
6. **Record what the delta leaves undone** in `docs/BACKLOG.md`, not in a
   sentence at the bottom of a changelog entry. That is where the port-style
   conversion sat, unfound, until it was swept up by a later audit.

Each conversation compounds: models start from vetted skeletons that grow richer over
time instead of a blank page.
