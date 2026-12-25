"""Changes values in a JSON file's text, and leaves its other lines as they are.

What it adds is laid out as FR-721-2 says.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    # The keys that lead from the file's outermost object to a value.
    type KeyPath = tuple[str, ...]

# Prettier's defaults for `printWidth` and `tabWidth`.
MAX_COLUMNS = 80
TAB_COLUMNS = 2

DECODER = json.JSONDecoder()
SPACE = re.compile(r"[ \t\r\n]*")
# A JSON string can't hold a line break, so the start of a line is never inside one.
FIRST_INDENT = re.compile(r"^[ \t]+(?=\S)", re.MULTILINE)


@dataclass(frozen=True)
class Entry:
    # None in a list.
    key: str | None
    # Where its key starts, or its value in a list.
    start: int
    value_start: int
    end: int


@dataclass(frozen=True)
class Container:
    """An object or a list."""

    start: int
    end: int
    entries: list[Entry]


def with_value(text: str, value: JsonValue, path: KeyPath = ()) -> str:
    """The text with `value` at `path`, where the text already has some value."""
    start = value_start(text, path)
    there, _ = DECODER.raw_decode(text, start)
    # Not `there == value`, since Python has 1 equal to True.
    if json.dumps(there) == json.dumps(value):
        return text
    if isinstance(there, dict) and isinstance(value, dict) and there and value:
        return with_object(text, value, path)
    if isinstance(there, list) and isinstance(value, list) and there:
        kept = len(there)
        if json.dumps(value[:kept]) == json.dumps(there):
            for item in value[kept:]:
                text = with_added(text, path, None, item)
            return text
    return edited(text, path[:-1], lambda text: replace_value(text, path, value))


def with_object(text: str, value: dict[str, JsonValue], path: KeyPath) -> str:
    there = {entry.key for entry in container_at(text, path).entries}
    # The missing entries go in before the others are changed. Otherwise a changed line
    # that just fits could get a comma after it, and be too wide.
    for key, item in value.items():
        if key not in there:
            text = with_added(text, path, key, item)
    for key, item in value.items():
        if key in there:
            text = with_value(text, item, (*path, key))
    # This goes by index, not by key, since an object can have the same key twice.
    # Taking an entry out moves the ones after it, so this looks again after each one.
    while extra := [
        index
        for index, entry in enumerate(container_at(text, path).entries)
        if entry.key not in value
    ]:
        text = without_entry(text, container_at(text, path), extra[0])
    return text


def with_added(text: str, path: KeyPath, key: str | None, value: JsonValue) -> str:
    return edited(text, path, lambda text: add_entry(text, path, key, value))


def edited(text: str, path: KeyPath, edit: Callable[[str], str]) -> str:
    """The text after `edit`, which changes something in the container at `path`.

    While the edit doesn't fit on the one line that a container on the way there is on,
    the outermost such container gets each of its entries on a line of its own first.
    """
    while True:
        after = edit(text)
        containers = [container_at(text, path[:n]) for n in range(len(path) + 1)]
        on_one_line = [
            x for x in containers if x.entries and "\n" not in text[x.start : x.end]
        ]
        if not on_one_line:
            return after
        outermost = on_one_line[0]
        # A line that was already too long can stay as long as it was.
        limit = max(MAX_COLUMNS, columns(line_at(text, outermost.start)))
        if (
            after.count("\n") == text.count("\n")
            and columns(line_at(after, outermost.start)) <= limit
        ):
            return after
        text = spread(text, outermost)


def add_entry(text: str, path: KeyPath, key: str | None, value: JsonValue) -> str:
    """Adds an entry after the last one of a container that isn't empty."""
    container = container_at(text, path)
    last = container.entries[-1]
    if all(starts_its_line(text, entry) for entry in container.entries):
        indent = indent_at(text, last.start)
        gap = f",{line_break(text)}{indent}"
        before = indent
    else:
        indent = indent_at(text, last.end)
        gap = ", "
        before = text[line_start(text, last.end) : last.end] + gap
    name = "" if key is None else f"{json.dumps(key)}: "
    used = columns(before + name + rest_of_line(text, last.end))
    added = gap + name + layout(text, value, indent, used)
    return text[: last.end] + added + text[last.end :]


def replace_value(text: str, path: KeyPath, value: JsonValue) -> str:
    start = value_start(text, path)
    _, end = DECODER.raw_decode(text, start)
    before = text[line_start(text, start) : start]
    used = columns(before + rest_of_line(text, end))
    return text[:start] + layout(text, value, indent_at(text, start), used) + text[end:]


def without_entry(text: str, container: Container, index: int) -> str:
    """Takes out an entry of a container that has others."""
    entries = container.entries
    if index + 1 < len(entries):
        return text[: entries[index].start] + text[entries[index + 1].start :]
    return text[: entries[index - 1].end] + text[entries[index].end :]


def spread(text: str, container: Container) -> str:
    """Puts each entry of a container on a line of its own."""
    indent = indent_at(text, container.start)
    entries = [text[entry.start : entry.end] for entry in container.entries]
    inside = on_lines(text, entries, indent)
    return text[: container.start + 1] + inside + text[container.end - 1 :]


def layout(text: str, value: JsonValue, indent: str, used: int) -> str:
    """The text of a value to add to `text`.

    `indent` is the indent of the line it starts on. `used` is how many columns the rest
    of that line takes.
    """
    one_line = json.dumps(value)
    if isinstance(value, dict) and value:
        inner = indent + indent_unit(text)
        entries = []
        last_key = list(value)[-1]
        for key, item in value.items():
            name = f"{json.dumps(key)}: "
            comma = "" if key == last_key else ","
            entry_used = columns(inner + name + comma)
            entries.append(name + layout(text, item, inner, entry_used))
        return f"{{{on_lines(text, entries, indent)}}}"
    if isinstance(value, list) and value and used + len(one_line) > MAX_COLUMNS:
        inner = indent + indent_unit(text)
        items = [layout(text, item, inner, columns(inner)) for item in value]
        return f"[{on_lines(text, items, indent)}]"
    return one_line


def on_lines(text: str, entries: list[str], indent: str) -> str:
    """What goes between a container's brackets.

    `indent` is the indent of the line the container starts on.
    """
    new_line = line_break(text) + indent
    inner = new_line + indent_unit(text)
    return inner + f",{inner}".join(entries) + new_line


def container_at(text: str, path: KeyPath) -> Container:
    return read_container(text, value_start(text, path))


def value_start(text: str, path: KeyPath) -> int:
    start = after_space(text, 0)
    for key in path:
        entries = read_container(text, start).entries
        # json.loads takes the last of several entries with one key, so this does too.
        start = [entry.value_start for entry in entries if entry.key == key][-1]
    return start


def read_container(text: str, start: int) -> Container:
    entries = []
    position = after_space(text, start + 1)
    while text[position] not in "]}":
        key = None
        value_at = position
        if text[start] == "{":
            key, key_end = DECODER.raw_decode(text, position)
            colon = after_space(text, key_end)
            value_at = after_space(text, colon + 1)
        _, end = DECODER.raw_decode(text, value_at)
        entries.append(Entry(key, position, value_at, end))
        position = after_space(text, end)
        if text[position] == ",":
            position = after_space(text, position + 1)
    return Container(start, position + 1, entries)


def after_space(text: str, position: int) -> int:
    space = SPACE.match(text, position)
    return space.end() if space else position


def starts_its_line(text: str, entry: Entry) -> bool:
    return not text[line_start(text, entry.start) : entry.start].strip()


def line_start(text: str, position: int) -> int:
    return text.rfind("\n", 0, position) + 1


def rest_of_line(text: str, position: int) -> str:
    return text[position:].partition("\n")[0].rstrip()


def line_at(text: str, position: int) -> str:
    return text[line_start(text, position) : position] + rest_of_line(text, position)


def indent_at(text: str, position: int) -> str:
    line = line_at(text, position)
    return line[: len(line) - len(line.lstrip())]


def indent_unit(text: str) -> str:
    """One level of the file's own indent, or Prettier's default in a file with none."""
    first = FIRST_INDENT.search(text)
    return first.group() if first else "  "


def line_break(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def columns(line: str) -> int:
    # Prettier counts a wide character, such as a Japanese one, as 2 columns.
    wide = sum(unicodedata.east_asian_width(character) in "WF" for character in line)
    return len(line.expandtabs(TAB_COLUMNS)) + wide
