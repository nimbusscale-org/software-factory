import os
import sys
from typing import TYPE_CHECKING

import pytest

from software_factory.github import add_issue_label, api, update_issue_status
from software_factory.github.fake_github import REPO

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.mark.parametrize(
    ("main", "arguments"),
    [
        (update_issue_status.main, ["7", "ready"]),
        (add_issue_label.main, ["from-nit"]),
    ],
)
def test_a_command_whose_request_hangs_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    main: Callable[[], None],
    arguments: list[str],
) -> None:
    gh = tmp_path / "gh"
    gh.write_text("#!/bin/sh\nexec sleep 40\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(api, "REQUEST_LIMIT_SECONDS", 1)
    monkeypatch.setattr(sys, "argv", ["command", str(REPO), *arguments])

    with pytest.raises(SystemExit) as error:
        main()

    # TR-710-1.
    assert error.value.code == "A request to GitHub took over 1 seconds."
