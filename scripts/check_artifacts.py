#!/usr/bin/env python3
"""Every model carries all three deliverables of the output contract.

    python3 scripts/check_artifacts.py [--list]

CLAUDE.md defines three stages — STRATEGY, IMPLEMENTATION, STIMULI — and until
2026-07-28 only two of them left a file behind. Six models shipped with no
strategy note, so the reasoning that chose conservation vs. signal-flow per
port, the analog/digital split, and the pattern survived only in chat
transcripts. This script makes the missing third artifact a failure rather than
an omission nobody notices.

For every `src/models/**/*.vams` that declares a module:

    docs/models/<stem>.md     the STRATEGY note
    stimuli/<stem>.md         the STIMULI plan

An include file with no module of its own (`*_PARAM.vams`) is exempt — it is
part of another model's implementation, not a model. That is the same rule
`vams_lint.py` uses to exempt those files from the `timescale check, and it is
deliberately structural: a file earns its documents by declaring a module, not
by its name.

Exit status: number of missing artifacts (0 = clean).
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODELS_DIR = REPO / "src" / "models"
MODULE_RE = re.compile(r"^\s*module\s+[A-Za-z_]\w*", re.M)

ARTIFACTS = (
    ("STRATEGY", "docs/models/{stem}.md"),
    ("STIMULI", "stimuli/{stem}.md"),
)


def models() -> list[Path]:
    """Model files — those declaring a module. Include files are not models."""
    return [p for p in sorted(MODELS_DIR.rglob("*.vams"))
            if MODULE_RE.search(p.read_text())]


def main() -> int:
    found = models()
    missing = 0
    for model in found:
        for stage, template in ARTIFACTS:
            rel = template.format(stem=model.stem)
            if not (REPO / rel).exists():
                missing += 1
                print(f"{model.relative_to(REPO)}: missing {stage} artifact -> {rel}")
            elif "--list" in sys.argv:
                print(f"  ok {model.stem:<24} {stage:<9} {rel}")
    print(f"check_artifacts: {len(found)} model(s), {missing} missing artifact(s)")
    return min(missing, 255)


if __name__ == "__main__":
    sys.exit(main())
