from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence


def unfit_finding_ids(
    role: str, handed_ids: Sequence[str], given_ids: Sequence[str]
) -> str | None:
    """Why the finding IDs a role's result hands back don't fit the findings the role
    was given, or None when each given ID is in `handed_ids` exactly once and no other
    ID is.
    """
    handed = Counter(handed_ids)
    problems = []
    if left_out := [i for i in given_ids if i not in handed]:
        problems.append(f"It left out {', '.join(left_out)}.")
    if repeated := [i for i, count in handed.items() if count > 1]:
        problems.append(f"It gave {', '.join(repeated)} more than once.")
    if not_given := [i for i in handed if i not in given_ids]:
        problems.append(f"It gave {', '.join(not_given)}, which it wasn't given.")
    if not problems:
        return None
    return f"The {role}'s result doesn't fit the findings it was given. " + " ".join(
        problems
    )
