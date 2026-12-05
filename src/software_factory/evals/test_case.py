import asyncio
import re
from pathlib import Path

import pytest

from software_factory.evals.case import find_cases, load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.graders import (
    FileFocus,
    RegexGrader,
    SkillLlmGrader,
    ToolUsedGrader,
)
from software_factory.evals.repo import place_files
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

REPO_ROOT = Path(__file__).parents[3]
ROLE_GRADER = "---\ntype: llm\n---\n\nThe review says the total skips the last price.\n"
SKILL_GRADER = (
    "---\ntype: llm\nfocus: last_message\n---\n\nThe reply names the booking limit.\n"
)
PLACE_FILES = "git init -q -b main\n"
PROMPT = "Review the change on this branch against main.\n"
BOTH = """\
name: one-fact
description: |
  A requirement repeats another.
tier: extended
tags: [review, items]
default: role
skill:
  model: opus
  max_turns: 40
role:
  name: quality-reviewer
"""
SKILL_ONLY = """\
name: limits
description: D.
tier: extended
tags: [write]
default: skill
skill: {runs: 1, model: opus, max_turns: 60}
"""
ROLE_ONLY = """\
name: clean
description: D.
tier: extended
tags: []
default: role
role: {name: doc-reviewer, runs: 1}
"""


def write_case(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder


def test_case_with_skill_runs_and_role_runs_loads_each(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "one-fact",
        {
            "case.yaml": BOTH,
            "place-files.sh": PLACE_FILES,
            "files/base/docs/functional-spec.md": "# Functional spec\n",
            "prompt.md": PROMPT,
            "issue.md": "## Why\n\nTotals.\n",
            "graders/skill/01-names.md": SKILL_GRADER,
            "graders/role/01-skips.md": ROLE_GRADER,
            "graders/role/02-file.md": "---\ntype: llm\n---\nIt names prices.py.\n",
        },
    )

    [case] = find_cases(tmp_path)

    assert case.skill is not None
    assert case.role is not None
    # TD-50.
    assert case.folder == folder
    assert case.place_files == folder / "place-files.sh"
    assert (case.name, case.tier, case.tags, case.default) == (
        "one-fact",
        "extended",
        ("review", "items"),
        "role",
    )
    assert case.skill.prompt == PROMPT
    assert (case.skill.model, case.skill.max_turns) == ("opus", 40)
    assert case.role.reviewer is not None
    assert case.role.reviewer.name == QUALITY_REVIEWER
    assert case.role.issue_body == "## Why\n\nTotals.\n"
    # Each kind of run runs 3 times when its case.yaml doesn't say.
    assert (case.skill.runs, case.role.runs) == (3, 3)
    # TD-51.
    assert case.skill.graders == (
        SkillLlmGrader(
            "01-names.md", "last_message", "The reply names the booking limit."
        ),
    )
    assert [(g.file, g.statement) for g in case.role.graders] == [
        ("01-skips.md", "The review says the total skips the last price."),
        ("02-file.md", "It names prices.py."),
    ]


def test_case_with_only_role_runs_has_no_skill_runs(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "clean",
        {
            "case.yaml": ROLE_ONLY,
            "place-files.sh": PLACE_FILES,
            "graders/role/01.md": ROLE_GRADER,
        },
    )

    case = load_case(folder)

    assert case.role is not None
    # TD-50.
    assert case.skill is None
    assert case.role.reviewer is not None
    assert case.role.reviewer.name == DOC_REVIEWER
    assert case.role.runs == 1
    assert case.role.issue_body is None


def test_skill_runs_graders_of_each_type_load(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "limits",
        {
            "case.yaml": SKILL_ONLY,
            "place-files.sh": PLACE_FILES,
            "prompt.md": PROMPT,
            "graders/skill/01-spec.md": (
                "---\ntype: llm\nfocus: {source: file, path: docs/functional-spec.md}\n"
                "---\n\nThe spec has a Why.\n"
            ),
            "graders/skill/02-loads.md": (
                "---\ntype: tool_used\ntool: Skill\ninput_match: '\"standards\"'\n"
                "min: 1\n---\n\nThe agent loaded the standards.\n"
            ),
            "graders/skill/03-no-edit.md": (
                "---\ntype: tool_used\ntool: Edit\nmin: 0\nmax: 0\n---\n"
            ),
            "graders/skill/04-id.md": (
                "---\ntype: regex\ntarget: last_message\nmatch: not_contains\n"
                "flags: m\n---\n\n^FR-\\d+\n"
            ),
            "graders/skill/05-token.md": (
                "---\ntype: regex\ntarget: last_message\nmatch: contains\n---\n\n"
                "room 5 \n"
            ),
        },
    )

    case = load_case(folder)

    assert case.skill is not None
    assert case.role is None
    spec = FileFocus(source="file", path="docs/functional-spec.md")
    # TD-52.
    assert case.skill.graders[0] == SkillLlmGrader(
        "01-spec.md", spec, "The spec has a Why."
    )
    # TD-53.
    assert case.skill.graders[1:4] == (
        ToolUsedGrader(
            "02-loads.md",
            "Skill",
            re.compile('"standards"'),
            1,
            None,
            "The agent loaded the standards.",
        ),
        ToolUsedGrader("03-no-edit.md", "Edit", None, 0, 0, ""),
        RegexGrader(
            "04-id.md",
            "last_message",
            "not_contains",
            re.compile(r"^FR-\d+", re.MULTILINE),
        ),
    )
    # Bug: a regex grader's pattern lost the spaces at its ends.
    assert case.skill.graders[4] == RegexGrader(
        "05-token.md", "last_message", "contains", re.compile("room 5 ")
    )


@pytest.mark.parametrize(
    ("files", "error"),
    [
        (
            {"case.yaml": SKILL_ONLY, "graders/skill/01.md": SKILL_GRADER},
            r"limits has skill in its case\.yaml, and no prompt\.md",
        ),
        (
            {
                "case.yaml": SKILL_ONLY.replace("default: skill", "default: role"),
                "prompt.md": PROMPT,
                "graders/skill/01.md": SKILL_GRADER,
            },
            r"case\.yaml has the default role, which the eval case doesn't have",
        ),
        (
            {
                "case.yaml": SKILL_ONLY,
                "prompt.md": "---\ntags: [write]\n---\n\nWrite the spec.\n",
                "graders/skill/01.md": SKILL_GRADER,
            },
            r"prompt\.md starts with front matter",
        ),
        (
            {"case.yaml": SKILL_ONLY, "prompt.md": PROMPT},
            r"graders/skill holds no grader",
        ),
        (
            {
                "case.yaml": SKILL_ONLY,
                "prompt.md": PROMPT,
                "graders/skill/01-no-edit.md": (
                    "---\ntype: tool_used\ntool: Edit\nmin: 0\nmax: 0\narm: both\n---\n"
                ),
            },
            r"01-no-edit\.md isn't a valid skill run's grader",
        ),
        (
            {
                "case.yaml": ROLE_ONLY,
                "graders/role/02-no-edit.md": (
                    "---\ntype: tool_used\ntool: Edit\nmin: 0\nmax: 0\n---\n"
                ),
            },
            r"02-no-edit\.md isn't a valid role run's grader",
        ),
        (
            {
                "case.yaml": ROLE_ONLY,
                "graders/role/01.md": ROLE_GRADER,
                "graders/skill/01.md": SKILL_GRADER,
            },
            r"graders/skill is for skill runs, and .*case\.yaml has no skill",
        ),
        (
            {
                "case.yaml": ROLE_ONLY + "twin_of: items-review-one-fact\n",
                "graders/role/01.md": ROLE_GRADER,
            },
            r"case\.yaml isn't a valid case\.yaml",
        ),
    ],
    ids=[
        "no prompt",
        "default it doesn't have",
        "prompt with front matter",
        "no grader",
        "grader key not listed",
        "role grader not llm",
        "graders for runs it doesn't have",
        "case key not listed",
    ],
)
def test_case_that_doesnt_fit_the_format_fails_and_names_the_file(
    tmp_path: Path, files: dict[str, str], error: str
) -> None:
    folder = write_case(tmp_path / "limits", {"place-files.sh": PLACE_FILES, **files})

    # TD-50, TD-51: a case that doesn't fit the format fails to load, and the error
    # names the file.
    with pytest.raises(EvalCaseError, match=error):
        load_case(folder)


@pytest.mark.parametrize("path", ["/etc/hostname", "../other-case/notes.md"])
def test_grader_on_a_file_outside_the_repo_fails_to_load(
    tmp_path: Path, path: str
) -> None:
    grader = (
        f"---\ntype: llm\nfocus: {{source: file, path: {path}}}\n---\n\nIt's fine.\n"
    )
    folder = write_case(
        tmp_path / "limits",
        {
            "place-files.sh": PLACE_FILES,
            "case.yaml": SKILL_ONLY,
            "prompt.md": PROMPT,
            "graders/skill/01-outside.md": grader,
        },
    )

    # TD-52: a grader reads only a file in the eval case's repo.
    with pytest.raises(EvalCaseError, match="isn't a path inside the eval case's repo"):
        load_case(folder)


def test_every_eval_case_in_the_repo_loads() -> None:
    folder = REPO_ROOT / "evals" / "cases"

    cases = find_cases(folder)

    # TD-50: each folder in evals/cases/ is an eval case in the format.
    assert sorted(c.folder for c in cases) == sorted(
        p for p in folder.iterdir() if p.is_dir()
    )


def test_every_eval_case_in_the_repo_builds_an_ablation_repo_with_no_claude_md(
    tmp_path: Path,
) -> None:
    cases = [c for c in find_cases(REPO_ROOT / "evals" / "cases") if c.skill]
    for case in cases:
        (tmp_path / case.name).mkdir()
        asyncio.run(place_files(case, tmp_path / case.name, ablation=True))

    # TD-57: each eval case's script passes its arguments on to add-claude-md.sh.
    assert [c.name for c in cases if (tmp_path / c.name / "CLAUDE.md").exists()] == []


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_an_issue_number_and_no_issue_is_refused(
    tmp_path: Path, name: str
) -> None:
    case_yaml = (
        "name: tiles\ndescription: D.\ntier: extended\ntags: []\ndefault: role\n"
        f"role: {{name: {name}, runs: 1, blueprint: docs/blueprints/tiles.md,"
        " issue_number: 12}\n"
    )
    folder = write_case(
        tmp_path / "tiles",
        {
            "place-files.sh": PLACE_FILES,
            "case.yaml": case_yaml,
            "graders/role/01-settles.md": ROLE_GRADER,
        },
    )

    # TR-47: the planning loop gives the role the issue's number only with its body.
    with pytest.raises(EvalCaseError, match=f"issue_number for the role {name}"):
        load_case(folder)
