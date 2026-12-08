import pytest

from software_factory.review.command import parse_request
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

REPO_AND_PR = ["example-org/example-repo", "5"]


def test_review_command_reads_the_reviewer_to_run() -> None:
    request = parse_request([*REPO_AND_PR, "--reviewer", "quality-reviewer"])

    # FR-170: the reviewer's name as REVIEWER_NAMES gives it.
    assert request.reviewer == QUALITY_REVIEWER


def test_review_command_without_a_reviewer_runs_each_one() -> None:
    # FR-600-2.
    assert parse_request(REPO_AND_PR).reviewer is None


def test_review_command_refuses_a_name_that_isnt_a_reviewers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        parse_request([*REPO_AND_PR, "--reviewer", "fact-checker"])

    # FR-170: only a reviewer can be the one the review command runs.
    assert "--reviewer" in capsys.readouterr().err
