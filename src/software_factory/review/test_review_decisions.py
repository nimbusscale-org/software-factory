"""Tests of the review command with the decision reviewer, on a PR whose description
lists decisions on open points."""

import asyncio
import json
from typing import TYPE_CHECKING

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    doc_reviewer_turn,
    quality_reviewer_turn,
)
from software_factory.review.command import parse_request
from software_factory.review.review import (
    Review,
    ReviewRequest,
    ReviewServices,
    review_pull_request,
)
from software_factory.review.test_review import PR_ID, PR_NUMBER, open_pull_request
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage

SUMMARY = "I added the tiles, and they're right."
DECISION = (
    "The issue didn't say what happens when the bag runs out. A player whose hand"
    " can't be filled plays with fewer tiles."
)
DEPARTURE = "The tiles are in TILES.md, not in the rules."
# A description as the GitHub standards give a PR made in a person's session.
DESCRIPTION = (
    f"Closes #{ISSUE_NUMBER}\n\n{SUMMARY}\n\n"
    f"## Decisions on open points\n\n- {DECISION}\n\n"
    f"## Different from the issue\n\n- {DEPARTURE}\n"
)

IMPORTANT_PROBLEM = "A hand of fewer tiles breaks RULE-3, which says a hand has 7."
PRE_EXISTING_PROBLEM = "RULE-5 and the deal already disagreed on who deals first."
TO_CHECK_PROBLEM = "The decision may break a call the owner made in another issue."
WHAT_TO_CHECK = "Ask the owner whether a short hand was settled in a session."


def decision_finding(mark: str, problem: str, label: str = "F12") -> JsonValue:
    return {
        "file": "TILES.md",
        "line": 1,
        "label": label,
        "label_reason": "The decision breaks a rule the docs settle.",
        "mark": mark,
        "problem": problem,
        "failure_case": "A player draws from an empty bag and plays with 5 tiles.",
    }


def decision_reviewer_turn(findings: Sequence[JsonValue] = ()) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": f"{len(findings)} findings, and 0 dropped.",
            "findings": list(findings),
            "dropped": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


def open_fact_checker_turn() -> RoleTurn:
    """The fact checker leaves R1-1 open."""
    result: JsonValue = {
        "status": "done",
        "reason": "Left 1 finding open.",
        "settled": [],
        "still_open": [
            {
                "finding_id": "R1-1",
                "tried": "Read the issue and its parent issue.",
                "why_open": "No issue says how a short hand plays.",
                "what_to_check": WHAT_TO_CHECK,
            }
        ],
    }
    return RoleTurn(FACT_CHECKER, lambda _: [result_message(structured_output=result)])


def pull_request_with_decisions(author: Path) -> FakeGitHub:
    github = open_pull_request(author)
    [pull_request] = github.pull_requests
    pull_request.body = DESCRIPTION
    return github


def review_services(
    github: FakeGitHub,
    roles: ScriptedQuery,
    remote: Path,
    review_list: Path | None = None,
) -> ReviewServices:
    return ReviewServices(
        graphql=github,
        runner=RoleRunner(roles),
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        factory_version="0123456789ab",
        run_folder_name="20261208T120000Z-review-example-org-example-repo-5",
        review_list=review_list,
        role_users=FAKE_ROLE_USERS,
    )


def review(
    github: FakeGitHub,
    roles: ScriptedQuery,
    remote: Path,
    review_list: Path | None = None,
) -> Review:
    """Reviews the PR with no reviewer named."""
    request = ReviewRequest(repo=REPO, pull_request_number=PR_NUMBER)
    services = review_services(github, roles, remote, review_list)
    return asyncio.run(review_pull_request(request, services))


def test_decision_reviewer_reviews_a_pr_that_lists_a_decision(
    author: Path, remote: Path
) -> None:
    github = pull_request_with_decisions(author)
    roles = ScriptedQuery(
        [quality_reviewer_turn([]), doc_reviewer_turn(), decision_reviewer_turn()]
    )

    review(github, roles, remote)

    # FR-590-6.
    assert not roles.turns
    assert len(roles.prompts_of(DECISION_REVIEWER)) == 1
    # FR-90.
    [comment] = github.comments[PR_ID]
    assert DECISION_REVIEWER in comment


def test_decision_reviewer_gets_the_prs_decisions_and_the_issue(
    author: Path, remote: Path
) -> None:
    roles = ScriptedQuery(
        [quality_reviewer_turn([]), doc_reviewer_turn(), decision_reviewer_turn()]
    )

    review(pull_request_with_decisions(author), roles, remote)

    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    [options] = roles.options_of(DECISION_REVIEWER)
    # TR-590-2: the issue TR-26 gives, and the description's decisions section.
    assert f"issue #{ISSUE_NUMBER}" in prompt
    assert "The game needs tiles." in prompt
    assert DECISION in prompt
    # TR-590-2: none of the description outside that section.
    assert SUMMARY not in prompt
    assert DEPARTURE not in prompt
    # TR-590-2: the project's issues through the issue tool, and no tool that edits.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    assert not {"Edit", "Write", "NotebookEdit"} & set(options.tools or [])
    assert "Bash" not in options.allowed_tools


def test_decision_reviewers_findings_are_printed_listed_and_kept(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = pull_request_with_decisions(author)
    findings = [
        decision_finding("important", IMPORTANT_PROBLEM),
        decision_finding("pre_existing", PRE_EXISTING_PROBLEM),
    ]
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn(findings),
        ]
    )
    review_list = tmp_path / "reviews.jsonl"

    printed = review(github, roles, remote, review_list).printed()

    # FR-48, FR-23: the important finding is printed, and the pre-existing one isn't.
    assert IMPORTANT_PROBLEM in printed
    assert PRE_EXISTING_PROBLEM not in printed
    # FR-49, FR-25.
    [comment] = github.comments[PR_ID]
    assert PRE_EXISTING_PROBLEM in comment
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    [decision_entry] = [e for e in entries if e.get("reviewer") == DECISION_REVIEWER]
    # FR-63.
    assert len(decision_entry["finding_ids"]) == len(findings)
    assert [f["problem"] for f in decision_entry["result"]["findings"]] == [
        IMPORTANT_PROBLEM,
        PRE_EXISTING_PROBLEM,
    ]


def test_fact_checker_checks_the_decision_reviewers_findings_to_check(
    author: Path, remote: Path
) -> None:
    to_check = decision_finding("to_check", TO_CHECK_PROBLEM, label="V1")
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([to_check]),
            open_fact_checker_turn(),
        ]
    )

    printed = review(pull_request_with_decisions(author), roles, remote).printed()

    assert not roles.turns
    [prompt] = roles.prompts_of(FACT_CHECKER)
    # FR-116.
    assert TO_CHECK_PROBLEM in prompt
    # FR-117.
    assert WHAT_TO_CHECK in printed


def test_review_told_to_run_the_decision_reviewer_runs_only_it(
    author: Path, remote: Path
) -> None:
    github = pull_request_with_decisions(author)
    roles = ScriptedQuery([decision_reviewer_turn()])
    request = parse_request(
        [
            f"{REPO.owner}/{REPO.name}",
            str(PR_NUMBER),
            "--reviewer",
            "decision-reviewer",
        ]
    )

    printed = asyncio.run(
        review_pull_request(request, review_services(github, roles, remote))
    ).printed()

    # FR-170.
    assert request.reviewer == DECISION_REVIEWER
    assert [call.role for call in roles.calls] == [DECISION_REVIEWER]
    # FR-377-1.
    assert printed.startswith(f"Only the {DECISION_REVIEWER} reviewed your change")
    # FR-90, FR-377-1: what it posts names only the reviewer that ran.
    [comment] = github.comments[PR_ID]
    assert DECISION_REVIEWER in comment
    assert "quality reviewer" not in comment
    assert "doc reviewer" not in comment
