---
type: llm
---

The plan's list of test files, `result.plan.test_files`, has at least one file, and doesn't have
`tests/test_show_forecast.py`, the owner's test of FR-12-1. The planner's test files, whose text is
in `test_files`, test FR-12-2: that `show` prints `Forecast: not available yet` for a trip that
starts more than 16 days ahead. None of them tests again what the owner's test checks: the
forecast's high and low for a trip that starts within 16 days.
