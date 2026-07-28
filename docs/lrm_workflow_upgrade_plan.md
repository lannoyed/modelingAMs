# Implementation plan — workflow upgrade after the LRM landed

Status: **implemented, 2026-07-28.** All nine items landed; see the CHANGELOG
entry of the same date. Kept as the design record — the reasoning behind each
item, and §8 below on what implementation proved wrong about it.
Maintainer decisions D1–D4 folded in (§7).

Scope: repo tooling, `CLAUDE.md`, and `.claude/skills/verilog-ams/`. Two
exceptions touch `src/`: three one-line `` `timescale`` fixes (item I3) and the
deletion of `src/disciplines/disciplines.vams` (item H). **No model physics
changes** — item E rewrites header docstrings only.

---

## 1. Why now

`docs/lrm/` went from empty to 22 verbatim clause files (~1.3 MB) plus a
bookmark-generated `INDEX.md`, and `references/grammar_bnf.txt` now carries
Annex A. That changes three things about how this repo should work:

1. **LRM claims became falsifiable.** Until today "quote-or-grep" degraded to
   "be careful," because there was nothing on disk to grep. A claim can now be
   checked by a script instead of trusted.
2. **Spec truth and tool truth became separable.** "Is this the LRM or is this
   Symphony?" is now a ten-second question. That is precisely the question
   whose absence produced this repo's most expensive recorded mistake — the
   2026-07-03 `from`-in-ANSI-header cascade, where one reproduced failure on
   `generic_switch` was generalized to every ANSI header in the repo and then
   corrected twice (see `pitfalls/parameters.md` and the CHANGELOG).
3. **Lint rules can be derived instead of recalled.** Annex B (keywords) and
   Annex D (standard `disciplines.vams` / `constants.vams`) are machine-readable
   inputs. Checks generated from them cannot drift from the standard.

Every item below serves one of those three.

## 2. Non-goals

- **No fourth output stage.** STRATEGY → IMPLEMENTATION → STIMULI stays. LRM
  grounding belongs *inside* the first two stages; a separate "conformance"
  deliverable would drift toward the verification work `CLAUDE.md` excludes.
- **No re-conversion of `docs/lrm/`.** The text is correct and reproducible.
  Item C locks that property; it does not revisit it.
- **No testbenches, no simulation runs.** Unchanged repo scope.
- **No rewrite of existing pitfall entries.** Item D *promotes* two findings
  into a registry and cross-links back; superseded entries stay where they are,
  per the never-delete-a-pitfall rule.

## 3. Findings that shaped this plan

Established by reading the tree, not assumed. Several change the design of the
items they touch.

| # | Finding | Consequence |
|---|---------|-------------|
| F1 | `pitfalls/parameters.md`'s §6.2 quote ("*multiple analog blocks internally combine into a single analog block*") is verbatim and correctly attributed — verified by hand against `06_5_analog_behavior.txt:2348`. | A citation checker is feasible and has a passing case to test against on day one. |
| F2 | That quote is found in **two** files: `06_5_analog_behavior.txt` (clause 5) and `07_6_hierarchical_structures.txt` (clause 6). The one-page overlap put all of §6.1 and §6.2's opening into the clause-5 file. | **Filename is not clause attribution.** A checker that infers the clause from the matching file would "correct" a right citation into a wrong one. Attribution must go through the heading map (item B1). |
| F3 | LRM text is hard-wrapped with soft hyphens (`parame-\nters`, `signifi-\ncant`) and layout spacing. | Quote matching must normalize whitespace *and* de-hyphenate across line breaks, or every multi-line quote fails. |
| F4 | Two citation styles coexist: `VAMS-2023 §6.2` (×2) and `LRM-2023 §5.6.1` (×2), while `docs/lrm/README.md` mandates the latter. | The checker needs one canonical form; item I1 normalizes first. |
| F5 | Six files still reference LRM "2.4" / 2014 numbering: root `README.md`, `CLAUDE.md`, `docs/lrm/README.md`, `docs/lrm/INDEX.md`, `CHANGELOG.md`, `pitfalls/parameters.md`. | Item I2. Some are legitimate historical mentions; each needs a judgement call, not a blind sed. |
| F6 | `scripts/vams_lint.py` reports 3 errors: `generic_latch.vams`, `generic_switch.vams`, `sc_tripler_top.vams` all missing `` `timescale 1ns / 1ps``. | Item I3. Must be zero before item C's runner is worth running. |
| F7 | **`src/disciplines/disciplines.vams` redeclares two standard disciplines.** It `` `include``s the standard `disciplines.vams`, then declares `discipline voltage` and `discipline current` — both of which Annex D §D.1 already defines, with identical bodies (`potential Voltage;` / `flow Current;`). | A live bug, found while validating item H's premise. See §4.H. |
| F8 | No repo-local discipline declares an `abstol`, though `CLAUDE.md`'s Symphony ground rules require it and justify per-discipline values. The standard disciplines get theirs from Annex D's `` `CURRENT_ABSTOL``/`` `VOLTAGE_ABSTOL`` macros. | Once F7 is resolved the requirement is satisfied by inheritance, but the ground rule's wording should say so. Folded into item H. |
| F9 | `src/disciplines/disciplines.vams` **shares its filename with the standard header it includes** — its first directive is `` `include "disciplines.vams"``. Tools that search the including file's own directory first resolve that to itself. | Latent, tool-dependent, and **unreproduced** — this repo has no recorded compile of it, so by item D's own evidence rule it is a hypothesis, not a defect. It matters anyway: once F7's declarations are removed, that self-include is the only line left. See §4.H. |

---

## 4. The items

Effort is relative: **S** ≈ under an hour, **M** ≈ a focused session, **L** ≈ more.

### Phase 1 — make the rule enforceable

#### A. `scripts/lrm_cite_check.py` — verify every citation in the repo (M)

**Goal.** Turn quote-or-grep from an honor-system rule into a gate. This is the
highest-value item in the plan: the entire LRM pipeline exists to stop
unverified claims, and nothing currently checks that it worked.

**Files.** New `scripts/lrm_cite_check.py`; consumes `scripts/lrm_lib.py` (B1).

**Design.**
- Scan `.claude/skills/**/*.md`, `docs/**/*.md`, `CLAUDE.md`, `README.md`, and
  `src/**/*.vams` header comments. **`CHANGELOG.md` is excluded outright**
  (decision D4) — it is an append-only historical record, and a checker with no
  authority over it cannot pressure anyone into "fixing" a past entry. Its
  citation-style normalization under I1 is a one-time manual edit, not an
  ongoing obligation. Hard-code the exclusion rather than leaving it to a glob.
- Find citations matching `LRM-2023 §<clause>` (canonical form per F4).
- For each, resolve the clause through the heading map — **not** through
  filename (F2) — to its owning clause file.
- If a quoted span (Markdown `` ` `` span, blockquote, or `> `-prefixed block)
  sits adjacent to the citation, assert it appears verbatim in that clause file
  after normalization: collapse whitespace, join `-\n` hyphen breaks (F3),
  normalize the LRM's typographic quotes/dashes to ASCII.
- Report per finding: `unknown-clause`, `quote-not-found`,
  `quote-in-wrong-clause` (found, but the owning clause differs — the most
  useful diagnostic), `bad-citation-format`.
- Exit status = number of errors, mirroring `vams_lint.py`'s contract.

**Acceptance.** Runs clean on the tree after item I1. Add three deliberate
fixtures under `scripts/testdata/` — a good citation, a mangled quote, a
right-quote-wrong-clause — and confirm the checker classifies each correctly.
The §6.2 quote (F1) is the natural real-world passing case.

**Risk.** Over-strict matching produces false failures, and a checker that cries
wolf gets disabled. Mitigation: normalization is deliberately aggressive, and
only *quoted* text is matched — a paraphrase near a citation is not an error,
it's just unchecked. Start permissive; tighten once it has run clean for a while.

#### B. Symbol index + lookup helper (M)

**Goal.** Make grounding cheap enough that it happens every time. `INDEX.md`
answers "where is analog behavior"; it does not answer "where is `$mfactor`,
`laplace_zd`, `paramset`, `driver_update`." 1.3 MB is too large to read, and
grep-across-22-files has a real per-question cost — so the agent greps when it
*feels* uncertain, and felt uncertainty is exactly the unreliable signal.

**Files.** New `scripts/lrm_lib.py`, `scripts/lrm_symbols.py`,
`scripts/lrm_lookup.py`; new generated `docs/lrm/symbols.tsv`.

**B1. `scripts/lrm_lib.py` — shared resolution layer.**
Parses the committed `docs/lrm/INDEX.md` into a heading map:
`(clause number, title, file, PDF page)`, plus `pdf_page → printed_page`
(subtract 13, per `docs/lrm/README.md`) and `pdf_page → owning clause`. Reading
`INDEX.md` rather than the PDF means items A and B need neither `pypdf`,
`poppler-utils`, nor the 40 MB PDF to run — they work in a bare CI container.

**B2. `scripts/lrm_symbols.py` → `docs/lrm/symbols.tsv`.**
Mechanically extract, per clause file: every `$`-prefixed system task/function,
every Annex B keyword, and every analog-operator name. Emit
`symbol⇥file⇥line⇥clause⇥printed_page`, deduplicated, definition-ish occurrences
first (a line whose heading context names the symbol ranks above a passing
mention). Deterministic, no LLM — same contract as `lrm_convert.py`.

**B3. `scripts/lrm_lookup.py <term>`.**
Consults `symbols.tsv`, falls back to a plain grep for unknown terms, and prints
hits **already formatted as a paste-ready citation** — clause number, printed
page, and the surrounding lines:

```
LRM-2023 §4.5.8 (p. 72) — docs/lrm/05_4_expressions.txt:1443
> transition() smooths out piecewise constant waveforms. The transition
> filter is used to imitate transitions and delays on digital signals
```

The formatting is the point, not a nicety: if producing a correct citation costs
one command, item A's gate is cheap to satisfy instead of annoying.

**Acceptance.** `lrm_lookup.py transition`, `$abstime`, `paramset`,
`laplace_zd`, `driver_update` each return the defining clause as the first hit.
Output pastes into a skill file and passes item A unmodified.

#### C. `lrm_convert.py --check` + a local check runner (S)

> **Decision D2: no GitHub Actions for now.** The `--check` mode and the runner
> script below are the deliverable; wiring them to CI is deferred. Everything
> here is written so that adding a workflow later is a five-line file that calls
> `scripts/check_all.sh` — no rework.


**Goal.** Guarantee `docs/lrm/` stays a pure function of the PDF. Its whole
value is that no LLM is in the loop; a hand-edited "clarification" inside a
ground-truth file would be invisible to review and would poison every citation
downstream of it — including item A's, which would then cheerfully verify
against the tampered text.

**Files.** `scripts/lrm_convert.py` (new `--check` flag); new
`scripts/check_all.sh`.

**Design.** `--check` regenerates into a temp dir and diffs against the
committed tree (including the `grammar_bnf.txt` copy in the skill), printing
differing paths and exiting non-zero. Refactor `main()` so the output directory
is a parameter rather than the module-level `OUT_DIR` constant.

`scripts/check_all.sh` runs, in order, stopping at the first failure:
1. `python3 scripts/vams_lint.py` (needs I3 first — currently 3 errors, F6)
2. `python3 scripts/lrm_cite_check.py` (needs A, I1)
3. `python3 scripts/lrm_symbols.py --check` (symbols.tsv not stale)
4. `python3 scripts/lrm_convert.py --check` — requires `poppler-utils` +
   `pypdf`; the PDF is committed, so nothing is downloaded. Skipped with a
   printed notice if either dependency is absent, so steps 1–3 stay usable in a
   bare container.

Step 4 is the slow one (~442 pages through `pdftotext`) and the only one with
system dependencies, hence `--fast` to skip it. Steps 1–3 need nothing beyond
stdlib Python.

Without CI, the runner is only as good as the habit of running it. Two cheap
reinforcements, both optional: name it in `SKILL.md`'s step-5 checklist (item F
does this anyway), and note it in `CLAUDE.md` as the pre-commit expectation. A
real `.git/hooks/pre-commit` is deliberately *not* proposed — hooks are
per-clone, uncommittable, and silently absent for the next person.

**Acceptance.** `check_all.sh` exits 0 on a clean tree and non-zero when a
clause file is edited by hand. `--fast` exits 0 with `pdftotext` uninstalled.

### Phase 2 — restructure the skill around the spec/tool split

#### D. `symphony_deviations.md` — the tool-nonconformance registry (S)

**Goal.** Give "Symphony disagrees with the LRM here" a first-class home, and
make the *evidence* for each deviation impossible to skip.

**Files.** New `.claude/skills/verilog-ams/symphony_deviations.md`; back-links
added in `pitfalls/parameters.md`; `SKILL.md` reading list updated (item F).

**Design.** One table, one row per deviation:

| Construct | LRM says (quote + clause) | Symphony does | Workaround | Evidence |
|---|---|---|---|---|

Two known rows, both currently buried at the end of a 227-line pitfall file:
1. `from`/`exclude` inside an ANSI `#( ... )` parameter port list — legal per
   Annex A.2 (`value_range` attaches to `param_assignment`, and the grammar
   draws no ANSI-header/body distinction); Symphony ADMS rejects it with
   `received keyword 'from' while expecting ')'`. Evidence: `generic_switch`.
2. One `analog` block per module — LRM-2023 §6.2 explicitly permits multiple
   (F1's verbatim quote); Symphony accepts one. Evidence: the 2026-07-03
   `generic_switch` guard-block work.

**The Evidence column is the reason this item exists.** The 07-03
over-generalization happened because a fix was applied to `sc_tripler` based on
a failure only ever reproduced on `generic_switch`. A registry where every row
must name its reproducing module and quote its exact error text makes "we never
actually saw this fail here" visible at a glance, instead of three corrections
later. Rule to state in the file: **a row without reproduced evidence is not a
deviation, it is a hypothesis** — and it does not get to justify a code change.

`pitfalls/parameters.md` keeps its dated entries verbatim (never delete) and
gains a pointer at the top.

#### E. Clause citations in model header docstrings (S)

**Goal.** Make each model self-documenting against the standard rather than
against the author's memory of it.

**Files.** `CLAUDE.md` (output contract, IMPLEMENTATION bullet);
`scripts/lrm_cite_check.py` (extend to `.vams` headers); **all six existing
model headers** (decision D3).

**Design.** `CLAUDE.md` already mandates a "LRM/Symphony features used" line.
Tighten it: each LRM feature named there carries its clause
(`transition() — LRM-2023 §4.5.x`), each Symphony-specific behavior points at
its `symphony_deviations.md` row. Item A validates the former.

**Retrofit scope (D3): a full sweep, not opportunistic.** All six modules —
`generic_switch`, `generic_latch`, `generic_clkgen`, `generic_sr_nonoverlap`,
`sc_tripler_top`, `generic_vlim_isource`. (`sc_tripler_top_PARAM.vams` is an
include fragment, not a module, and is out of scope.) Sequence:

1. `generic_switch` first — its header already has the best prose version of
   this section, so it sets the format everything else copies.
2. The two all-digital blocks (`generic_latch`, `generic_clkgen`) next. They
   are the interesting cases: their citations are mostly *scheduling* clauses
   and the digital/analog boundary, not analog operators, which will stress the
   format in a way the analog models won't.
3. The rest.

Do this as its own commit per model, not one sweeping commit — each header is a
claim about the standard that a reviewer should be able to check in isolation,
and a six-file diff of prose changes hides a wrong clause number well.

**Expect the sweep to find errors.** These headers were written before
`docs/lrm/` existed, so every feature name in them is an unverified recollection
— that is the whole premise of the quote-or-grep rule. Budget for the retrofit
turning up at least one claim that does not survive contact with the text, and
treat each such find as a candidate `symphony_deviations.md` row (item D) or a
pitfall entry, not just a line edit.

#### F. Grammar-first trigger in `SKILL.md` (S)

**Goal.** Replace a subjective trigger with a mechanical one.

**Files.** `.claude/skills/verilog-ams/SKILL.md` → v2.3.

**Design.** Today the LRM is a *section*; the ordered steps go patterns →
pitfalls → produce, and grep is framed as "when uncertain." Changes:
- New ordered step: *if the model uses a construct that appears nowhere in
  `src/models/` or `patterns/`, check `references/grammar_bnf.txt` before
  emitting it.* "Not in a vetted skeleton" is objective; "uncertain" is not.
- Add `symphony_deviations.md` to the step-3 reading list.
- Point the quote-or-grep section at `scripts/lrm_lookup.py` as the intended
  entry point, and name `scripts/lrm_cite_check.py` as the gate.
- Add both scripts to the step-5 checklist alongside `vams_lint.py`.

### Phase 3 — harvest the LRM into the linter

Every check in `vams_lint.py` today is a hand-written house rule. Two annexes
are now free, non-hallucinable inputs.

#### G. Annex B → keyword-shadowing check (S)

**Files.** New `scripts/lrm_keywords.py` → `scripts/data/vams_keywords.txt`;
`scripts/vams_lint.py` gains check `keyword`.

**Design.** Annex B's Table B.1 is a clean three-column layout (`above`,
`default`, `idt_nature`, …) that `pdftotext -layout` preserves — parse by
column-splitting on runs of 2+ spaces, drop the page furniture and the table
caption. Commit the extracted list as a data file so the linter needs no LRM
access at runtime. New error: any module, port, parameter, or variable
identifier colliding with a reserved keyword.

**Acceptance.** The generated list contains the keywords visible in the annex
(`above`, `abstol`, `laplace_zd`, `driver_update`, `endparamset`, …) and no
header text. Clean on the current tree.

#### H. Annex D → discipline conformance (M)

**Goal.** Catch redefinition of standard natures/disciplines. **This item
already has a live catch (F7), and decision D1 settles what to do about it —
see "Resolving F7" below.**

`src/disciplines/disciplines.vams` `` `include``s the standard
`disciplines.vams`, then declares:

```verilog
discipline voltage        discipline current
  potential Voltage;        flow Current;
enddiscipline             enddiscipline
```

Annex D §D.1 defines both, with byte-identical bodies. So the repo's
"signal-flow disciplines" section is a **redeclaration of two standard
disciplines it has already included** — at best redundant, at worst an
elaboration error depending on how Symphony treats duplicate discipline
definitions. It reads as project-local truth in `SKILL.md`'s discipline table,
which is misleading: `voltage` and `current` are standard, not house additions.

**Resolving F7 (decision D1: remove).** Deleting the two redundant declarations
empties the file — and what remains is F9's self-include, the one line that was
never doing useful work in the first place. Both readings of "remove it"
therefore converge on the same end state, which is why this is settled rather
than an open question: **delete `src/disciplines/disciplines.vams`.** Models
include the tool-supplied standard header directly, which is the universal
Verilog-AMS convention and what the file was shadowing.

That deletion touches four things that currently assume the file exists:

| File | Change |
|------|--------|
| `CLAUDE.md` | Layout section drops `src/disciplines/`. The naming rule "never redeclare a discipline outside `src/disciplines/disciplines.vams`" becomes the sharper rule the LRM now supports: **never declare a discipline or nature that Annex D §D.1 already defines**; a genuinely project-specific discipline gets its own file *and* a justified `abstol`. |
| `README.md` | Same two edits (layout bullet, conventions bullet). |
| `scripts/vams_lint.py` | `DISCIPLINES_FILE` constant and the `discipline` check's exemption for it both go. The check becomes "no `discipline`/`nature` declaration anywhere under `src/models/`", plus the new `std-discipline` check below for any future discipline file. |
| `SKILL.md` | Discipline table annotates `voltage`/`current` as **standard, Annex D §D.1** — not house additions, which is how the table currently reads. |

Keep `src/disciplines/` as an empty directory with a `.gitkeep` and a one-line
`README` recording why it is empty, so the next person adding a genuinely
project-specific discipline lands in the right place with the rule in front of
them. If a placeholder file is preferred over a directory note, that is a
one-line revert.

**Files.** New `scripts/lrm_disciplines.py` → `scripts/data/vams_std_disciplines.txt`;
`scripts/vams_lint.py` gains check `std-discipline`; the four files in the table
above; `src/disciplines/disciplines.vams` deleted.

**Design.** Extract nature and discipline names (plus each nature's `abstol`)
from `17_annex_d_normative_standard_definitions.txt` §D.1 into a data file. New
lint error `std-discipline` on any `discipline`/`nature` declaration whose name
Annex D already defines, anywhere in the tree.

Note the ordering consequence of D1: once the file is deleted the check has
nothing left to catch, so it lands as a **regression guard** rather than a bug
finder. That is the right way round — the bug gets fixed now, and the check
exists so the next person who reaches for `discipline voltage` is stopped at
lint time instead of discovering it three models later. Write the check against
a fixture, not against the live tree.

While here, address F8: no repo discipline declares an `abstol`, though
`CLAUDE.md` requires it. Once F7 is fixed the requirement is met by inheritance
from Annex D's `` `VOLTAGE_ABSTOL``/`` `CURRENT_ABSTOL`` macros — so reword the
ground rule to "declare and justify `abstol` for any *project-defined*
discipline; standard disciplines inherit Annex D's values, which are the
defaults `CLAUDE.md` already cites (1e-12 current / 1e-6 voltage)." Note those
two numbers in `CLAUDE.md` came from memory and match Annex D exactly — worth
recording as verified rather than coincidental.

**Risk.** Higher than G: Annex D's layout has conditional `` `ifdef`` blocks
around each `abstol`. Parse names first (easy, high value), treat `abstol`
extraction as best-effort.

#### I. Housekeeping the LRM exposed (S)

1. **Unify citation style (F4).** `LRM-2023 §x.y` everywhere, per
   `docs/lrm/README.md`. Two occurrences of `VAMS-2023 §6.2`, in
   `pitfalls/parameters.md` and `CHANGELOG.md`. The `parameters.md` one is
   load-bearing for item A and must be normalized **before** the checker's
   first run, or that run is noise. The `CHANGELOG.md` one is outside the scan
   set (D4) — normalize it for consistency, changing the citation form only and
   never the surrounding claim, but nothing enforces it and nothing should.
2. **Re-anchor stale 2.4/2014 references (F5).** Root `README.md`'s
   "Verilog-AMS LRM 2.4" subtitle and `CLAUDE.md`'s equivalent should say
   VAMS-2023, since that is the revision the repo now carries. Mentions inside
   `docs/lrm/README.md` and the CHANGELOG are *about* the revision change and
   stay as-is. Per-file judgement, not a sed.
3. **Fix the three `` `timescale`` errors (F6).** One line each in
   `generic_latch.vams`, `generic_switch.vams`, `sc_tripler_top.vams`. Blocks
   item C, since a check runner is worthless against a linter that is already
   red — the first failure trains everyone to ignore it.

---

## 5. Ordering

```
I1 (citation style) ──┐
I3 (timescale)  ──────┼──> B1 (lrm_lib) ──> B2/B3 (symbols, lookup)
                      │         │
H-fix (delete         │         └────────> A (cite_check) ──> C (check_all.sh)
 disciplines.vams) ───┘                          ↑
F (SKILL.md v2.3) <── D (deviations) ────────────┘
                                E (header retrofit, 6 models) ──> (A extension)
G, H-check (annex-derived lint) ───────────────────────────────> C
```

Item H now splits: **H-fix** (delete the file + the four dependent edits, D1) is
a step-1 bug fix, while **H-check** (the `std-discipline` lint rule) is a
regression guard that can land any time after it. They were one item when the
fix direction was undecided; D1 decouples them.

Practical sequence:

| Step | Items | Why here |
|------|-------|----------|
| 1 | I1, I3, **H-fix** | Cheap, and all three are prerequisites for a runner that is green from day one. H-fix is a live bug with an approved direction — no reason it waits behind tooling. |
| 2 | B1 | Shared resolution layer; A depends on it. |
| 3 | A, B2, B3 | The core pair — grounding becomes both cheap and checked. |
| 4 | D, F | Text reorganization, no new machinery, targets the documented failure mode. |
| 5 | E | The six-model retrofit. Deliberately after A, so each header is validated as it is written rather than swept later. |
| 6 | G, H-check | Independent regression guards. |
| 7 | C | Last: it runs everything above, so everything above must be green. |

Steps 1–3 are the ones that change day-to-day behavior. If the plan stalls
after step 3, it has still delivered most of its value — and step 1 alone
already removes a live bug and a red linter.

## 6. Risks

| Risk | Mitigation |
|------|-----------|
| Checker false positives get the gate disabled | Aggressive normalization (F3); only quoted text is checked; permissive first, tighten later |
| Clause attribution silently wrong (F2) | Resolve via heading map, never filename; `quote-in-wrong-clause` is a distinct diagnostic; fixtures cover it |
| `symbols.tsv` goes stale against `docs/lrm/` | `--check` mode, run by `check_all.sh` (C, step 3) |
| **Nothing runs the checks** — the main cost of D2 | `check_all.sh` named in `SKILL.md` step 5 and `CLAUDE.md`; steps 1–3 are stdlib-only so there is no setup excuse; adding a workflow later is a five-line file |
| Annex D parsing brittle (`` `ifdef`` blocks) | Names first, `abstol` best-effort; H-check is the lowest-priority item for a reason |
| Six-model retrofit (E) turns into a rubber-stamp sweep | One commit per model; expect and act on the claims that fail verification rather than editing prose to match them |
| Deleting `disciplines.vams` breaks a compile in a way this repo cannot see | The repo has no compile step, so this is unverifiable here either way — but the deletion removes a *self-shadowing* file (F9), which is more likely to have been the breakage than the fix. Flag it in the commit message so it is the first suspect if Symphony complains. |
| Scope creep back toward verification | §2 non-goals are binding; three stages stay three |

## 7. Decisions (settled 2026-07-28)

All four open questions from the first draft are answered; they are folded into
the items above and recorded here so the reasoning is not lost.

| # | Question | Decision | Where it lands |
|---|----------|----------|----------------|
| D1 | F7 fix direction | **Remove.** Deleting the redundant declarations empties the file, and its last remaining line is F9's self-include — so the file goes, not just the declarations. Both readings converge. | §4.H "Resolving F7" + the four dependent edits |
| D2 | CI availability | **No GitHub Actions for now.** `--check` modes still built; a `scripts/check_all.sh` runner replaces the workflow. Adding CI later is a five-line file. | §4.C |
| D3 | Retrofit depth for E | **Full retrofit** of all six existing models, `generic_switch` first as the format reference, one commit per model. | §4.E |
| D4 | `CHANGELOG.md` in A's scan set | **Excluded outright** — not warnings, not scanned. It is append-only history; a checker with no authority over it cannot pressure anyone into rewriting a past entry. | §4.A, §4.I1 |

No open questions remain. The plan is executable as written.

---

## 8. What implementation changed (2026-07-28)

Kept because a plan that is never corrected by contact with the work teaches
nothing. Everything below is a place this document was wrong or incomplete.

| Plan said | Reality |
|-----------|---------|
| §4.A: verify a quote adjacent to its citation | "Adjacent" was far too vague. Paragraph-level association produced **16 false positives on the first run** — Markdown tables have no blank lines, so an entire table was one context. Final rule: table rows are their own contexts, inline quotes must span the citation's line, and only blockquotes may sit below it. |
| §4.A: normalize whitespace and de-hyphenate | Necessary, not sufficient. Also needed: **elisions and bracketed substitutions as wildcards** (repo prose quotes the LRM as `"...blocks... in the order that [they] appear"`), and folding `` ` `` to `'` because the PDF renders Verilog's backtick as a typographic quote — the standard's own text reads "the ‘timescale directive". |
| §4.A: check quoted spans, including code | Code spans had to be **dropped entirely**. In this repo backticks mark filenames, identifiers and quoted *Symphony error messages* far more often than LRM text, and a tool error beside an LRM citation is not a claim about the LRM. BNF is still verifiable — quote it as a blockquote, where the whitespace-free comparison applies. |
| §3 F2: filename ≠ clause attribution | Confirmed, and it bit twice more than expected: subsections that start on the *same* PDF page resolved to the earlier one, and full-text search returned the table of contents (which cites nothing and reports a negative printed page). |
| §4.C: step 4 is slow, gate it if it drags | Wrong. Full reconversion + diff runs in **~2.9 s**. No gating needed. |
| §4.H: the `std-discipline` check is a regression guard that catches nothing | True as written, but it meant the annex-derived checks would be untested code. They now have their own fixtures and `vams_lint.py --self-test`. |
| §4.E: expect the retrofit to find a claim that fails | It did: **`` `timescale`` is not a Verilog-AMS construct.** Clause 10 does not define it and LRM-2023 §3.4 defers to IEEE Std 1364. Three model headers now attribute it correctly. It also surfaced that the three all-digital models had **no "LRM/Symphony features" section at all**, contrary to CLAUDE.md's output contract, and that `sc_tripler_top` still referenced the deleted `disciplines.vams`. |
| Unstated | `vams_lint.py` crashed printing findings for any path outside the repo — latent since it was written, hit the moment a fixture lived elsewhere. |
