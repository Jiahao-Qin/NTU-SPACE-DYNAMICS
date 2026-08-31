"""Shared bootstrap for the individual one-click case scripts."""

from pathlib import Path
import sys

SUITE_DIR = Path(__file__).resolve().parents[1]
if str(SUITE_DIR) not in sys.path:
    sys.path.insert(0, str(SUITE_DIR))

from run_suite import main


def run(case_id: str) -> None:
    raise SystemExit(main(["--case", case_id]))

