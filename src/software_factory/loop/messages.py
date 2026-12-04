from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.review_findings import MARK_NAMES, where, with_article

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from software_factory.github.review_findings import NumberedFinding

FINDINGS_INTRO = (
    "The reviewers reviewed your change. Here are their findings. Fix each one,"
    " or decline it with a reason."
)


def implementer_message(issue_body: str, plan_comment: str | None) -> str:
    """The message that starts the implementer (TR-22).

    With a plan comment, the issue's body and the plan comment are each in tags, not
    under a heading, since both have headings of their own.
    """
    if plan_comment is None:
        return issue_body
    return (
        f"<issue>\n{issue_body.strip()}\n</issue>\n\n"
        f"<plan_comment>\n{plan_comment.strip()}\n</plan_comment>\n"
    )


def findings_message(
    given: Sequence[NumberedFinding], intro: str = FINDINGS_INTRO
) -> str:
    """The message that gives the implementer a round's findings (FR-9), opening with
    `intro`.

    With the default `intro`, it names no reviewer, neither in its opening line nor on
    a finding. The implementer answers each finding the same way whichever reviewer it
    came from, so it has no need to know.
    """
    parts = [intro]
    parts.extend(
        finding_text(numbered, mark="") + fact_check_text(numbered)
        for numbered in given
    )
    return "\n\n".join(parts) + "\n"


def fact_check_text(numbered: NumberedFinding) -> str:
    """What the fact checker found out about the finding (FR-114), or empty when it
    didn't settle the finding.

    Only the implementer gets it, not the reviewer's later rounds. The reason TR-54
    gives for leaving out a dropped finding's evidence holds for this one too.
    """
    check = numbered.finding.fact_check
    if check is None:
        return ""
    # Quoted, since the fact checker's text can quote Markdown with headings of its
    # own, which would otherwise split the finding under its `###` heading.
    return (
        f"\n\nThe review labeled it {check.reviewer_label}, and the fact checker"
        f" labeled it {numbered.finding.label}."
        "\n\n**Why the fact checker's label fits:**"
        f"\n\n{block_quote(check.label_reason)}"
        "\n\n**What the fact checker ran or read, and what that showed:**"
        f"\n\n{block_quote(check.evidence)}"
    )


def block_quote(text: str) -> str:
    return "\n".join(f"> {line}".rstrip() for line in text.splitlines())


@dataclass(frozen=True)
class ReviewedWork:
    """What a reviewer or the fact checker is told about the work, apart from the
    findings."""

    # None when the work has no issue, such as a PR that closes no issue.
    issue_body: str | None
    # The message leaves the list out when it's empty, so a review that doesn't know
    # the work's acceptance test files, such as the review command's, doesn't tell
    # the reviewer there are none.
    acceptance_files: Sequence[str] = ()


@dataclass(frozen=True)
class EarlierOutcomes:
    """What became of the findings from earlier reviews, by finding ID: a run's earlier
    rounds, or the first review of a plan's edits."""

    # The ones the workflow gave the author.
    given_ids: Collection[str]
    # The ones the author declined.
    declined_ids: Collection[str]
    # The ones the fact checker made dropped candidates.
    dropped_ids: Collection[str]
    # The role the findings were given to, which the marks name: the implementer, or
    # the planner for a plan's edits.
    author: str = "implementer"


def reviewer_message(
    work: ReviewedWork,
    earlier: Sequence[NumberedFinding],
    outcomes: EarlierOutcomes,
    *,
    checks_passed: bool,
) -> str:
    """The message that starts a reviewer (TR-21, TR-26), or the doc reviewer on a
    plan's edits (TR-58).

    `earlier` holds the reviewer's own findings from the run's earlier rounds, or from
    its first review of the plan.
    `checks_passed` says whether the check step passed on the work the reviewer
    reviews (FR-162, FR-164). When it's True, the message says which checks passed
    (TR-21).
    """
    earlier_text = (
        "\n\n".join(
            finding_text(n, earlier_mark(n.finding_id, outcomes)) for n in earlier
        )
        if earlier
        else "None."
    )
    checks = f"{checks_text(work)}\n\n" if checks_passed else ""
    return (
        f"{work_text(work)}\n\n"
        f"{checks}"
        "The findings from earlier rounds:\n\n"
        f"<earlier_findings>\n{earlier_text}\n</earlier_findings>\n"
    )


def checks_text(work: ReviewedWork) -> str:
    """The part of a reviewer's message that says the check step passed on the work
    (TR-21)."""
    acceptance = ""
    if work.acceptance_files:
        acceptance = (
            " Each acceptance test file listed above passed on its own, run with"
            " `make test FILE=<path>`."
        )
    return (
        "The workflow's checks passed on the work you review. `make check` passed. It"
        " runs the project's checks, such as its tests and its linter. The"
        f" `Makefile` says which ones.{acceptance} The doc check passed: the"
        " factory's `check_docs.py`, run against the branch the work merges into,"
        " printed no `RULE` line. So each rule it checks holds, such as that each"
        " spec ID the docs and code cite exists. The test check passed: the factory's"
        " `check_tests.py` found no test whose body has no comment that names a spec"
        " ID or a bug.\n\n"
        "Don't raise a candidate these checks settle, and don't spend turns checking"
        " one, such as a test that fails, a spec ID that doesn't exist, or a test with"
        " no rule comment. Whether a test's comment names the right rule isn't settled."
        " A type"
        " error is settled when `make check` runs a type checker. An import that"
        " fails is settled when `make check` runs a test that imports the code. The"
        " checks settle only what they"
        " run. A case no test covers isn't settled, and neither is a `SIGNAL` line"
        " of the doc check, which is only worth a look."
    )


def fact_checker_message(
    work: ReviewedWork, findings: Sequence[NumberedFinding]
) -> str:
    """The message that starts the fact checker on `findings` (TR-50)."""
    findings_text = "\n\n".join(finding_text(n, mark="") for n in findings)
    return (
        f"{work_text(work)}\n\n"
        "The findings to check:\n\n"
        f"<findings_to_check>\n{findings_text}\n</findings_to_check>\n"
    )


def work_text(work: ReviewedWork) -> str:
    """The part of a message that gives the work's task issue and its acceptance test
    files."""
    issue_text = "The change has no task issue."
    if work.issue_body is not None:
        # Tags, not headings, since the issue's body has headings of its own.
        issue_text = (
            "The body of the change's task issue:\n\n"
            f"<issue>\n{work.issue_body.strip()}\n</issue>"
        )
    if work.acceptance_files:
        files_text = "\n".join(f"- `{file}`" for file in work.acceptance_files)
        issue_text += (
            "\n\nThe acceptance test files:\n\n"
            f"<acceptance_test_files>\n{files_text}\n</acceptance_test_files>"
        )
    return issue_text


def earlier_mark(finding_id: str, outcomes: EarlierOutcomes) -> str:
    """What the heading of an earlier finding adds after the finding's mark."""
    # Checked before TR-20's case, which leaves a dropped finding out, since the
    # implementer didn't get it either. The fact checker's evidence stays out (TR-54).
    if finding_id in outcomes.dropped_ids:
        return ", dropped by the fact checker"
    if finding_id in outcomes.declined_ids:
        # The author's reason stays out (TR-10, TR-58).
        return f", declined by the {outcomes.author}"
    if finding_id not in outcomes.given_ids:
        # Meets TR-20. A review of a plan's edits marks its findings the same way
        # (FR-158).
        return f", not given to the {outcomes.author}"
    return ""


def finding_text(numbered: NumberedFinding, mark: str) -> str:
    finding = numbered.finding
    parts = [
        f"### {numbered.finding_id}, {with_article(MARK_NAMES[finding.mark])}{mark}",
        f"{where(finding)}, labeled {finding.label}.",
        f"**Problem:** {finding.problem}",
    ]
    parts.extend(f"**{heading}:** {text}" for heading, text in finding.details)
    return "\n\n".join(parts)
