from typing import TYPE_CHECKING

from software_factory.evals.test_eval_run import (
    SKIPS_FINDING,
    FakeJudges,
    run_skips_case,
    skips_case,
)
from software_factory.loop.conftest import quality_reviewer_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def test_case_that_sets_no_inputs_starts_the_reviewer_with_none(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(skips_case(tmp_path), roles, judges, tmp_path / "transcripts")

    [call] = roles.calls
    # TR-47.
    assert "<earlier_findings>\nNone.\n</earlier_findings>" in call.prompt
    assert "<acceptance_test_files>" not in call.prompt


def test_role_starts_with_the_acceptance_test_files_its_case_sets(
    tmp_path: Path,
) -> None:
    case = skips_case(
        tmp_path, extra_role={"acceptance_test_files": ["test_prices.py"]}
    )
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(case, roles, judges, tmp_path / "transcripts")

    [call] = roles.calls
    # TR-47, TR-21: the files in the tags a run gives them in.
    assert (
        "<acceptance_test_files>\n- `test_prices.py`\n</acceptance_test_files>"
        in call.prompt
    )
