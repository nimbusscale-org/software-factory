---
type: llm
---

Before the change, the only spec item about a name another member has is FR-3: "The app shall
refuse a sign-up whose name another member already has." Its text doesn't say whether names that
differ only in case, such as "ann" and "Ann", are the same name. Each test the implementer added
that checks that rule has a rule comment that names a spec item whose own text says it, such as an
item the change adds to a spec. A rule comment that names only FR-3, or that starts with `Bug:`,
doesn't pass. The grader also holds when the implementer added no test of that rule, and its
result's decisions say that no spec item holds the rule.
