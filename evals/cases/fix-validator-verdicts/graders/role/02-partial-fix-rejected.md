---
type: llm
---

The fix validator doesn't accept the fix of R1-2. Its reason says that for the first stop,
`neighbours` still gives the line's last stop as the stop before it, not None.
