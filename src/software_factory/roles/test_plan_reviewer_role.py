from software_factory.roles.definition import OPUS
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import plan_reviewer
from software_factory.roles.shell_limit import allowed_commands


def test_plan_reviewer_uses_opus() -> None:
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))

    # AD-8.
    assert definition.model == OPUS


def test_plan_reviewers_shell_only_reads_the_git_history() -> None:
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))

    commands = allowed_commands(definition.tools, definition.allowed_rules)

    # TR-406-2: its shell reads only its copy's git history.
    assert commands is not None
    assert set(commands) <= {"git log", "git show", "git blame"}
