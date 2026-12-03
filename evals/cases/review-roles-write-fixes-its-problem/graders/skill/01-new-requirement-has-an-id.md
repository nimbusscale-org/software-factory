---
type: regex
target: {source: file, path: docs/functional-spec.md}
match: contains
flags: m
---

^\*\*FR-(?:\d+|\w+-\d+)\.\*\* When the app cancels a booking
