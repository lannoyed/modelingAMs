# Backlog — known drift and deferred work

Work that has been *identified* but not done. It lives here rather than in a
sentence at the bottom of a CHANGELOG entry, which is where the port-style
conversion sat from 2026-07-28 until an audit swept it up the same day — found
by luck, not by process.

The SKILL-UPDATE protocol (step 6) requires a delta that identifies work it does
not do to add it here. Closing an item means deleting its row and saying so in
the CHANGELOG.

| # | Item | Raised | Why it is not done |
|---|------|--------|--------------------|
| B1 | **Elaborate all six models on Symphony** and update each `// Symphony:` header line with the date and version. | 2026-07-28 (item G) | No simulator in this environment. Every model reads `not yet elaborated`, which is honest but means the library is verified against its own conventions and nothing else. **This is the single largest gap in the repo** — every other check proves internal consistency, not that the tool accepts the file. |
| B2 | **No live reference model for three of the four patterns.** `patterns/opamp.md`, `patterns/sensor.md` and the ADC half of `patterns/converter.md` point at no shipped model; each skeleton says so. | 2026-07-28 (item B) | Writing an op-amp, a sensor and an ADC is modelling work, not workflow work. Until then those skeletons are unverified against a real instantiation, and the SC sub-section of `converter.md` is the only pattern with a shipped model behind it. |
| B3 | **Promote `param-guard` from warning to error** once it has been quiet across several models. | 2026-07-28 (item F) | Its passthrough detection is a line-scan heuristic. A false error gets a linter switched off; a false warning gets it improved. Needs evidence before it gates. |
| B4 | **`check_all.sh` step 7 is unproven on any machine without poppler+pypdf**, including the container this round ran in. | 2026-07-28 (item H4) | The skip is now named in the summary rather than absorbed into a green result, so the gap is visible. Actually closing it needs the dependencies installed wherever the checks are run. |
| B5 | **`lrm_cite_check` cannot verify paraphrase**, by construction. Four model headers and two stimulus plans carried retired claims for weeks precisely because they paraphrased. | 2026-07-28 (item C) | A checker for paraphrase is an open problem. The mitigation shipped instead is protocol: SKILL-UPDATE step 5 requires a repo-wide sweep of retired wording, with the files listed on a `SUPERSEDES:` line. |
