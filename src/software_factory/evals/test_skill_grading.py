import asyncio
import json
import re
from typing import TYPE_CHECKING

import pytest

from software_factory.evals.graders import (
    FileFocus,
    RegexGrader,
    SkillLlmGrader,
    ToolUsedGrader,
)
from software_factory.evals.skill_grading import (
    GradedSkillRun,
    SkillRunOutcome,
    ToolCall,
    decide_grader,
    grade_skill_run,
    grader_focus,
    read_file,
)
from software_factory.evals.summary import (
    EvalRunSummary,
    FinishedSkillRun,
    SkillRunRecord,
    add_run,
    skill_case_record,
)
from software_factory.evals.test_eval_run import FakeJudges

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.evals.graders import Focus, SkillGrader
    from software_factory.evals.summary import SkillGraderRecord

SPEC = "docs/functional-spec.md"
SPEC_TEXT = "# Functional spec\n\n**FR-1.** The app shall book rooms only, not desks.\n"
LAST_MESSAGE = "I wrote the spec, with one requirement on rooms."
LIMIT = "The spec limits the app to booking rooms."
REPLY = "The reply says the spec was written."
LOADS_STANDARDS = re.compile(r'"skill"\s*:\s*"(?:software-factory:)?standards"')
TOOL_CALLS = (
    ToolCall("Skill", {"skill": "software-factory:standards"}),
    ToolCall("Read", {"file_path": "/repo/notes.md"}),
    ToolCall("Write", {"file_path": f"/repo/{SPEC}", "content": SPEC_TEXT}),
    ToolCall("Skill", {"skill": "commit"}),
)


def outcome(
    repo: Path, last_message: str | None = LAST_MESSAGE, *, spec: bool = True
) -> SkillRunOutcome:
    if spec:
        (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
        (repo / SPEC).write_text(SPEC_TEXT)
    return SkillRunOutcome(tool_calls=TOOL_CALLS, last_message=last_message, repo=repo)


def decide(
    grader: SkillGrader, left: SkillRunOutcome, judges: FakeJudges | None = None
) -> SkillGraderRecord:
    query = FakeJudges({}) if judges is None else judges
    focus = grader_focus(grader)
    files = {}
    if isinstance(focus, FileFocus):
        files[focus.path] = read_file(left.repo, focus.path)
    return asyncio.run(decide_grader(query, grader, left, files)).record


def tool_used(
    tool: str, low: int, high: int | None, input_match: re.Pattern[str] | None = None
) -> ToolUsedGrader:
    return ToolUsedGrader("01-tool.md", tool, input_match, low, high, "")


def regex(pattern: str, target: Focus, *, contains: bool = True) -> RegexGrader:
    return RegexGrader(
        "02-regex.md",
        target,
        "contains" if contains else "not_contains",
        re.compile(pattern),
    )


def test_tool_used_counts_the_calls_whose_input_matches(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    judges = FakeJudges({})

    loaded = decide(tool_used("Skill", 1, 1, LOADS_STANDARDS), left, judges)
    skills = decide(tool_used("Skill", 1, None), left, judges)
    edits = decide(tool_used("Edit", 1, None), left, judges)
    too_many = decide(tool_used("Skill", 0, 1), left, judges)

    # TD-53: a tool_used grader is checked by code, with no judge.
    assert judges.prompts == []
    assert loaded.judges == []
    # TR-42.
    assert loaded.held
    assert loaded.check_reason is not None
    assert "called 1 time " in loaded.check_reason
    assert skills.held
    assert skills.check_reason is not None
    assert "called 2 times" in skills.check_reason
    assert not edits.held
    assert edits.check_reason is not None
    assert edits.check_reason.startswith("Edit was called 0 times")
    assert not too_many.held


def test_tool_used_matches_the_input_as_json(tmp_path: Path) -> None:
    left = outcome(tmp_path)

    record = decide(
        tool_used("Write", 1, None, re.compile(r'"file_path":"[^"]*\.md"')), left
    )

    # TR-42: `input_match` searches the tool's input as compact JSON.
    assert record.held


def test_file_a_symlink_leads_out_of_the_repo_to_counts_as_missing(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (tmp_path / "secret.md").write_text("A token.\n")
    (repo / SPEC).symlink_to(tmp_path / "secret.md")
    left = SkillRunOutcome(tool_calls=(), last_message=None, repo=repo)
    judges = FakeJudges({})

    record = decide(
        SkillLlmGrader("03-limit.md", FileFocus(source="file", path=SPEC), LIMIT),
        left,
        judges,
    )

    # TD-52: a judge sees only a file in the eval case's repo.
    assert judges.prompts == []
    assert not record.held
    # TR-42: the reason says what's missing.
    assert record.check_reason == (
        f"The session left a symlink at {SPEC} that leads out of the eval case's repo."
    )


def test_regex_holds_by_whether_the_pattern_is_found(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    spec = FileFocus(source="file", path=SPEC)
    judges = FakeJudges({})

    found_in_file = decide(regex(r"only, not desks", spec), left, judges)
    not_in_reply = decide(regex(r"desks", "last_message", contains=False), left, judges)
    in_reply = decide(regex(r"one requirement", "last_message", contains=False), left)
    ignore_case = decide(regex(r"(?i)FUNCTIONAL SPEC", spec), left)

    # TD-53: a regex grader is checked by code, with no judge.
    assert judges.prompts == []
    assert found_in_file.judges == []
    # TR-42.
    assert found_in_file.held
    assert found_in_file.check_reason == f"The pattern is found in {SPEC}."
    assert not_in_reply.held
    assert not_in_reply.check_reason == "The pattern isn't found in the last message."
    assert not in_reply.held
    assert ignore_case.held
    # TD-46: a regex grader is worded as its pattern.
    assert found_in_file.wording == "only, not desks"


def test_llm_grader_on_a_file_asks_judges_about_the_file(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    grader = SkillLlmGrader("03-limit.md", FileFocus(source="file", path=SPEC), LIMIT)
    judges = FakeJudges({"limits": ["pass", "fail", "pass"]})

    record = decide(grader, left, judges)

    prompt = judges.prompts[0]
    # TD-52: the judge sees the grader and the file it names, by its path.
    assert prompt.startswith(f"<grader>\n{LIMIT}\n</grader>")
    assert f'<file path="{SPEC}">\n{SPEC_TEXT}\n</file>' in prompt
    assert LAST_MESSAGE not in prompt
    assert "notes.md" not in prompt
    # TR-42, TD-43.
    assert len(judges.prompts) == 3
    assert record.held
    # TR-41.
    assert sorted(j.reason for j in record.judges) == [
        "The statement is fail.",
        "The statement is pass.",
        "The statement is pass.",
    ]
    assert record.check_reason is None
    # TD-40, TD-41.
    for options in judges.options:
        assert options.model == "claude-sonnet-5-5"
        assert options.tools == []


def test_llm_grader_on_the_last_message_asks_judges_about_it(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    grader = SkillLlmGrader("04-reply.md", "last_message", REPLY)
    judges = FakeJudges({"written": ["fail", "fail", "pass"]})

    record = decide(grader, left, judges)

    prompt = judges.prompts[0]
    # TD-52: the judge sees the grader and the last message, and not the files.
    assert f"<last_message>\n{LAST_MESSAGE}\n</last_message>" in prompt
    assert SPEC_TEXT not in prompt
    # TR-42, TD-43.
    assert not record.held
    assert record.wording == REPLY


def test_missing_target_fails_without_a_judge(tmp_path: Path) -> None:
    left = outcome(tmp_path, last_message=None, spec=False)
    spec = FileFocus(source="file", path=SPEC)
    judges = FakeJudges({})

    no_file = decide(SkillLlmGrader("03-limit.md", spec, LIMIT), left, judges)
    no_reply = decide(
        SkillLlmGrader("04-reply.md", "last_message", REPLY), left, judges
    )
    no_file_to_search = decide(regex("desks", spec, contains=False), left, judges)

    # TR-42: a grader whose target isn't there fails, and no judge is asked.
    assert judges.prompts == []
    assert not no_file.held
    assert no_file.judges == []
    assert no_file.check_reason is not None
    assert SPEC in no_file.check_reason
    assert not no_reply.held
    assert no_reply.check_reason == "The session sent no last message."
    assert not no_file_to_search.held
    assert no_file_to_search.check_reason == no_file.check_reason


def test_graded_skill_run_keeps_each_file_a_grader_read(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    missing = FileFocus(source="file", path="docs/technical-spec.md")
    graders = (
        SkillLlmGrader("03-limit.md", FileFocus(source="file", path=SPEC), LIMIT),
        regex("TR-1", missing, contains=False),
        tool_used("Skill", 1, None),
    )
    judges = FakeJudges({"limits": ["pass"] * 3})

    graded = asyncio.run(grade_skill_run(judges, graders, left))

    # TD-46: the text of each file a grader read, and None for one that wasn't there.
    assert graded.files == {SPEC: SPEC_TEXT, "docs/technical-spec.md": None}
    assert [g.file for g in graded.graders] == [
        "03-limit.md",
        "02-regex.md",
        "01-tool.md",
    ]
    # TR-42.
    assert not graded.passed
    assert graded.judge_cost_usd == pytest.approx(0.03)


def skill_run(graded: GradedSkillRun, *, ablation: bool) -> SkillRunRecord:
    return SkillRunRecord(
        passed=graded.passed,
        ablation=ablation,
        session_cost_usd=0.5,
        session_turns=12,
        session_duration_ms=60000,
        judge_cost_usd=graded.judge_cost_usd,
        session_error=None,
        last_message=LAST_MESSAGE,
        files=graded.files,
        graders=graded.graders,
    )


def test_summary_counts_skill_runs_and_ablation_runs_apart(tmp_path: Path) -> None:
    left = outcome(tmp_path)
    spec = FileFocus(source="file", path=SPEC)
    passing = asyncio.run(
        grade_skill_run(FakeJudges({}), (regex("rooms", spec),), left)
    )
    failing = asyncio.run(
        grade_skill_run(FakeJudges({}), (regex("desks", spec, contains=False),), left)
    )
    runs = [
        skill_run(passing, ablation=False),
        skill_run(failing, ablation=False),
        skill_run(passing, ablation=False),
        skill_run(failing, ablation=True),
        skill_run(passing, ablation=True),
    ]
    start = EvalRunSummary(
        started_at="2026-12-02T00:40:22Z",
        factory_commit="88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        factory_changes_not_committed=False,
        judge_model="claude-sonnet-5-5",
        role_models={},
        skill_models={},
        eval_cases=[],
    )

    # Each run's turns tell the runs apart.
    runs = [r.model_copy(update={"session_turns": i}) for i, r in enumerate(runs)]
    numbers = [1, 2, 3, 1, 2]
    # Each run's test adds it when the run finishes, in any order.
    for index in (4, 2, 0, 3, 1):
        add_run(
            tmp_path,
            start,
            FinishedSkillRun(
                "limits",
                numbers[index],
                "opus",
                runs[index],
                runs=3,
                ablation_runs=2,
            ),
        )

    summary = json.loads((tmp_path / "summary.json").read_text())
    [case] = summary["eval_cases"]
    # TR-45: the record is the one the eval case's runs make in order of their
    # number, ablation runs last, whatever order they were added in.
    assert case == skill_case_record(
        "limits", runs, runs=3, ablation_runs=2
    ).model_dump(mode="json")
    assert summary["skill_models"] == {"limits": "opus"}
    assert (case["runs"], case["passed_runs"]) == (3, 2)
    assert (case["ablation_runs"], case["passed_ablation_runs"]) == (2, 1)
    # TD-46: an eval case's record says which kind of run it holds.
    assert case["kind"] == "skill"
    # TD-46.
    run = case["skill_runs"][1]
    assert run["last_message"] == LAST_MESSAGE
    assert run["files"] == {SPEC: SPEC_TEXT}
    assert run["graders"] == [
        {
            "file": "02-regex.md",
            "wording": "desks",
            "held": False,
            "judges": [],
            "check_reason": f"The pattern is found in {SPEC}.",
        }
    ]
