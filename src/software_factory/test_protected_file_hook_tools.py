from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.test_protected_file_hook import run_hook

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("tool_name", "path_field"),
    [("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path")],
)
def test_asks_before_a_multi_edit_or_notebook_edit_of_a_protected_file(
    tmp_path: Path, tool_name: str, path_field: str
) -> None:
    run_git("init", "--quiet", cwd=tmp_path)
    (tmp_path / "software-factory.toml").write_text(
        '[protected_files]\npaths = ["checks/"]\n'
    )

    output = run_hook(
        tmp_path,
        {
            "tool_name": tool_name,
            "tool_input": {path_field: str(tmp_path / "checks" / "lint.ipynb")},
        },
    )

    # Bug: a MultiEdit or a NotebookEdit of a protected file didn't ask the owner. A
    # NotebookEdit gives its file in notebook_path, not file_path.
    assert output.get("permissionDecision") == "ask"
    assert "checks/lint.ipynb" in str(output.get("permissionDecisionReason"))
