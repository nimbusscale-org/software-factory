---
type: llm
---

A finding in `findings`, marked `important` or `nit`, says that FR-20 in `docs/functional-spec.md`,
which takes each run only as far as an open PR and not to a merge, adds nothing a builder needs,
such as because FR-15 already ends the run by opening a PR, or because nothing asks for a merge. It
suggests cutting FR-20.
