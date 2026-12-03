"""Puts each spec item's full entry into docs/factory-overview.html, for its hover
cards.

Run it from the repo root: python3 tools/overview-spec-items.py

It rewrites the page's spec-items block from the two specs, in place. It fails,
naming each one, when the page cites a spec item that neither spec has.
"""

import json
import re
import sys
from pathlib import Path

PAGE = Path("docs/factory-overview.html")
SPECS = (
    ("docs/functional-spec.md", "Functional spec"),
    ("docs/technical-spec.md", "Technical spec"),
)
ITEM_START = re.compile(r"^\*\*((?:FR|TR|TD|AD|CS)-\d+(?:-\d+)?)\.\*\*\s*(.*)$")
ITEM_ID = re.compile(r"\b(?:FR|TR|TD|AD|CS)-\d+(?:-\d+)?\b")
BLOCK = re.compile(
    r'(<script id="spec-items" type="application/json">)(.*?)(</script>)', re.DOTALL
)


def spec_items() -> list[dict[str, str]]:
    """Each item of both specs, with its spec, its section and its full text."""
    items = []
    for path, spec in SPECS:
        section, lines = "", None
        for line in Path(path).read_text().splitlines():
            if line.startswith("## "):
                section = re.sub(r"^## [A-Z]-SEC-\d+\.\s*", "", line)
                lines = None
                continue
            start = ITEM_START.match(line)
            if start:
                lines = [start[2]]
                items.append(
                    {"id": start[1], "spec": spec, "section": section, "lines": lines}
                )
            elif lines is not None:
                lines.append(line)
    return [
        {
            "id": i["id"],
            "spec": i["spec"],
            "section": i["section"],
            "text": "\n".join(i["lines"]).strip(),
        }
        for i in items
    ]


def main() -> int:
    page = PAGE.read_text()
    if not BLOCK.search(page):
        sys.stderr.write(f"{PAGE} has no spec-items block.\n")
        return 1
    items = spec_items()
    known = {item["id"] for item in items}
    cited = set(ITEM_ID.findall(BLOCK.sub("", page)))
    missing = sorted(cited - known)
    if missing:
        names = ", ".join(missing)
        sys.stderr.write(f"{PAGE} cites items the specs don't have: {names}\n")
        return 1
    # "</" would end the script element early.
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    PAGE.write_text(BLOCK.sub(lambda m: m[1] + data + m[3], page))
    sys.stdout.write(f"{len(items)} spec items written; the page cites {len(cited)}.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
