"""The errors that end a run with a reason for the owner, and what the run reads from
an error as it ends."""

from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.github.api import GitHubError
from software_factory.loop.acceptance import AcceptanceBranchError
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.comment_check import CommentCheckError
from software_factory.loop.continuation import AnswerNotOnPullRequestError
from software_factory.loop.contract import ContractError
from software_factory.loop.fix_requests import FixRequestsError, continued_pr
from software_factory.loop.job_list import JobListError
from software_factory.loop.rounds import NothingToReviewError
from software_factory.loop.run_end import Ending
from software_factory.role_users import RoleCommandError
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from software_factory.loop.fix_requests import Continuation
    from software_factory.roles.usage_limit import UsageLimit

# Each one means a job aborted (FR-80), the check step still failed after its last try
# (FR-164), or a resumed run's job list or its fix requests don't fit their schema
# (TR-14), or a continuation can't take in the acceptance branch's files, such as when
# one clashes with the default branch (FR-744-18), or its change isn't on the run's PR.
RUN_ENDING_ERRORS = (
    RoleFailedError,
    CommentCheckError,
    GitError,
    GitHubError,
    NothingToReviewError,
    CheckStepError,
    ContractError,
    RoleCommandError,
    TranscriptError,
    JobListError,
    FixRequestsError,
    AcceptanceBranchError,
    AnswerNotOnPullRequestError,
)


def unhandled_reason(error: Exception) -> str:
    return f"The workflow failed with an error it doesn't handle: {error!r}"


def ending_of(error: Exception, continuation: Continuation | None) -> Ending:
    """How `error` ends the run, or the run's `continuation` when it isn't None."""
    handled = isinstance(error, RUN_ENDING_ERRORS)
    pull_request = continued_pr(continuation)
    if isinstance(error, FixRequestsError):
        pull_request = error.pull_request
    return Ending(
        str(error) if handled else unhandled_reason(error),
        usage_limit_of(error),
        pull_request,
    )


def usage_limit_of(error: Exception) -> UsageLimit | None:
    """The usage limit `error` says its job reached, or None when it names none."""
    if isinstance(error, (RoleFailedError, CommentCheckError)):
        return error.usage_limit
    return None
