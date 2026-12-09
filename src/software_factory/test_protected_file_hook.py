import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from software_factory.conftest import commit_file, run_git

HOOK = Path(__file__).parents[2] / ".claude" / "hooks" / "ask-before-protected-file.py"
SETTINGS = Path(__file__).parents[2] / ".claude" / "settings.json"

PROTECTED_FILES = """[protected_files]
paths = [
    "ruff.toml",
    "lefthook.yml",
    ".claude/hooks/",
]
"""


async def run_python_on(
    script: Path, stdin: str, cwd: Path, env: dict[str, str]
) -> tuple[int | None, str, str]:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(script),
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate(stdin.encode())
    return process.returncode, stdout.decode(), stderr.decode()


def run_hook(project: Path, tool_call: dict[str, object]) -> dict[str, object]:
    """Runs the hook on a tool call's JSON in a session whose project is `project`,
    and gives back its `hookSpecificOutput`, or an empty dict when it prints none."""
    returncode, stdout, stderr = asyncio.run(
        run_python_on(
            HOOK,
            json.dumps(
                {"hook_event_name": "PreToolUse", "cwd": str(project), **tool_call}
            ),
            project,
            {**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        )
    )
    assert returncode == 0, stderr
    if not stdout.strip():
        return {}
    output: dict[str, object] = json.loads(stdout).get("hookSpecificOutput", {})
    return output


def edit(file: Path) -> dict[str, object]:
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(file), "old_string": "a", "new_string": "b"},
    }


def bash(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The session's main checkout, which lists its protected files."""
    checkout = tmp_path / "project"
    checkout.mkdir()
    run_git("init", "--quiet", cwd=checkout)
    (checkout / "src").mkdir()
    (checkout / "src" / "app.py").write_text("a = 1\n")
    (checkout / ".claude" / "hooks").mkdir(parents=True)
    (checkout / ".claude" / "hooks" / "x.sh").write_text("a\n")
    commit_file(checkout, "lefthook.yml", "a: 1\n")
    commit_file(checkout, "software-factory.toml", PROTECTED_FILES)
    return checkout


def test_asks_before_an_edit_of_a_protected_file_in_the_main_checkout(
    project: Path,
) -> None:
    output = run_hook(project, edit(project / "lefthook.yml"))

    # FR-647-1: an edit of a protected file asks the owner, and the reason names it.
    assert output.get("permissionDecision") == "ask"
    assert "lefthook.yml" in str(output.get("permissionDecisionReason"))


def test_asks_before_an_edit_of_a_protected_file_in_a_worktree(
    project: Path, tmp_path: Path
) -> None:
    worktree = tmp_path / "worktree"
    run_git("worktree", "add", "--quiet", "-b", "work", str(worktree), cwd=project)

    output = run_hook(project, edit(worktree / "lefthook.yml"))

    # Bug: an edit of a protected file in a worktree didn't ask the owner.
    assert output.get("permissionDecision") == "ask"
    assert "lefthook.yml" in str(output.get("permissionDecisionReason"))


def test_asks_before_a_write_of_a_file_under_a_protected_folder(project: Path) -> None:
    folder = project / ".claude" / "hooks" / "more"
    folder.mkdir()

    output = run_hook(
        project,
        {
            "tool_name": "Write",
            "tool_input": {"file_path": str(folder / "new.sh"), "content": "a\n"},
        },
    )

    # TD-647-1: an entry that ends in / covers each file in its subfolders too.
    assert output.get("permissionDecision") == "ask"
    assert "new.sh" in str(output.get("permissionDecisionReason"))


@pytest.mark.parametrize(
    "command", ["sed -i 's/a/b/' lefthook.yml", "sed -i 's/a/b/' .claude/hooks/x.sh"]
)
def test_asks_before_a_shell_command_that_names_a_protected_file(
    project: Path, command: str
) -> None:
    output = run_hook(project, bash(command))

    # Bug: a shell command that changed a protected file didn't ask the owner.
    assert output.get("permissionDecision") == "ask"


@pytest.mark.parametrize(
    "tool_call", [edit(Path("src") / "app.py"), bash("ls src && git status")]
)
def test_gives_no_decision_on_a_call_that_touches_no_protected_file(
    project: Path, tool_call: dict[str, object]
) -> None:
    tool_input = tool_call["tool_input"]
    assert isinstance(tool_input, dict)
    if "file_path" in tool_input:
        tool_input = {**tool_input, "file_path": str(project / tool_input["file_path"])}

    output = run_hook(project, {**tool_call, "tool_input": tool_input})

    # FR-647-1: a file the project doesn't list isn't protected.
    assert "permissionDecision" not in output


@pytest.mark.parametrize("settings", [None, "[protected_files\npaths = ["])
def test_asks_when_it_cannot_read_the_list(project: Path, settings: str | None) -> None:
    settings_file = project / "software-factory.toml"
    if settings is None:
        settings_file.unlink()
    else:
        settings_file.write_text(settings)

    output = run_hook(project, edit(project / "src" / "app.py"))

    # FR-647-1: when the hook can't read the project's list, it asks the owner.
    assert output.get("permissionDecision") == "ask"


def test_settings_have_no_ask_rule_for_the_main_checkout_only() -> None:
    settings = json.loads(SETTINGS.read_text())
    ask_rules = settings.get("permissions", {}).get("ask", [])

    # Bug: the ask rules in .claude/settings.json matched only the main checkout.
    assert [rule for rule in ask_rules if rule.startswith("Edit(/")] == []
