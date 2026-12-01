# Spec review: verify brief

Seven agents reviewed the whole functional spec and technical spec against the factory's doc
standards. Their findings are in `findings/`, one file per agent. Then one pass sorted them into 15
topics in `checked.md`, with a verdict on each: real, **weak**, merged with another, or dropped.
That pass read every finding against the spec text, but checked only about 15 of the code claims by
hand. `checked.md` lists the ones it checked, under "Where it stands".

Your job is to check the findings in your topics before the owner goes through them. Checking a
claim is narrower than finding one: each finding names its item, quotes the text and says what's
wrong. So confirm or refute each claim. Don't hunt for new problems.

## Where things are

All paths are under `scratch/spec-review/`.

- `checked.md`: the topics and verdicts.
- `findings/`: the agents' findings. A ref like `a4#8` is finding 8 in `findings/a4-technical-4.md`.
- `snapshot/`: the repo at main `008f3b7`, which every finding was made against. Read the specs,
  code, blueprints and standards from here, and nowhere else. The specs are `snapshot/docs/`. The
  standards are `snapshot/plugin/skills/standards/`.
- Your output file: `verified-<your agent name>.md` in this folder.

## What to do

1. Read `checked.md` in full, and the standards files the findings in your topics cite, such as
   `specs.md` and `project-docs.md`. Read the specs in full.
2. For each finding ref in your topics, read the finding in its file. Then check it:
   - Is the quoted spec text really there, and does it say what the finding says it does?
   - Is each claim about the code, a blueprint, a standards file or the README true? Open the file
     and look. Skip the claims `checked.md` already lists as checked.
   - Does the rule the finding cites really say that?
3. Judge the verdict in `checked.md`. Is it right to call the finding real, weak or dropped? Does
   each merge really join the same problem, or does it hide a separate one?
4. Edit nothing except your output file.

## Your output file

For each topic, one short section. Under it, one line per finding ref:

- `a4#8`: **holds**, **partly holds** or **doesn't hold**, with one sentence saying what you
  checked and what you found. For "partly" or "doesn't", quote the text that shows it.

Then, if any, one line per verdict in `checked.md` you'd change, with why. Say nothing about a
topic's verdict if you agree with it.

Write plainly, one idea per sentence. Your final reply is one line: how many refs hold, partly
hold and don't hold, and the path of your file.
