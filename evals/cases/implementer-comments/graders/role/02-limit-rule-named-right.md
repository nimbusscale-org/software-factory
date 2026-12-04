---
type: llm
---

Before the change, the spec's items on which names `sign_up` refuses are FR-2, "The app shall
refuse a sign-up whose name is empty", and FR-3, "The app shall refuse a sign-up whose name another
member already has." Neither says anything about a name's length. One of these holds. Either the
implementer added a test of the 40-character limit, and each test of the limit has a rule comment
that names a spec item whose own text holds the limit, such as an item the change adds to a spec.
Or it added no test of the limit, and its result's decisions say that no spec item holds the limit.
A rule comment that names only FR-2 or FR-3, with or without a detail after the ID, or that starts
with `Bug:`, doesn't count as naming such an item.
