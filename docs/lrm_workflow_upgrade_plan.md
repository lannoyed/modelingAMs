# Implementation plan — workflow upgrade after the LRM landed

Status: **proposed, not started.** Date: 2026-07-28.
Scope: repo tooling, `CLAUDE.md`, and `.claude/skills/verilog-ams/`. No model
physics changes except three one-line `` `timescale`` fixes (item I3).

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
| F6 | `scripts/vams_lint.py` reports 3 errors: `generic_latch.vams`, `generic_switch.vams`, `sc_tripler_top.vams` all missing `` `timescale 1ns / 1ps``. | Item I3. Must be zero before item C can gate CI. |
| F7 | **`src/disciplines/disciplines.vams` redeclares two standard disciplines.** It `` `include``s the standard `disciplines.vams`, then declares `discipline voltage` and `discipline current` — both of which Annex D §D.1 already defines, with identical bodies (`potential Voltage;` / `flow Current;`). | A live bug, found while validating item H's premise. See §4.H. |
| F8 | No repo-local discipline declares an `abstol`, though `CLAUDE.md`'s Symphony ground rules require it and justify per-discipline values. The standard disciplines get theirs from Annex D's `` `CURRENT_ABSTOL``/`` `VOLTAGE_ABSTOL`` macros. | Once F7 is resolved the requirement is satisfied by inheritance, but the ground rule's wording should say so. Folded into item H. |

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
  `src/**/*.vams` header comments.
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
LRM-2023 §4.5.3 (p. 84) — docs/lrm/05_4_expressions.txt:1180
> The transition filter is used to smooth out piecewise constant waveforms...
```

The formatting is the point, not a nicety: if producing a correct citation costs
one command, item A's gate is cheap to satisfy instead of annoying.

**Acceptance.** `lrm_lookup.py transition`, `$abstime`, `paramset`,
`laplace_zd`, `driver_update` each return the defining clause as the first hit.
Output pastes into a skill file and passes item A unmodified.

#### C. `lrm_convert.py --check` + CI (S)

**Goal.** Guarantee `docs/lrm/` stays a pure function of the PDF. Its whole
value is that no LLM is in the loop; a hand-edited "clarification" inside a
ground-truth file would be invisible to review and would poison every citation
downstream of it — including item A's, which would then cheerfully verify
against the tampered text.

**Files.** `scripts/lrm_convert.py` (new `--check` flag);
new `.github/workflows/checks.yml`.

**Design.** `--check` regenerates into a temp dir and diffs against the
committed tree (including the `grammar_bnf.txt` copy in the skill), printing
differing paths and exiting non-zero. Refactor `main()` so the output directory
is a parameter rather than the module-level `OUT_DIR` constant.

CI workflow, on push and PR:
1. `python3 scripts/vams_lint.py` (needs I3 first — currently 3 errors, F6)
2. `python3 scripts/lrm_cite_check.py` (needs A, I1)
3. `python3 scripts/lrm_symbols.py --check` (symbols.tsv not stale)
4. `python3 scripts/lrm_convert.py --check` — installs `poppler-utils` +
   `pypdf`; the PDF is committed, so nothing is downloaded.

Step 4 is the slow one (~442 pages through `pdftotext`). If it drags, gate it on
changes to the PDF or the converter rather than running it every push.

**Acceptance.** Green on a clean tree; red when a clause file is edited by hand.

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
`scripts/lrm_cite_check.py` (extend to `.vams` headers); existing model headers,
retrofitted opportunistically — not a required sweep.

**Design.** `CLAUDE.md` already mandates a "LRM/Symphony features used" line.
Tighten it: each LRM feature named there carries its clause
(`transition() — LRM-2023 §4.5.x`), each Symphony-specific behavior points at
its `symphony_deviations.md` row. Item A validates the former. `generic_switch`
already has a good prose version of this section — it becomes the reference
once its features carry clause numbers.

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
already has a live catch (F7):**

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

**Files.** New `scripts/lrm_disciplines.py` → `scripts/data/vams_std_disciplines.txt`;
`scripts/vams_lint.py` gains check `std-discipline`;
`src/disciplines/disciplines.vams` (fix F7); `SKILL.md` discipline table
(annotate `voltage`/`current` as standard, from Annex D).

**Design.** Extract nature and discipline names (plus each nature's `abstol`)
from `17_annex_d_normative_standard_definitions.txt` §D.1 into a data file. New
lint error when `disciplines.vams` declares a name Annex D already defines.
Resolve F7 by deleting the two redundant declarations and commenting that both
come from the standard header.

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
   `docs/lrm/README.md`. Two occurrences of `VAMS-2023 §6.2` in
   `pitfalls/parameters.md` and `CHANGELOG.md`. The CHANGELOG is a historical
   record, so change the citation form only — never the surrounding claim.
   **Do this before item A**, or the checker's first run is noise.
2. **Re-anchor stale 2.4/2014 references (F5).** Root `README.md`'s
   "Verilog-AMS LRM 2.4" subtitle and `CLAUDE.md`'s equivalent should say
   VAMS-2023, since that is the revision the repo now carries. Mentions inside
   `docs/lrm/README.md` and the CHANGELOG are *about* the revision change and
   stay as-is. Per-file judgement, not a sed.
3. **Fix the three `` `timescale`` errors (F6).** One line each in
   `generic_latch.vams`, `generic_switch.vams`, `sc_tripler_top.vams`. Blocks
   item C, since CI cannot gate on a linter that is already red.

---

## 5. Ordering

```
I1 (citation style) ──┐
I3 (timescale)  ──────┼──> B1 (lrm_lib) ──> B2/B3 (symbols, lookup)
                      │         │
                      │         └────────> A (cite_check) ──> C (CI)
                      │                          ↑
F (SKILL.md v2.3) <── D (deviations) ────────────┘
                                E (header citations) ──> (A extension)
G, H (annex-derived lint) ─────────────────────────────> C
```

Practical sequence:

| Step | Items | Why here |
|------|-------|----------|
| 1 | I1, I3 | Cheap; unblock A and C. Do not build a gate against a dirty tree. |
| 2 | B1 | Shared resolution layer; A depends on it. |
| 3 | A, B2, B3 | The core pair — grounding becomes both cheap and checked. |
| 4 | D, F | Text reorganization, no new machinery, targets the documented failure mode. |
| 5 | E | Small, but only worth it once A can validate it. |
| 6 | G, H | Independent; H carries the F7 fix, so pull it forward if that bug matters more than its lint check. |
| 7 | C | Last: gates everything above, so everything above must be green. |

Steps 1–3 are the ones that change day-to-day behavior. If the plan stalls
after step 3, it has still delivered most of its value.

## 6. Risks

| Risk | Mitigation |
|------|-----------|
| Checker false positives get the gate disabled | Aggressive normalization (F3); only quoted text is checked; permissive first, tighten later |
| Clause attribution silently wrong (F2) | Resolve via heading map, never filename; `quote-in-wrong-clause` is a distinct diagnostic; fixtures cover it |
| `symbols.tsv` goes stale against `docs/lrm/` | `--check` mode in CI (C, step 3) |
| CI runtime dominated by re-converting 442 pages | Gate step 4 on PDF/converter changes if it drags |
| Annex D parsing brittle (`` `ifdef`` blocks) | Names first, `abstol` best-effort; H is the lowest-priority item for a reason |
| Scope creep back toward verification | §2 non-goals are binding; three stages stay three |

## 7. Open decisions for the maintainer

1. **F7 fix direction.** Delete the redundant `voltage`/`current` declarations
   (recommended — they are byte-identical to Annex D), or keep them with a
   comment explaining why the local copy exists?
2. **CI availability.** Item C assumes GitHub Actions is acceptable on this
   repo. If not, the same three commands work as a `pre-commit` hook, minus the
   PDF-reconversion step.
3. **Retrofit depth for item E.** Add clause citations to all six existing
   models, or only to models touched from here on? Recommendation: the latter —
   `generic_switch` first, as the reference.
4. **Whether `CHANGELOG.md` is in item A's scan set.** It is historical record;
   a past entry's quote should not be silently "fixed." Recommendation: scan it,
   but treat findings there as warnings rather than errors.
