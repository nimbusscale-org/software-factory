import re

import pytest

from software_factory.roles.views import role_views

VIEWS = role_views()


def view_line(view: str, start: str) -> str:
    [line] = [line for line in view.splitlines() if line.startswith(f"- {start}: ")]
    return line


def denied_commands(view: str) -> set[str]:
    return set(re.findall(r"`Bash\((.+?):?\*?\)`", view_line(view, "Denied")))


def system_prompt(view: str) -> str:
    section = view.split("\n## System prompt\n", 1)[1]
    prompt = section.split("````text\n", 1)[1].split("\n````\n", 1)[0]
    # On one line, so a command that wraps in the prompt file still matches.
    return " ".join(prompt.split())


def test_role_with_an_unlimited_shell_runs_gh_with_no_login() -> None:
    unlimited = {
        name: view
        for name, view in VIEWS.items()
        if "no limit" in view_line(view, "Shell")
    }
    assert unlimited

    # TR-732-1.
    refused_gh = [
        name
        for name, view in unlimited.items()
        if any(command.split()[0] == "gh" for command in denied_commands(view))
    ]
    assert refused_gh == []
    # TR-732-1: `gh` finds no GitHub token in the role's environment.
    for view in unlimited.values():
        environment = view_line(view, "Environment")
        assert "`GH_TOKEN=`" in environment
        assert "`GITHUB_TOKEN=`" in environment


@pytest.mark.parametrize("file_name", list(VIEWS))
def test_prompt_with_a_stop_rule_names_the_commands_no_role_may_run(
    file_name: str,
) -> None:
    no_role_may_run = set.intersection(*map(denied_commands, VIEWS.values()))
    assert {"git push", "git commit"} <= no_role_may_run
    prompt = system_prompt(VIEWS[file_name])
    if '"stopped"' not in prompt:
        pytest.skip("The role's prompt has no rule on when to stop.")

    # FR-732-1: the role knows which commands to do a step without.
    assert [command for command in no_role_may_run if command not in prompt] == []
