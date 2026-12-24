"""The messages that give the fix validator the implementer's answers to check, and
give the implementer back the ones the fix validator didn't accept."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.github.listed_calls import protected_file_lines
from software_factory.github.review_findings import FixRequestFinding
from software_factory.loop.fix_requests import fix_request_text
from software_factory.loop.messages import (
    ReviewedWork,
    block_quote,
    fact_check_text,
    finding_text,
    work_text,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.github.review_findings import (
        AnsweredFinding,
        NumberedFinding,
    )
    from software_factory.loop.messages import TaskIssue
    from software_factory.loop.protected_files import ChangedProtectedFile


@dataclass(frozen=True)
class FindingAnswers:
    """The implementer's answers to the findings the fix validator checks, and the
    fix validator's own reasons from its first check, by finding ID."""

    # The reason for each finding the implementer declined. A finding with
    # no reason here counts as fixed.
    declined: Mapping[str, str] = field(default_factory=dict)
    # Empty in a first check.
    earlier_reasons: Mapping[str, str] = field(default_factory=dict)
    # Each protected file the changes touch, when the answer is to a fix request
    # (TR-744-4). Empty for a round's findings.
    protected_files: Sequence[ChangedProtectedFile] = ()


ANSWER_CHANGED_NO_FILE = "The answer changed no file."


def fix_validator_message(
    issue: TaskIssue,
    findings: Sequence[AnsweredFinding],
    answers: FindingAnswers,
    *,
    changed_no_file: bool,
) -> str:
    """The message that starts the fix validator on the answers to `findings`, which
    are a round's findings, or one fix request.

    Of a finding the implementer fixed, it says only that it was fixed, with no
    account of how (TR-439-1). `changed_no_file` says whether the diff the fix validator
    gets is empty (TR-467-1).
    """
    parts = [work_text(ReviewedWork(issue))]
    if changed_no_file:
        parts.append(ANSWER_CHANGED_NO_FILE)
    if answers.protected_files:
        files = "\n".join(protected_file_lines(answers.protected_files))
        parts.append(
            "The changes you check touch these protected files. After each one comes"
            " the implementer's reason for the change, or that it gave none:\n\n"
            f"<protected_files>\n{files}\n</protected_files>"
        )
    if any(isinstance(n, FixRequestFinding) for n in findings):
        intro, tag = "The fix request to validate, with", "fix_request_to_validate"
    else:
        intro, tag = "The findings to validate, each with", "findings_to_validate"
    findings_text = "\n\n".join(
        answered_text(n) + answer_text(n, answers) for n in findings
    )
    parts.append(
        f"{intro} the implementer's answer:\n\n<{tag}>\n{findings_text}\n</{tag}>"
    )
    return "\n\n".join(parts) + "\n"


def answered_text(answered: AnsweredFinding) -> str:
    if isinstance(answered, FixRequestFinding):
        text = fix_request_text(answered)
        return f"### {answered.finding_id}, a fix request\n\n{text}"
    return finding_text(answered) + fact_check_text(answered)


def answer_text(answered: AnsweredFinding, answers: FindingAnswers) -> str:
    """The part of the fix validator's message that gives the implementer's answer to
    the finding, and the fix validator's reason from its first check, if it has one."""
    reason = answers.declined.get(answered.finding_id)
    if reason is None:
        text = "\n\n**The implementer's answer:** Fixed."
    else:
        text = (
            "\n\n**The implementer's answer:** Declined, with this reason:"
            f"\n\n{block_quote(reason)}"
        )
        if isinstance(answered, FixRequestFinding):
            text += (
                "\n\nEach problem of the fix request that the reason doesn't name"
                " counts as fixed."
            )
    earlier = answers.earlier_reasons.get(answered.finding_id)
    if earlier is not None:
        text += f"\n\n**Your reason from your first check:**\n\n{block_quote(earlier)}"
    return text


ROUND_GIVEN_BACK = (
    "The fix validator checked your answers to the round's important findings, and"
    " didn't accept your answer to these. Each one comes with your answer and the"
    " fix validator's reason. Fix each one, or decline it with a reason."
)


def fix_request_given_back(fix_request: str) -> str:
    """What opens the message that gives the fix request with the ID `fix_request`
    back. Its sentence on what to do with each problem restates FR-744-17."""
    return (
        f"The fix validator checked your answer to the fix request `{fix_request}`, and"
        " didn't accept it. The fix request comes with your answer and the fix"
        " validator's reason. Answer the whole fix request again: fix each problem it"
        " gives, or decline the problem with a reason. This answer replaces your"
        " earlier one, so name again each problem you still decline."
    )


LISTED_FINDINGS_INTRO = (
    "A review checked the items listed with your work, and found these problems in"
    " them. Fix each one, or decline it with a reason."
)


def given_back_message(
    findings: Sequence[AnsweredFinding],
    answers: FindingAnswers,
    listed_findings: Sequence[NumberedFinding] = (),
    *,
    intro: str,
) -> str:
    """Meets FR-440-4, and FR-590-11 with the decision reviewer's important findings
    in `listed_findings`. Leaves out the part for a list that's empty.

    `intro` opens the part for `findings`."""
    parts: list[str] = []
    if findings:
        parts.append(intro)
        parts.extend(answered_text(n) + given_back_text(n, answers) for n in findings)
    if listed_findings:
        parts.append(LISTED_FINDINGS_INTRO)
        parts.extend(answered_text(n) for n in listed_findings)
    return "\n\n".join(parts) + "\n"


def given_back_text(answered: AnsweredFinding, answers: FindingAnswers) -> str:
    reason = answers.declined.get(answered.finding_id)
    if reason is None:
        text = "\n\n**Your answer:** Fixed."
    else:
        text = (
            f"\n\n**Your answer:** Declined, with this reason:\n\n{block_quote(reason)}"
        )
    rejected = answers.earlier_reasons[answered.finding_id]
    return (
        f"{text}\n\n**Why the fix validator didn't accept it:**"
        f"\n\n{block_quote(rejected)}"
    )
