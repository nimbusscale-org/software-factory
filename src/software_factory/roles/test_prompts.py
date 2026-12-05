from importlib.resources import files

import pytest

from software_factory.roles.definition import read_prompt

PROMPTS = files("software_factory") / "prompts"
PROMPT_FILES = sorted(
    path.name for path in PROMPTS.iterdir() if path.name.endswith(".md")
)


@pytest.mark.parametrize("file_name", PROMPT_FILES)
def test_prompt_leaves_out_its_files_top_comment(file_name: str) -> None:
    text = (PROMPTS / file_name).read_text(encoding="utf-8")

    prompt = read_prompt(file_name)

    # TR-464-1.
    assert "<!--" not in prompt
    assert text.endswith(prompt)
