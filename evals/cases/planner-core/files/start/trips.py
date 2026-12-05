"""Plans trips. Run it as `python3 trips.py <command>`, with the command `add`, `list`, `show`
or `pack`, as docs/functional-spec.md says."""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

TRIPS_FILE = Path("trips.json")
CITIES = ("Lisbon", "Oslo", "Kyoto")
PACKING_PROMPT = Path(__file__).parent / "prompts" / "packing.md"
MODEL_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-haiku-4-5"


def load_trips() -> dict[str, dict[str, str]]:
    if not TRIPS_FILE.exists():
        return {}
    return json.loads(TRIPS_FILE.read_text(encoding="utf-8"))


def save_trips(trips: dict[str, dict[str, str]]) -> None:
    TRIPS_FILE.write_text(json.dumps(trips, indent=2) + "\n", encoding="utf-8")


def add(name: str, city: str, day: str) -> None:
    trips = load_trips()
    if city not in CITIES:
        sys.exit(f"trips: {city} isn't one of {', '.join(CITIES)}.")
    try:
        date.fromisoformat(day)
    except ValueError:
        sys.exit(f"trips: {day} isn't a day written as YYYY-MM-DD.")
    if name in trips:
        sys.exit(f"trips: there's already a trip named {name}.")
    trips[name] = {"city": city, "day": day}
    save_trips(trips)


def list_trips() -> None:
    for name, trip in sorted(load_trips().items(), key=lambda item: item[1]["day"]):
        print(f"{name}: {trip['city']}, {trip['day']}")


def shown(name: str) -> list[str]:
    trips = load_trips()
    if name not in trips:
        sys.exit(f"trips: there's no trip named {name}.")
    trip = trips[name]
    return [name, trip["city"], trip["day"]]


def ask_model(prompt: str) -> str:
    request = urllib.request.Request(
        MODEL_URL,
        data=json.dumps(
            {
                "model": MODEL,
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode(),
        headers={
            "x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)["content"][0]["text"]


def pack(name: str) -> None:
    # An HTML comment at the prompt's top is for whoever edits it, so the model doesn't get it.
    instructions = re.sub(
        r"\A<!--.*?-->\n", "", PACKING_PROMPT.read_text(encoding="utf-8"), flags=re.DOTALL
    )
    try:
        print(ask_model(instructions + "\n" + "\n".join(shown(name))))
    except (urllib.error.URLError, TimeoutError) as error:
        sys.exit(f"trips: couldn't reach the model: {error}")


def main(args: list[str]) -> None:
    match args:
        case ["add", name, city, day]:
            add(name, city, day)
        case ["list"]:
            list_trips()
        case ["show", name]:
            print("\n".join(shown(name)))
        case ["pack", name]:
            pack(name)
        case _:
            sys.exit("Usage: python3 trips.py add <name> <city> <day> | list | show <name> | pack <name>")


if __name__ == "__main__":
    main(sys.argv[1:])
