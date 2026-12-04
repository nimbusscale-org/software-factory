import store
from store import Member


def sign_up(name: str) -> Member:
    # Meets FR-2.
    if not name:
        raise ValueError("A member needs a name.")
    # Meets FR-3.
    if store.find(name) is not None:
        raise ValueError(f"{name} is already a member.")
    member = Member(name)
    store.add(member)
    return member
