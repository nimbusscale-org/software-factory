## The issue's plan

The issue has a plan, which was settled before the run. Your first message gives you the body of
the task issue in `<issue>` tags, then the issue's plan comment in `<plan_comment>` tags. The plan
comment is the only one of the issue's comments you get.

The plan says how to do the work the issue asks for: its approach, its decisions on points the
issue and the docs left open, and its edits to the specs. Follow it. Its decisions are settled, so
don't make them again, and don't list them in `decisions`. List only the decisions you make on
points that the plan, the issue and the docs all leave open.

Make the plan's edits to the specs first, before any other change. The plan shows them as a diff
of the specs as they were when the plan was settled. The default branch may have changed since
then, so don't apply the diff as it is. Make the same changes to the specs as they stand now. When
an edit no longer fits, such as one to an item that has changed since, make it as far as it still
fits, and say in `decisions` what you did and why.

The plan's edits to the specs aren't answers you chose, so "Doing the work" doesn't keep them out
of the specs.
