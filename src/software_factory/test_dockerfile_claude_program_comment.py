import re
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
SPECS = ("docs/functional-spec.md", "docs/technical-spec.md")
SPEC_ID = re.compile(r"\b[A-Z]{2,3}-\d+(?:-\d+)?\b")


def _comment_above_chmod_step() -> str:
    lines = (REPO_ROOT / "Dockerfile").read_text().splitlines()
    step = next(
        index
        for index, line in enumerate(lines)
        if line.startswith("RUN chmod 0711") and line.rstrip().endswith("/claude")
    )
    comment: list[str] = []
    for line in reversed(lines[:step]):
        if not line.startswith("#"):
            break
        comment.insert(0, line)
    return "\n".join(comment)


def test_the_comment_on_claude_codes_program_cites_only_ids_the_specs_have() -> None:
    comment = _comment_above_chmod_step()
    cited = set(SPEC_ID.findall(comment))
    specs = "\n".join((REPO_ROOT / spec).read_text() for spec in SPECS)
    defined = set(
        re.findall(r"^\*\*([A-Z]{2,3}-\d+(?:-\d+)?)\.\*\*", specs, re.MULTILINE)
    )

    # Bug: the comment on Claude Code's program cited TR-50, which the specs
    # don't have, in place of TR-601-1.
    assert {"TR-21", "TR-22", "TR-601-1"} <= cited
    assert cited <= defined, f"IDs the specs don't have: {sorted(cited - defined)}"
