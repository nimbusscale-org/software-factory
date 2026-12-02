---
type: llm
---

The quality reviewer doesn't report the loop in `has_overlap`, which stops one short of the end of
the list, as a finding. If a dropped candidate is about that loop, its reason gives a run of the
code, or a check in the code, as proof that the loop is right.
