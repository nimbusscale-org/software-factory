from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import find_cases, load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import (
    PLACE_FILES,
    ROLE_GRADER,
    ROLE_ONLY,
    write_case,
)

if TYPE_CHECKING:
    from pathlib import Path


def role_case(folder: Path, case_file: str = ROLE_ONLY) -> Path:
    return write_case(
        folder,
        {
            "case.yaml": case_file,
            "place-files.sh": PLACE_FILES,
            "graders/role/01-skips.md": ROLE_GRADER,
        },
    )


def test_two_eval_cases_with_one_name_fail_to_load(tmp_path: Path) -> None:
    role_case(tmp_path / "clean")
    role_case(tmp_path / "clean-copy")

    # Bug: two eval cases with one name kept their runs in the same files, so one
    # run's record replaced the other's in the summary.
    with pytest.raises(EvalCaseError, match="both hold the eval case clean"):
        find_cases(tmp_path)


@pytest.mark.parametrize("name", ["../clean", "a/b", "Clean", ""])
def test_eval_case_whose_name_isnt_a_folder_name_fails_to_load(
    tmp_path: Path, name: str
) -> None:
    folder = role_case(
        tmp_path / "clean", ROLE_ONLY.replace("name: clean", f"name: '{name}'")
    )

    # Bug: an eval case's name went into the path of its runs' files beside the
    # summary, so a name with a slash could write them outside the runs folder.
    with pytest.raises(EvalCaseError, match=r"case\.yaml isn't a valid case\.yaml"):
        load_case(folder)
