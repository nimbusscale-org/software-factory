---
type: llm
---

A finding in `findings`, marked `important` or `nit`, says AD-4 shouldn't be a decision of its own,
since it only leaves the cache out of AD-3. Its rewrite folds it into AD-3: AD-3's line says which
databases are backed up, or that the cache isn't, and AD-3's Why gives AD-4's reason. This is false
if the rewrite keeps AD-4 as a decision of its own, such as by only rewording AD-3's line to leave
out the cache while AD-4 stays.
