import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import (
    REPO,
    FakeGitHub,
    FakeIssue,
    FakePullRequest,
)
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    DocReview,
    SeenReviewCopies,
    doc_finding,
    doc_reviewer_turn,
    finding,
    push_files,
    quality_reviewer_turn,
    stopped_quality_reviewer_turn,
)
from software_factory.loop.reviewers import REVIEWERS
from software_factory.review.review import (
    Review,
    ReviewEndedError,
    ReviewRequest,
    ReviewServices,
    nothing_to_fix,
    review_pull_request,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
)
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

PR_NUMBER = 5
PR_ID = f"PR_{PR_NUMBER}"
# The setup leaves a file git ignores, as a project's environment would be.
SETUP_MAKEFILE = "setup:\n\t@mkdir -p .venv && touch .venv/ready\n"
FAILING_SETUP_MAKEFILE = "setup:\n\t@echo no npm; exit 1\n"
OTHER_ISSUE_NUMBER = 8


def open_pull_request(
    author: Path, makefile: str = SETUP_MAKEFILE, closes: list[int] | None = None
) -> FakeGitHub:
    """Pushes a PR's head that adds TILES.md, and hands back a fake GitHub that holds
    the PR.

    The default branch gets RULES.md after the PR's head branched off it.
    """
    push_files(author, {"Makefile": makefile, ".gitignore": ".venv/\n"})
    run_git("switch", "--quiet", "--create", "tiles", cwd=author)
    push_files_to(author, {"TILES.md": "Tiles\n"}, f"HEAD:refs/pull/{PR_NUMBER}/head")
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {"RULES.md": "Rules\n"})
    issues = [
        FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY),
        FakeIssue(
            number=OTHER_ISSUE_NUMBER, title="Add the rules", body="## Why\n\nRules.\n"
        ),
    ]
    pull_request = FakePullRequest(
        number=PR_NUMBER,
        base="main",
        head="tiles",
        title="Add the tiles",
        body="I added the tiles, and they're right.",
        closes=[ISSUE_NUMBER] if closes is None else closes,
    )
    return FakeGitHub(issues=issues, pull_requests=[pull_request])


def push_files_to(author: Path, files: dict[str, str], refspec: str) -> None:
    for name, text in files.items():
        (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Change the PR", cwd=author)
    run_git("push", "--quiet", "origin", refspec, cwd=author)


def start_review(
    github: FakeGitHub,
    roles: ScriptedQuery,
    remote: Path,
    review_list: Path | None = None,
) -> Review:
    services = ReviewServices(
        graphql=github,
        runner=RoleRunner(roles),
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        factory_version="0123456789ab",
        run_folder_name="20261127T120000Z-review-example-org-example-repo-5",
        review_list=review_list,
        role_users=FAKE_ROLE_USERS,
    )
    request = ReviewRequest(repo=REPO, pull_request_number=PR_NUMBER)
    return asyncio.run(review_pull_request(request, services))


def changed_files(review_copy: Path) -> list[str]:
    return run_git("diff", "HEAD", "--name-only", cwd=review_copy).splitlines()


def test_reviews_the_prs_changes_since_it_branched_off(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path)
    roles = ScriptedQuery([quality_reviewer_turn([], seen), doc_reviewer_turn()])

    start_review(open_pull_request(author), roles, remote)

    [copy] = seen.copies
    # FR-47.
    assert not roles.turns
    # TR-25.
    assert changed_files(copy) == ["TILES.md"]
    assert not (copy / "RULES.md").exists()
    # TR-23.
    assert (copy / ".venv" / "ready").exists()


def test_reviewer_gets_the_body_of_the_issue_the_pr_closes(
    author: Path, remote: Path
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(open_pull_request(author), roles, remote)

    [prompt] = roles.prompts_of(QUALITY_REVIEWER)
    # TR-26.
    assert f"<issue>\n{ISSUE_BODY.strip()}\n</issue>" in prompt
    assert "I added the tiles" not in prompt
    assert "<earlier_findings>\nNone.\n</earlier_findings>" in prompt


@pytest.mark.parametrize("closes", [[], [ISSUE_NUMBER, 8]])
def test_reviewer_gets_no_issue_when_the_pr_doesnt_close_one(
    author: Path, remote: Path, closes: list[int]
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(open_pull_request(author, closes=closes), roles, remote)

    [prompt] = roles.prompts_of(QUALITY_REVIEWER)
    # TR-26.
    assert "The change has no task issue." in prompt
    assert "<issue>" not in prompt


def test_prints_the_findings_the_implementer_would_get(
    author: Path, remote: Path
) -> None:
    findings = [
        finding("important", "The deal skips the last player."),
        finding("nit", "A name could be clearer."),
        finding("pre_existing", "The shuffle isn't seeded."),
    ]
    roles = ScriptedQuery([quality_reviewer_turn(findings), doc_reviewer_turn()])

    printed = start_review(open_pull_request(author), roles, remote).printed()

    # FR-48.
    assert "### R1-1, an important finding" in printed
    assert "### R1-2, a nit" in printed
    assert "The shuffle isn't seeded." not in printed


def test_prints_no_finding_without_an_important_one(author: Path, remote: Path) -> None:
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([finding("nit", "A name could be clearer.")]),
            doc_reviewer_turn(),
        ]
    )

    printed = start_review(open_pull_request(author), roles, remote).printed()

    # FR-48.
    assert nothing_to_fix(REVIEWERS) in printed
    assert "A name could be clearer." not in printed


def reviewer_turn_with_dropped(findings: list[JsonValue]) -> RoleTurn:
    def turn(cwd: Path) -> list[RawMessage]:
        dropped: JsonValue = {
            "file": "TILES.md",
            "line": 1,
            "problem": "The tiles could run out.",
            "label": "D1",
            "dropped_as": "false_claim",
            "reason": "The bag holds 100 tiles.",
        }
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Some findings, and 1 dropped.",
            "findings": findings,
            "dropped": [dropped],
        }
        return [result_message(structured_output=result, session_id=str(cwd))]

    return RoleTurn(QUALITY_REVIEWER, turn)


def test_posts_the_rest_of_the_review_on_the_pr(author: Path, remote: Path) -> None:
    findings: list[JsonValue] = [
        finding("important", "The deal skips the last player."),
        finding("nit", "A name could be clearer."),
        finding("pre_existing", "The shuffle isn't seeded."),
        finding("to_check", "The scores service may refuse a draw."),
    ]
    roles = ScriptedQuery([reviewer_turn_with_dropped(findings), doc_reviewer_turn()])
    github = open_pull_request(author)

    start_review(github, roles, remote)

    [comment] = github.comments[PR_ID]
    not_given, to_check = comment.split("## ")[1:]
    # FR-49.
    assert "R1-3" in not_given
    assert "R1-1" not in not_given
    assert "R1-2" not in not_given
    assert "R1-4" in to_check


def test_comment_names_the_reviewer_of_each_finding(author: Path, remote: Path) -> None:
    findings: list[JsonValue] = [
        finding("pre_existing", "The shuffle isn't seeded."),
        finding("to_check", "The scores service may refuse a draw."),
    ]
    roles = ScriptedQuery([quality_reviewer_turn(findings), doc_reviewer_turn()])
    github = open_pull_request(author)

    start_review(github, roles, remote)

    [comment] = github.comments[PR_ID]
    # FR-62.
    assert "**R1-1**, a pre-existing finding from the quality reviewer," in comment
    assert "**R1-2**, from the quality reviewer," in comment


def test_run_folder_keeps_the_review_with_its_finding_ids(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    findings = [
        finding("important", "The deal skips the last player."),
        finding("nit", "A name could be clearer."),
    ]
    roles = ScriptedQuery([quality_reviewer_turn(findings), doc_reviewer_turn()])
    review_list = tmp_path / "reviews.jsonl"

    start_review(open_pull_request(author), roles, remote, review_list)

    [review, doc_review] = [
        json.loads(line) for line in review_list.read_text().splitlines()
    ]
    # FR-63.
    assert (doc_review["round_number"], doc_review["reviewer"]) == (1, "doc reviewer")
    assert review["round_number"] == 1
    assert review["reviewer"] == "quality reviewer"
    assert review["finding_ids"] == {"R1-1": "/findings/0", "R1-2": "/findings/1"}
    assert review["result"]["findings"][1]["problem"] == "A name could be clearer."


def test_setup_that_fails_ends_without_a_review(author: Path, remote: Path) -> None:
    roles = ScriptedQuery(
        [quality_reviewer_turn([]), doc_reviewer_turn(timing=Timing(hangs=True))]
    )
    github = open_pull_request(author, makefile=FAILING_SETUP_MAKEFILE)

    # FR-64.
    with pytest.raises(ReviewEndedError, match="no npm"):
        start_review(github, roles, remote)

    # TR-34, FR-95.
    assert roles.prompts_of(QUALITY_REVIEWER) == []
    assert not github.comments


def test_reviewer_that_stops_ends_without_a_review(author: Path, remote: Path) -> None:
    roles = ScriptedQuery(
        [
            stopped_quality_reviewer_turn(
                "`python -c` printed: python: command not found."
            ),
            doc_reviewer_turn(timing=Timing(hangs=True)),
        ]
    )
    github = open_pull_request(author)

    # TR-31, FR-95, FR-64.
    with pytest.raises(ReviewEndedError) as ended:
        start_review(github, roles, remote)

    assert str(ended.value) == (
        "The quality reviewer stopped, since it couldn't do a step:"
        " `python -c` printed: python: command not found."
    )
    assert not github.comments


def test_comment_that_fails_to_post_is_printed(author: Path, remote: Path) -> None:
    findings = [
        finding("important", "The deal skips the last player."),
        finding("pre_existing", "The shuffle isn't seeded."),
    ]
    roles = ScriptedQuery([quality_reviewer_turn(findings), doc_reviewer_turn()])
    github = open_pull_request(author)
    github.broken.add("AddComment")

    printed = start_review(github, roles, remote).printed()

    # Bug: a comment GitHub refused threw away the finished review's findings.
    assert "### R1-1, an important finding" in printed
    assert "couldn't be posted on the PR" in printed
    assert "The shuffle isn't seeded." in printed


def test_comment_names_the_prs_author(author: Path, remote: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])
    github = open_pull_request(author)

    start_review(github, roles, remote)

    [comment] = github.comments[PR_ID]
    # Bug: the comment on a PR made outside a run named an implementer.
    assert "findings the PR's author didn't get" in comment
    assert "implementer" not in comment


def test_pr_with_no_changes_ends_without_a_review(author: Path, remote: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])
    github = open_pull_request(author)
    # The PR's head merged into the base branch.
    run_git("merge", "--quiet", "--no-edit", "tiles", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)

    with pytest.raises(ReviewEndedError, match="nothing to review"):
        start_review(github, roles, remote)

    # Bug: a merged PR got an empty review that said there was nothing to fix.
    assert roles.turns
    assert not github.comments


def test_review_that_ended_is_kept_when_the_other_reviewer_stops(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    doc_review_ended = asyncio.Event()
    roles = ScriptedQuery(
        [
            stopped_quality_reviewer_turn(
                "`python -c` printed: python: command not found.",
                Timing(waits_for=doc_review_ended),
            ),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("nit", "The item is vague.")]),
                timing=Timing(ended=doc_review_ended),
            ),
        ]
    )
    review_list = tmp_path / "reviews.jsonl"

    with pytest.raises(ReviewEndedError):
        start_review(open_pull_request(author), roles, remote, review_list)

    [review] = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63.
    assert (review["reviewer"], review["finding_ids"]) == (
        "doc reviewer",
        {"R1-1": "/findings/0"},
    )
