from dataclasses import replace
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from software_factory.config import factory_config
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)
from software_factory.roles.explore import EXPLORE, EXPLORE_AGENT

if TYPE_CHECKING:
    from collections.abc import Sequence

ACCEPTANCE_TEST_FILES_PLACEHOLDER = "{{acceptance_test_files}}"

# Each description below goes in the result schema, which the implementer sees as the
# StructuredOutput tool's input schema. The prompt says how the workflow uses the
# result.


class DeclinedFinding(ResultModel):
    finding_id: str = Field(
        description="The finding's ID, as the message gave it, such as `R1-2`."
    )
    reason: str = Field(description="Why you declined it.")


class DocCodeDisagreement(ResultModel):
    item_id: str = Field(description="The doc item's ID, such as `TR-6`.")
    code: str = Field(description="Where the code is, such as a file and a function.")
    disagreement: str = Field(description="What the doc says, and what the code does.")


class Decision(ResultModel):
    text: str = Field(description="The text of the issue or doc it's about, quoted.")
    unclear: str = Field(description="What the text left unclear.")
    decision: str = Field(description="What you decided, and why.")


class MissingReason(ResultModel):
    decision: str = Field(description="The decision, quoted from the spec.")
    suggested_reason: str | None = Field(
        description="The reason you'd suggest, or null when you have none."
    )


class WrongAcceptanceTest(ResultModel):
    file: str = Field(description="The acceptance test file the test is in.")
    test: str = Field(description="The test's name, as the file gives it.")
    reason: str = Field(description="Why you think the test is wrong.")


class ImplementerResult(ResultModel):
    status: Literal["done", "stopped"] = Field(
        description=(
            '"done" when you did the work, and "stopped" when the factory or the'
            " container you run in kept you from doing a step the work needs."
        )
    )
    reason: str = Field(
        description=(
            "Always a sentence. When you stopped, say which step you couldn't do and"
            " what failed, such as the tool call that was refused or what the command"
            " printed. When you're done, say which checks you ran and how each one"
            " ended."
        )
    )
    summary: str = Field(
        description=(
            "What your change does, in a few plain sentences, for someone skimming the"
            " project's PRs. Covers your whole change so far."
        )
    )
    declined: list[DeclinedFinding] = Field(
        description=(
            "Each finding in the last message you got that you declined. Covers only"
            " that message. Empty for your first result, and when you fixed every"
            " finding."
        )
    )
    disagreements: list[DocCodeDisagreement] = Field(
        description=(
            "Each place where a doc and the code say different things and your change"
            " leaves both as they are, such as one outside the issue's scope. Covers"
            " your whole change so far."
        )
    )
    decisions: list[Decision] = Field(
        description=(
            "Each decision you made on a point that neither the issue nor the docs"
            " settle. Covers your whole change so far, so leave out one that a later"
            " change undid."
        )
    )
    missing_reasons: list[MissingReason] = Field(
        description=(
            "Each decision you wrote into a spec with no Why, because neither the issue"
            " nor the docs give its reason. Covers your whole change so far."
        )
    )
    wrong_acceptance_tests: list[WrongAcceptanceTest] = Field(
        description=(
            "Each acceptance test you think is wrong, with your reason. Covers your"
            " whole change so far, so leave out one you no longer think is wrong."
            " Empty when the issue has no acceptance tests."
        )
    )
    commit_message: str = Field(
        description=(
            "The message the workflow uses when it commits your changes. The commit"
            " holds the changes you made since your last result, or since the start"
            " for your first result. Follow the project's docs on commit messages. In"
            " the message, give the history of the change, such as what you tried and"
            " why you chose this way."
        )
    )


def stopped_reason(result: ImplementerResult) -> str | None:
    """Meets TR-31, in the first answer and in every round's answer."""
    if result.status == "stopped":
        return f"The implementer stopped, since it couldn't do a step: {result.reason}"
    return None


# Meets TR-22 and TR-36. Each one is also its own permission rule.
IMPLEMENTER_TOOLS = (
    # Read, Glob and Grep read the issue's docs and code.
    "Read",
    "Glob",
    "Grep",
    # Edit and Write make the issue's changes.
    "Edit",
    "Write",
    # Runs the project's checks and the doc check script on its change (TR-12).
    "Bash",
    # WebSearch and WebFetch look up what the repo doesn't hold, such as a library's
    # docs.
    "WebSearch",
    "WebFetch",
)

IMPLEMENTER = RoleDefinition(
    name="implementer",
    model=OPUS,
    effort="high",
    prompt=read_prompt("implementer.md"),
    # Agent starts explore agents, which find where the change goes and what code it
    # touches (TD-35).
    tools=(*IMPLEMENTER_TOOLS, "Agent"),
    # Agent(explore) lets it start only the explore agent.
    allowed_rules=(*IMPLEMENTER_TOOLS, f"Agent({EXPLORE})"),
    agents={EXPLORE: EXPLORE_AGENT},
    turn_cap=factory_config().settings.turn_caps.implementer,
    result_model=ImplementerResult,
    aborts_job=stopped_reason,
    wrong_test_advice=(
        "When you think a test in it is wrong, list the test in"
        " `wrong_acceptance_tests` in your result, with your reason."
    ),
)


def implementer(
    acceptance_test_files: Sequence[str], *, has_plan: bool = False
) -> RoleDefinition[ImplementerResult]:
    """The implementer of a run with these acceptance test files, which may be none.

    Each file is a path from the root of the repo. With `has_plan`, the prompt gets the
    section on the issue's settled plan. That section tells the implementer its first
    message holds the plan comment, so pass it only when the first message does.
    """
    sections = []
    if has_plan:
        # Meets FR-154.
        sections.append(read_prompt("implementer-plan.md"))
    if acceptance_test_files:
        sections.append(acceptance_tests_section(acceptance_test_files))
    if not sections:
        return IMPLEMENTER
    return replace(
        IMPLEMENTER,
        prompt="\n".join([IMPLEMENTER.prompt, *sections]),
        acceptance_test_files=tuple(acceptance_test_files),
    )


def acceptance_tests_section(acceptance_test_files: Sequence[str]) -> str:
    """The part of the prompt that names the acceptance test files (FR-68, FR-69)."""
    template = read_prompt("implementer-acceptance-tests.md")
    files = "\n".join(f"- `{file}`" for file in acceptance_test_files)
    return template.replace(ACCEPTANCE_TEST_FILES_PLACEHOLDER, files)
