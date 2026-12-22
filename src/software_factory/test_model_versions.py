import re
from typing import TYPE_CHECKING

from software_factory.evals.graders import SkillLlmGrader
from software_factory.evals.test_eval_run import (
    SKIPS_FINDING,
    FakeJudges,
    run_skips_case,
    skips_case,
)
from software_factory.evals.test_skill_grading import REPLY, decide, outcome
from software_factory.loop.conftest import quality_reviewer_turn
from software_factory.loop.test_comment_check import FakeModel, checked_repo
from software_factory.roles import views
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

OPUS_5_6 = "claude-opus-5-6"
SONNET_5_6 = "claude-sonnet-5-6"

# In a view file, the role's own model has its effort after it, and the model of an
# agent the role starts has nothing after it.
ROLE_MODEL = re.compile(r"^Model: `([^`]+)`\. Effort:", re.MULTILINE)
AGENT_MODEL = re.compile(r"^Model: `([^`]+)`\.$", re.MULTILINE)


def written_views(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The text of each view file `write-role-views` writes, by the file's name."""
    monkeypatch.setattr(views, "VIEWS_FOLDER", tmp_path)
    views.main()
    return {path.name: path.read_text(encoding="utf-8") for path in tmp_path.iterdir()}


def test_every_role_runs_on_opus_5_6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = written_views(tmp_path, monkeypatch)

    models = {name: ROLE_MODEL.findall(text) for name, text in written.items()}
    # AD-8: the Opus each role uses is 5.6.
    assert models
    assert models == {name: [OPUS_5_6] for name in written}


def test_every_agent_a_role_starts_runs_on_opus_5_6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = written_views(tmp_path, monkeypatch)

    models = [model for text in written.values() for model in AGENT_MODEL.findall(text)]
    # AD-19: the Opus each agent uses is 5.6.
    assert models
    assert set(models) == {OPUS_5_6}


def test_every_comment_check_call_runs_on_sonnet_5_6(tmp_path: Path) -> None:
    model = FakeModel()

    checked_repo(tmp_path, model)

    # TD-443-1: the Sonnet the calls use is 5.6.
    assert model.options
    assert {options.model for options in model.options} == {SONNET_5_6}


def test_every_judge_runs_on_sonnet_5_6(tmp_path: Path) -> None:
    role_judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})
    skill_judges = FakeJudges({"written": ["pass"] * 3})

    run_skips_case(
        skips_case(tmp_path),
        ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])]),
        role_judges,
        tmp_path / "transcripts",
    )
    decide(
        SkillLlmGrader("04-reply.md", "last_message", REPLY),
        outcome(tmp_path),
        skill_judges,
    )

    # TD-40: the Sonnet each judge uses is 5.6, in a role run and in a skill run.
    assert role_judges.options
    assert {options.model for options in role_judges.options} == {SONNET_5_6}
    assert skill_judges.options
    assert {options.model for options in skill_judges.options} == {SONNET_5_6}
