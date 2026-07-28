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
- `src/models/INDEX.md` — generated index: every model's ports, parameters and kind
- `docs/BACKLOG.md` — known drift and deferred work, with why each item waits
- `stimuli/` — stimulus-plan reports, `<block>.md` (sequences, corners, ranges)
- `docs/models/` — per-model STRATEGY notes, `<block>.md` (stage 1 of the contract)
- `docs/lrm/` — the normative LRM text, verbatim and greppable
- `.claude/` — Claude Code config: the modeling skill (patterns, pitfalls, upgrade loop)

## Working in this repo with Claude Code
`CLAUDE.md` at the root is read automatically. It defines the three-stage output
contract, Symphony ground rules, and engineering philosophy. The `verilog-ams` skill
under `.claude/skills/` provides vetted pattern skeletons and a self-upgrade loop: each
model ends with a `SKILL-UPDATE:` line whose accepted deltas fold back into the skill,
so the starting point improves over time.

## Checks

    sh scripts/check_all.sh           # everything, stops at the first failure
    sh scripts/check_all.sh --fast    # skip the PDF reconversion

Run it before committing — there is no CI. Every step but the last needs nothing
but stdlib Python; the PDF reconversion needs `pypdf` + `poppler-utils` and skips
itself with a notice. A skipped step is named in the summary line, never absorbed
into a green result.

| Script | Proves |
|--------|--------|
| `vams_lint.py` | Structural rules from CLAUDE.md hold in every model |
| `vams_lint.py --docs` | The same rules hold in the skeletons embedded in the skill's Markdown |
| `check_artifacts.py` | Every model has all three deliverables: a STRATEGY note and a STIMULI plan beside it |
| `lrm_cite_check.py` | Every LRM citation and quoted span in the repo really says that, in that clause |
| `models_index.py --check` | `src/models/INDEX.md` still describes the models it indexes |
| `lrm_symbols.py --check` | The symbol index matches `docs/lrm/` |
| `lrm_annex_data.py --check` | The linter's keyword/discipline data matches Annexes B and D |
| `lrm_convert.py --check` | `docs/lrm/` is still a pure function of the PDF — nobody hand-edited ground truth |

Looking something up in the standard:

    python3 scripts/lrm_lookup.py transition    # -> paste-ready citation + quote

## Conventions
- Model file == module name; strategy note is `docs/models/<block>.md`, stimulus
  plan is `stimuli/<block>.md`. All three exist, or `check_artifacts.py` fails.
- Never declare a discipline or nature the standard already defines (Annex D §D.1).
- Ports named in the port list, direction and discipline declared in the body;
  parameters in an ANSI `#( ... )` header.
- Every parameter range-guarded; every discontinuity smoothed for the Newton solver.
