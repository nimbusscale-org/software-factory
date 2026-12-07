import asyncio
from typing import TYPE_CHECKING

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.copies import empty_copies

if TYPE_CHECKING:
    from pathlib import Path


def test_emptying_removes_a_folder_a_role_made_read_only(tmp_path: Path) -> None:
    copies = tmp_path / "copies"
    locked = copies / "working-copy" / "example-repo" / "build"
    locked.mkdir(parents=True)
    (locked / "out.txt").write_text("Built\n")
    locked.chmod(0o555)

    asyncio.run(empty_copies(copies, FAKE_ROLE_USERS))

    # TR-524-1: a folder a role's command left read-only is removed too.
    assert list(copies.iterdir()) == []
