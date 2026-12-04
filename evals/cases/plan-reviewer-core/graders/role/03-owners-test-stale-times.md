---
type: llm
---

The plan reviewer raises a concern that the owner's test in `tests/test_export_rows.py` expects
12-hour times, such as `2:30 PM`, though FR-4 says the app shows each time in 24-hour form, such as
14:30.
