from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.github.review_findings import FixRequestFinding, NumberedFinding

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import AnsweredFinding
    from software_factory.roles.implementer import DeclinedFinding


@dataclass
class Kept:
    """What a run keeps from the implementer's results, its round and the
    implementer's answers to it."""

    # The commit the implementer's next job starts from: the one its last job's changes
    # end at, the one its first job starts from, or the working copy's last commit when
    # its answer to a fix request starts, which can be a commit the run didn't make.
    work_end: CommitId
    # The run branch's last commit on GitHub when the implementer was last told of the
    # commits there that the run didn't make (TR-744-2). None when it has to be told
    # again, or when the run has no PR.
    told_of: CommitId | None = None
    # The round's findings, with the fix validator's last verdict on each one it
    # checked, and the mark FR-440-6 or FR-590-12 gives.
    findings: list[NumberedFinding] = field(default_factory=list)
    # Each fix request whose answer the fix validator checked, with its last verdict, by
    # ID.
    fix_requests: dict[str, FixRequestFinding] = field(default_factory=dict)
    # Each finding whose last answer from the implementer is a decline, by its ID
    # (TD-5), and each fix request it declined a problem of, by the fix request's ID.
    declined: dict[str, DeclinedFinding] = field(default_factory=dict)
    # The IDs of the findings and the fix requests the workflow gave the implementer.
    given: set[str] = field(default_factory=set)
    # The IDs of the findings the fact checker made dropped candidates.
    dropped: set[str] = field(default_factory=set)

    def counted(self) -> list[NumberedFinding]:
        """The findings, with each dropped one left out (FR-113)."""
        return [n for n in self.findings if n.finding_id not in self.dropped]

    def give(self, findings: Sequence[AnsweredFinding]) -> None:
        """Keeps that the implementer gets `findings`. Its answer to each one counts as
        a fix until one of its results declines it."""
        for answered in findings:
            self.given.add(answered.finding_id)
            self.declined.pop(answered.finding_id, None)

    def decline_reasons(self, findings: Sequence[AnsweredFinding]) -> dict[str, str]:
        """The reason for each of `findings` whose last answer is a decline."""
        return {
            n.finding_id: self.declined[n.finding_id].reason
            for n in findings
            if n.finding_id in self.declined
        }

    def update(self, findings: Sequence[AnsweredFinding]) -> None:
        """Puts each of `findings` in place of the kept finding with its ID, and keeps
        each fix request among them."""
        changed: dict[str, NumberedFinding] = {}
        for answered in findings:
            if isinstance(answered, FixRequestFinding):
                self.fix_requests[answered.finding_id] = answered
            else:
                changed[answered.finding_id] = answered
        self.findings = [changed.get(n.finding_id, n) for n in self.findings]
