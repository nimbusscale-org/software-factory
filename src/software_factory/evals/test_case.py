from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import EvalCaseError, find_cases, load_case
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

LLM_GRADER = "---\ntype: llm\n---\n\nThe review says the total skips the last price.\n"
PLACE_FILES = "git init -q -b main\n"


def write_case(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder


def test_loads_a_case_with_its_input_and_graders(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "roles" / "quality-reviewer" / "skips",
        {
            "case.yaml": "name: skips\ndescription: |\n  The total skips one.\n",
            "place-files.sh": PLACE_FILES,
            "files/base/prices.py": "",
            "issue.md": "## Why\n\nTotals.\n",
            "graders/01-total.md": LLM_GRADER,
            "graders/02-names.md": "---\ntype: llm\n---\nIt names prices.py.\n",
        },
    )

    case = load_case(folder, tmp_path / "docs")

    # TD-37.
    assert case.name == "skips"
    assert case.reviewer.name == QUALITY_REVIEWER
    assert case.place_files == folder / "place-files.sh"
    assert case.issue_body == "## Why\n\nTotals.\n"
    assert [(g.file, g.statement) for g in case.graders] == [
        ("01-total.md", "The review says the total skips the last price."),
        ("02-names.md", "It names prices.py."),
    ]
    # TD-37: a case runs 3 times when its case.yaml doesn't say.
    assert case.runs == 3


def test_case_with_no_issue_has_no_issue_body(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "roles" / "doc-reviewer" / "clean",
        {
            "case.yaml": "name: clean\ndescription: Clean.\nruns: 1\n",
            "place-files.sh": PLACE_FILES,
            "graders/01.md": LLM_GRADER,
        },
    )

    case = load_case(folder, tmp_path / "docs")

    # TD-37.
    assert case.issue_body is None
    assert case.reviewer.name == DOC_REVIEWER
    assert case.runs == 1


def test_twin_builds_its_repo_from_its_docs_eval_cases_files(tmp_path: Path) -> None:
    docs_case = write_case(
        tmp_path / "docs" / "items-review-one-fact",
        {"place-files.sh": PLACE_FILES, "graders/01.md": "---\ntype: regex\n---\n"},
    )
    folder = write_case(
        tmp_path / "roles" / "doc-reviewer" / "one-fact",
        {
            "case.yaml": (
                "name: one-fact\ndescription: FR-5 repeats FR-1.\n"
                "twin_of: items-review-one-fact\n"
            ),
            "graders/01-repeat.md": LLM_GRADER,
        },
    )

    [case] = find_cases(tmp_path / "roles", tmp_path / "docs")

    # TD-38.
    assert case.place_files == docs_case / "place-files.sh"
    # TD-47.
    assert [g.file for g in case.graders] == ["01-repeat.md"]
    assert case.folder == folder


def test_twin_with_files_of_its_own_fails_to_load(tmp_path: Path) -> None:
    write_case(tmp_path / "docs" / "one-fact", {"place-files.sh": PLACE_FILES})
    folder = write_case(
        tmp_path / "roles" / "doc-reviewer" / "one-fact",
        {
            "case.yaml": "name: one-fact\ndescription: D.\ntwin_of: one-fact\n",
            "files/base/docs/functional-spec.md": "# Functional spec\n",
            "graders/01.md": LLM_GRADER,
        },
    )

    # TD-38.
    with pytest.raises(EvalCaseError, match="can't have files of its own"):
        load_case(folder, tmp_path / "docs")


def test_grader_of_another_type_fails_to_load_and_names_its_file(
    tmp_path: Path,
) -> None:
    folder = write_case(
        tmp_path / "roles" / "quality-reviewer" / "skips",
        {
            "case.yaml": "name: skips\ndescription: D.\n",
            "place-files.sh": PLACE_FILES,
            "graders/01-total.md": LLM_GRADER,
            "graders/02-no-edit.md": "---\ntype: tool_used\ntool: Edit\nmax: 0\n---\n",
        },
    )

    # TR-42: a role eval decides only llm graders.
    with pytest.raises(EvalCaseError, match=r"02-no-edit\.md is a grader of type"):
        load_case(folder, tmp_path / "docs")


def test_case_in_a_folder_that_names_no_role_fails_to_load(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "roles" / "implementer" / "tiles",
        {
            "case.yaml": "name: tiles\ndescription: D.\n",
            "place-files.sh": PLACE_FILES,
            "graders/01.md": LLM_GRADER,
        },
    )

    # TR-38: the eval runs the role its folder names.
    with pytest.raises(EvalCaseError, match="implementer, which names no role"):
        load_case(folder, tmp_path / "docs")
