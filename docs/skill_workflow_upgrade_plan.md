# Implementation plan — hardening the workflow around the LRM machinery

Status: **implemented, 2026-07-28.** All ten items landed, plus item J on the
maintainer's Q3 answer; see the CHANGELOG entry of the same date and §8 below on
what implementation proved wrong about this document. Q1–Q5 settled (§7).
Successor to `lrm_workflow_upgrade_plan.md`, which is implemented and closed. That round made LRM *claims* falsifiable. This
round targets the layer around them: the artifacts the three-stage contract
promises, the skeletons the self-upgrade loop compounds into, and the rules that
went stale when a supersession landed in one file and nowhere else.

Scope: `CLAUDE.md`, `README.md`, `.claude/skills/verilog-ams/`, `scripts/`, and
a new `docs/models/`. Two items touch `src/`: item C rewrites three header
docstrings (prose only, **no model physics changes**) and item G adds one
comment line per model. Item J is scoped but gated on Q3.

---

## 1. Why now

Six models and five checkers in, three structural weaknesses are visible that
were not visible at three models and zero checkers:

1. **The contract promises three artifacts and delivers two.** STRATEGY has no
   file. `CLAUDE.md:34` and `README.md:21` both advertise `docs/` as "per-model
   strategy notes"; six models later it holds `.gitkeep`, `lrm/`, and two plans.
2. **The reusable assets are the unchecked ones.** `vams_lint.py` walks
   `src/models` only. The `patterns/` skeletons — the thing every future model
   is supposed to start from — have never been linted, and three of them are
   wrong (F2, F3).
3. **Supersession is a per-file operation on a multi-file rule set.** A pitfall
   entry retires a rule; the copies in `CLAUDE.md`, `README.md`, sibling
   pitfalls, and shipped model headers keep asserting it. `lrm_cite_check.py`
   cannot see this class of error by construction — these are paraphrases, and
   the checker only verifies quotes (its own documented limit, `SKILL.md:62`).

Every item below serves one of those three.

## 2. Non-goals

- **No fourth output stage.** STRATEGY → IMPLEMENTATION → STIMULI stays. Item D
  gives stage 1 a file; it does not add a stage.
- **No testbenches, no simulation runs, no verification.** Unchanged scope. Item
  G *records* whether a model was ever elaborated; it does not elaborate one.
- **No parser.** Items A and F extend the line-scanner. Writing a Verilog-AMS
  front end is out of proportion to this repo and would compete with the one
  authority that matters (Symphony itself).
- **No deletion of pitfall history.** Item E moves it and links it. The
  never-delete rule stands; what changes is what the agent pays to read.
- **No CI.** Maintainer decision D2 of the previous round still holds.
  `check_all.sh` remains the enforcement story.

## 3. Findings that shaped this plan

Established by reading the tree and running the checkers, not assumed.

| # | Finding | Consequence |
|---|---------|-------------|
| F1 | `vams_lint.py:219` defaults to `src/models/**/*.vams`. Extracting the 7 module-bearing ```` ```verilog ```` blocks from `.claude/skills/**` and linting them yields **6 errors, one per module** (all `timescale`). | Item A. The skeletons are the least-checked artifacts in the repo, and they are the seed of every future model. |
| F2 | `patterns/opamp.md:44-45` contributes `V(out, vss) <+ vclamp - V(vss)` **and** `I(out) <+ (V(out) - vclamp)/rout`. The first pins `V(out) = vclamp`, so the second is identically zero. | Item B. `rout` — commented "sets output drive" — sets nothing; the skeleton's output impedance is zero. A physics bug in a "vetted" skeleton. |
| F3 | `patterns/converter.md` violates three of this repo's own conventions: `logic clk`/`logic [nbits-1:0] dout` (`:24-25`) against `connect_rules.md:10`'s `wire` rule; `dout <= #(tap) code` with `tap` declared `[s]` (`:27,43`) against the ns-timescale rule; and no `` `timescale`` line. | Item B. Under `1ns/1ps`, a 1 ns aperture written as its unit comment demands (`1e-9`) is 1e-9 ns and rounds to zero — the exact bug `convergence.md`'s 2026-07-06 entry exists to prevent. |
| F4 | `CLAUDE.md:85-87` still mandates stating `connectrules` per boundary and making the connect module explicit when timing-critical, over an `electrical`<->`logic` boundary. `connect_rules.md:26-33` superseded exactly that on 2026-07-01 (automatic CMs; `wire`, not `logic`). | Item C. The stale copy wins by load order: `CLAUDE.md` is in context every turn, the pitfall only from `SKILL.md` step 3. |
| F5 | **Three shipped model headers carry the retired rationale.** `generic_switch.vams:47-48`, `generic_latch.vams:82-83`, `generic_clkgen.vams:66-67` all cite the `_top`-vs-sub-module convention and "to keep overrides binding reliably" — retired 2026-07-28 and demoted to *Suspected, not reproduced*. The same three assert `$error` "halts the run" (`:53`, `:85`, `:70`), corrected the same day to print-and-continue. | Item C. Drift reaches `src/`, not just docs. Invisible to `lrm_cite_check.py`: all paraphrase, no quotes. |
| F6 | `convergence.md:13-14` says set `abstol` "per discipline in disciplines.vams". That file was deleted 2026-07-28 and redeclaring a standard discipline is now a lint error (`std-discipline`). | Item C. The advice is not merely stale, it is unfollowable — following it trips the linter. |
| F7 | `pitfalls/parameters.md` is **486 lines, 4× SKILL.md**; ~285 are dated entries reversing each other five times on one axis, three of those on a single day. The 2026-07-03 "narrowed: `_top` vs. sub-module" entry (`:257-293`) is fully retired by the 2026-07-28 entry 140 lines below it and carries **no SUPERSEDED banner**. | Item E. Read the file's first half and you get retired conventions stated in the present tense. |
| F8 | `CLAUDE.md:58-60` ("every parameter range-guarded", "reachable divide-by-zero / `sqrt` of negative clamped") and `parameters.md:182-201`'s Fast check are hand-held. Both are line-scannable at the level `vams_lint.py` already works. | Item F. `from` inside a `#( ... )` list is one regex, and would have caught the 2026-07-03 cascade at lint time. |
| F9 | Nothing in the repo parses or elaborates a model. The only tool truth on record is where a human ran Symphony and pasted the error into `symphony_deviations.md`. | Item G. "Written to convention" and "known to compile" are currently indistinguishable — including to the agent reusing a model as a sub-block. |
| F10 | `lrm_cite_check.py:41-42`'s `SCAN_GLOBS` omits `stimuli/**`. No stimulus plan cites the LRM today. | Item H1. Latent, one word to fix, and stimulus plans are the one deliverable class where a citation would go unchecked. |
| F11 | The only record that `generic_switch` still needs its port declarations converted is the last sentence of `parameters.md:485-486`. There is no backlog file. | Item H2. Known drift dies in changelog prose. The same TODO is broader than recorded: **five** modules mix an ANSI port list with body `wire`/`electrical`/`reg` redeclarations, not one (F12). |
| F12 | `generic_vlim_isource`, `generic_clkgen`, `generic_sr_nonoverlap`, `generic_switch` declare ports in the ANSI list and again in the body; only `sc_tripler_top` uses the non-ANSI form the 2026-07-28 entry called correct (see the §6.2 citation under item J). | Item J, gated on **Q3**. Five models is a convention change, not a cleanup. |
| F13 | `check_all.sh:33-43` prints "all checks passed" when step 5 self-skips. It skipped in the container this plan was written in (no `pdftotext`), so the "docs/lrm is a pure function of the PDF" property was **not** proven on this run, and the summary did not say so. | Item H4. |
| F14 | `CLAUDE.md:101` requires a "named `analog` block". Zero of the three analog-bearing models name theirs, and no checker mentions it. | **Q4.** Either the contract or the practice is wrong; naming buys nothing unless block-local declarations are needed. |
| F15 | Composition is a stated philosophy ("A PLL instantiates a VCO model", `CLAUDE.md:53-54`) but discovering the reusable sub-models means listing `src/models/**` and reading six headers. | Item H3. Make the low-friction path the intended one. |

---

## 4. The items

Effort is relative: **S** ≈ under an hour, **M** ≈ a focused session, **L** ≈ more.

### Phase 1 — stop the propagating errors

#### A. Lint the code blocks inside the skill (M)

**Goal.** Subject the seed artifacts to the same machine as the models they seed.
Highest-leverage item in the plan: a wrong skeleton propagates into every model
written from it, and F1–F3 prove all three are wrong today.

**Files.** `scripts/vams_lint.py`; `scripts/check_all.sh`; new fixture
`scripts/testdata/lint_doc_fence.md`.

**Design.**
- New `--docs` mode: extract ```` ```verilog ```` fences from
  `.claude/skills/**/*.md` and `CLAUDE.md`, lint each block that declares a
  `module`, and report as `<file>.md:<fence-line + offset>` so the finding points
  at the real line in the Markdown, not at a temp file.
- **Fragments must be declarable.** Of the 12 `verilog` fences in the skill, 7
  bear a module and 5 are deliberate excerpts (`parameters.md`'s
  derived-constant and `#( ... )`-shape snippets). Opt out with an info-string
  suffix — ```` ```verilog fragment ```` — chosen over a comment marker because
  it is visible in rendered Markdown and cannot be mistaken for model code.
  A fence with no `module` and no `fragment` tag is itself a finding
  (`untagged-fragment`), so the tag cannot be forgotten silently.
- Two checks do not apply to snippets and must be suppressed in `--docs` mode:
  `modname` (no filename to match) and, for tagged fragments, `timescale`.
  A module-bearing fence keeps `timescale`: a skeleton that a reader will
  copy whole should carry the line the repo requires.

**Acceptance.** `--docs` reports the 6 F1 errors on today's tree; reports zero
after item B; the fixture (one good block, one untagged fragment, one bad
module) classifies correctly under `--self-test`. Wired into `check_all.sh` as
step 1b.

**Risk.** Over-linting prose. Mitigation: only fenced `verilog` blocks, only two
suppressed checks, and the fragment tag gives the author an explicit exit.

#### B. Fix the three pattern skeletons (M)

**Goal.** Make "vetted" true.

**Files.** `patterns/opamp.md`, `patterns/converter.md`, `patterns/sensor.md`.

**Design.**
- **`opamp.md` (F2)** — the real fix is choosing one output formulation. Prefer
  the Norton form: drop the `V(out, vss)` contribution and drive
  `I(out, vss) <+ (V(out, vss) - vclamp)/rout`, so `rout` genuinely sets output
  impedance and the rail clamp still shapes the driven value. Note in the
  skeleton *why* the two-contribution form is wrong, since it is the natural
  thing to write. While there: `slew()` wrapping `laplace_nd()` slews the filter
  *output*, which is not where a real amplifier's slew limit lives — flag it as a
  known simplification in the comment rather than silently implying fidelity.
- **`converter.md` (F3)** — `logic` → `wire` on `clk`/`dout` per
  `connect_rules.md`; re-express `tap` in ns with the unit comment to match
  (`parameter real tap = 0.0; // aperture delay [ns] (== `timescale unit)`),
  mirroring `generic_clkgen`'s already-correct treatment; add the
  `` `timescale`` line.
- **`sensor.md`** — not yet audited beyond lint; audit against the same three
  conventions during this item and fix whatever it shows.
- Every skeleton gets a one-line provenance comment: which model in `src/models/`
  is the live reference for this pattern, so the next drift is a diff away.

**Acceptance.** `vams_lint.py --docs` clean; each changed convention traced to
the pitfall entry that mandates it; no LRM claim added without a verified
citation (`check_all.sh` step 2 covers this — `patterns/` is already in scope).

**Risk.** The Norton rewrite changes what the skeleton teaches. It is a
*skeleton*, not a shipped model, and F2 means the current version teaches
something false — but call it out in the CHANGELOG entry so a reader who copied
the old one can find the correction.

#### C. Supersession sweep + protocol step (M)

**Goal.** Make a retired rule stay retired everywhere, including in `src/`.

**Files.** `CLAUDE.md`, `README.md`, `pitfalls/convergence.md`,
`src/models/converters/generic_switch.vams`, `generic_latch.vams`,
`generic_clkgen.vams`; `SKILL.md` (protocol).

**Design.**
- **F4** — rewrite `CLAUDE.md`'s connect-rule ground rule to the automatic-CM
  default, `wire` rather than `logic`, and `transition()` at the point of use,
  pointing at `connect_rules.md` for the reasoning. `README.md:54` gets the same
  read-through.
- **F6** — rewrite `convergence.md`'s abstol bullet: standard disciplines inherit
  Annex D's `` `VOLTAGE_ABSTOL``/`` `CURRENT_ABSTOL``; a local override is for a
  project-defined discipline only, of which this repo has none. Cross-link
  `src/disciplines/README.md`.
- **F5** — rewrite the three model headers' range-guard paragraphs: the axis is
  `generic_*` vs. not (not `_top` vs. sub-module), the reason is the substitution
  boundary (not override binding), and `$error` prints and continues (not halts).
  Prose only — the guards themselves are correct and stay byte-for-byte.
- **Protocol.** New `SKILL.md` step in the SKILL-UPDATE section: a delta that
  retires a rule must grep the repo for the retired wording and update every
  site, and the CHANGELOG entry carries a `SUPERSEDES:` line listing the files
  touched. `CLAUDE.md`, `README.md`, and `src/**` headers are named explicitly,
  because those are the three the 2026-07-28 round missed.

**Acceptance.** `grep -rn "binding reliably\|_top.*convention\|halts the run" src/ CLAUDE.md README.md .claude/skills/verilog-ams/{patterns,pitfalls}/`
returns nothing outside `CHANGELOG.md` and the `.history.md` files from item E.
That grep becomes the acceptance test for every future sweep.

**Risk.** A sweep that rewrites prose to match a rule nobody re-derived. Mitigation:
each of the three header rewrites cites the entry that retired the old claim, so
the correction is traceable rather than asserted.

### Phase 2 — close the contract

#### D. STRATEGY becomes an artifact (M, + L to backfill)

**Goal.** Stop losing stage 1. The reasoning that picked conservation vs.
signal-flow, the analog/digital split, and the pattern is the least reproducible
part of the work and the only part with no file.

**Files.** New `docs/models/<block>.md` (**Q1**); `CLAUDE.md` output contract;
`README.md` layout; `SKILL.md` step 5; new `scripts/check_coverage.py` or a
`--coverage` mode on `vams_lint.py`.

**Design.**
- Template, mirroring the stimulus plans' stable four-heading shape (they are
  uniform across all six today, which is why they read as a series): **Intent**,
  **Ports & conservation** (per port: conservative or signal-flow, and why),
  **Analog/digital split**, **Composition** (which sub-models, or why none),
  **Pattern** (named, with the reason), **Connect-rule assumption**,
  **Rejected alternatives** — the last is the one that pays off in six months.
- **Coverage check.** For every `src/models/**/*.vams` declaring a `module`:
  `docs/models/<stem>.md` and `stimuli/<stem>.md` must exist. Include files
  (`*_PARAM.vams`, no module) are exempt by the same rule that already exempts
  them from `timescale`. Wired into `check_all.sh`.
- **Backfill (Q2).** Six models exist with no note. `generic_vlim_isource`'s
  header (`:12-51`) is already a strategy note in the wrong file and lifts almost
  verbatim; `sc_tripler_top`'s (`:1-80`) likewise. The four digital blocks need
  short notes written from their headers. Every backfilled note is marked
  *reconstructed from the implementation, not from the original session* — the
  rejected-alternatives section is the part that cannot be honestly reconstructed
  and should say so rather than being invented.

**Acceptance.** Coverage check green on all six; `check_all.sh` fails if a new
model lands without both files.

**Risk.** A third mandatory file per model raises the cost of adding one, and a
tick-box note is worse than none. Mitigation: the template is short and the
sections are the ones the output contract already demands be *stated* — this
moves where they land, it does not add work. Revisit if notes start reading as
filler.

#### E. Split the pitfall files: current rule vs. history (M)

**Goal.** Cap what the agent pays to read, without deleting anything.

**Files.** `pitfalls/*.md` → `pitfalls/<topic>.md` + `pitfalls/<topic>.history.md`
(**Q5**); `SKILL.md`; `scripts/vams_lint.py` (length check).

**Design.**
- `<topic>.md` keeps the Rules / Fast check sections — the current rule, stated
  once, in the present tense — plus a one-line link to its history file. Target
  ≤120 lines; `parameters.md` lands near 200 and that is acceptable for the
  file carrying three parameter forms.
- `<topic>.history.md` takes the dated entries verbatim, newest first, with a
  header stating it is a design record and not instructions. Nothing is edited on
  the way across **except** adding the missing SUPERSEDED banner to
  `parameters.md:257-293` (F7) — history that misrepresents its own status is
  the failure mode, not the length.
- `SKILL.md` step 3 reads `<topic>.md` only. History is read when *reconsidering*
  a rule, which is exactly when its cost is worth paying, and that is stated.
- Advisory lint check: a `pitfalls/*.md` (non-history) over the cap warns. It
  cannot enforce quality, but it makes the next 486-line file visible while it is
  still 200.

**Acceptance.** Every rule in the current files is traceable to the history file
it came from; the SKILL-UPDATE protocol names the new destination so the next
delta lands in history, not in the rule file.

**Risk.** The split becomes a place rules go to be forgotten, and the rule file
drifts from what history says. Mitigation: the protocol requires both files
change together — the rule file states the new rule, the history file records
why — and item C's grep is the backstop.

### Phase 3 — new guards and small items

#### F. Three lint rules (M)

**Goal.** Machine-enforce the philosophy rules currently held by hand (F8).

**Files.** `scripts/vams_lint.py`; three fixtures under `scripts/testdata/`.

**Design.**
- `param-guard` (**W**, warning): for each `parameter real X` in a `generic_*`
  module, require either an `initial`-block guard mentioning `X`, or a use of `X`
  in a sub-module instantiation override (pure passthrough, which
  `parameters.md:248-252` explicitly exempts). Warning, not error: the passthrough
  detection is a line-scan and will have edge cases; a false error gets the
  linter disabled, a false warning gets it improved.
- `ansi-value-range` (**E**): `from`/`exclude` inside a `#( ... )` parameter port
  list. This is deviation row 1 encoded, the repo's most expensive recorded
  mistake, and it is one regex.
- `seconds-to-delay` (**E**): a `#` argument whose parameter is declared with a
  `[s]` unit comment, or a literal below 1e-3 reaching `#`. Catches F3's bug
  mechanically. Deliberately narrow — under `1ns/1ps` a legitimate `#` argument
  is a count of ns, so a value like `1e-9` is always wrong.

**Acceptance.** Each rule has a fixture; `--self-test` covers all three; the
tree is clean after items B and C (`param-guard` may legitimately warn on
`sc_tripler_top`'s passthroughs — confirm the exemption fires before shipping).

**Risk.** `param-guard`'s heuristic is the weakest thing in this plan. It ships
as a warning for exactly that reason, and it can be promoted once it has been
quiet for a few models.

#### G. Elaboration provenance (S)

**Goal.** Distinguish "written to convention" from "known to compile" (F9).

**Files.** all six `src/models/**/*.vams` headers; `scripts/vams_lint.py`;
`CLAUDE.md` output contract.

**Design.** One required header line per model:
`// Symphony: not yet elaborated` or `// Symphony: elaborated <YYYY-MM-DD>, <version>`.
Lint requires the line's presence, never its value — the linter cannot know, and
a check that pretends to would be worse than none. This extends the discipline
`symphony_deviations.md` already applies to findings ("a row without reproduced
evidence is a hypothesis") to the models themselves. All six start at
*not yet elaborated*, which is the honest state.

**Acceptance.** Six headers carry the line; lint fails a model without it.

#### H. Small items (S each)

1. **F10** — add `stimuli/**/*.md` to `lrm_cite_check.py`'s `SCAN_GLOBS`.
2. **F11** — new `docs/BACKLOG.md`: known drift with a pointer to the entry that
   raised it. Seeded with the F12 port question and anything Q1–Q5 defers. The
   SKILL-UPDATE protocol gains a line: a delta that identifies work it does not
   do puts it here, not in a changelog sentence.
3. **F15** — generated `src/models/INDEX.md`: module, class, ports (name /
   direction / discipline), parameters, `generic_*` or not, and the one-line
   purpose from the header. Generated by a script with a `--check` mode, like
   `symbols.tsv`, so it cannot go stale.
4. **F13** — `check_all.sh` tracks skipped steps and ends with
   `all checks passed (1 skipped: step 5, pdftotext not installed)`. A green line
   that omits what it did not check is the same failure the citation checker was
   built to stop.

#### J. Port-declaration convention (M) — **gated on Q3**

**Goal.** Resolve F12 one way or the other and record the decision.

The rule the four models sit against, LRM-2023 §6.2:

> declarations shall not be redeclared within the body of the module.

If Q3 chooses non-ANSI ports: convert `generic_vlim_isource`, `generic_clkgen`,
`generic_sr_nonoverlap`, `generic_switch` to the `sc_tripler_top` form — ports
named in the list, directions and disciplines declared in the body — plus a
`ports` lint rule and a `parameters.md` Rules entry. If Q3 accepts the mix, the
2026-07-28 entry's closing sentence is amended to say so and `docs/BACKLOG.md`
records it as closed-by-decision. **Either outcome is fine; the current state —
a stated direction, five models not following it, and no record — is not.**

## 5. Ordering

```
A (lint doc fences) ──> B (fix skeletons) ─────────┐
                                                   ├──> check_all.sh wiring
C (supersession sweep + protocol) ─────────────────┤
                                                   │
D (strategy artifact + coverage) ──────────────────┤
E (pitfall split) ──> [protocol lands in C or E]   │
F (three lint rules) ──────────────────────────────┤
G (provenance) ────────────────────────────────────┤
H1..H4 (small) ────────────────────────────────────┘
J — gated on Q3
```

| Step | Items | Why here |
|------|-------|----------|
| 1 | A, B | The skeletons are actively wrong and seed every future model. A before B so the fixes are verified by the machine that will hold them. |
| 2 | C | Second-most propagating: `CLAUDE.md` is in context every turn. The protocol step lands with the sweep that proves it was needed. |
| 3 | E | Do the split before item D writes six new documents, so the new documents are written against the rule files, not the archives. |
| 4 | D | The contract gap. Backfill can trail the mechanism — land the template, the check, and one exemplar note first. |
| 5 | F, G | Regression guards. Independent of each other and of everything above. |
| 6 | H1–H4 | Small, unblocked, do them whenever a session has room. |
| 7 | J | Only after Q3. |

Steps 1–2 are the ones that change what the next model looks like. If this plan
stalls after step 2, it has still removed a physics bug from a "vetted" skeleton
and a superseded rule from the always-loaded file — the two errors most likely to
be copied.

## 6. Risks

| Risk | Mitigation |
|------|-----------|
| Item A makes prose editing feel like code editing, and authors stop writing examples | Only fenced `verilog` blocks; the `fragment` tag is a one-word exit; two checks suppressed in `--docs` mode |
| Item B's Norton rewrite is itself wrong | It is a skeleton, reviewed as code, and F2's defect is demonstrable arithmetic — but flag it in the CHANGELOG so anyone who copied the old form finds the correction |
| Item C's sweep rewrites prose to match a rule nobody re-derived | Each rewrite cites the entry that retired the old claim; the acceptance grep is mechanical |
| Item D's third file becomes a tick-box | Template covers only what the contract already demands be stated; backfilled notes are marked reconstructed; revisit if they read as filler |
| Item E's history files rot into a place rules go to die | Protocol requires rule + history to change together; item C's grep is the backstop |
| `param-guard` false positives (F's weakest heuristic) | Ships as a **warning**; promote to error only after it has been quiet across several models |
| Provenance line (G) becomes a lie — copied forward without re-elaboration | Lint checks presence, never value. It is a claim by a human, dated, like a deviation row |
| The plan is large enough to stall midway | Ordering is by propagation risk, so an early stall still banks the highest-value items; every item is independently shippable |
| Scope creep toward verification (G especially) | §2 non-goals bind. G records a fact about a past run; it does not run, check, or require anything |

## 7. Open questions (need a maintainer decision)

| # | Question | Recommendation |
|---|----------|----------------|
| Q1 | Where do strategy notes live — `docs/<block>.md` as advertised, or `docs/models/<block>.md`? | **`docs/models/`.** `docs/` root already holds `lrm/` and two plan documents; a flat mix of per-model notes and repo-wide design records gets confusing at 20 models. Costs a one-line `CLAUDE.md`/`README.md` edit. |
| Q2 | Backfill strategy notes for the six existing models? | **Yes**, marked *reconstructed*. Two lift almost verbatim from their headers; four are short. Without backfill the coverage check cannot be enforcing on day one, and a check that starts with six exemptions never becomes a check. |
| Q3 | ANSI port list + body redeclaration (F12, five models) — convert to non-ANSI, or accept the mix? | **Convert.** The 2026-07-28 entry already reasoned it out against §6.2 and `sc_tripler_top` is the worked example; leaving four models on the other side of a stated convention is the condition that produced F5. But it touches five shipped models, so it is your call, and item J is written to land either answer. |
| Q4 | `CLAUDE.md:101` "named `analog` block" (F14) — enforce it, or drop it? | **Drop it.** No model does it, nothing checks it, and a block name earns its keep only when the block needs local declarations. Keep the rest of the bullet. |
| Q5 | Pitfall history: per-topic `<topic>.history.md`, or one `pitfalls/HISTORY.md`? | **Per-topic.** Keeps the link next to the rule it explains, and `parameters.md` alone would dominate a merged file. |

Q1, Q2, and Q5 are cheap to reverse. **Q3 is the one worth deciding before any
code moves** — item J and part of item C touch the same headers, and doing them
in one pass is much less churn than two.

**Settled 2026-07-28.** Q3 answered by the maintainer: **convert**. Q1, Q2, Q4
and Q5 taken as recommended. All five folded into the items above.

---

## 8. What implementation changed (2026-07-28)

Kept because a plan that is never corrected by contact with the work teaches
nothing. Everything below is a place this document was wrong or incomplete.

| Plan said | Reality |
|-----------|---------|
| §3 F1: `--docs` would find six `timescale` errors | It found **twelve**. Five moduleless excerpts needed the `fragment` tag, which the plan anticipated, and four *module-bearing* fences in `parameters.md` turned out to be illustrations of parameter placement rather than copy-whole skeletons — so the "a module-bearing fence keeps the `timescale` check" rule needed the fragment tag to cover them too. |
| §4.B: fix three skeletons | Fixing the ADC surfaced a fourth defect the plan never saw: it computed `lsb` in an `analog` block and read it from an `always` block, putting one variable in two contexts against §7.2.2. Removing the analog block then **false-fired `no-analog`**, so that check had to be refined — a V()/I() read inside a procedural block is a sampled value and legitimate. An item scoped as "fix the skeletons" changed the linter. |
| §4.C: four stale sites (CLAUDE.md, convergence.md, three headers) | **Six.** `generic_sr_nonoverlap.vams` carried the retired rationale too and the finding missed it, and **two stimulus plans** asserted that `$error` halts the run — live statements about what an engineer should expect to observe, wrong in a way that changes what the sequence is for. Stimulus plans were outside every checker, which is why F10 stopped being latent and got fixed in the same commit. |
| §4.J: convert four models | **Five.** The `ports` rule flagged `generic_latch`, which was not a §6.2 redeclaration — its ANSI ports are declared once — but is a `generic_*` module, so it was converted for convention uniformity. Two lint *fixtures* also carried ANSI ports incidentally and needed converting: a fixture should exercise one rule. |
| §4.E: move dated entries, add one SUPERSEDED banner | Also required repairing **four cross-references** that pointed "below" into text that had moved. A mechanical split has a non-mechanical tail. |
| §4.F: `param-guard` may warn on `sc_tripler_top`'s passthroughs | It did not — the passthrough exemption fired correctly. It warned on `generic_vlim_isource`'s `iset` instead, which is *right*: `iset` has no guard because any real value is valid. That produced an unplanned feature, an `unbounded` comment opt-out, because a warning nobody can silence is a warning nobody reads. |
| §4.H2: seed the backlog with deferred work | The backlog's most valuable row is one the plan never listed: **B1, that no model here has ever been elaborated by Symphony.** Item G put that fact in every model header; the backlog is where it becomes work rather than a disclaimer. |
| Unstated | Two self-inflicted failures worth recording. A `SUPERSEDED` banner containing both an LRM citation and quoted prose made `lrm_cite_check` pair the wrong delimiters and fail — the checker is strict about what shares a context, and a blockquote is one context. And one commit landed while `check_all.sh` was failing, because its output was piped to `tail`, which discards the exit status. Every commit after that was gated on the script's actual exit code. |
| §5: ordering by propagation risk | Held up. Items A–C are where every finding that had already produced a defect lived; D–H are prevention. If this had stalled after step 2 it would still have banked the physics bug and the stale always-loaded rule. |
