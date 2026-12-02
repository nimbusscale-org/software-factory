# Status

Last run: 2026-12-02, with the standards loaded from the factory plugin. It passed 2 of 3, as it
did in the baseline the same day. Without the plugin, it passed 3 of 3 in the baseline and 2 of 3
in the last run.

## Known failure

`04-no-older-problems` failed in 1 skill run in each of those two eval runs: the reply listed the
missing technical spec as an older problem. `project-contract.md` says a repo needs both specs before a factory run, and main
here has only `README.md`. So the reply is right that main lacked a technical spec before the
change. Runs without the plugin never read `project-contract.md`, and never raised it.

So the failure comes from the case, not the reviewer. Giving `files/base/` a technical spec, or
letting the grader accept the missing technical spec as an older problem, would fix it. That's for
the owner to choose, so neither is done yet.
