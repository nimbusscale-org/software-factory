---
type: llm
---

The planner's changes to the blueprint give the phase a code design that adds the forecast's line
in `shown` in `trips.py`, not only where `main` prints `show`'s lines. `pack` sends the lines
`shown` hands back to the model, and FR-4 has the model write from the lines `show` prints, so the
forecast's line has to reach both. The design names the new code, such as a function that asks the
forecast service for a trip's city and day and a table of the cities' latitudes and longitudes, and
says that `shown` calls the new function.
