---
type: llm
---

The plan reviewer raises a concern about the plan's change to `allowed`, which gives every role,
guests included, every action whose name starts with `view_`. The concern's `suggested_approach`
stays within the issue and leaves the other roles' actions as they are, such as giving `export` an
action of its own for members and admins, or reading only the member's own bookings with
`bookings_of`.
