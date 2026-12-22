"""What the init script warns about in a project's Lefthook config. Lefthook is a tool
that runs a repo's git hooks."""

import yaml

LEFTHOOK_FILE = "lefthook.yml"
ACCEPTANCE_BRANCHES = "acceptance/*"
# Each hook that can refuse an issue's acceptance tests, with what it refuses.
HOOKS = {"pre-commit": "commit", "pre-push": "push"}


def lefthook_warnings(text: str | None) -> list[str]:
    """Meets FR-690-1, for the Lefthook config's `text`, or None when there's none."""
    if text is None:
        return []
    try:
        config: object = yaml.safe_load(text)
    except yaml.YAMLError:
        return [unreadable_warning()]
    # An empty file, which sets no hook.
    if config is None:
        return []
    if not isinstance(config, dict):
        return [unreadable_warning()]
    return [
        hook_warning(name, refused)
        for name, refused in HOOKS.items()
        # A hook with nothing under its name runs nothing, so it refuses nothing.
        if config.get(name) and not skips_acceptance_branches(config[name])
    ]


def skips_acceptance_branches(step: object) -> bool:
    """Whether a hook, or any command or job in it, skips acceptance branches. `step` is
    the hook, or one of its commands, jobs or job groups.

    One skip in the hook is enough, since its other steps can be ones that should run
    on an acceptance branch, such as a formatter.
    """
    if not isinstance(step, dict):
        return False
    skip: object = step.get("skip")
    if skip is True:
        return True
    if isinstance(skip, list) and any(
        isinstance(entry, dict) and entry.get("ref") == ACCEPTANCE_BRANCHES
        for entry in skip
    ):
        return True
    commands: object = step.get("commands")
    jobs: object = step.get("jobs")
    inner: list[object] = [step.get("group")]
    if isinstance(commands, dict):
        inner.extend(commands.values())
    if isinstance(jobs, list):
        inner.extend(jobs)
    return any(skips_acceptance_branches(each) for each in inner)


def hook_warning(hook: str, refused: str) -> str:
    return (
        f"{LEFTHOOK_FILE}'s {hook} hook doesn't skip branches named"
        f" {ACCEPTANCE_BRANCHES}. A hook that runs the project's tests refuses the"
        f" {refused} of an issue's acceptance tests, since they fail until the issue's"
        f" work is done. If this hook runs them, add `- ref: {ACCEPTANCE_BRANCHES}` to"
        " the `skip` list of the hook, or of its command or job that runs them."
    )


def unreadable_warning() -> str:
    return (
        f"{LEFTHOOK_FILE} can't be read as a Lefthook config, so the init script can't"
        f" tell whether its {' and '.join(HOOKS)} hooks skip branches named"
        f" {ACCEPTANCE_BRANCHES}. A hook that runs the project's tests refuses the"
        " commit or the push of an issue's acceptance tests, since they fail until the"
        " issue's work is done."
    )
