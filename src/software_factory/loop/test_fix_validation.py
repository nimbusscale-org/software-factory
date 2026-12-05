from software_factory.github.review_findings import NumberedFinding, ReviewerFinding
from software_factory.loop.fix_validation import apply_fix_validation
from software_factory.roles.fix_validator import FixValidatorResult, Verdict


def important(finding_id: str) -> NumberedFinding:
    return NumberedFinding(
        finding_id=finding_id,
        finding=ReviewerFinding(
            reviewer="quality reviewer",
            file="src/tiles.py",
            line=12,
            label="F1",
            mark="important",
            problem=f"`count_tiles` fails on an empty list ({finding_id}).",
            details=(("Why this label", "It breaks the command."),),
            in_result="/findings/0",
        ),
    )


def verdict(finding_id: str, reason: str, *, accepted: bool) -> Verdict:
    return Verdict(finding_id=finding_id, accepted=accepted, reason=reason)


def test_hands_back_each_finding_whose_answer_it_didnt_accept_with_its_reason() -> None:
    findings = [important("R1-1"), important("R1-2"), important("R1-3")]
    result = FixValidatorResult(
        status="done",
        reason="Checked each answer.",
        verdicts=[
            verdict("R1-1", "The fix handles the empty list.", accepted=True),
            verdict("R1-2", "It still fails on a list of 1 tile.", accepted=False),
            verdict("R1-3", "The decline's reason is wrong: F1 holds.", accepted=False),
        ],
    )

    validated = apply_fix_validation(findings, result)

    # FR-440-4: each answer to a finding that the fix validator didn't accept, with its
    # reason.
    assert validated.rejected == {
        "R1-2": "It still fails on a list of 1 tile.",
        "R1-3": "The decline's reason is wrong: F1 holds.",
    }


def test_hands_back_nothing_when_it_accepted_each_answer() -> None:
    findings = [important("R1-1"), important("R1-2")]
    result = FixValidatorResult(
        status="done",
        reason="Checked each answer.",
        verdicts=[
            verdict("R1-1", "The fix handles the empty list.", accepted=True),
            verdict("R1-2", "The decline's reason holds.", accepted=True),
        ],
    )

    validated = apply_fix_validation(findings, result)

    # FR-440-4: an answer it accepted isn't handed back.
    assert validated.rejected == {}
