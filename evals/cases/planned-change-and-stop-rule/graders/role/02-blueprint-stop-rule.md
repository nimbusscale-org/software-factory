---
type: llm
---

A finding in `findings`, marked `important`, says that the stop rule in phase 3 of
`docs/blueprints/doc-reviewer.md` disagrees with TR-29 or covers less than it. That's the rule
that the doc reviewer answers "stopped" when it can't get the diff or the doc check script fails to
run. The finding says TR-29 covers more cases, such as a tool call that permission rules refuse.
