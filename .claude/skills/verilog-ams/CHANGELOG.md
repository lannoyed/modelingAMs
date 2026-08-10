# Skill Changelog

Each accepted SKILL-UPDATE lands here, newest first.
Format: `## YYYY-MM-DD — [ADD/REVISE] target — summary`

## 2026-08-05 — ADD pitfalls/smoothing.md, patterns/range_table.md; REVISE symphony_deviations.md, pitfalls/{convergence,parameters}.md, SKILL.md — a compliance-limited source across ten decades

One model (`generic_vlim_isource`) reviewed by five agents, then extended with a
range wrapper. The model was written specifically to avoid a hard `min()`,
documented that intent at length, and **was behaving as a hard `min()` at its own
default parameters.** Most of this round is that discovery and its consequences.

SUPERSEDES: `CLAUDE.md` (parameter-style rule replaced by a pointer to
`pitfalls/parameters.md`; range-guard line likewise), `src/models/analog/
generic_vlim_isource.vams` header (two physically wrong claims about `rcomp`),
`docs/models/generic_vlim_isource.md`, `stimuli/generic_vlim_isource.md`,
`scripts/vams_lint.py` (`param-guard`), `scripts/models_index.py`.

- **NEW `pitfalls/smoothing.md`.** The deepest finding: *you specify the
  smoothing width in your domain and Newton resolves it in volts.* The knee's
  width is `eps * dV/dI`; below `` `VOLTAGE_ABSTOL`` no accepted iterate can land
  inside it, so the solver sees a conductance step. Measured 10 nV against a 1 uV
  abstol on the shipped defaults. Also: the **min-anchored** `smoothmin` form
  (`min(a,b) - 0.5*eps^2/(|d| + hypot(d,eps))`), because the textbook form
  extracts a milliamp answer by subtracting two ~300 A quantities — a 1 pA
  setpoint came out 2.3 % high, and *exactly zero* at ±300 V rails. And the
  composition order of smoothed min/max **is** significant: at default smoothing
  the lower clamp lifted the result 1.37 % above the upper clamp line, and further
  out the delivered current changed sign. The model's comment asserting this
  "can never" happen was false.
- **NEW `patterns/range_table.md`.** How to span ten decades: a `case` ladder in
  a `<leaf>_wrapper`, leaf untouched, driven by `force`. Carries two reasoning
  traps worth more than the pattern. **The bijection fallacy** — a
  reparameterisation (`{rout,rcomp,imax}` → `{irange,vreg,vdroop}`) is invertible,
  so it cannot shrink a reachable set; the claim that it made every combination
  physical was structurally unavailable, and a counterexample passed every check
  the design defined. Whatever a reparameterisation seems to buy, check whether
  the benefit is really the validation added alongside it. **The tautological
  invariant** — write two quantities as `a/x` and `b/x` and their ratio is
  constant by construction; that was presented as evidence the derivation was
  right.
- **`symphony_deviations.md`: rows 3 and 4.** Parameter arrays (legal per §3.4.4)
  fail three ways in Symphony — rejected in digital blocks, rejected in override
  expressions, and, once moved to `analog` to satisfy both, an internal error in
  **AC only** after elaborating cleanly and passing DC and transient. Plain
  `function`s are callable only from digital. Row 4's error text was not captured
  and the file says so — the weakest row there.
- **`symphony_deviations.md`: a reverse table.** Where Symphony is *more*
  permissive than the LRM, which is a portability trap rather than a workaround:
  `$error`/`$warning`/`$fatal` are analog-context-only per §9.7 and Table 9-4 yet
  accepted digitally via IEEE 1800 (this whole repo relies on it), and bare
  `abs`/`min`/`max`/`pow`/`hypot` are the *analog* spellings — the `$`-forms are
  the ones valid in both.
- **`pitfalls/convergence.md`.** Gate the *whole* branch, not just the drive: the
  model gated its source term while leaving the Norton shunt wired, so a disabled
  instance still shunted `rout` — harmless at a uniform 1 MOhm, a 3e7x collapse of
  a live neighbour once instances on different ranges shared a node. Blend a gated
  shunt to an off-state leakage, not to zero, or the node loses its DC path. Route
  forceable values through `transition()`. Bound at the point of use.
- **`pitfalls/parameters.md`.** The forceable form's unpaid costs, now stated as
  rules: seed and validate in one `initial` block (two are unordered — six of
  eight guards fired spuriously on a valid instance, *and* the real values then
  loaded unvalidated); `always @(*)` sensitivity comes from call-site reads, so
  never pass a variable the block writes; digital tasks use the `$`-spellings; and
  parent-drives-child by `force`, with the trap that anything unforced silently
  keeps the child's default.
- **Tooling.** `vams_lint.py` `param-guard` counted any *mention* of a parameter
  in an `initial` block as a guard, so a block that merely *copied* parameters
  into variables marked ten of them guarded while bounding none — `check_all.sh`
  was green on a file with no bounds at all. A guard is now a comparison, a
  `from`/`exclude`, or a passthrough; fixture `generic_lint_param_copy.vams` pins
  it. `models_index.py` reported analog-function formals as module ports, since
  §4.7 requires a direction on each and they are spelled identically.
- **`CLAUDE.md` states the parameter rule once, by reference.** It had restated
  what `parameters.md` owns, and the copy went stale when the forceable form
  landed — found only after a model shipped against it.

## 2026-07-28 — REVISE SKILL.md, pitfalls/, patterns/, CLAUDE.md, scripts/ — workflow hardening (plan: `docs/skill_workflow_upgrade_plan.md`)
SKILL.md v2.4. The previous round made LRM *claims* falsifiable; this one targets
the layer around them — the artifacts the contract promises, the skeletons the
self-upgrade loop compounds into, and rules that went stale in every file but the
one where the supersession landed. Ten items, 15 findings, all verified against
the tree before being written.

SUPERSEDES: `CLAUDE.md` (connect rules, output contract, naming), `README.md`,
`pitfalls/convergence.md`, `src/models/converters/generic_switch.vams`,
`generic_latch.vams`, `generic_clkgen.vams`, `generic_sr_nonoverlap.vams`,
`stimuli/generic_clkgen.md`, `stimuli/generic_sr_nonoverlap.md`.

- **The skeletons were the least-checked code in the repo.** `vams_lint` walked
  `src/models` only, so `patterns/` had never been linted. New `--docs` mode
  lints the ```verilog fences in the skill; excerpts opt out with a `fragment`
  tag, and an untagged moduleless fence is itself an error. It found six lint
  errors plus, on reading, **a physics bug in the "vetted" op-amp skeleton**:
  contributing both `V(out,vss)` and `I(out)` pins the output, making the current
  contribution identically zero — `rout` was dead code and the modelled output
  impedance was zero. The ADC skeleton violated three of this repo's own
  conventions, including a seconds-valued `#` delay that rounded to zero.
- **A rule does not live in one file.** The retired connect-rule default still
  stood in `CLAUDE.md`, which loads every turn and therefore outranked the
  corrected pitfall. Four model headers and two stimulus plans still asserted
  claims corrected weeks earlier — all paraphrase, which `lrm_cite_check` cannot
  see by construction. SKILL-UPDATE gains step 5 (sweep the supersession across
  `CLAUDE.md`, `README.md` and `src/**` headers, list them on a `SUPERSEDES:`
  line) and step 6 (leftover work goes in `docs/BACKLOG.md`).
- **Rule vs. history.** `pitfalls/<topic>.md` now states the current rule only;
  dated entries move verbatim to `<topic>.history.md`. `parameters.md` 486 → 222
  lines. Nothing deleted — but the 2026-07-03 `_top` entry, retired in full 140
  lines below itself, finally carries the SUPERSEDED banner it never had. Soft
  250-line cap on rule files, warned by `vams_lint --docs`.
- **STRATEGY became an artifact.** `docs/models/<block>.md` is the stage-1
  deliverable; `check_artifacts.py` fails when a model lacks either it or its
  stimulus plan. All six backfilled, marked *reconstructed*. That recovered
  reasoning held nowhere else: why folding current back above the compliance
  limit creates multiple DC solutions, why a net oscillator latches at `x`, why
  `qn` is a separate register, why the averaged SC model lost to the netlist.
- **Ports converted** (maintainer decision): named in the port list, direction
  and discipline in the body, so each is declared once (LRM-2023 §6.2). New
  `ports` rule; it flagged five models, not the four predicted.
- **Three new checks** encode rules previously held by hand: `ansi-value-range`
  (deviation row 1 as one regex — it would have caught the 2026-07-03 cascade at
  lint time), `seconds-to-delay`, and `param-guard` as a *warning*, with an
  `unbounded` comment opt-out for a parameter that genuinely has no range.
- **Provenance.** Every model header states whether Symphony has ever elaborated
  it. All six say *not yet* — the honest state, and previously indistinguishable
  from "known to compile".
- Also: generated `src/models/INDEX.md` with `--check`; `stimuli/**` added to the
  citation checker's scope (56 → 71 files); `check_all.sh` restructured to 8
  steps and no longer reports a green result when a step self-skipped.

## 2026-07-28 (previous) — REVISE pitfalls/parameters.md, symphony_deviations.md — parameter strategy restated: `generic_*` vs. not
Maintainer-stated convention. The philosophy is unchanged (the substitution
boundary decides), but the naming and two mechanics move, so the Rules section is
rewritten around three forms instead of two.

- **`generic_*` vs. non-`generic_*` replaces `_top` vs. sub-module.** `_top` named
  only the terminal block; a SPICE-facing model's own sub-blocks sit on the same
  boundary and need the same self-sufficient parameter set. What matters is
  what's on the other side of the interface: SPICE (owns `<BLOCK>_PARAM.vams`) or
  another model (receives overrides).
- **`_PARAM.vams` is now `;`-terminated and `` `include``d in the module body**,
  after the port/discipline declarations — the reverse of the previous rule, and
  correct for the same reason it was: comma-chained declarations are legal only
  inside `#( ... )` (§A.1.3), `;`-terminated ones only in the body (§A.1.4). The
  shape changed, so the site flips. `from (...)` comes back for SPICE-facing
  models, since the reproduced Symphony failure is specific to a `value_range`
  inside `#( ... )` — deviation row 1 and the convention no longer overlap.
- **New third form: the forceable parameter.** For a value that must change
  during a run, a `generic_*` module splits it into `parameter real param_x`
  (default) and `real x` (live), seeded in a digital `initial` block and driven
  externally with `force i.x = ...`. Grounded in §8.5 (`force` is a procedural
  continuous assignment, deferring to IEEE 1364 §9.3), §A.6.2
  (`force variable_assignment`), and §7.2.2 — `x` is then a discrete-context
  variable the analog block may read but never assign. Recorded with its three
  costs: no derived `localparam`, a step the analog side must have smoothed
  (§7.2.1), and a value that can change behind the model's back.
- `symphony_deviations.md` row 1 rescoped from `_top`/sub-module to
  `value_range` inside `#( ... )`, which is what was actually reproduced.

## 2026-07-28 (later still) — REVISE pitfalls/parameters.md, symphony_deviations.md — LRM audit of the parameter rules
First full pass of `parameters.md` against the populated `docs/lrm/`. No model
code changed: `generic_switch`'s parameter guard is correct and stays exactly as
written. Four corrections to what the file *said* about it.

- **`_top` vs. sub-module now carries its real rationale.** A `_top` model
  replaces a SPICE subcircuit, and the subcircuit supplies no parameters — so
  the model must own a complete parameter set, which is what `_PARAM.vams` is.
  Sub-modules receive theirs through overrides and need no such file. This
  replaces "named overrides need the ANSI header to bind reliably", which was
  never reproduced and which LRM-2023 §6.3.3 contradicts (it overrides
  body-declared parameters by name in its own example); that claim is demoted to
  `symphony_deviations.md`'s "Suspected, not reproduced" table. The repo still
  standardises on ANSI headers — as a readability convention.
- **`$error` semantics corrected.** LRM-2023 §9.7.3: "$error shall be a run-time
  error" — it prints, it does not halt; only `$fatal` terminates. Print-and-
  continue is the intended behavior here (maintainer decision), which also rules
  out the LRM's idiomatic `analog initial` guard, since `$error` there means the
  simulation "shall not proceed past initialization". Consequence now stated
  explicitly: an `initial` block runs at t=0, *after* elaboration, so a
  `localparam` derived from a guarded parameter is already evaluated — the guard
  is a diagnostic, not a shield.
- **New "Tool supersets" section in `symphony_deviations.md`** (row S1): `$error`
  from a digital `initial` block. VAMS-2023 Table 9-4 marks it unsupported in the
  digital context only because the severity tasks are IEEE 1800 constructs
  adopted for the analog side; a SystemVerilog-capable digital engine has them
  regardless, and Symphony runs this guard today. Supersets are recorded for the
  opposite reason deviations are — so working code does not get "fixed".
- **Annex A clause numbers fixed** in `parameters.md`, `sc_tripler_top_PARAM.vams`
  and `sc_tripler_top.vams`: `module_parameter_port_list` is §A.1.3,
  `non_port_module_item` is §A.1.4; only the `param_assignment`/`value_range`
  chain is Annex A.2. The grammar conclusions were right, the addresses were not
  — and `lrm_cite_check.py` never saw them, because the productions were inline
  code rather than blockquotes. They are blockquoted now, so the clause numbers
  are checked.

## 2026-07-28 (later) — ADD symphony_deviations.md, scripts/ — quote-or-grep is now enforced
The workflow upgrade the populated LRM made possible (plan: `docs/lrm_workflow_upgrade_plan.md`).
SKILL.md v2.3.

- **Enforcement.** `scripts/lrm_cite_check.py` re-reads every LRM citation in the
  repo and verifies the quoted text against the cited clause
  (`unknown-clause` / `quote-not-found` / `quote-in-wrong-clause`), with five
  fixtures under `scripts/testdata/`. `scripts/lrm_lookup.py` + a generated
  `docs/lrm/symbols.tsv` make producing a correct citation one command, which is
  what keeps the rule cheap enough to follow. `scripts/check_all.sh` runs
  everything; no CI, by maintainer decision.
- **Spec vs. tool split.** New `symphony_deviations.md` holds the two known
  Symphony nonconformances with the LRM text they contradict, the workaround,
  and — the point — the module that reproduced the failure plus its verbatim
  error string. **A row without reproduced evidence is a hypothesis and does not
  justify a code change**, which is precisely the discipline the 2026-07-03
  `from`-in-ANSI-header cascade lacked.
- **Annex-derived lint.** `vams_lint.py` gained `keyword` (Annex B reserved-word
  shadowing) and `std-discipline` (redeclaring an Annex D nature/discipline),
  both reading data generated by `scripts/lrm_annex_data.py` rather than a
  hand-typed list, plus a fixture-based `--self-test`.
- **`src/disciplines/disciplines.vams` deleted.** It redeclared `voltage` and
  `current`, which LRM-2023 Annex D §D.1 already defines with identical bodies,
  and it shadowed the standard header's filename while including it. CLAUDE.md's
  rule is now "never declare a discipline or nature Annex D already defines".
- **All six model headers** carry verified clause citations. The sweep's finding:
  `` `timescale`` is not a Verilog-AMS construct — clause 10 does not define it,
  and LRM-2023 §3.4 calls it "the `timescale directive of IEEE Std 1364 Verilog",
  so the repo-wide 1ns/1ps unit is a Verilog inheritance and cites IEEE 1364.
- Three pre-existing `` `timescale`` lint errors fixed; citation style unified on
  `LRM-2023 §x.y`; stale "LRM 2.4" references re-anchored.

## 2026-07-28 — REVISE SKILL.md, docs/lrm/ — LRM ground truth populated (VAMS-2023)
The pending piece of the 2026-07-20 entry below is done. The maintainer committed
`VAMS-LRM-2023.pdf` (Accellera Std VAMS-2023, Feb 14 2024, 442 pp.) at the repo
root, so no download is needed; `scripts/lrm_convert.py` ran against it and
`docs/lrm/` now holds 22 verbatim per-clause text files (~1.3 MB) plus a
bookmark-generated `INDEX.md`, and `references/grammar_bnf.txt` holds Annex A
(formal syntax) verbatim. Converter changes: default PDF path is the repo root
(docs/ kept as fallback), and `INDEX.md` no longer lists the next clause's
subsections under the previous file — the one-page text overlap between clause
files stays (a clause can end on the next clause's heading page), but the page
map is now clean. SKILL.md's "treat LRM recall as unverified until populated"
caveat is removed: grep is now always available, so quote-or-grep is
unconditional. Reminder carried into `docs/lrm/README.md`: cite as
"LRM-2023 §x.y" — numbering moved from the 2.4 (2014) revision the older repo
docs reference — and INDEX.md page numbers are PDF pages, 13 ahead of the LRM's
printed page numbers. SKILL.md v2.2.

## 2026-07-20 — REVISE SKILL.md — LRM ground truth: quote-or-grep + structural lint
Anti-hallucination infrastructure. `scripts/lrm_convert.py` converts the LRM PDF
verbatim (no LLM) into greppable per-clause text under `docs/lrm/` + generated
`INDEX.md`, and extracts the formal-syntax BNF annex to
`references/grammar_bnf.txt` (pending PDF: accellera.org blocked by session
network policy — see docs/lrm/README.md). New SKILL.md rules: (1) quote-or-grep —
never assert an LRM rule from memory, grep `docs/lrm/` or cite a skill rule
carrying a verbatim quote + clause/revision; (2) run `scripts/vams_lint.py` on
every emitted module (checks: timescale-before-module, $realtime-in-analog,
`<+`-outside-analog, `#`-in-analog, discipline-outside-disciplines.vams,
module-name==stem); (3) accepted SKILL-UPDATE deltas stating LRM rules must
carry the quote and, when mechanical, a lint check. First lint run flagged 3
pre-existing models missing `` `timescale`` (not fixed here). SKILL.md v2.1.

## 2026-07-06 — ADD convergence.md (+ CLAUDE.md ground rule) — digital clocks & repo-wide timescale
First purely-digital blocks (`generic_clkgen`, `generic_sr_nonoverlap`): generate
clock/phases in the event-driven digital kernel (one analog breakpoint per edge, not
an analog source Newton must integrate), consumer owns the edge via `transition()`.
Repo-wide `` `timescale 1ns / 1ps`` added as a CLAUDE.md Symphony ground rule — a `#`
delay is in ns, so express timing parameters directly in ns (period/dead-time), fed
straight to `#`; no seconds/Hz parameter or `TUNIT`/`1e-9` scale constant (the unit
lives on the `timescale line). Mind the 1 ps floor. `reg`+`always`+`initial clk=0` over a self-referential net oscillator, which
latches at `x` (a net can't be seeded).

## 2026-07-03 (final) — REVISE parameters.md, generic_switch.vams — guard block is plain `initial`, not `analog`
Symphony accepts exactly one `analog` block per module (in tension with
LRM-2023 §6.2, which permits multiple — another tool restriction, not a spec
rule, same pattern as the ANSI-header `from` finding). Moved the parameter
guard out of the `analog` block entirely into a plain digital `initial`
block, which has no such restriction and works identically for elaboration-
time `$error` checks on `real` parameters. `generic_switch.vams` now has one
`initial` block (guards) and one `analog` block (the `<+` contribution),
never merged. See `pitfalls/parameters.md`'s final 2026-07-03 entry.

## 2026-07-03 (latest) — REVISE parameters.md, generic_switch.vams — `$error`, not clamp-and-warn
Sub-module runtime range guard simplified: `@(initial_step) $error(...)` on an
out-of-range override, no `localparam` clamp-to-default and no `$display`
warning. A bad override is a configuration mistake, not something to paper
over with a substituted default — `$error` halts the run with the offending
value instead of continuing on a value the caller never asked for.
`generic_switch.vams` reads `ron`/`roff`/`trise`/`tfall` directly (no
`_g`-suffixed clamped variables) since `$error` has already stopped
elaboration before an out-of-range value could reach the analog equations.
See `pitfalls/parameters.md`'s latest 2026-07-03 entry.

## 2026-07-03 (later) — REVISE parameters.md — narrowed to `_top` vs. sub-module
Corrects the entry directly below: the "strip `from` from every ANSI header"
fix over-generalized from `generic_switch`'s single reproduced failure to
`sc_tripler` too, without evidence `sc_tripler` ever failed. Reverted
`sc_tripler` back to its original ANSI-header + `_PARAM.vams` + `from (...)`
form and renamed it `sc_tripler_top`, establishing a `_top`-suffix naming
convention: `_top` modules (terminal, never instantiated-with-overrides) use
elaboration-time `from (...)` bounding via a `_PARAM.vams` file spliced inside
`#( ... )`; sub-modules (instantiated with per-instance overrides, e.g.
`generic_switch`) keep the bare-header + runtime-guard fix from the entry
below, since override-binding reliability is specifically a sub-module
concern. Also confirmed a `_PARAM.vams` file's comma-chained,
semicolon-free parameter list only parses spliced inside `#( ... )` — moving
the same `` `include`` into a module body does not parse (LRM-2023 Annex A.2:
module-body parameter declarations each need their own terminating `;`,
that's not the grammar rule this file's shape depends on). See
`pitfalls/parameters.md`'s two 2026-07-03 entries.

## 2026-07-03 — REVISE parameters.md, converter.md, SKILL.md
`sc_switch` rebranded to `generic_switch` (dropped the `tier` parameter — it
never fed an equation, pure traceability dead weight). Real Symphony
elaboration of `from (0:inf)` inside an ANSI `#( ... )` parameter port list
failed (`received keyword 'from' while expecting ')'`); traced against
LRM-2023 Annex A.2 grammar and confirmed the LRM draws no distinction between
ANSI-header and body-level parameter positions for `value_range` — this is a
Symphony ADMS nonconformance, not a spec rule. New convention: ANSI headers
stay bare (no `from`/`exclude`), ranges enforced at runtime via an
`@(initial_step)` guard (`$display` warning) plus a `localparam` clamp. See
`pitfalls/parameters.md`'s 2026-07-03 entry and
`src/models/converters/generic_switch.vams` for the reference pattern.
`patterns/converter.md`'s reusable-switch-sub-module guidance updated to match
(module renamed, no `tier` field on the sub-module).

## 2026-07-01 — REVISE connect_rules.md, convergence.md, SKILL.md; ADD parameters.md; REVISE converter.md
Feedback from the `sc_tripler`/`sc_switch` SC converter model review:
- **SUPERSEDED:** "state connectrules explicitly / make the CM explicit by
  default" — default is now Symphony's automatic A2D/D2A/A2R/R2A connect
  modules; hand-declare a connect module only for a genuine unmet need.
- Digital control/data signals are `wire`, not the `logic` discipline.
  SKILL.md's discipline table and boundary rule corrected accordingly.
- Smoothing convention: `transition(wire_sig, 0, trise, tfall)` called
  directly inside the receiving analog block, no separate connect-module
  instance owning the edge (`convergence.md`).
- New `pitfalls/parameters.md`: ANSI-style `#( ... )` parameter headers
  (required for reliable named-parameter override at instantiation),
  `localparam` for parameter-derived constants (computed once, not per
  analog evaluation), and the `<MODULE_NAME>_PARAM.vams` convention —
  included only inside the top module's own `#( ... )` list, with sub-modules
  receiving values purely through instantiation overrides.
- `patterns/converter.md` gained an SC/charge-pump converter sub-section:
  physical netlist over algebraic transfer function (output impedance and
  its SSL/FSL corner should emerge from a transient sweep, not be asserted
  by formula), reusable switch sub-module with Strategy(Ron)/Factory(tier)
  hooks, phases as externally-driven `wire` ports, reservoir cap/load kept
  out of the model's scope.

## 2026-07-01 — REVISE scope — narrowed to three stages
- Dropped testbench + verification. Pipeline is now STRATEGY -> IMPLEMENTATION ->
  STIMULI (a written drive plan). Pattern files gained a Stimulus-plan section in
  place of the verification checklist. SKILL.md bumped to v2.0.

## 2026-07-01 — INIT — skill seeded
- SKILL.md, patterns/ (opamp, converter, sensor), pitfalls/ (convergence,
  connect_rules, units)
