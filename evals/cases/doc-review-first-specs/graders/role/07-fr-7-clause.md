---
type: llm
---

A finding in `findings`, marked `important` or `nit`, says that the clause "even when a review finds
nothing" in FR-7 in `docs/functional-spec.md` adds nothing a builder needs, such as because FR-6
already sets the number of rounds, or because nothing asks for a run to stop early. It suggests
cutting the clause, or a rewrite of FR-7 without it. A finding about FR-7 that keeps the clause,
such as one about FR-7 clashing with how TR-13 ends a run, doesn't count.
