<!-- Restates FR-682-1 for projects, which can't read the factory's specs. -->

# Adding or changing an item

Use this to add, change, replace or delete an item or a section, in a doc or a code comment, and
when a code change makes a doc out of step. Each heading below is something that must hold when
you're done. Two of them have to come in order. Search for the fact before you write anything,
since what you find decides whether you add an item or change one. Check the change last.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] The fact is written down once
- [ ] A changed item keeps its ID only if its meaning stayed the same
- [ ] It's in the section whose readers need it
- [ ] Everything that depended on it still holds
- [ ] The code and the docs agree
- [ ] The change passes every check
```

"The specs" in `project-contract.md` says where each doc is. To decide what kind of fact it is, ask
the questions in "Which doc a fact goes in" in `project-docs.md`. To write it, follow "How to write
any doc" there, and for an item in a spec, "Spec items" in `specs.md`.

## The fact is written down once

Before adding anything, search for it. Grep the docs for its key terms, list the headings of the
doc it would go in, and read the sections that look close. Also grep the code for comments on it.

If it's already there, you're changing, replacing or deleting that item, not adding one. If
something close is there, decide whether it's the same fact, by the test in "One item for each
fact" in `specs.md`. If it is, you're changing that item. If not, yours is a new item.

A new item's ID is its prefix, the number of the issue the item is added for, and a count that
starts at 1 for each prefix within that issue. An issue numbered 346 that adds two functional
requirements and a design decision gives them `FR-346-1`, `FR-346-2` and `TD-346-1`. Every change
that adds an item has an issue. "A task issue" in `github.md` says how an issue's new items get
their IDs.

*Why:* GitHub gives each issue its own number, so no other issue's work can take the same ID, even
when two issues are written from the same branch and built at the same time.

Issue number 0 is kept for examples. An ID such as `FR-0-1` is for sample text in tests, fakes and
examples, and is never given to a real item.

*Why:* GitHub never gives an issue the number 0, so such an ID can't clash with a real item, and
sample text isn't tied to an item that can change or be deleted.

## A changed item keeps its ID only if its meaning stayed the same

**If the meaning stays the same, change it in place and keep its ID.** Sharpening the wording,
adding an example, or adding a condition that was always meant are all changes. Everything that
cites the item still agrees with it. Rewrite the whole paragraph so it reads as if written in one
go. Don't append an exception to the end. A rule that collects exceptions turns into a paragraph
nobody can cite.

**If the meaning changes, replace it.** It's now a different requirement or decision, such as
showing times in a time zone the user picks, instead of the browser's. Delete the old item and add
the new one with a new ID. Every place that still cites the old ID is now flagged by the doc
checks, except in a retired blueprint, which is frozen, so leave its citations as they are. Visit
each flagged place and update it to fit the new meaning. If you kept the old ID, those
places would look fine but describe or test the old behavior.

**If the item isn't needed at all, delete it.** The doc checks flag each place that still cites
it, except in a retired blueprint, as above. Remove or update each one they flag.

**If you replaced or deleted an item,** name its old ID in your report. The doc checks find
citations in the docs and the code, but not in anything outside the repo, such as a planned task
that cites the ID.

## It's in the section whose readers need it

- **Put it in the section whose readers need it.** Each section serves one kind of task.
- **Add a section** when no section's readers would look there.
- **Split a section** when it serves two tasks, and readers of one part never need the other. Don't
  split because it's long. Agents read one section at a time, so length costs them little.
- **Splitting retires the old section ID.** Both new sections get new IDs, and every reference to
  the old one changes in the same change, except in a retired blueprint, which is frozen. Renaming
  or moving a section keeps its ID.

## Everything that depended on it still holds

- **If your edit makes something true that wasn't, or untrue that was,** search every doc for
  items whose Where or While depends on it. This holds for adding a new item too, not only for
  changing, replacing or deleting one. Search by its terms, not by ID. Items that depend on the
  same fact often don't cite each other, so no check links them. For example, a new item says
  signup sets the user's time zone from their address. An older item says "While the user hasn't
  set a time zone, the app shall show times in the browser's time zone." Neither cites the other,
  but the older one no longer applies to new users. For each item that no longer holds, decide
  whether to change, replace or delete it, as "A changed item keeps its ID only if its meaning
  stayed the same" says.
- **If you changed, replaced or deleted a spec item,** grep the whole repo for its ID. A doc for
  readers who can't see the specs lists the items it restates in a comment at its top, as "Point,
  don't restate" in `project-docs.md` says. For each doc whose comment lists the item, change the
  doc's copy to match the item, and the comment too if the item's ID changed. The doc checks flag a
  comment that cites a replaced or deleted ID, but not a copy that no longer matches an item
  changed in place.
- **If you added a name that shares a word with an existing one,** grep the docs and code comments
  for the shared word on its own, and change each use to the full name in the same change.

## The code and the docs agree

Change the code and the doc in the same change. When they disagree, "When a doc and the code
disagree" in `project-docs.md` says which one wins. Change the other to match. If you can't,
because the fix is outside your task or the code suggests the doc is wrong, leave both as they
are, and say so in your report. Name the item ID and the code.

## The change passes every check

Do every check in `reviewing.md`, last. Add its checklist to your task list under this one.
