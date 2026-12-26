import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).parents[2] / "plugins" / "operations"
HOOKS_FILE = PLUGIN / "hooks" / "hooks.json"

REPO = "acme/app"
OTHER_REPO = "acme/tools"

SETTINGS = """[protected_files]
paths = ["ruff.toml", "mypy.ini", ".claude/hooks/"]
"""

# A stand-in for gh. It answers the calls the hook makes from state.json, which is next
# to it, as the real gh does, and fails on any other call.
FAKE_GH = r"""
import argparse, base64, json, os, re, sys
from pathlib import Path

state = json.loads((Path(__file__).parent / "state.json").read_text())


def fail(message, body=""):
    sys.stdout.write(body)
    sys.exit(message)


def pr_view(args):
    parser = argparse.ArgumentParser()
    parser.add_argument("pr", nargs="?")
    parser.add_argument("--repo", "-R")
    parser.add_argument("--json", required=True)
    options = parser.parse_args(args)
    if "pr view" in state["failing"]:
        fail("HTTP 502: Bad Gateway")
    folder = state["folders"].get(os.getcwd(), {})
    repo = options.repo or folder.get("repo")
    selector = options.pr or folder.get("branch")
    for pr in state["prs"]:
        if selector == pr["url"] or (
            repo == pr["repo"] and selector in (str(pr["number"]), pr["headRefName"])
        ):
            names = ("number", "url", "body", "headRefName", "changedFiles")
            fields = options.json.split(",")
            if not set(fields) <= set(names):
                fail("Unknown JSON field")
            print(json.dumps({field: pr[field] for field in fields}))
            return
    fail("no pull requests found")


def api(args):
    parser = argparse.ArgumentParser()
    parser.add_argument("endpoint")
    parser.add_argument("--paginate", action="store_true")
    parser.add_argument("--slurp", action="store_true")
    options = parser.parse_args(args)
    path, _, query = options.endpoint.lstrip("/").partition("?")
    if files := re.fullmatch(r"repos/([^/]+/[^/]+)/pulls/(\d+)/files", path):
        if "files" in state["failing"]:
            fail("gh: Bad Gateway (HTTP 502)")
        size = re.search(r"per_page=(\d+)", query)
        pr_files(files[1], int(files[2]), int(size[1]) if size else 30, options)
    elif settings := re.fullmatch(
        r"repos/([^/]+/[^/]+)/contents/software-factory\.toml", path
    ):
        if "settings" in state["failing"]:
            fail("gh: Bad Gateway (HTTP 502)")
        text = state["settings"].get(settings[1])
        if query:
            fail("the fake gh has only the default branch's settings file")
        if text is None:
            fail("gh: Not Found (HTTP 404)", '{"message":"Not Found","status":"404"}')
        content = base64.encodebytes(text.encode()).decode()
        print(json.dumps({"encoding": "base64", "content": content}))
    else:
        fail(f"the fake gh doesn't know {options.endpoint}")


def pr_files(repo, number, size, options):
    files = next(
        pr["files"]
        for pr in state["prs"]
        if (pr["repo"], pr["number"]) == (repo, number)
    )
    size = min(size, 100)
    pages = [files[i : i + size] for i in range(0, len(files), size)] or [[]]
    if not options.paginate:
        pages = pages[:1]
    print(json.dumps(pages if options.slurp else sum(pages, [])))


if sys.argv[1:3] == ["pr", "view"]:
    pr_view(sys.argv[3:])
elif sys.argv[1:2] == ["api"]:
    api(sys.argv[2:])
else:
    fail(f"the fake gh doesn't know {sys.argv[1:]}")
"""


class FakeGitHub:
    """What the fake gh answers from, and the folder a session merges from."""

    def __init__(self, tmp_path: Path) -> None:
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}")
        gh.chmod(0o755)
        # pytest gives each worker one parent folder for all its tests' folders.
        self.bytecode = tmp_path.parent / "bytecode"
        self.checkout = tmp_path / "checkout"
        self.checkout.mkdir()
        # Not the default branch's copy, so the hook has no reason to read it.
        (self.checkout / "software-factory.toml").write_text(
            "[protected_files]\npaths = []\n"
        )
        self.settings: dict[str, str] = {REPO: SETTINGS, OTHER_REPO: SETTINGS}
        self.prs: list[dict[str, object]] = []
        self.folders: dict[str, dict[str, str]] = {
            str(self.checkout): {"repo": REPO, "branch": "work"}
        }
        # The calls that fail: "pr view", "files" or "settings".
        self.failing: list[str] = []

    def add_pr(
        self, number: int, files: list[str], *, repo: str = REPO, branch: str = "work"
    ) -> dict[str, object]:
        pull_request: dict[str, object] = {
            "repo": repo,
            "number": number,
            "url": f"https://github.com/{repo}/pull/{number}",
            "body": "Closes #123\n",
            "headRefName": branch,
            "changedFiles": len(files),
            "files": [{"filename": name, "status": "modified"} for name in files],
        }
        self.prs.append(pull_request)
        return pull_request

    def save(self) -> None:
        state = {
            "settings": self.settings,
            "prs": self.prs,
            "folders": self.folders,
            "failing": self.failing,
        }
        (self.bin / "state.json").write_text(json.dumps(state))


@pytest.fixture
def github(tmp_path: Path) -> FakeGitHub:
    return FakeGitHub(tmp_path)


def merge_hooks() -> list[dict[str, str]]:
    """The hooks Claude Code runs before a `gh pr merge` in Bash."""
    entries = json.loads(HOOKS_FILE.read_text())["hooks"]["PreToolUse"]
    return [
        hook
        for entry in entries
        if entry["matcher"] == "Bash"
        for hook in entry["hooks"]
        if hook.get("if") == "Bash(gh pr merge *)"
    ]


async def run_shell(
    command: str, stdin: str, env: dict[str, str]
) -> tuple[int | None, str, str]:
    process = await asyncio.create_subprocess_exec(
        *("/bin/sh", "-c", command),
        # Not the folder the session's command runs in.
        cwd="/",
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate(stdin.encode())
    return process.returncode, stdout.decode(), stderr.decode()


def run_hook(github: FakeGitHub, stdin: str) -> str:
    """Runs the plugin's hook as Claude Code does, and gives back what it prints."""
    github.save()
    (hook,) = merge_hooks()
    env = {
        **os.environ,
        "PATH": f"{github.bin}{os.pathsep}{os.environ['PATH']}",
        "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
        "CLAUDE_PROJECT_DIR": str(github.checkout),
        # Otherwise a Python that has no bytecode for its standard library, and can't
        # write any next to it, compiles each module it imports at every start.
        "PYTHONPYCACHEPREFIX": str(github.bytecode),
        "PYTHONDONTWRITEBYTECODE": "",
    }
    returncode, stdout, stderr = asyncio.run(run_shell(hook["command"], stdin, env))
    assert returncode == 0, stderr
    return stdout.strip()


def before(github: FakeGitHub, command: str) -> str:
    """What the hook prints before a session runs `command` in its checkout."""
    tool_call = {
        "hook_event_name": "PreToolUse",
        "cwd": str(github.checkout),
        "permission_mode": "auto",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    return run_hook(github, json.dumps(tool_call))


def asked(printed: str) -> str:
    """The reason the owner sees. Fails when the hook didn't ask."""
    assert printed, "the hook didn't ask"
    output = json.loads(printed)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "ask"
    return str(output["permissionDecisionReason"])


def test_asks_before_merging_a_pr_that_changes_protected_files(
    github: FakeGitHub,
) -> None:
    github.add_pr(4812, ["src/app.py", "ruff.toml", ".claude/hooks/more/new.sh"])

    reason = asked(before(github, "gh pr merge 4812 --squash"))

    # FR-664-2, FR-664-5.
    assert "4812" in reason
    assert "ruff.toml" in reason
    assert ".claude/hooks/more/new.sh" in reason


@pytest.mark.parametrize(
    "files", [["src/app.py"], ["docs/ruff.toml", "ruff.toml.md", ".claude/hooks.md"]]
)
def test_prints_nothing_for_a_pr_that_changes_no_protected_file(
    github: FakeGitHub, files: list[str]
) -> None:
    github.add_pr(4812, files)

    # FR-647-1, TD-647-1: a file the project doesn't list isn't protected.
    assert not before(github, "gh pr merge 4812 --squash")


@pytest.mark.parametrize("settings", [None, "[check_docs]\nignore = []\n"])
def test_prints_nothing_for_a_repo_that_sets_no_protected_files(
    github: FakeGitHub, settings: str | None
) -> None:
    github.add_pr(4812, ["ruff.toml"])
    if settings is None:
        del github.settings[REPO]
    else:
        github.settings[REPO] = settings

    # FR-647-1: a project that sets no protected files has none.
    assert not before(github, "gh pr merge 4812")


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge",
        "gh pr merge --squash --delete-branch",
        "gh pr merge 4812",
        "gh pr merge work --squash",
        f"gh pr merge --squash https://github.com/{REPO}/pull/4812",
        'gh pr merge --squash --subject "Merge 77" --body 77 4812',
        'gh pr merge -s -t "Merge 77" -b 77 4812',
    ],
)
def test_finds_the_pr_the_command_names(github: FakeGitHub, command: str) -> None:
    github.add_pr(4812, ["ruff.toml"])
    github.add_pr(77, ["src/app.py"], branch="other")

    reason = asked(before(github, command))

    # FR-664-1, FR-664-2.
    assert "4812" in reason
    assert "ruff.toml" in reason


@pytest.mark.parametrize(
    "command",
    [
        f"gh pr merge 4812 --repo {OTHER_REPO}",
        f"gh pr merge --repo={OTHER_REPO} 4812",
        f"gh pr merge -R {OTHER_REPO} 4812 --squash",
        f"gh pr merge https://github.com/{OTHER_REPO}/pull/4812",
    ],
)
def test_finds_the_pr_in_the_repo_the_command_names(
    github: FakeGitHub, command: str
) -> None:
    # The same number in the checkout's own repo changes no protected file.
    github.add_pr(4812, ["src/app.py"])
    github.add_pr(4812, ["Makefile"], repo=OTHER_REPO)
    github.settings[OTHER_REPO] = '[protected_files]\npaths = ["Makefile"]\n'

    # FR-664-1, FR-664-2.
    assert "Makefile" in asked(before(github, command))


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 77 --squash && gh pr merge 4812 --squash",
        "cd {other} && gh pr merge --squash",
    ],
)
def test_asks_when_one_command_does_more_than_one_merge_from_the_folder(
    github: FakeGitHub, tmp_path: Path, command: str
) -> None:
    github.add_pr(77, ["src/app.py"])
    github.add_pr(4812, ["ruff.toml"], branch="lint")
    other = tmp_path / "other"
    other.mkdir()
    github.folders[str(other)] = {"repo": REPO, "branch": "lint"}

    printed = before(github, command.format(other=other))

    # FR-664-1, FR-664-3.
    asked(printed)


def test_asks_about_a_protected_file_past_the_first_page(github: FakeGitHub) -> None:
    github.add_pr(4812, [*(f"src/{n}.py" for n in range(250)), "ruff.toml"])

    # FR-664-1, FR-664-2.
    assert "ruff.toml" in asked(before(github, "gh pr merge 4812"))


def test_asks_about_a_protected_file_that_is_renamed_away(github: FakeGitHub) -> None:
    pull_request = github.add_pr(4812, ["old/ruff.toml"])
    pull_request["files"] = [
        {
            "filename": "old/ruff.toml",
            "previous_filename": ".claude/hooks/check.sh",
            "status": "renamed",
        }
    ]

    # FR-664-1, FR-664-2.
    assert ".claude/hooks/check.sh" in asked(before(github, "gh pr merge 4812"))
