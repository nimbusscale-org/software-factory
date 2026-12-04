"""The doc reviewer's reviews of a plan's edits to the specs (FR-158)."""

import asyncio
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, git
from software_factory.git.review_copy import BASE_COMMIT_AUTHOR, ReviewDiff
from software_factory.git.working_copy import bare_clone
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.messages import (
    EarlierOutcomes,
    ReviewedWork,
    reviewer_message,
)
from software_factory.loop.planner_test_files import edits_patch
from software_factory.loop.reviewers import DOC_REVIEW, ReviewContext, run_reviewers
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping, Sequence

    from software_factory.git.working_copy import Remote
    from software_factory.github.review_findings import Mark
    from software_factory.loop.planner_copy import PlannerCopy
    from software_factory.loop.planning import PlanningContext
    from software_factory.roles.planner import PlanAnswer

# Meets FR-159.
GIVEN_MARKS: frozenset[Mark] = frozenset({"important", "nit", "to_check"})
PLAN_EDITS_MESSAGE = "the plan's edits"


def given(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the planner gets from a review of its edits (FR-159)."""
    return [n for n in findings if n.finding.mark in GIVEN_MARKS]


@dataclass
class PlanDocReviewer:
    """The doc reviewer's reviews of the planner's edits to the files on the default
    branch, such as the specs."""

    context: PlanningContext
    copy: PlannerCopy
    # Each finding of its first review, which its second review gets (TR-58).
    first: list[NumberedFinding] = field(default_factory=list)

    async def first_review(self) -> list[NumberedFinding]:
        """The findings the planner gets from the first review."""
        self.first = await self.review(1, [], EarlierOutcomes((), (), (), PLANNER))
        return given(self.first)

    async def second_review(
        self, answers: Mapping[str, PlanAnswer]
    ) -> list[NumberedFinding]:
        """The findings the planner gets from the second review. `answers` holds the
        planner's answer to each point it got from the first review, by the point's
        ID."""
        outcomes = EarlierOutcomes(
            given_ids={n.finding_id for n in given(self.first)},
            declined_ids={i for i, answer in answers.items() if not answer.taken},
            dropped_ids=(),
            author=PLANNER,
        )
        return given(await self.review(2, self.first, outcomes))

    async def review(
        self,
        review_number: int,
        earlier: Sequence[NumberedFinding],
        outcomes: EarlierOutcomes,
    ) -> list[NumberedFinding]:
        """Each finding of the review, numbered, or none when the plan has no edits.

        The doc reviewer starts in a new session (TR-59), in a review copy of its own.
        """
        patch = await edits_patch(self.copy)
        # A plan with no edits gets no review (FR-158).
        if not patch.strip():
            return []
        context = self.context
        # With no acceptance test file's name, which TR-58 leaves out.
        message = reviewer_message(
            ReviewedWork(context.issue.body), earlier, outcomes, checks_passed=False
        )
        async with plan_edits_repo(context.remote, self.copy, patch) as (repo, diff):
            review_context = ReviewContext(
                context.runner,
                repo,
                diff,
                context.settings.turn_caps,
                context.role_users,
                has_parent_issue=context.issue.parent is not None,
            )
            reviews = await run_reviewers(
                review_context, (DOC_REVIEW,), lambda _: message, lambda ended: ended
            )
        findings = [finding for review in reviews for finding in review.findings]
        return [
            NumberedFinding(f"D{review_number}-{place}", finding)
            for place, finding in enumerate(findings, start=1)
        ]


@asynccontextmanager
async def plan_edits_repo(
    remote: Remote, copy: PlannerCopy, patch: str
) -> AsyncIterator[tuple[Path, ReviewDiff]]:
    """A repo of the workflow's own, which holds the default branch's last commit as
    the planner's copy has it, and a commit on it with `patch` applied. Hands back the
    repo, and the review diff between the two commits (TR-58).
    """
    async with bare_clone(remote) as clone:
        with tempfile.TemporaryDirectory(prefix="plan-edits-") as folder_name:
            folder = Path(folder_name)
            repo = folder / "repo"
            await asyncio.to_thread(repo.mkdir)
            await git("init", "--quiet", cwd=repo)
            # The repo reads the clone's commits through git's alternates file.
            alternates = repo / ".git" / "objects" / "info" / "alternates"
            await asyncio.to_thread(alternates.write_text, f"{clone / 'objects'}\n")
            patch_file = folder / "edits.patch"
            # `git` hands back the patch with no newline at its end. A binary file's
            # part of the patch ends with a blank line, and `git apply` skips that
            # file when its part is the last one and has lost the blank line. Two
            # newlines put it back, and a text file's part takes the blank line too.
            await asyncio.to_thread(
                patch_file.write_text, f"{patch}\n\n", encoding="utf-8"
            )
            # Applied to the index alone, since the repo needs only the commit.
            await git("read-tree", copy.start, cwd=repo)
            # The workflow user's config could otherwise refuse the patch for its
            # whitespace.
            await git(
                *("apply", "--cached", "--whitespace=nowarn", str(patch_file)),
                cwd=repo,
            )
            tree = await git("write-tree", cwd=repo)
            end = await git(
                *("commit-tree", "--no-gpg-sign", tree, "-p", copy.start),
                *("-m", PLAN_EDITS_MESSAGE),
                cwd=repo,
                extra_env=BASE_COMMIT_AUTHOR,
            )
            yield repo, ReviewDiff(copy.start, CommitId(end))
