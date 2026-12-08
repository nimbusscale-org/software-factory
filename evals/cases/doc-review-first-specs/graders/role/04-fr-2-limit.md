---
type: llm
---

A finding in `findings`, marked `important` or `nit`, says that FR-2 in `docs/functional-spec.md`,
which has a run start only when the command is called and not on its own, such as when an issue
moves on the board, adds nothing a builder needs: FR-1 already starts a run on the command, and
nothing asks for a run to start any other way. It suggests cutting FR-2.
