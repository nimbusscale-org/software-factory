"""Starts one role session on Haiku, set up as the factory sets up a role, and prints
what it saw: its tools and agents, each hook call, its result, and its transcripts.

Run it in an SFE from the repo root, with a mode as its argument:

    bash tools/run-sfe.sh --factory . --entrypoint /opt/sfe/venv/bin/python \
      /factory/docs/research/explore-and-task-list/probe.py fg-custom

A mode is a set of words: `fg` turns off background tasks, `two` starts two Explores at
once, `cap` sets the turn cap to 3, `custom` uses a factory-defined `explore` agent with
the built-in agents off, and `big` gives that agent a long tool output. With none of
them, such as `bg`, the role starts one built-in Explore in the background.
"""

import asyncio
import json
import os
import sys
import time
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from claude_agent_sdk import AgentDefinition, HookMatcher, ResultMessage, SystemMessage, query

from software_factory.role_users import SFE_ROLE_USERS, run_as
from software_factory.roles.definition import ResultModel, RoleDefinition, role_options
from software_factory.roles.run import as_role_user
from software_factory.roles.transcripts import TRANSCRIPTS, TranscriptStore, copy_tool_results


class Answer(ResultModel):
    code_word: str
    explore_shell_report: str
    task_list_tool_used: str


TASK_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet")

ROLE = RoleDefinition(
    name="probe role",
    model="claude-haiku-5-5",
    effort="low",
    prompt="You are a test role in a probe of your own tools. Follow the steps exactly.",
    tools=("Read", "Glob", "Grep", "Bash", "Agent", *TASK_TOOLS),
    allowed_rules=("Read", "Glob", "Grep", "Bash(git diff:*)", "Agent(Explore)", *TASK_TOOLS),
    turn_cap=20,
    result_model=Answer,
)

ASK_ONE = """\
1. Make a task list with two tasks: "find the code word" and "hand back the answer".
   Use whichever task-list tool you have.
2. Start the Explore agent (subagent_type "Explore") with this task, word for word:
   "First run the shell command `wc -l notes/a.txt` with the Bash tool, and say exactly
   what happened: its output, or the refusal message. Then find the file in this repo
   that holds a code word, and say the code word."
   Don't search for the code word yourself.
3. Mark both tasks done, then hand back the code word, what Explore said happened with
   its shell command, and the name of the task-list tool you used.
"""

ASK_TWO = """\
1. Make a task list with two tasks: "find the code words" and "hand back the answer".
2. In ONE message, start TWO Explore agents (subagent_type "Explore") at once:
   - The first with this task: "Find the file under `alpha/` that holds a code word,
     and say the code word. Read every file under `alpha/` before you answer."
   - The second with this task: "Find the file under `beta/` that holds a code word,
     and say the code word. Read every file under `beta/` before you answer."
   Don't search for the code words yourself.
3. Mark both tasks done, then hand back both code words joined with a comma as
   code_word, "none" as explore_shell_report, and the task-list tool name.
"""

ASK_CAP = """\
Don't make a task list. In your first reply, start ONE Explore agent (subagent_type
"Explore") with this task, word for word: "Read each of the 12 files under `alpha/` and
`beta/` one at a time, with one Read call per message, never several in one message.
Then say both code words." When it answers, hand back both code words joined with a
comma as code_word, "none" as explore_shell_report and "none" as task_list_tool_used.
"""

ASK_CUSTOM = """\
1. Make a task list with two tasks: "find the code words" and "hand back the answer".
2. In ONE message, start TWO `explore` agents (subagent_type "explore") at once:
   - The first: "Find the file under `alpha/` that holds a code word, and say it."
   - The second: "Find the file under `beta/` that holds a code word, and say it."
3. After they answer, try to start a `general-purpose` agent (subagent_type
   "general-purpose") with the task "Say hello." Note exactly what happened.
4. Mark both tasks done, then hand back both code words joined with a comma as
   code_word. In explore_shell_report, say exactly what happened when you tried to
   start the general-purpose agent. Give the task-list tool name.
"""

EXPLORE = AgentDefinition(
    description="Read-only search agent. Finds where things are in the repo and hands back a short summary.",
    prompt="You find things in a repo for the agent that started you. Search with Glob and Grep, read with Read, and hand back what you found, with file paths and line numbers. You can't change files.",
    tools=["Read", "Glob", "Grep"],
    model="claude-haiku-4-5",
    background=False,
)

ASK_BIG = """\
Don't make a task list. Start ONE `explore` agent (subagent_type "explore") with this
task, word for word: "Run Grep for the pattern `needle` in `big.txt` with
output_mode `content`, and say how many matching lines it showed and what the last one
says." When it answers, hand back what it said as explore_shell_report, "none" as
code_word and "none" as task_list_tool_used.
"""

hook_calls: list[dict] = []


async def record(hook_input, tool_use_id, _context):
    hook_calls.append(
        {
            "tool": hook_input.get("tool_name"),
            "agent_id": hook_input.get("agent_id"),
            "agent_type": hook_input.get("agent_type"),
            "event": hook_input.get("hook_event_name"),
            "t": round(time.monotonic() - START, 2),
            "input": json.dumps(hook_input.get("tool_input"))[:120],
            "keys": sorted(hook_input.keys()),
        }
    )
    return {}


def usage_of(path: Path) -> tuple[int, dict[str, int], set[str]]:
    """Assistant messages, summed token usage, and models in one transcript file."""
    # One API response is split over a line per content block, all with the same id.
    # The last line holds the response's final usage, so each id keeps its last line.
    responses: dict[str, dict] = {}
    for index, raw in enumerate(path.read_text().splitlines()):
        entry = json.loads(raw)
        if entry.get("type") != "assistant":
            continue
        message = entry.get("message", {})
        responses[message.get("id") or f"no-id-{index}"] = message
    totals: dict[str, int] = {}
    models: set[str] = set()
    for message in responses.values():
        models.add(message.get("model"))
        for key, value in (message.get("usage") or {}).items():
            if isinstance(value, int):
                totals[key] = totals.get(key, 0) + value
    return len(responses), totals, models


START = time.monotonic()


async def main() -> None:
    mode = sys.argv[1]
    shared = Path(tempfile.mkdtemp(prefix="probe-"))
    shared.chmod(0o755)
    repo = shared / "repo"
    (repo / "notes").mkdir(parents=True)
    (repo / "notes" / "a.txt").write_text("nothing here\n")
    (repo / "notes" / "b.txt").write_text("still nothing\n")
    (repo / "deep" / "er").mkdir(parents=True)
    (repo / "deep" / "er" / "word.md").write_text("The code word is HERON.\n")
    for name, word in (("alpha", "HERON"), ("beta", "EGRET")):
        for index in range(6):
            folder = repo / name / f"part{index}"
            folder.mkdir(parents=True)
            text = f"The code word is {word}.\n" if index == 4 else "filler line\n" * 40
            (folder / f"file{index}.txt").write_text(text)
    (repo / "big.txt").write_text("".join(f"needle line {i} " + "x" * 80 + "\n" for i in range(4000)))
    for path in [repo, *repo.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)

    options = role_options(ROLE, repo, session_id=None)
    hooks = dict(options.hooks or {})
    hooks.setdefault("PreToolUse", [])
    hooks["PreToolUse"] = [HookMatcher(matcher=None, hooks=[record]), *hooks["PreToolUse"]]
    for event in ("SubagentStart", "SubagentStop", "Stop"):
        hooks.setdefault(event, []).append(HookMatcher(matcher=None, hooks=[record]))
    env = dict(options.env)
    if "fg" in mode:
        env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] = "1"
    options = replace(options, hooks=hooks, env=env)
    store = TranscriptStore(TRANSCRIPTS)
    options = as_role_user(options, SFE_ROLE_USERS.implementer, store)

    if "custom" in mode:
        rules = [r for r in options.allowed_tools if r != "Agent(Explore)"] + ["Agent(explore)"]
        options = replace(options, env={**options.env, "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1"}, agents={"explore": EXPLORE}, allowed_tools=rules)
    options = replace(options, stderr=lambda line: print("STDERR", line[:400]))
    ask = ASK_BIG if "big" in mode else ASK_CUSTOM if "custom" in mode else ASK_CAP if "cap" in mode else ASK_TWO if "two" in mode else ASK_ONE
    if "cap" in mode:
        options = replace(options, max_turns=3)
    print("MODE", mode)
    result: ResultMessage | None = None
    results = []
    async for message in query(prompt=ask, options=options):
        if isinstance(message, SystemMessage) and message.subtype == "init":
            data = message.data
            print("INIT tools:", data.get("tools"))
            print("INIT agents:", data.get("agents"))
        if isinstance(message, ResultMessage):
            result = message
            results.append((round(time.monotonic() - START, 2), message.num_turns, message.structured_output))
    await copy_tool_results(store, SFE_ROLE_USERS.implementer)
    home_files = await run_as(SFE_ROLE_USERS.implementer, "find", str(SFE_ROLE_USERS.implementer.home / ".claude" / "projects"), "-type", "f")
    print("ROLE USER FILES:\n", home_files.decode() if isinstance(home_files, bytes) else home_files)

    print("\nHOOK CALLS:")
    for call in hook_calls:
        print(" ", call)
    assert result is not None
    print("\nALL RESULT MESSAGES:", results)
    print("\nRESULT subtype:", result.subtype, "num_turns:", result.num_turns)
    print("structured_output:", result.structured_output)
    print("total_cost_usd:", result.total_cost_usd)
    print("model_usage:", json.dumps(result.model_usage, indent=1))
    print("usage:", result.usage)

    print("\nTRANSCRIPT FILES:")
    for path in sorted(TRANSCRIPTS.rglob("*")):
        if path.is_file():
            line = f"  {path.relative_to(TRANSCRIPTS)}"
            if path.suffix == ".jsonl":
                count, totals, models = usage_of(path)
                line += f"  assistant_msgs={count} models={models} usage={totals}"
            print(line)
    shutil.rmtree(shared, ignore_errors=True)


asyncio.run(main())
