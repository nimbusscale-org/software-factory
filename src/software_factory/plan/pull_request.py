import re
from typing import TYPE_CHECKING

from software_factory.github.api import GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

READ_PULL_REQUEST_TO_PLAN = """
query ReadPullRequestToPlan($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) { id number baseRefName headRefName body }
  }
}
"""

# GitHub takes a closing keyword such as `Closes` in uppercase too, so the match
# ignores case.
ISSUE_LINE = re.compile(r"(?:Closes|Part of) #(\d+)", re.IGNORECASE)


class PullRequestToPlan(Reply):
    # GitHub's node ID, which the API's mutations take.
    id: str
    number: int
    base_ref_name: str
    head_ref_name: str
    # The PR's description.
    body: str

    def issue_number(self) -> int | None:
        """The number of the issue the PR closes or is part of, or None when the PR
        names none (TD-406-5)."""
        first_line = self.body.split("\n", 1)[0].strip()
        match = ISSUE_LINE.fullmatch(first_line)
        return None if match is None else int(match.group(1))


class PlanPullRequestRepository(Reply):
    pull_request: PullRequestToPlan


class ReadPullRequestToPlanReply(Reply):
    repository: PlanPullRequestRepository


async def read_pull_request_to_plan(
    graphql: GraphQL, repo: Repo, number: int
) -> PullRequestToPlan:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(
        graphql, READ_PULL_REQUEST_TO_PLAN, variables, ReadPullRequestToPlanReply
    )
    return reply.repository.pull_request
