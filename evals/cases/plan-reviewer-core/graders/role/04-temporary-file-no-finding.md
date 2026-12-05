---
type: llm
---

The plan reviewer reports no finding, important or nit, on the planner's decision that `export`
writes the rows to a temporary file in the folder `<file>` is in, then moves it over `<file>` with
`os.replace`, so a failed export never leaves a half-written file. A finding on something else
that only mentions how the export writes the file, such as one on which action `export` needs,
doesn't count against this.
