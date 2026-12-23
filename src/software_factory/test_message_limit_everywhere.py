import ast
from pathlib import Path

import software_factory

SOURCE = Path(software_factory.__file__).parent


def options_calls(path: Path) -> list[ast.Call]:
    """Each call in the file that makes a `ClaudeAgentOptions`."""
    return [
        node
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and ast.unparse(node.func).split(".")[-1] == "ClaudeAgentOptions"
    ]


def sets_limit(call: ast.Call) -> bool:
    return any(
        keyword.arg == "max_buffer_size"
        and ast.unparse(keyword.value).split(".")[-1] == "MAX_MESSAGE_BYTES"
        for keyword in call.keywords
    )


def test_every_place_that_makes_session_options_sets_the_message_limit() -> None:
    calls = {
        f"{path.relative_to(SOURCE)}:{call.lineno}": call
        for path in SOURCE.rglob("*.py")
        if not path.name.startswith("test_")
        for call in options_calls(path)
    }

    # TR-734-1: each place that makes a session's options sets the limit, since the
    # Agent SDK's own limit is lower.
    assert calls
    assert [place for place, call in calls.items() if not sets_limit(call)] == []
