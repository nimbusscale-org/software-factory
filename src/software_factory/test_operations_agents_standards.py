import json
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[2]
AGENTS = REPO_ROOT / "plugins" / "operations" / "agents"
STANDARDS_PLUGIN = REPO_ROOT / "plugins" / "standards"


def front_matter(path: Path) -> dict[str, object]:
    _, block, _ = path.read_text(encoding="utf-8").split("---\n", 2)
    fields = yaml.safe_load(block)
    assert isinstance(fields, dict)
    return fields


@pytest.mark.parametrize("agent", ["run-supervisor", "acceptance-test-writer"])
def test_the_agent_starts_with_the_standards_plugins_skill(agent: str) -> None:
    manifest = STANDARDS_PLUGIN / ".claude-plugin" / "plugin.json"
    plugin = json.loads(manifest.read_text(encoding="utf-8"))["name"]
    skill = front_matter(STANDARDS_PLUGIN / "skills" / "standards" / "SKILL.md")["name"]

    skills = front_matter(AGENTS / f"{agent}.md").get("skills")

    # FR-689-16: Claude Code gives an agent each skill its front matter lists.
    assert isinstance(skills, list)
    assert f"{plugin}:{skill}" in skills
