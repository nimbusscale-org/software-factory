# Explore agents and a task list in a role session: what Claude Code does

2026-12-01. A record of what was tested on this date. It isn't kept up to date.

Issue: #241. The decisions that came out of it are AD-19 and TD-35 in `docs/technical-spec.md`,
which give the implementer explore agents on Opus, and a task list for every role, whose reason is
a code comment. #252 and #253 build them.

## Why this was tested

In a person's own Claude Code session in a new repo, Claude Code often starts Explore agents to
find where a change goes. The roles read the repo themselves, on Opus. The standards also tell
whoever follows them to copy a checklist into their task list, and no role had one. Before giving
roles either, the owner wanted to know how both behave in a session set up the way the factory
sets up a role: no setting sources, `dontAsk` permissions, the role's hooks, and the transcript
store.

## How it was tested

`probe.py` starts one role session in an SFE, as the implementer's role user, with the options
`role_options` and `as_role_user` give a role. Its tools are `Read`, `Glob`, `Grep`, `Bash`,
`Agent` and the task-list tools. Its shell is limited to `git diff` by the shell-limit hook. It
records every hook call, and prints the session's result and the transcripts the store wrote.

Every role in the tests ran on `claude-haiku-5-5` at `low` effort. The agent's model in the last
two tests was `claude-haiku-4-5`, so the transcripts show which model each agent used. Claude
Code was the one bundled with `claude-agent-sdk` 0.2.188. The six runs cost about $0.08 in all.

| Mode | What the role was told to do |
|---|---|
| `bg` | Make a task list, and start one built-in Explore that runs `wc -l` and finds a code word. |
| `fg-two` | Background tasks off. Start two built-in Explores in one message. |
| `fg-cap` | Background tasks off, turn cap 3. Start one Explore that reads 12 files one at a time. |
| `fg-custom` | A factory-defined `explore` agent, built-in agents off. Start two, then try `general-purpose`. |
| `fg-custom-big` | The same `explore` agent, given a search whose output is too long for the transcript. |

## Results

**The task list.** The tools are `TaskCreate`, `TaskUpdate`, `TaskList` and `TaskGet`. This Claude
Code has no `TodoWrite`. The role used them with no trouble.

**The built-in Explore is there with no setting sources.** The session listed the agents `claude`,
`Explore`, `general-purpose`, `Plan` and `statusline-setup`.

**The built-in Explore uses the role's model, not Haiku.** Its definition in Claude Code has
`model: "inherit"`, capped at Opus. In an Opus role it runs on Opus.

**The role's hooks apply to an agent's tool calls.** The Explore ran `wc -l notes/a.txt`, and the
shell-limit hook refused it with its usual message. A hook's input has `agent_id` and `agent_type`
when the call is an agent's.

**An agent runs in the background unless background tasks are off.** In `bg`, the `Agent` tool
answered "Async agent launched successfully" at once. The role got the factory's nudge to hand
back its result, and handed back "not yet available" for the code word. The Explore finished two
seconds later, its result reopened the session, and the role handed back the right answer. A
longer search would have left the first result standing. With
`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, the role waited for each agent. Setting
`background: false` in an agent's definition doesn't do this: Claude Code runs an agent in the
background unless the call itself asks it not to.

**Turning background tasks off also turns off background shell commands.** Claude Code's
[environment variables page](https://code.claude.com/docs/en/env-vars.md) says
`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` removes the `run_in_background` parameter from the Bash
tool as well as from agents. A shell command that runs too long also stays in the foreground. Before
the setting went in, no role had run a shell command in the background. The 68 run folders on the
owner's machine, from 2026-11-27 to 2026-12-01, held 2,527 Bash calls by roles. None set
`run_in_background`, and none was moved to the background.

**Agents started in one message run at the same time, in the foreground too.** In `fg-two` the two
Explores started 0.4 seconds apart and both finished at 10.1 seconds. The role handed back one
result, after both answered.

**An agent's turns don't count toward the role's turn cap.** In `fg-cap` the cap was 3. The
Explore made 14 model calls, and the role ended with success at 3 turns.

**The cost the session reports includes its agents'.** In `bg`, the tokens written to the cache
were 26,404: the role's 16,880 and the Explore's 9,524. In `fg-custom` the session's model usage
listed both models, with `claude-haiku-4-5` at $0.036 and `claude-haiku-5-5` at $0.004.

**An agent's transcript reaches the run folder.** The store wrote each agent's transcript to
`<session>/subagents/agent-<id>.jsonl`, next to the role's.

**An agent's long tool output reaches the run folder.** In `fg-custom-big`, the `explore` agent's
search output went to the session's own `tool-results` folder, which the workflow already copies.

**A factory-defined agent can be pinned to a model and kept to the factory's agents.** Passed in
the options' `agents`, the `explore` agent ran on `claude-haiku-4-5` while the role ran on
`claude-haiku-5-5`. With `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS=1`, starting `general-purpose`
failed with "Agent type 'general-purpose' not found. Available agents: explore".

## Running it again

From the repo root, with a mode from the table above:

```bash
bash tools/run-sfe.sh --factory . --entrypoint /opt/sfe/venv/bin/python \
  /factory/docs/research/explore-and-task-list/probe.py fg-custom
```

Each run gets a run folder, which holds the transcripts.
