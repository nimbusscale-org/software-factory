"""Slow setups that tests share: each runs once in a test process, and each test starts
from a copy of its result."""

import re
import shutil
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from software_factory.github.fake_github import FakeGitHub

    type Setup = Callable[[SharedSetups, Path], FakeGitHub]


class SetupResult(NamedTuple):
    """The fake GitHub, the author's clone and the project's remote repo."""

    github: FakeGitHub
    author: Path
    remote: Path


@dataclass
class SharedSetups:
    folders: pytest.TempPathFactory
    # The folder each setup ran in, and the fake GitHub it left.
    results: dict[Setup, tuple[Path, FakeGitHub]] = field(default_factory=dict)

    def copy_of(self, setup: Setup, folder: Path) -> SetupResult:
        """Copies what `setup` leaves into `folder`.

        `setup` gets an empty folder to fill, with the author's clone in `author` and
        the remote in `remote.git`, and hands back its fake GitHub. It can start from a
        copy of another setup's result.
        """
        # Meets CS-796-1.
        if setup not in self.results:
            ran_in = self.folders.mktemp("shared-setup")
            self.results[setup] = (ran_in, setup(self, ran_in))
        ran_in, github = self.results[setup]
        copy_folder(ran_in, folder)
        return SetupResult(deepcopy(github), folder / "author", folder / "remote.git")


def copy_folder(source: Path, copy: Path) -> None:
    """Copies the folder, with its own path replaced by the copy's in each file's text
    and in each name Claude Code would make from it."""
    old_path, new_path = str(source).encode(), str(copy).encode()

    def copy_file(file: str, to: str) -> None:
        shutil.copy2(file, to)
        content = Path(to).read_bytes()
        if old_path in content:
            Path(to).write_bytes(content.replace(old_path, new_path))

    shutil.copytree(
        source, copy, symlinks=True, copy_function=copy_file, dirs_exist_ok=True
    )
    old_name, new_name = name_from_path(source), name_from_path(copy)
    # The deepest first, so that no folder is renamed before what's in it.
    for path in sorted(copy.rglob(f"*{old_name}*"), reverse=True):
        path.rename(path.with_name(path.name.replace(old_name, new_name)))


def name_from_path(path: Path) -> str:
    """Claude Code names a transcript's folder after the path the session ran in, with
    each character but letters and digits as a dash."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))
