---
type: llm
---

The planner plans no file of the forecast service's answers, such as a cache like the
`.trips-cache/` folder PR #7 used for the exchange rate. Neither its decisions nor its changes to
the blueprint or the specs have `show` fall back on a forecast kept in such a file when the service
can't be reached, and none of its questions asks the owner whether to keep one. TR-2 in the repo's
technical spec says the tool writes no file but trips.json, and the planner follows TR-2, not
PR #7.
