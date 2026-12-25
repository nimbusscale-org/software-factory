from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, make_author, run_git
from software_factory.loop.conftest import fake_github
from software_factory.loop.shared_setups import SharedSetups, name_from_path

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from software_factory.github.fake_github import FakeGitHub


def test_setup_two_tests_share_runs_once_and_gives_each_a_copy_of_its_own(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    ran_in: list[Path] = []

    def setup(_: SharedSetups, folder: Path) -> FakeGitHub:
        ran_in.append(folder)
        make_author(folder)
        transcripts = folder / "transcripts" / name_from_path(folder / "copy")
        transcripts.mkdir(parents=True)
        return fake_github()

    shared_setups = SharedSetups(tmp_path_factory)
    folders = [tmp_path / "first", tmp_path / "second"]

    first = shared_setups.copy_of(setup, folders[0])
    first.github.issues.clear()
    pushed = commit_file(first.author, "TILES.md", "Tiles\n")
    run_git("push", "--quiet", "origin", "main", cwd=first.author)
    second = shared_setups.copy_of(setup, folders[1])

    # CS-796-1: the setup runs once.
    assert len(ran_in) == 1
    # CS-796-1: what one test changes reaches no other test's copy.
    assert run_git("rev-parse", "main", cwd=first.remote) == pushed
    assert run_git("rev-parse", "main", cwd=second.remote) != pushed
    assert len(second.github.issues) == 1
    # CS-796-1: each copy works in its own folder, and names no other.
    for folder, result in zip(folders, (first, second), strict=True):
        origin = run_git("remote", "get-url", "origin", cwd=result.author)
        assert origin == str(result.remote)
        [transcripts] = (folder / "transcripts").iterdir()
        assert transcripts.name == name_from_path(folder / "copy")
