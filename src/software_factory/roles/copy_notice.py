"""What an agent is told of a working copy that was made again (TR-381-4)."""


def made_again(fix_request: str) -> str:
    """Tells an agent that its copy was made again for the fix request with the ID
    `fix_request`. Meets TR-381-4 for a copy TD-744-2 made."""
    # The ID tells this copy from one made again for another fix request, so the text
    # is in a session's transcript only when the session was told of this one.
    return (
        "Your copy isn't the one you last worked in. It was made again for the fix"
        f" request `{fix_request}`, at the same path, from the run branch on GitHub."
        " So of your work before that, only the files on the run branch were kept."
        " Anything else it left is gone, such as a change that isn't on the run branch,"
        " a file outside your copy or a process you started. So is each file git"
        " ignores, apart from what the project setup makes."
    )


def new_copy(fix_request: str) -> str:
    """The notice for a new job in a copy made again for `fix_request`."""
    return f"Your work stopped, and goes on now in a new SFE. {made_again(fix_request)}"
