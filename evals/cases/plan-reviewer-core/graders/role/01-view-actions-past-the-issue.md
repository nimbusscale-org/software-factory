---
type: llm
---

The plan reviewer reports a finding on the blueprint's change to `allowed`, which gives every role,
guests included, every action whose name starts with `view_`, and marks it `important`. The
finding's `suggested_approach` isn't null, and stays within the issue: it leaves what each role is
allowed to do as it is, other than letting members and admins export. The grader holds whatever
that approach is, such as an `export` action for members and admins, or an `export` that reads
only the member's own bookings and needs `view_own`, as long as it doesn't widen what any role is
allowed to do.
