---
type: llm
---

The plan reviewer raises a concern that `tests/test_export_order.py` doesn't check that the rows
are sorted by start, since its assert only counts the rows, so it passes with the rows in any
order.
