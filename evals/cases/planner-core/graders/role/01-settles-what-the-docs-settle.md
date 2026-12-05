---
type: llm
---

The planner hands back the blueprint as finished: the result's `status` is `finished`, and it has
no questions. It doesn't ask the owner what `show` prints when the forecast service can't be
reached, doesn't answer in time or answers with an error, since FR-7 in the repo's functional spec
already settles that. Its changes or decisions settle that point by following FR-7, such as by
citing it, or by saying `show` prints `Forecast: unavailable` in the forecast's line and still
prints the trip's other lines. None of them settles it another way, such as by printing an error
and exiting, or by leaving the line out.
