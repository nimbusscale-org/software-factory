"""The fake GitHub's boards."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.config import factory_config

if TYPE_CHECKING:
    from software_factory.github.fake_github import FakeIssue


@dataclass(frozen=True)
class FakeOption:
    id: str
    name: str
    color: str = "GRAY"
    description: str = ""


def starting_options() -> list[FakeOption]:
    names = ["Todo", "In development", "In review", "Needs attention", "Done"]
    return [FakeOption(id=f"opt-{i}", name=name) for i, name in enumerate(names)]


@dataclass
class FakeBoard:
    number: int = field(default_factory=lambda: factory_config().board.number)
    id: str = "PVT_board"
    title: str = "example-board"
    field_id: str = "PVTSSF_status"
    options: list[FakeOption] = field(default_factory=starting_options)
    has_status_field: bool = True
    # Each issue's node ID, and the ID of the status option its item is in, or None.
    items: dict[str, str | None] = field(default_factory=dict)

    def status_of(self, issue: FakeIssue) -> str | None:
        option_id = self.items.get(issue.id)
        return next((o.name for o in self.options if o.id == option_id), None)
