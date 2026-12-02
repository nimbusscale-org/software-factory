import asyncio
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
import yaml
from claude_agent_sdk import query

from software_factory.config import factory_config
from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import (
    EvalRunError,
    EvalServices,
    eval_run_summary,
    role_model,
    run_case,
)
from software_factory.evals.summary import add_to_summary
from software_factory.evals.test_case import write_case
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.conftest import (
    SeenReviewCopies,
    finding,
    quality_reviewer_turn,
    stopped_quality_reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    ReplayTransport,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.quality_reviewer import (
    QUALITY_REVIEWER,
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.evals.case import EvalCase, RoleRuns
    from software_factory.evals.summary import RoleCaseRecord

ISSUE_BODY = "## Why\n\nThe cart needs a total.\n"
DESCRIPTION = "A planted bug, where the loop stops one price short."
SKIPS = "The review says the total skips the last price."
NAMES = "The review names prices.py."
PLACE_FILES = """\
set -eu
git init -q -b main
printf 'setup:\\n\\t@true\\n' > Makefile
echo 'A shop' > README.md
git add -A
git commit -q -m 'Add the shop'
git checkout -q -b total
echo 'def total(prices): return sum(prices[:-1])' > prices.py
git add -A
git commit -q -m 'Add the total'
"""


@dataclass
class FakeJudges:
    """Judges that hand back the next verdict for the grader whose statement holds a
    key of `verdicts`, and keep each call."""

    verdicts: dict[str, list[str]]
    prompts: list[str] = field(default_factory=list)
    options: list[ClaudeAgentOptions] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.prompts.append(prompt)
        self.options.append(options)
        grader = prompt.split("</grader>", maxsplit=1)[0]
        key = next(k for k in self.verdicts if k in grader)
        verdict = self.verdicts[key].pop(0)
        output: JsonValue = {
            "verdict": verdict,
            "reason": f"The statement is {verdict}.",
        }
        message = result_message(structured_output=output, total_cost_usd=0.01)
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )


def skips_case(
    tmp_path: Path, runs: int = 1, extra_role: dict[str, JsonValue] | None = None
) -> EvalCase:
    """`extra_role` holds more keys for the `role` section of the case's case.yaml."""
    role: dict[str, JsonValue] = {"name": "quality-reviewer", "runs": runs}
    folder = write_case(
        tmp_path / "cases" / "skips-last-item",
        {
            "case.yaml": yaml.safe_dump(
                {
                    "name": "skips-last-item",
                    "description": DESCRIPTION,
                    "tier": "extended",
                    "tags": [],
                    "default": "role",
                    "role": role | (extra_role or {}),
                }
            ),
            "place-files.sh": PLACE_FILES,
            "issue.md": ISSUE_BODY,
            "graders/role/01-skips.md": f"---\ntype: llm\n---\n\n{SKIPS}\n",
            "graders/role/02-names.md": f"---\ntype: llm\n---\n\n{NAMES}\n",
        },
    )
    return load_case(folder)


def role_of(case: EvalCase) -> RoleRuns:
    assert case.role is not None
    return case.role


def run_skips_case(
    case: EvalCase, roles: ScriptedQuery, judges: FakeJudges, transcripts: Path
) -> RoleCaseRecord:
    services = EvalServices(
        role_query=roles,
        judge_query=judges,
        session_query=FakeQuery([]),
        transcripts=transcripts,
        role_users=FAKE_ROLE_USERS,
    )
    return asyncio.run(run_case(case, role_of(case), services))


SKIPS_FINDING = finding("important", "The total skips the last price.")


def test_runs_the_role_on_the_cases_change_with_its_issue(tmp_path: Path) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING], seen)])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(skips_case(tmp_path), roles, judges, tmp_path / "transcripts")

    [call] = roles.calls
    [copy] = seen.copies
    reviewer = quality_reviewer(UNCOMMITTED_CHANGES)
    # TR-38.
    assert call.role == QUALITY_REVIEWER
    assert (call.options.model, call.options.effort) == (
        reviewer.model,
        reviewer.effort,
    )
    assert (
        call.options.max_turns == factory_config().settings.turn_caps.quality_reviewer
    )
    assert f"<issue>\n{ISSUE_BODY.strip()}\n</issue>" in call.prompt
    # TR-38: the review diff is the change on the case's branch.
    changed = run_git("diff", "HEAD", "--name-only", cwd=copy)
    assert changed.splitlines() == ["prices.py"]
    assert (copy / "Makefile").is_file()


def test_each_time_the_role_runs_gets_a_transcripts_folder_of_its_own(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])] * 2)
    judges = FakeJudges({"skips": ["pass"] * 6, "names": ["pass"] * 6})
    transcripts = tmp_path / "transcripts"

    record = run_skips_case(skips_case(tmp_path, runs=2), roles, judges, transcripts)

    case_transcripts = transcripts / "quality-reviewer" / "skips-last-item"
    # TR-38: each time the role runs gets a transcripts folder of its own.
    assert sorted(p.name for p in case_transcripts.iterdir()) == ["1", "2"]
    assert (case_transcripts / "2" / "agents.jsonl").is_file()
    assert (record.runs, record.passed_runs) == (2, 2)


def test_grader_holds_when_most_judges_pass_it(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges(
        {"skips": ["pass", "fail", "pass"], "names": ["fail", "pass", "fail"]}
    )

    record = run_skips_case(skips_case(tmp_path), roles, judges, tmp_path / "t")

    [role_run] = record.role_runs
    skips, names = role_run.graders
    # TR-42, TD-43.
    assert len(judges.prompts) == 6
    assert skips.held
    assert not names.held
    assert not role_run.passed
    assert record.passed_runs == 0
    # TR-41.
    assert sorted(j.reason for j in skips.judges) == [
        "The statement is fail.",
        "The statement is pass.",
        "The statement is pass.",
    ]
    # TD-46.
    assert (skips.file, skips.statement) == ("01-skips.md", SKIPS)
    assert role_run.role_result == {
        "status": "done",
        "reason": "1 findings, and 0 dropped.",
        "findings": [SKIPS_FINDING],
        "dropped": [],
    }


def test_judge_sees_only_the_grader_and_the_roles_result(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    run_skips_case(skips_case(tmp_path), roles, judges, tmp_path / "t")

    prompt = judges.prompts[0]
    grader = SKIPS if SKIPS in prompt else NAMES
    result = json.loads(prompt.split("<result>\n")[1].split("\n</result>")[0])
    # TD-42.
    assert prompt.startswith(f"<grader>\n{grader}\n</grader>")
    assert result["findings"] == [SKIPS_FINDING]
    assert DESCRIPTION not in prompt
    assert ISSUE_BODY.strip() not in prompt
    for options in judges.options:
        # TD-40.
        assert options.model == "claude-sonnet-5-5"
        assert options.thinking == {"type": "disabled"}
        # TD-41.
        assert options.tools == []
        # Bug: with the verdict before the reason, judges failed statements that
        # their own reasons showed were true.
        assert options.output_format is not None
        assert list(options.output_format["schema"]["properties"]) == [
            "reason",
            "verdict",
        ]


def test_time_whose_role_job_aborts_fails_and_the_next_time_runs(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery(
        [
            stopped_quality_reviewer_turn("`python3` printed: not found."),
            quality_reviewer_turn([SKIPS_FINDING]),
        ]
    )
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})

    record = run_skips_case(skips_case(tmp_path, runs=2), roles, judges, tmp_path / "t")

    aborted, passed = record.role_runs
    # TR-42: a time whose role's job aborted fails, and its graders aren't judged.
    assert not aborted.passed
    assert aborted.role_error is not None
    assert "`python3` printed: not found." in aborted.role_error
    assert aborted.graders == []
    assert passed.passed
    assert record.passed_runs == 1
    # TD-46: the result of a role that stopped is kept too.
    assert aborted.role_result is not None


def test_judge_that_gives_no_verdict_counts_as_a_fail(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])

    def no_verdict(
        *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        message = result_message(subtype="error_max_structured_output_retries")
        message["is_error"] = True
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )

    services = EvalServices(
        role_query=roles,
        judge_query=no_verdict,
        session_query=FakeQuery([]),
        transcripts=tmp_path / "t",
        role_users=FAKE_ROLE_USERS,
    )

    case = skips_case(tmp_path)

    record = asyncio.run(run_case(case, role_of(case), services))

    [role_run] = record.role_runs
    # TR-42, TR-41.
    assert not role_run.passed
    assert all(j.verdict == "fail" for g in role_run.graders for j in g.judges)
    assert "error_max_structured_output_retries" in role_run.graders[0].judges[0].reason


def test_summary_records_the_factory_code_the_eval_run_ran(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})
    case = skips_case(tmp_path)
    record = run_skips_case(case, roles, judges, tmp_path / "t")
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "1",
    }

    add_to_summary(
        tmp_path, record, role_model(role_of(case)), eval_run_summary(environment)
    )

    summary = json.loads((tmp_path / "summary.json").read_text())
    # TD-45.
    assert summary["factory_commit"] == environment["FACTORY_EVAL_COMMIT"]
    assert summary["factory_changes_not_committed"] is True
    # TD-46.
    assert summary["judge_model"] == "claude-sonnet-5-5"
    assert summary["role_models"] == {QUALITY_REVIEWER: "claude-opus-5-5"}
    [case_record] = summary["eval_cases"]
    assert case_record["name"] == "skips-last-item"
    assert case_record["role_runs"][0]["graders"][0]["statement"] == SKIPS
    # TD-46: an eval case's record says which kind of run it holds.
    assert case_record["kind"] == "role"


def test_summary_keeps_the_eval_cases_each_worker_added(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})
    case = skips_case(tmp_path)
    record = run_skips_case(case, roles, judges, tmp_path / "t")
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "0",
    }
    folder = tmp_path / "run"
    folder.mkdir()

    # Each call passes a summary that holds no eval case, so the eval cases have to
    # come from the summary already in `folder`.
    for name in ("skips-last-item", "skips-first-item"):
        add_to_summary(
            folder,
            record.model_copy(update={"name": name}),
            role_model(role_of(case)),
            eval_run_summary(environment),
        )

    summary = json.loads((folder / "summary.json").read_text())
    # TR-39.
    assert [c["name"] for c in summary["eval_cases"]] == [
        "skips-last-item",
        "skips-first-item",
    ]


def test_eval_run_without_the_factory_commit_doesnt_start() -> None:
    # TD-45.
    with pytest.raises(EvalRunError, match="FACTORY_EVAL_COMMIT"):
        eval_run_summary(
            {
                "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
                "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "0",
            }
        )
