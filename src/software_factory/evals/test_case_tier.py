"""Tests of the tier in an eval case's `case.yaml`."""

from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import (
    PLACE_FILES,
    ROLE_GRADER,
    ROLE_ONLY,
    write_case,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("keys", "error"),
    [
        ("tier: core\nreason: R.\ntags: []", "needs the issue it came from"),
        ("tier: core\nissue: 41\ntags: []", "needs the issue it came from"),
        (
            "tier: core\nissue: 41\nreason: R.\ntags: [regression]",
            "core eval case tagged regression",
        ),
    ],
    ids=["no issue", "no reason", "tagged regression"],
)
def test_core_case_without_its_issue_or_tagged_regression_fails_to_load(
    tmp_path: Path, keys: str, error: str
) -> None:
    folder = write_case(
        tmp_path / "clean",
        {
            "case.yaml": ROLE_ONLY.replace("tier: extended\ntags: []", keys),
            "place-files.sh": PLACE_FILES,
            "graders/role/01.md": ROLE_GRADER,
        },
    )

    # TD-50: a core eval case gives the issue it came from and its reason. It isn't
    # tagged regression, so an extended run covers every core eval case (TR-48).
    with pytest.raises(EvalCaseError, match=error):
        load_case(folder)


@pytest.mark.parametrize(
    ("keys", "error"),
    [
        ("tags: []", "isn't a valid case\\.yaml"),
        ("tier: extended\ntags: [core]", "has the tag core, which is a tier's name"),
        ("tier: extended\ntags: [extended]", "has the tag extended"),
    ],
    ids=["no tier", "tag core", "tag extended"],
)
def test_case_without_a_tier_or_with_a_tag_named_for_one_fails_to_load(
    tmp_path: Path, keys: str, error: str
) -> None:
    folder = write_case(
        tmp_path / "clean",
        {
            "case.yaml": ROLE_ONLY.replace("tier: extended\ntags: []", keys),
            "place-files.sh": PLACE_FILES,
            "graders/role/01.md": ROLE_GRADER,
        },
    )

    # TR-48: each kind of eval run picks an eval case by its tier alone, so the eval
    # case needs one, and no tag can stand in for one.
    with pytest.raises(EvalCaseError, match=error):
        load_case(folder)
