#!/bin/sh
# Run every repo check, in dependency order, stopping at the first failure.
#
#     sh scripts/check_all.sh          everything
#     sh scripts/check_all.sh --fast   skip the PDF reconversion (last step)
#
# There is no CI wiring by design (maintainer decision, 2026-07-28). That makes
# this script the whole enforcement story, so every step but the last depends on
# nothing but stdlib Python — there is no setup excuse for skipping them. The
# reconversion step needs pypdf + poppler-utils and skips itself when absent.
#
# A skipped step is reported in the final line, never absorbed into a green
# "all checks passed" (2026-07-28: it was, and the property nobody proved that
# run was the one guaranteeing docs/lrm/ still matches the PDF). A summary that
# omits what it did not check is the same failure the citation checker exists to
# stop.
#
# Adding CI later is a five-line workflow that calls this script.
set -e
cd "$(dirname "$0")/.."

FAST=0
[ "$1" = "--fast" ] && FAST=1

TOTAL=8
STEP=0
N_SKIPPED=0
SKIPPED=""

step() {
    STEP=$((STEP + 1))
    echo "== $STEP/$TOTAL  $1 =="
}

skip() {
    echo "   skipped: $1"
    N_SKIPPED=$((N_SKIPPED + 1))
    SKIPPED="$SKIPPED
   - step $STEP: $1"
}

step "vams_lint (structural rules in src/models)"
python3 scripts/vams_lint.py --self-test
python3 scripts/vams_lint.py

step "vams_lint --docs (the skeletons embedded in the skill)"
python3 scripts/vams_lint.py --docs

step "check_artifacts (every model has a STRATEGY note and a STIMULI plan)"
python3 scripts/check_artifacts.py

step "lrm_cite_check (every LRM citation and quote)"
python3 scripts/lrm_cite_check.py --self-test
python3 scripts/lrm_cite_check.py

step "models_index --check (src/models/INDEX.md not stale)"
python3 scripts/models_index.py --check

step "lrm_symbols --check (symbol index not stale)"
python3 scripts/lrm_symbols.py --check

step "lrm_annex_data --check (keyword/discipline data not stale)"
python3 scripts/lrm_annex_data.py --check

step "lrm_convert --check (docs/lrm/ is still a pure function of the PDF)"
if [ "$FAST" = "1" ]; then
    skip "--fast requested"
elif ! command -v pdftotext >/dev/null 2>&1; then
    skip "pdftotext not installed (apt-get install poppler-utils)"
elif ! python3 -c "import pypdf" >/dev/null 2>&1; then
    skip "pypdf not installed (pip install pypdf)"
else
    python3 scripts/lrm_convert.py --check >/dev/null && \
        echo "   docs/lrm/ matches the PDF"
fi

echo
if [ "$N_SKIPPED" -gt 0 ]; then
    echo "checks passed, but $N_SKIPPED of $TOTAL did NOT run:$SKIPPED"
else
    echo "all $TOTAL checks passed"
fi
