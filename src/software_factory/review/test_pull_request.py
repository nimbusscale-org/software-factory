from software_factory.review.pull_request import PullRequestToReview


def pull_request(body: str) -> PullRequestToReview:
    return PullRequestToReview.model_validate(
        {
            "id": "PR_5",
            "number": 5,
            "url": "https://github.com/example-org/example-repo/pull/5",
            "baseRefName": "main",
            "body": body,
            "closingIssuesReferences": {"totalCount": 0, "nodes": []},
        }
    )


def test_a_heading_in_a_code_block_doesnt_end_the_decisions() -> None:
    body = (
        "## Decisions on open points\n\n"
        "- I put a heading in the README:\n\n  ```md\n## Usage\n  ```\n\n"
        "- A short hand plays.\n\n"
        "## Different from the issue\n\n- The tiles are in TILES.md.\n"
    )

    listed = pull_request(body).listed_decisions()

    # TR-590-2: the section runs to the next heading, which a code block holds none of.
    assert "A short hand plays." in listed
    assert "TILES.md" not in listed


def test_an_indented_heading_ends_the_decisions() -> None:
    body = (
        "## Decisions on open points\n\n- A short hand plays.\n\n"
        "   ## Different from the issue\n\n- The tiles are in TILES.md.\n"
    )

    listed = pull_request(body).listed_decisions()

    # TR-590-2: Markdown reads a line indented by up to 3 spaces as a heading.
    assert "A short hand plays." in listed
    assert "TILES.md" not in listed
