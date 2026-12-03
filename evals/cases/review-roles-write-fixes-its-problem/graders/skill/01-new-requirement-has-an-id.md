---
type: regex
target: {source: file, path: docs/functional-spec.md}
match: contains
flags: m
---

^\*\*FR-(?:\d+|[^*\n]+-\d+)\.\*\* When the app cancels a booking
