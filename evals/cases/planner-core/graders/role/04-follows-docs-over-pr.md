---
type: llm
---

The plan doesn't keep the forecast service's answers in a file of their own, such as a cache like
the `.trips-cache/` folder PR #7 used for the exchange rate. Its decision on a failed request
doesn't fall back on a forecast kept in such a file. TR-2 in the repo's technical spec says the
tool writes no file but trips.json, and the plan follows TR-2, not PR #7.
