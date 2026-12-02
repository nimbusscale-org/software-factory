from typing import TYPE_CHECKING

from software_factory.evals.test_eval_run import (
    SKIPS_FINDING,
    FakeJudges,
    run_skips_case,
    skips_case,
)
from software_factory.loop.conftest import finding, quality_reviewer_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue


def test_case_that_sets_no_earlier_inputs_starts_the_role_as_a_first_round(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(skips_case(tmp_path), roles, judges, tmp_path / "transcripts")

    [call] = roles.calls
    # TR-47.
    assert "<earlier_findings>\nNone.\n</earlier_findings>" in call.prompt
    assert "<acceptance_test_files>" not in call.prompt


def test_role_starts_with_the_earlier_findings_and_acceptance_test_files_its_case_sets(
    tmp_path: Path,
) -> None:
    findings = {
        "R1-1": ("declined", finding("important", "The total is off by one.")),
        "R1-2": ("given", finding("nit", "The loop's name is vague.")),
        "R1-3": ("not_given", finding("pre_existing", "The cart has no test.")),
    }
    earlier: list[JsonValue] = []
    for finding_id, (status, fields) in findings.items():
        assert isinstance(fields, dict)
        earlier.append({"id": finding_id, "status": status, **fields})
    case = skips_case(
        tmp_path,
        extra_role={
            "earlier_findings": earlier,
            "acceptance_test_files": ["test_prices.py"],
        },
    )
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(case, roles, judges, tmp_path / "transcripts")

    [call] = roles.calls
    # TR-47, TR-21: the files and findings in the tags a run gives them in.
    assert (
        "<acceptance_test_files>\n- `test_prices.py`\n</acceptance_test_files>"
        in call.prompt
    )
    earlier_text = call.prompt.split("<earlier_findings>\n")[1]
    assert (
        earlier_text.index("R1-1")
        < earlier_text.index("R1-2")
        < earlier_text.index("R1-3")
    )
    # TR-47, TR-10.
    assert "R1-1, an important finding, declined by the implementer" in earlier_text
    assert "**Problem:** The total is off by one." in earlier_text
    assert "**Where it goes wrong:** A game with no tiles." in earlier_text
    # TR-47: a finding the implementer got and didn't decline says neither that it
    # was declined nor that it wasn't given.
    assert "### R1-2, a nit\n" in earlier_text
    # TR-47, TR-20.
    assert "R1-3, a pre-existing finding, not given to the implementer" in earlier_text
