from software_factory.github.issue import Issue
from software_factory.loop.issue_rules import issue_rule_reasons

TASK_BODY = (
    "## Why\n\nThe game needs tiles.\n\n"
    "## Design\n\nNone.\n\n"
    "## Do\n\n1. Add the tiles.\n\n"
    "## Acceptance criteria\n\n- The game has tiles.\n"
)


def issue(body: str, issue_type: str | None) -> Issue:
    return Issue.model_validate(
        {
            "id": "I_7",
            "number": 7,
            "title": "Add the tiles",
            "body": body,
            "parent": None,
            "issueType": None if issue_type is None else {"name": issue_type},
            "subIssues": {"totalCount": 0},
        }
    )


def test_issue_with_no_issue_type_is_refused() -> None:
    [reason] = issue_rule_reasons(issue(TASK_BODY, None))

    # FR-428-2: the reason for an issue with no issue type says it has none.
    assert "no issue type" in reason


def test_body_with_windows_line_ends_has_its_sections() -> None:
    body = TASK_BODY.replace("\n", "\r\n")

    # FR-428-4: a line that ends in a carriage return is still the heading.
    assert issue_rule_reasons(issue(body, "Task")) == []
