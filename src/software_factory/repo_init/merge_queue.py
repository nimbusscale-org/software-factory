"""The merge queue the init script has a project's default branch require."""

from typing import TYPE_CHECKING

from pydantic import Field

from software_factory.git.command import git
from software_factory.github.api import (
    GraphQL,
    Reply,
    Repo,
    RestPatch,
    RestReply,
    ask,
    patch,
)
from software_factory.github.board_settings import Change
from software_factory.repo_init.checks_workflow import (
    CHECKS_JOB,
    CHECKS_WORKFLOW_FILE,
    checks_workflow_gaps,
)
from software_factory.repo_init.github import RepoToSetUp, base_branch

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

# Ref.rules holds the rules of each active ruleset that applies to the branch.
READ_DEFAULT_BRANCH_RULES = """
query ReadDefaultBranchRules($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef {
      rules(first: 100) {
        nodes {
          type
          parameters {
            ... on RequiredStatusChecksParameters { requiredStatusChecks { context } }
          }
        }
      }
    }
  }
}
"""

CREATE_REPOSITORY_RULESET = """
mutation CreateRepositoryRuleset($input: CreateRepositoryRulesetInput!) {
  createRepositoryRuleset(input: $input) {
    ruleset { id }
  }
}
"""

RULESET_NAME = "Merge queue"


class StatusCheck(Reply):
    context: str


class RuleParameters(Reply):
    # Empty for a rule of any other type, whose parameters the read doesn't ask for.
    required_status_checks: list[StatusCheck] = Field(default_factory=list)


class BranchRule(Reply):
    type: str
    parameters: RuleParameters | None


class BranchRules(Reply):
    nodes: list[BranchRule]


class DefaultBranchWithRules(Reply):
    rules: BranchRules | None


class RepoWithRules(Reply):
    default_branch_ref: DefaultBranchWithRules | None


class ReadDefaultBranchRulesReply(Reply):
    repository: RepoWithRules


class CreatedRuleset(Reply):
    id: str


class CreatedRulesetPayload(Reply):
    ruleset: CreatedRuleset | None


class CreateRepositoryRulesetReply(Reply):
    create_repository_ruleset: CreatedRulesetPayload


def private_repo_warnings(found: RepoToSetUp) -> list[str]:
    """Meets FR-590-10."""
    if not found.is_private:
        return []
    warning = (
        f"{found.name_with_owner} is private. On GitHub Free, a private repo can have"
        " no merge queue, so a run's PR there merges without the merge queue's test"
        " against the latest commits of the default branch."
    )
    return [warning]


class UpdatedRepo(RestReply):
    allow_auto_merge: bool


async def merge_queue_changes(
    graphql: GraphQL, rest: RestPatch, found: RepoToSetUp, workflow: str | None
) -> list[Change]:
    """Meets FR-590-8, for the checks workflow on the default branch, `workflow`, and
    FR-623-1. Leaves a default branch that already requires the merge queue and the
    checks job as it is, and a repo that already allows auto-merge (FR-56)."""
    if found.is_private:
        return []
    rules = await default_branch_rules(graphql, Repo.parse(found.name_with_owner))
    workflow_is_ready = workflow is not None and not checks_workflow_gaps(workflow)
    adds_ruleset = workflow_is_ready and not requires_the_merge_queue(rules)
    changes: list[Change] = []
    if adds_ruleset:
        changes.append(ruleset_change(graphql, found))
    has_merge_queue = any(rule.type == "MERGE_QUEUE" for rule in rules)
    if not found.auto_merge_allowed and (adds_ruleset or has_merge_queue):
        changes.append(auto_merge_change(rest, found))
    return changes


def ruleset_change(graphql: GraphQL, found: RepoToSetUp) -> Change:
    line = (
        f"{found.name_with_owner}'s default branch doesn't require the merge queue with"
        f" the {CHECKS_JOB} check. It gets a ruleset that requires them."
    )

    async def create() -> None:
        variables: dict[str, JsonValue] = {"input": ruleset_input(found)}
        await ask(
            graphql,
            CREATE_REPOSITORY_RULESET,
            variables,
            CreateRepositoryRulesetReply,
        )

    return Change((line,), create)


def auto_merge_change(rest: RestPatch, found: RepoToSetUp) -> Change:
    """GitHub's GraphQL API can't change the setting, so this uses its REST API."""
    line = (
        f"{found.name_with_owner} doesn't allow auto-merge, so no PR can join its merge"
        " queue. Its setting that allows auto-merge gets turned on."
    )

    async def allow() -> None:
        fields: dict[str, JsonValue] = {"allow_auto_merge": True}
        await patch(rest, f"repos/{found.name_with_owner}", fields, UpdatedRepo)

    return Change((line,), allow)


async def default_branch_checks_workflow(found: RepoToSetUp, clone: Path) -> str | None:
    """The checks workflow on the default branch (FR-590-8), or None when it has
    none."""
    ref = f"origin/{base_branch(found)}"
    listed = await git(
        "ls-tree", "--name-only", ref, "--", CHECKS_WORKFLOW_FILE, cwd=clone
    )
    if not listed:
        return None
    return await git("show", f"{ref}:{CHECKS_WORKFLOW_FILE}", cwd=clone)


async def default_branch_rules(graphql: GraphQL, repo: Repo) -> list[BranchRule]:
    variables: dict[str, JsonValue] = {"owner": repo.owner, "name": repo.name}
    reply = await ask(
        graphql, READ_DEFAULT_BRANCH_RULES, variables, ReadDefaultBranchRulesReply
    )
    branch = reply.repository.default_branch_ref
    return [] if branch is None or branch.rules is None else branch.rules.nodes


def requires_the_merge_queue(rules: list[BranchRule]) -> bool:
    merge_queue = any(rule.type == "MERGE_QUEUE" for rule in rules)
    checks = {
        check.context
        for rule in rules
        if rule.type == "REQUIRED_STATUS_CHECKS" and rule.parameters is not None
        for check in rule.parameters.required_status_checks
    }
    return merge_queue and CHECKS_JOB in checks


def ruleset_input(found: RepoToSetUp) -> dict[str, JsonValue]:
    """ALLGREEN, so a PR whose check fails is removed from the merge queue, rather than
    merged with the PRs after it. The status check timeout is GitHub's default, since
    the init script can't know how long a project's checks take. The mutation has to
    give every merge queue setting, so each other one is GitHub's default."""
    return {
        "sourceId": found.id,
        "name": RULESET_NAME,
        "target": "BRANCH",
        "enforcement": "ACTIVE",
        "conditions": {"refName": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {
                "type": "MERGE_QUEUE",
                "parameters": {
                    "mergeQueue": {
                        "mergeMethod": "MERGE",
                        "groupingStrategy": "ALLGREEN",
                        "checkResponseTimeoutMinutes": 60,
                        "maxEntriesToBuild": 5,
                        "maxEntriesToMerge": 5,
                        "minEntriesToMerge": 1,
                        "minEntriesToMergeWaitMinutes": 5,
                    }
                },
            },
            {
                "type": "REQUIRED_STATUS_CHECKS",
                "parameters": {
                    "requiredStatusChecks": {
                        "requiredStatusChecks": [{"context": CHECKS_JOB}],
                        "strictRequiredStatusChecksPolicy": False,
                    }
                },
            },
        ],
    }
