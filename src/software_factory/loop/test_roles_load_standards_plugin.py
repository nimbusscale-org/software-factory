"""Tests of the plugin each role of a run and of the plan command loads."""

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import (
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    implementer_turn,
    push_files_to,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.planning import (
    BlueprintReady,
    PlanningContext,
    plan_blueprint,
)
from software_factory.loop.settings import project_settings
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER, PullRequestIssue
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from claude_agent_sdk import ClaudeAgentOptions
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

REPO_ROOT = Path(__file__).parents[3]
# Where the SFE's image has the repo's plugins/standards folder, since it holds the
# repo at /factory.
STANDARDS_PLUGIN_PATH = "/factory/plugins/standards"
STANDARDS_SKILL = "software-factory-standards:standards"

SPEC = "docs/functional-spec.md"
TO_CHECK = "The item says 7 tiles, and the issue's comments may settle another count."
HEAD_BRANCH = "blueprint-tile-cache"
BLUEPRINT = "docs/blueprints/tile-cache.md"
DRAFT = "# The tile cache\n\nCache each map tile. How long a tile stays is open.\n"
FINISHED = DRAFT + "\nA tile stays in the cache for a day.\n"


def assert_loads_only_the_standards_plugin(options: ClaudeAgentOptions) -> None:
    # AD-14, AD-432-1: the standards plugin from the SFE's image, and no other plugin,
    # so never the operations plugin.
    assert options.plugins == [{"type": "local", "path": STANDARDS_PLUGIN_PATH}]
    # AD-14: the standards skill, by the standards plugin's name.
    assert options.skills == [STANDARDS_SKILL]
    assert f"Skill({STANDARDS_SKILL})" in options.allowed_tools


def fact_checker_turn() -> RoleTurn:
    """The fact checker marks the finding to check R1-1 important."""

    def turn(_: Path) -> list[RawMessage]:
        settled: JsonValue = {
            "finding_id": "R1-1",
            "label": "F6",
            "label_reason": "The change wrote 7, and the issue settles another count.",
            "mark": "important",
            "evidence": "The issue tool read #7. Its last comment says 9 tiles.",
        }
        result: JsonValue = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [settled],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def planner_turn() -> RoleTurn:
    """The planner finishes the blueprint, with no question and no decision."""

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        result: JsonValue = {
            "status": "finished",
            "reason": "",
            "questions": [],
            "decisions": [],
            "answers": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(PLANNER, play)


def plan_reviewer_turn() -> RoleTurn:
    """The plan reviewer raises no finding."""

    def play(_: Path) -> list[RawMessage]:
        result: JsonValue = {
            "status": "done",
            "reason": "",
            "findings": [],
            "verdict": None,
            "to_owner_reason": None,
        }
        return [result_message(structured_output=result)]

    return RoleTurn(PLAN_REVIEWER, play)


def test_the_standards_plugin_is_in_the_repo_where_the_image_has_it() -> None:
    folder = REPO_ROOT / "plugins" / "standards"
    manifest = json.loads(
        (folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )

    # AD-14: the folder the roles load holds the standards plugin and its skill.
    assert manifest["name"] == "software-factory-standards"
    assert (folder / "skills" / "standards" / "SKILL.md").is_file()


def test_each_role_of_a_run_loads_only_the_standards_plugin(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn(),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    # The run started every role of a run.
    assert {call.role for call in roles.calls} == {
        IMPLEMENTER.name,
        QUALITY_REVIEWER,
        DOC_REVIEWER,
        FACT_CHECKER,
        FIX_VALIDATOR,
    }
    # AD-14, AD-432-1.
    for call in roles.calls:
        assert_loads_only_the_standards_plugin(call.options)


def test_each_role_of_the_plan_command_loads_only_the_standards_plugin(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    roles = ScriptedQuery([planner_turn(), plan_reviewer_turn(), doc_reviewer_turn()])
    context = PlanningContext(
        remote=Remote(str(remote)),
        head_branch=HEAD_BRANCH,
        base_branch="main",
        blueprint=BLUEPRINT,
        issue=PullRequestIssue(number=4417, body="Cache each map tile."),
        settings=project_settings(None),
        runner=RoleRunner(roles),
        role_users=FAKE_ROLE_USERS,
        issue_tool=fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=tmp_path / "home",
    )

    outcome = asyncio.run(plan_blueprint(context))

    # The planning loop started each of its roles.
    assert isinstance(outcome, BlueprintReady)
    assert {call.role for call in roles.calls} == {
        PLANNER,
        PLAN_REVIEWER,
        DOC_REVIEWER,
    }
    # AD-14, AD-432-1.
    for call in roles.calls:
        assert_loads_only_the_standards_plugin(call.options)
