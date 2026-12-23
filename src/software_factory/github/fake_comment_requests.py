"""The fake GitHub's handler of the request that reads an issue's last comments."""

from typing import TYPE_CHECKING

from software_factory.github.fake_requests import text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue


def read_last_comments(
    comments: Mapping[str, list[str]], variables: Mapping[str, JsonValue]
) -> JsonValue:
    bodies = comments.get(text(variables, "id"), [])
    nodes: list[JsonValue] = [
        {"id": f"IC_{number}", "body": body}
        for number, body in enumerate(bodies, start=1)
    ]
    return {"node": {"comments": {"nodes": nodes[-100:]}}}
