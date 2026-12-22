#!/usr/bin/env python3
"""publish_model.py — publish a gate-passing retrain candidate.

Thin CLI entry point referenced by the retrain workflow and task-11. All logic lives in
prepare_release.py (assets copy + verification, update/model.json manifest, THANKS.md append,
release notes, release_plan.json). Run `publish_model.py --help` for options.

Typical use (only after retrain gates passed; smoke runs need --allow-failed-gates):
    python ml/publish_model.py --candidate-dir ml/artifacts/release_candidate \
        --repo kaixuanjun/ADeona --tag model-v<ver> --stats ml/artifacts/feedback_round_stats.json
"""
from __future__ import annotations

import sys

from prepare_release import main


if __name__ == "__main__":
    sys.exit(main())
