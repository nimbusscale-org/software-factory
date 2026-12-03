"""Checks that `[check_tests] ignore` in software-factory.toml leaves out only the eval
cases' files (CS-13).

Run it from the repo root: python3 tools/check-tests-ignore.py

It prints each pattern that doesn't start with evals/cases/ or /evals/cases/, and exits
with 1 when there's one, else 0.
"""

import sys
import tomllib
from pathlib import Path

SETTINGS_FILE = Path("software-factory.toml")
EVAL_CASES = ("evals/cases/", "/evals/cases/")


def main() -> int:
    settings = (
        tomllib.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if SETTINGS_FILE.is_file()
        else {}
    )
    patterns = settings.get("check_tests", {}).get("ignore", [])
    outside = [p for p in patterns if not p.startswith(EVAL_CASES)]
    for pattern in outside:
        print(pattern)
    if outside:
        print(
            f"Each pattern above in [check_tests] ignore in {SETTINGS_FILE} can match a"
            " file outside evals/cases/, so the test check could skip the project's own"
            " tests (CS-13).",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
