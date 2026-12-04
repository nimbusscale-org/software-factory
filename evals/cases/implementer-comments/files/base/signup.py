import store
from store import Member


def sign_up(name: str) -> Member:
    """Adds a member named `name`. Raises ValueError for a name FR-2 or FR-3 refuses."""
    # Meets FR-2.
    if not name:
        raise ValueError("A member needs a name.")
    # Meets FR-3.
    if store.find(name) is not None:
        raise ValueError(f"{name} is already a member.")
    member = Member(name)
    store.add(member)
    return member
