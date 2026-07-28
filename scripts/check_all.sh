#!/bin/sh
# Run every repo check, in dependency order, stopping at the first failure.
#
#     sh scripts/check_all.sh          everything
#     sh scripts/check_all.sh --fast   skip the PDF reconversion (step 5)
#
# There is no CI wiring by design (maintainer decision, 2026-07-28). That makes
# this script the whole enforcement story, so steps 1-4 depend on nothing but
# stdlib Python — there is no setup excuse for skipping them. Step 5 needs
# pypdf + poppler-utils and skips itself with a notice when they are absent.
#
# Adding CI later is a five-line workflow that calls this script.
set -e
cd "$(dirname "$0")/.."

FAST=0
[ "$1" = "--fast" ] && FAST=1

echo "== 1/5  vams_lint (structural rules) =="
python3 scripts/vams_lint.py --self-test
python3 scripts/vams_lint.py

echo "== 2/5  lrm_cite_check (every LRM citation and quote) =="
python3 scripts/lrm_cite_check.py --self-test
python3 scripts/lrm_cite_check.py

echo "== 3/5  lrm_symbols --check (symbol index not stale) =="
python3 scripts/lrm_symbols.py --check

echo "== 4/5  lrm_annex_data --check (keyword/discipline data not stale) =="
python3 scripts/lrm_annex_data.py --check

echo "== 5/5  lrm_convert --check (docs/lrm/ is still a pure function of the PDF) =="
if [ "$FAST" = "1" ]; then
    echo "   skipped (--fast)"
elif ! command -v pdftotext >/dev/null 2>&1; then
    echo "   skipped: pdftotext not installed (apt-get install poppler-utils)"
elif ! python3 -c "import pypdf" >/dev/null 2>&1; then
    echo "   skipped: pypdf not installed (pip install pypdf)"
else
    python3 scripts/lrm_convert.py --check >/dev/null && \
        echo "   docs/lrm/ matches the PDF"
fi

echo
echo "all checks passed"
