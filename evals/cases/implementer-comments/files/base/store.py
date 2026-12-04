"""The club's members (AD-1)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Member:
    name: str


_members: dict[str, Member] = {}


def add(member: Member) -> None:
    _members[member.name] = member


def find(name: str) -> Member | None:
    return _members.get(name)


def names() -> list[str]:
    return list(_members)


def clear() -> None:
    _members.clear()
