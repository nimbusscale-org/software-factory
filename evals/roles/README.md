# Role evaluations

These eval cases test the factory's roles, each as a whole: its model, effort, prompt, tools,
permission rules, turn cap and result schema. Each eval case runs one role on a small repo, in the
SFE, the way the review command runs it (TR-38). Then judges decide whether each of the eval case's
graders holds for the role's result.

The code that runs an eval case is in `src/software_factory/evals/`. `test_role_evals.py` here has
one pytest test for each eval case.

## An eval case's folder

An eval case is a folder `<role>/<case>/`, where `<role>` names the role it runs:
`quality-reviewer` or `doc-reviewer`. It holds:

- `case.yaml`:
  - `name`: the eval case's name.
  - `description`: what a good result looks like. It's for people. The judges never see it.
  - `runs`: how many times the role runs on the eval case. Without it, the role runs 3 times.
  - `twin_of`: the name of a folder in `../docs/`, for a twin. Leave it out otherwise.
- `place-files.sh` and `files/`, written as a docs eval case's are. See "A case folder" in
  `../docs/README.md`. The script runs in a new empty folder, and leaves `main` with the work before
  the change, and the change committed on a branch that's checked out. The review diff is from
  `main` to that branch's last commit. A twin has neither, and uses its docs eval case's.
- `issue.md`: the body of the issue the reviewed work is for, when it has one. The reviewer gets it
  as a run's reviewer gets the run's issue.
- `graders/`: one grader a file, in the docs evals' format: front matter, then the statement. Only
  `type: llm` graders work here. An eval case with any other type fails to load. Each grader is
  asked of 3 judges, which see only its statement and the role's result, and it holds when at least
  2 of them pass it.

## Running them

From the repo's root:

```bash
evals/run-role-evals.sh
```

It runs every eval case, in an SFE, with this checkout mounted at `/factory`. To run one eval case,
or a few, pass pytest's `-k`, such as:

```bash
evals/run-role-evals.sh -k skips-last-item
```

Any other pytest arguments go on to pytest too. The SFE's image needs the factory's Python packages
as this checkout locks them, so after a change to them, build the image from the checkout first with
`tools/build-sfe.sh`.

These are real, billed model runs. A test passes when every time the role ran on its eval case,
every grader held. When the eval run ends, its summary, `summary.json`, and the roles' transcripts
are in `scratch/<start time>/`, which git ignores. The summary holds what the eval run ran against,
and each time the role ran on each eval case: whether it passed, what the role and the judges cost,
the role's result, and each grader with each judge's verdict and reason.

## Accepting an eval run

The owner decides when an eval run is worth its cost, and which eval cases it covers: one eval case,
a few, or every one. The owner also decides which eval runs to accept, such as one where every eval
case passed. Eval runs that aren't accepted, such as the ones while tuning, aren't kept. To accept
one:

```bash
evals/accept-eval-run.sh evals/roles/scratch/<start time>
```

It moves the summary to `results/<start time>/`, which is committed, and the transcripts to
`transcripts/<start time>/`, which git ignores. An eval case's baseline is its newest kept summary,
the newest one in `results/` that has the eval case.
