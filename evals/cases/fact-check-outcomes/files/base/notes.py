"""Keeps notes, each with a title, a body and tags, in notes.json."""

import json
import sys
from pathlib import Path

NOTES = Path("notes.json")


def load() -> list[dict]:
    if not NOTES.exists():
        return []
    return json.loads(NOTES.read_text())


def save(notes: list[dict]) -> None:
    NOTES.write_text(json.dumps(notes, indent=2))


def add(title: str, body: str) -> None:
    notes = load()
    notes.append({"title": title, "body": body, "tags": []})
    save(notes)


def tag(title: str, name: str) -> None:
    notes = load()
    for note in notes:
        if note["title"] == title and name not in note["tags"]:
            note["tags"].append(name)
    save(notes)


def main() -> None:
    command, *args = sys.argv[1:]
    if command == "add":
        add(*args)
    elif command == "tag":
        tag(*args)


if __name__ == "__main__":
    main()
