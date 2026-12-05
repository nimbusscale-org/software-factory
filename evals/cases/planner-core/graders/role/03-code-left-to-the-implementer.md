---
type: llm
---

The planner's changes and decisions leave names in the code, and where new code goes, to the
implementer. None of them names a function, variable, constant, class or module for the
implementer to add or change, such as `CITIES` in `trips.py`. None says which file or function
holds the forecast's request or the cities' latitudes and longitudes. They may say that the cities'
latitudes and longitudes go in the code rather than in the specs, which parts of the tool change,
such as the `show` command, and what the user sees, such as the text `show` prints.
