import asyncio
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices
from software_factory.evals.skill_run import case_skill_run, run_skill_once
from software_factory.evals.summary import skill_case_record
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.role_users import CLAUDE_AS_ROLE
from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import pytest
    from claude_agent_sdk import ClaudeAgentOptions, Message

    from software_factory.evals.summary import SkillCaseRecord
    from software_factory.roles.fake_agent_sdk import RawMessage, Turn

REPO_ROOT = Path(__file__).parents[3]
PROMPT = "Write a functional spec for the room booking app in docs/spec.md.\n"
SPEC = "docs/spec.md"
SPEC_TEXT = "**FR-1.** The app shall book rooms only.\n"
LIMIT = "The spec limits the app to booking rooms."
PLACE_FILES = f"""\
set -eu
git init -q -b main
git config user.name Eval
git config user.email eval@example.com
source {shlex.quote(str(REPO_ROOT / "evals" / "add-claude-md.sh"))} "$@"
git add -A
git commit -q --allow-empty -m 'Start the repo'
"""


def write_limits_case(tmp_path: Path, runs: int = 1) -> Path:
    """An eval case with skill runs, in `evals/cases/` with the shared grader that
    checks the session loaded the factory standards."""
    evals = tmp_path / "evals"
    grader = (REPO_ROOT / "evals" / "loads-standards-grader.md").read_text()
    write_case(evals, {"loads-standards-grader.md": grader})
    return write_case(
        evals / "cases" / "items-write-limits",
        {
            "case.yaml": (
                "name: items-write-limits\ndescription: D.\ntier: extended\n"
                "tags: [write]\ndefault: skill\n"
                f"skill: {{runs: {runs}, model: opus, max_turns: 30}}\n"
            ),
            "place-files.sh": PLACE_FILES,
            "prompt.md": PROMPT,
            "graders/skill/01-limit.md": (
                f"---\ntype: llm\nfocus: {{source: file, path: {SPEC}}}\n---\n\n"
                f"{LIMIT}\n"
            ),
            "graders/skill/02-reply.md": (
                "---\ntype: regex\ntarget: last_message\nmatch: contains\n---\n"
                "wrote the spec\n"
            ),
        },
    )


def assistant(*content: RawMessage, parent: str | None = None) -> RawMessage:
    return {
        "type": "assistant",
        "message": {
            "model": "claude-opus-5-5",
            "role": "assistant",
            "content": list(content),
        },
        "parent_tool_use_id": parent,
        "session_id": "11111111-2222-3333-4444-555555555555",
    }


def tool_use(name: str, tool_input: RawMessage) -> RawMessage:
    return {
        "type": "tool_use",
        "id": f"toolu_{name}",
        "name": name,
        "input": tool_input,
    }


def text(words: str) -> RawMessage:
    return {"type": "text", "text": words}


def writes_the_spec(*, loads_standards: bool = True) -> Turn:
    """A session that writes the spec, and loads the factory standards first when
    `loads_standards` is true."""

    def play(repo: Path) -> list[RawMessage]:
        (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
        (repo / SPEC).write_text(SPEC_TEXT)
        skill = tool_use("Skill", {"skill": "software-factory-standards:standards"})
        return [
            *([assistant(skill)] if loads_standards else []),
            assistant(tool_use("Write", {"file_path": str(repo / SPEC)})),
            # An agent's message, which isn't the session's own last message.
            assistant(text("Done reading."), parent="toolu_Agent"),
            assistant(text("I wrote the spec.")),
            result_message(total_cost_usd=0.5, num_turns=3, duration_ms=4000),
        ]

    return play


def stops_at_max_turns(repo: Path) -> list[RawMessage]:
    (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
    (repo / SPEC).write_text(SPEC_TEXT)
    return [
        assistant(text("I'll write the spec.")),
        result_message(subtype="error_max_turns", is_error=True, num_turns=30),
    ]


@dataclass(frozen=True)
class SessionCall:
    prompt: str
    options: ClaudeAgentOptions
    # The files in the session's `cwd` when it started.
    files: list[str]


@dataclass
class FakeSessions:
    """Plays one turn for each session, in its `cwd`, and keeps each call."""

    turns: list[Turn]
    calls: list[SessionCall] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        assert options.cwd is not None
        repo = Path(options.cwd)
        files = sorted(p.name for p in repo.iterdir() if p.name != ".git")
        self.calls.append(SessionCall(prompt, options, files))
        transport = ReplayTransport(self.turns.pop(0)(repo))
        return query(prompt=prompt, options=options, transport=transport)


def run_limits_case(
    tmp_path: Path,
    sessions: FakeSessions,
    judges: FakeJudges,
    *,
    ablation: bool = False,
) -> SkillCaseRecord:
    """Runs the eval case with as many skill runs, and ablation runs when `ablation` is
    true, as `sessions` has turns for."""
    runs = len(sessions.turns) // 2 if ablation else len(sessions.turns)
    services = EvalServices(
        role_query=FakeSessions([]),
        judge_query=judges,
        session_query=sessions,
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    case = load_case(write_limits_case(tmp_path, runs))
    skill_runs = [
        asyncio.run(
            run_skill_once(case_skill_run(case, number, ablation=kind), services)
        )
        for kind in ([False, True] if ablation else [False])
        for number in range(1, runs + 1)
    ]
    return skill_case_record(
        case.name, skill_runs, runs=runs, ablation_runs=runs if ablation else 0
    )


def test_session_starts_with_the_standards_plugin_in_the_cases_repo(
    tmp_path: Path,
) -> None:
    sessions = FakeSessions([writes_the_spec()])
    judges = FakeJudges({"limit": ["pass"] * 3})

    run_limits_case(tmp_path, sessions, judges)

    [call] = sessions.calls
    options = call.options
    # TR-43.
    assert options.plugins == [{"type": "local", "path": "/factory/plugins/standards"}]
    # TR-46.
    assert options.setting_sources == ["project"]
    assert call.files == ["CLAUDE.md"]
    # TR-42: the session gets the eval case's prompt, and the settings its case.yaml
    # gives, with Claude Code's own system prompt and tools.
    assert call.prompt == PROMPT
    assert (options.model, options.max_turns) == ("opus", 30)
    assert options.system_prompt == {"type": "preset", "preset": "claude_code"}
    assert options.tools == {"type": "preset", "preset": "claude_code"}
    assert options.permission_mode == "bypassPermissions"
    # TR-53, TD-62: Claude Code's own tools, but for web search and web fetch.
    assert {"WebSearch", "WebFetch"} <= set(options.disallowed_tools)
    # AD-7.
    assert (options.env["GH_TOKEN"], options.env["GITHUB_TOKEN"]) == ("", "")


def test_session_and_its_repo_are_the_implementers_users(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    sessions = FakeSessions([writes_the_spec()])

    run_limits_case(tmp_path, sessions, FakeJudges({"limit": ["pass"] * 3}))

    [call] = sessions.calls
    ran = [line.split("\t") for line in log.read_text().splitlines()]
    # TD-54, TD-56: Claude Code starts through the SFE's script that runs it as a
    # role's user, as the implementer's user.
    assert call.options.cli_path == CLAUDE_AS_ROLE
    assert call.options.env["FACTORY_ROLE_USER"] == "implementer"
    # TD-56: the implementer's user builds the session's repo too.
    assert any(
        user == "implementer" and command.endswith("place-files.sh")
        for user, command in ran
    )
    assert {user for user, _ in ran} == {"implementer"}


def test_skill_run_is_graded_on_what_its_session_did(tmp_path: Path) -> None:
    sessions = FakeSessions([writes_the_spec()])
    judges = FakeJudges({"limit": ["pass"] * 3})

    record = run_limits_case(tmp_path, sessions, judges)

    [skill_run] = record.skill_runs
    loads, limit, reply = skill_run.graders
    # TR-42.
    assert skill_run.passed
    assert (record.runs, record.passed_runs) == (1, 1)
    # TR-42: the loads-standards grader is added to a skill run's own graders.
    assert loads.file == "loads-standards-grader.md"
    assert loads.held
    assert (limit.file, limit.held) == ("01-limit.md", True)
    assert reply.held
    # TD-46.
    assert skill_run.last_message == "I wrote the spec."
    assert skill_run.files == {SPEC: SPEC_TEXT}
    assert (
        skill_run.session_cost_usd,
        skill_run.session_turns,
        skill_run.session_duration_ms,
    ) == (0.5, 3, 4000)
    assert skill_run.session_error is None


def test_session_that_doesnt_load_the_standards_fails(tmp_path: Path) -> None:
    sessions = FakeSessions([writes_the_spec(loads_standards=False)])
    judges = FakeJudges({"limit": ["pass"] * 3})

    record = run_limits_case(tmp_path, sessions, judges)

    [skill_run] = record.skill_runs
    # TR-42.
    assert not skill_run.graders[0].held
    assert not skill_run.passed


def test_ablation_runs_start_without_the_plugin_and_count_apart(
    tmp_path: Path,
) -> None:
    sessions = FakeSessions(
        [
            writes_the_spec(),
            writes_the_spec(),
            writes_the_spec(loads_standards=False),
            writes_the_spec(loads_standards=False),
        ]
    )
    judges = FakeJudges({"limit": ["pass"] * 9 + ["fail"] * 3})

    record = run_limits_case(tmp_path, sessions, judges, ablation=True)

    plugins = [call.options.plugins for call in sessions.calls]
    ablation_runs = [r for r in record.skill_runs if r.ablation]
    # TR-43.
    assert (
        plugins[:2] == [[{"type": "local", "path": "/factory/plugins/standards"}]] * 2
    )
    assert plugins[2:] == [[], []]
    # TR-46, TD-57.
    assert [call.files for call in sessions.calls] == [["CLAUDE.md"]] * 2 + [[]] * 2
    # TR-45.
    assert (record.runs, record.passed_runs) == (2, 2)
    assert (record.ablation_runs, record.passed_ablation_runs) == (2, 1)
    # TR-42: the loads-standards grader isn't added to an ablation run.
    assert [[g.file for g in r.graders] for r in ablation_runs] == [
        ["01-limit.md", "02-reply.md"]
    ] * 2


def test_each_skill_run_gets_a_new_repo_and_transcripts_folder(
    tmp_path: Path,
) -> None:
    sessions = FakeSessions([writes_the_spec(), writes_the_spec()])
    judges = FakeJudges({"limit": ["pass"] * 6})

    run_limits_case(tmp_path, sessions, judges)

    first, second = sessions.calls
    transcripts = tmp_path / "transcripts" / "skill-runs" / "items-write-limits"
    # TR-42: the spec the first session wrote isn't in the second session's repo.
    assert first.options.cwd != second.options.cwd
    assert second.files == ["CLAUDE.md"]
    assert sorted(p.name for p in transcripts.iterdir()) == ["1", "2"]
    # TR-42: each repo is removed once its skill run is graded.
    assert not Path(str(first.options.cwd)).exists()


def test_skill_run_whose_session_fails_is_recorded_and_the_next_runs(
    tmp_path: Path,
) -> None:
    sessions = FakeSessions([stops_at_max_turns, writes_the_spec()])
    judges = FakeJudges({"limit": ["pass"] * 3})

    record = run_limits_case(tmp_path, sessions, judges)

    stopped, passed = record.skill_runs
    # TR-42: a skill run whose session failed fails, and its graders aren't decided.
    assert not stopped.passed
    assert stopped.session_error == "The session reached its max_turns of 30 turns."
    assert stopped.graders == []
    assert stopped.last_message == "I'll write the spec."
    assert passed.passed
    assert (record.runs, record.passed_runs) == (2, 1)
