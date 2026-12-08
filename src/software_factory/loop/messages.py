import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.github.review_findings import MARK_NAMES, where, with_article

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.comment_check import FlaggedComment
    from software_factory.roles.implementer import Decision, DocCodeDisagreement

FINDINGS_INTRO = (
    "The reviewers reviewed your change. Here are their findings. Fix each one,"
    " or decline it with a reason."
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
        finding_text(numbered) + fact_check_text(numbered) for numbered in given
    )
    return "\n\n".join(parts) + "\n"


def fact_check_text(numbered: NumberedFinding) -> str:
    """What the fact checker found out about the finding (FR-114, TR-439-1), or empty
    when it didn't settle the finding.

    FR-121 says who gets it.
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
class TaskIssue:
    """What a role is told about the issue it works on."""

    body: str
    # A message names no number when it's None.
    number: int | None = None


def implementer_message(issue: TaskIssue) -> str:
    """The message that starts the implementer on the issue (TR-22)."""
    if issue.number is None:
        return issue.body
    return f"The task issue is issue #{issue.number}. Its body:\n\n{issue.body}"


BACKTICK_RUN = re.compile(r"`+")

FLAGGED_INTRO = (
    "The comment check checked each code comment your work on the issue added or"
    " changed, and flagged the comments below. Each flag is advice. Change each"
    " comment you agree needs it, and keep the rest as they are, with no reason."
)


def flagged_comments_message(flagged: Sequence[FlaggedComment]) -> str:
    """The message that gives the implementer the comments the comment check flagged
    (FR-444-4)."""
    parts = [FLAGGED_INTRO]
    parts.extend(flagged_text(comment) for comment in flagged)
    return "\n\n".join(parts) + "\n"


def flagged_text(comment: FlaggedComment) -> str:
    lines = (
        f"line {comment.start}"
        if comment.start == comment.end
        else f"lines {comment.start} to {comment.end}"
    )
    return (
        f"### `{comment.path}`, {lines}\n\n"
        f"{fenced(comment.text)}\n\n"
        f"**What breaks the rule:**\n\n{block_quote(comment.breaks)}"
    )


def fenced(text: str) -> str:
    # Longer than any run of backticks in the text, so nothing in the text can end it.
    longest = max((len(run) for run in BACKTICK_RUN.findall(text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


@dataclass(frozen=True)
class ReviewedWork:
    """What a reviewer, the decision reviewer or the fact checker is told about the
    work, apart from what it's given to check."""

    # None when the work has no issue, such as a PR that closes no issue.
    issue: TaskIssue | None
    # The message leaves the list out when it's empty, so a review that doesn't know
    # the work's acceptance test files, such as the review command's, doesn't tell
    # the reviewer there are none.
    acceptance_files: Sequence[str] = ()


def reviewer_message(
    work: ReviewedWork,
    *,
    checks_passed: bool,
    earlier: Sequence[NumberedFinding] = (),
) -> str:
    """The message that starts a reviewer (TR-21, TR-26, TR-406-3).

    `checks_passed` says whether the check step passed on the work the reviewer
    reviews (FR-162, FR-164). When it's True, the message says which checks passed
    (TR-21). `earlier` holds the reviewer's own findings from its first review. The
    message has no part about them when it's empty.
    """
    parts = [work_text(work)]
    if checks_passed:
        parts.append(checks_text(work))
    if earlier:
        earlier_text = "\n\n".join(finding_text(n) for n in earlier)
        parts.append(
            "Your findings from your first review:\n\n"
            f"<earlier_findings>\n{earlier_text}\n</earlier_findings>"
        )
    return "\n\n".join(parts) + "\n"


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
        " ID or a bug. The check of new spec items' IDs passed: the ID of each item"
        " the run's work adds to `docs/functional-spec.md` or"
        " `docs/technical-spec.md` carries this run's issue number.\n\n"
        "Don't raise a candidate these checks settle, and don't spend turns checking"
        " one, such as a test that fails, a spec ID that doesn't exist, a new spec"
        " item's ID that doesn't carry the issue's number, or a test with no rule"
        " comment. Whether a test's comment names the right rule isn't settled."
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
    findings_text = "\n\n".join(finding_text(n) for n in findings)
    return (
        f"{work_text(work)}\n\n"
        "The findings to check:\n\n"
        f"<findings_to_check>\n{findings_text}\n</findings_to_check>\n"
    )


def decision_reviewer_message(
    work: ReviewedWork,
    disagreements: Sequence[DocCodeDisagreement],
    decisions: Sequence[Decision],
) -> str:
    """The message that starts the decision reviewer (TR-590-1)."""
    parts = [work_text(work)]
    if disagreements:
        texts = "\n\n".join(
            disagreement_text(place, disagreement)
            for place, disagreement in enumerate(disagreements, start=1)
        )
        parts.append(
            "The disagreements between a doc and the code that the implementer found"
            " and left as they were:\n\n"
            f"<disagreements>\n{texts}\n</disagreements>"
        )
    else:
        parts.append(
            "The implementer lists no disagreement between a doc and the code."
        )
    if decisions:
        texts = "\n\n".join(
            decision_text(place, decision)
            for place, decision in enumerate(decisions, start=1)
        )
        parts.append(
            "The decisions the implementer made on points the issue and the docs left"
            f" open:\n\n<decisions>\n{texts}\n</decisions>"
        )
    else:
        parts.append("The implementer lists no decision.")
    return "\n\n".join(parts) + "\n"


def disagreement_text(place: int, disagreement: DocCodeDisagreement) -> str:
    # Quoted, since the implementer's text can hold Markdown headings of its own.
    return (
        f"### Disagreement {place}\n\n"
        f"**The doc item:** {disagreement.item_id}\n\n"
        f"**The code:**\n\n{block_quote(disagreement.code)}\n\n"
        "**What the doc says, and what the code does:**\n\n"
        f"{block_quote(disagreement.disagreement)}"
    )


def decision_text(place: int, decision: Decision) -> str:
    # Quoted, since the implementer's text can hold Markdown headings of its own.
    return (
        f"### Decision {place}\n\n"
        f"**The text it's about:**\n\n{block_quote(decision.text)}\n\n"
        f"**What the text left unclear:**\n\n{block_quote(decision.unclear)}\n\n"
        f"**The decision, and why:**\n\n{block_quote(decision.decision)}"
    )


@dataclass(frozen=True)
class FindingAnswers:
    """The implementer's answers to the findings the fix validator checks, and the
    fix validator's own reasons from its first check, by finding ID."""

    # The reason for each finding the implementer declined. It fixed each other one.
    declined: Mapping[str, str] = field(default_factory=dict)
    # Empty in a first check.
    earlier_reasons: Mapping[str, str] = field(default_factory=dict)


ANSWER_CHANGED_NO_FILE = "The answer changed no file."


def fix_validator_message(
    issue: TaskIssue,
    findings: Sequence[NumberedFinding],
    answers: FindingAnswers,
    *,
    changed_no_file: bool,
) -> str:
    """The message that starts the fix validator on the answers to `findings`.

    Of a finding the implementer fixed, it says only that it was fixed, with no
    account of how (TR-439-1). `changed_no_file` says whether the answer's diff is
    empty (TR-467-1).
    """
    findings_text = "\n\n".join(
        finding_text(n) + fact_check_text(n) + answer_text(n, answers) for n in findings
    )
    changed = f"{ANSWER_CHANGED_NO_FILE}\n\n" if changed_no_file else ""
    return (
        f"{work_text(ReviewedWork(issue))}\n\n"
        f"{changed}"
        "The findings to validate, each with the implementer's answer:\n\n"
        f"<findings_to_validate>\n{findings_text}\n</findings_to_validate>\n"
    )


def answer_text(numbered: NumberedFinding, answers: FindingAnswers) -> str:
    """The part of the fix validator's message that gives the implementer's answer to
    the finding, and the fix validator's reason from its first check, if it has one."""
    reason = answers.declined.get(numbered.finding_id)
    if reason is None:
        text = "\n\n**The implementer's answer:** Fixed."
    else:
        text = (
            "\n\n**The implementer's answer:** Declined, with this reason:"
            f"\n\n{block_quote(reason)}"
        )
    earlier = answers.earlier_reasons.get(numbered.finding_id)
    if earlier is not None:
        text += f"\n\n**Your reason from your first check:**\n\n{block_quote(earlier)}"
    return text


GIVEN_BACK_INTRO = (
    "The fix validator checked your answers to the round's important findings, and"
    " didn't accept your answer to these. Each one comes with your answer and the fix"
    " validator's reason. Fix each one, or decline it with a reason."
)


def given_back_message(
    findings: Sequence[NumberedFinding], answers: FindingAnswers
) -> str:
    """Meets FR-440-4."""
    parts = [GIVEN_BACK_INTRO]
    parts.extend(
        finding_text(n) + fact_check_text(n) + given_back_text(n, answers)
        for n in findings
    )
    return "\n\n".join(parts) + "\n"


def given_back_text(numbered: NumberedFinding, answers: FindingAnswers) -> str:
    reason = answers.declined.get(numbered.finding_id)
    if reason is None:
        text = "\n\n**Your answer:** Fixed."
    else:
        text = (
            f"\n\n**Your answer:** Declined, with this reason:\n\n{block_quote(reason)}"
        )
    rejected = answers.earlier_reasons[numbered.finding_id]
    return (
        f"{text}\n\n**Why the fix validator didn't accept it:**"
        f"\n\n{block_quote(rejected)}"
    )


def work_text(work: ReviewedWork) -> str:
    """The part of a message that gives the work's task issue and its acceptance test
    files."""
    issue_text = "The change has no task issue."
    if work.issue is not None:
        named = "" if work.issue.number is None else f", issue #{work.issue.number}"
        # Tags, not headings, since the issue's body has headings of its own.
        issue_text = (
            f"The body of the change's task issue{named}:\n\n"
            f"<issue>\n{work.issue.body.strip()}\n</issue>"
        )
    if work.acceptance_files:
        files_text = "\n".join(f"- `{file}`" for file in work.acceptance_files)
        issue_text += (
            "\n\nThe acceptance test files:\n\n"
            f"<acceptance_test_files>\n{files_text}\n</acceptance_test_files>"
        )
    return issue_text


def finding_text(numbered: NumberedFinding) -> str:
    finding = numbered.finding
    parts = [
        f"### {numbered.finding_id}, {with_article(MARK_NAMES[finding.mark])}",
        f"{where(finding)}, labeled {finding.label}.",
        f"**Problem:** {finding.problem}",
    ]
    parts.extend(f"**{heading}:** {text}" for heading, text in finding.details)
    return "\n\n".join(parts)
