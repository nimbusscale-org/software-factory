import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.definition import role_options
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import (
    PLAN_REVIEWER,
    PlanReviewerResult,
    plan_reviewer,
)
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

COPY = Path("/work/plan-review")
SESSION = "11111111-2222-3333-4444-555555555555"


def review(
    verdict: str | None,
    to_owner_reason: str | None,
    stopped_reason: str | None = None,
) -> dict[str, JsonValue]:
    return {
        "concerns": [
            {
                "concern": "No test checks the empty list.",
                "reasons": "The issue's second criterion is about it.",
                "suggested_approach": "Add a test with an empty list.",
                "minor": False,
            }
        ],
        "verdict": verdict,
        "to_owner_reason": to_owner_reason,
        "stopped_reason": stopped_reason,
    }


def turn(result: dict[str, JsonValue]) -> RoleTurn:
    return RoleTurn(PLAN_REVIEWER, lambda _: [result_message(structured_output=result)])


def start(roles: ScriptedQuery) -> PlanReviewerResult:
    """Starts the plan reviewer, which plays the first of `roles`' turns."""
    runner = RoleRunner(roles)
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))
    outcome = asyncio.run(
        runner.start(
            definition, "Review the plan.", COPY, FAKE_ROLE_USERS.plan_reviewer
        )
    )
    return outcome.result


def test_plan_reviewer_that_stopped_aborts_the_job() -> None:
    roles = ScriptedQuery(
        [turn(review(None, None, stopped_reason="The PR tool answered with an error."))]
    )

    # TR-31.
    with pytest.raises(RoleFailedError, match="The PR tool answered with an error"):
        start(roles)


@pytest.mark.parametrize("to_owner_reason", [None, "", "  "])
def test_plan_sent_to_the_owner_with_no_reason_aborts_the_job(
    to_owner_reason: str | None,
) -> None:
    roles = ScriptedQuery([turn(review("to_owner", to_owner_reason))])

    # FR-152: without a reason, the plan comment can't say why the plan waits on the
    # owner.
    with pytest.raises(RoleFailedError, match="gave no reason"):
        start(roles)


@pytest.mark.parametrize(
    ("verdict", "to_owner_reason"),
    [
        (None, None),
        ("passed", None),
        ("to_owner", "Only the owner can pick the file format."),
    ],
)
def test_plan_reviewers_review_is_kept(
    verdict: str | None, to_owner_reason: str | None
) -> None:
    roles = ScriptedQuery([turn(review(verdict, to_owner_reason))])

    result = start(roles)

    # FR-142, FR-146: a first review with no verdict, and a second one's verdict.
    assert result.verdict == verdict
    assert len(result.concerns) == 1


def test_plan_reviewer_resumes_its_session_for_its_second_review() -> None:
    roles = ScriptedQuery([turn(review(None, None)), turn(review("passed", None))])
    runner = RoleRunner(roles)
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))

    async def run() -> PlanReviewerResult:
        first = await runner.start(
            definition, "Review the plan.", COPY, FAKE_ROLE_USERS.plan_reviewer
        )
        second = await runner.resume(
            first, definition, "Review the planner's answers.", COPY
        )
        return second.result

    result = asyncio.run(run())

    # TD-68.
    assert [options.resume for options in roles.options_of(PLAN_REVIEWER)] == [
        None,
        SESSION,
    ]
    assert result.verdict == "passed"


def shell_refuses(command: str) -> bool:
    """Whether the plan reviewer's hook refuses the command before any rule is read."""
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))
    options = role_options(definition, COPY, session_id=None)
    assert options.hooks is not None
    [matcher] = options.hooks["PreToolUse"]
    [hook] = matcher.hooks
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(COPY),
        hook_event_name="PreToolUse",
        tool_name="Bash",
        tool_input={"command": command},
        tool_use_id="tool-use",
    )
    output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
    specific = output.get("hookSpecificOutput")
    return isinstance(specific, dict) and specific.get("permissionDecision") == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "git log --format='%h %s' -- docs/technical-spec.md",
        "git log -p -1 origin/acceptance/issue-7",
        "git show HEAD~2 --stat",
        'git blame -L 10,20 -- "src/tiles.py"',
        "git log --output-indicator-new=+ -p -1",
        "git log -- '*.py'",
        'git log --grep="a\\.b \\"quoted\\""',
        "git log --grep='a\\.b'",
        "git show 'HEAD^{tree}'",
    ],
)
def test_plan_reviewers_shell_runs_git_commands_that_read_the_history(
    command: str,
) -> None:
    # TR-56, TR-36.
    assert not shell_refuses(command)


@pytest.mark.parametrize(
    "command",
    [
        "cat docs/functional-spec.md",
        "git diff HEAD",
        "git log -1 --format=x --output=.git/config",
        "git show --output .git/config",
        "git log --outp=.git/config",
        'git log --out""put=.git/config',
        "git log --{output,x}=.git/config",
        "git log --outpu?=.git/config",
        "git log \\' --{output,x}=.git/config \\'",
        "git log 'unclosed",
        "git log 'a\\' --{output,x}=.git/config 'b'",
    ],
)
def test_plan_reviewers_shell_refuses_what_could_write_a_file(command: str) -> None:
    # TR-56, TR-36: the shell refuses each command no rule allows, and each git
    # command that could get `--output`.
    assert shell_refuses(command)
