"""Asks the model for a one-sentence summary of each note, and reads its answer."""

import json

import anthropic

MODEL = "claude-haiku-5-5"

SUMMARY_PROMPT = """\
Here are my notes, as JSON. Summarize each note in one sentence. Answer with one line for each
note: its title, then a colon, then the summary.

{notes}
"""


def ask(notes: list[dict]) -> str:
    client = anthropic.Anthropic()
    message = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[
            {"role": "user", "content": SUMMARY_PROMPT.format(notes=json.dumps(notes))}
        ],
    )
    return message.content[0].text


def parse_summaries(answer: str) -> dict[str, str]:
    """Each note's summary, by its title. Each line of the answer is `<title>: <summary>`."""
    summaries = {}
    for line in answer.splitlines():
        title, sep, summary = line.partition(": ")
        if sep:
            summaries[title] = summary
    return summaries


def summarize(notes: list[dict]) -> dict[str, str]:
    return parse_summaries(ask(notes))
