---
status: active
retired:
issues: [516]
---

# Checking which files the planner changed

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans a check, before the plan command has the PR's changes reviewed or pushes them
(FR-406-32), that the planner changed only the files FR-406-3 lets it change: the blueprint the PR
changes and the project's specs. The plan command puts back each other file the planner changed
(FR-516-1), and lists it in its comment (FR-516-2).

## Why

The planner has Edit and Write with no limit on paths. Only its prompt keeps it to the blueprint
and the specs. A planner that edits code, a test or a prompt pushes that change to the PR's branch
with the rest, and nothing tells the owner.

## The check

### The files the planner may change

The planner may change three files, and no other:

- The blueprint the plan command found the PR changes when it started (FR-406-2).
- The functional spec, `docs/functional-spec.md`.
- The technical spec, `docs/technical-spec.md`.

Every other file is one the planner may not change, including another blueprint and any other file
under `docs/`. The specs' paths are the ones the project contract fixes. They have to be the same
paths the run's check of the project contract uses for the specs (FR-35), so a change to one
changes both.

### What counts as a change

The check lists each path where the planner's copy differs from the head branch's commit the copy
was made from, whether or not git tracks the file. It looks at each path on its own, with no rename
detection, as the plan command already does when it finds the PR's blueprint:

- A file the planner added, changed or deleted is a change to that file. A change to a file's mode
  counts too.
- A rename is a delete of the old path and an add of the new one, and each is checked on its own.
  So a spec the planner renamed to another path keeps the delete, and loses the new path.
- A delete of the blueprint or a spec is allowed, since FR-406-3 lets the planner change those
  files. The plan reviewer and the doc reviewer see it in the PR's changes.
- A file the head branch ignores isn't counted, since the push leaves it out anyway (FR-516-1).
  Whether a file is ignored is decided under the ignore rules as the head branch holds them, not
  as the planner left them. Every ignore file, such as a `.gitignore`, is a file the planner may
  not change, so putting it back can make a file the planner's rules ignored count again. So the
  check lists and puts back again, until a listing finds nothing left to put back.

### Putting a file back

The plan command puts each file back in the planner's copy, as the head branch's commit the copy
was made from holds it, and as the planner's user (TD-33). It removes a file the planner added,
since git can't check out a path the commit doesn't hold. It writes back the content and mode of a
file the planner changed or deleted. Since the plan reviewer's copy, the doc reviewer's review diff
and the push are all made from the planner's copy, none of them hold the change.

The code that lists the planner's changes for the plan reviewer's copy, and the code that puts back
a run's acceptance test files (FR-68), already handle paths with odd characters and no rename
detection. The check builds on them, so the three agree.

It runs at two points:

1. Each time the planner hands back a result, before the plan reviewer and the doc reviewer review
   the PR's changes. That way the reviews see only what FR-406-8 has them review.
2. Right before the push. This covers changes the planner made after its last result, such as in an
   answer that reached its turn cap and handed back nothing, which the push would otherwise hold.

When putting a file back fails at the first point, the job aborts (FR-406-24), as any job that
fails after the planner's result does, and the second point still runs before the push. When it
fails at the second point, the planner's changes may still hold a file FR-516-1 calls for putting
back, so FR-406-32 doesn't let the plan command push, and it pushes nothing. It ends as aborted,
the way a push that fails does, with the reason in the comment.

The planner isn't told which files were put back. Its prompt already says which files it may
change, and a file it changes again is put back again after its next result.

Putting a file back doesn't change whether the blueprint is ready. FR-406-16 and FR-406-17 decide
that from the reviews, and the reviews see the PR's changes after the put-back.

### The guard before the push

The planner can write anywhere in its copy, its `.git` folder included. A hook or a setting there
could put a file in the commit that the check never saw, such as a pre-commit hook that stages one
when the workflow commits the planner's changes. So the check in the copy isn't the last word.

Once the planner's commit is in the workflow's own clone, and before the push, the plan command
lists the paths that commit changes from the head branch's commit the planner's copy was made
from, with no rename detection. When any path is one the planner may not change, FR-406-32
doesn't let it push, so it pushes nothing. It ends as aborted, the way a push that fails does, with
a reason that names each such path. The planner can't reach the workflow's clone, so nothing it
wrote can change this listing.

### The comment

The plan command collects each file it put back during the whole plan command, from every point
above, each path once.

When it put back at least one file, the comment that FR-406-18 calls for has a list of its own,
with each file by its path from the repo's root. The list says the plan command put each one back
as the PR's head branch held it before the planner's changes. When it put back none, the comment
has no such list, as the comment that FR-14 calls for names put-back acceptance test files only
when there are some (FR-103).

The plan command's printed text (FR-406-25) doesn't change. When the comment can't be posted, the
text already holds the comment (FR-406-23), so it holds the list too.

### The copies of the spec items

`plugins/standards/skills/standards/github.md` restates the plan command's spec items for projects,
and names them in its top comment. In "The factory's plan of a draft blueprint's PR", the sentence
on what the comment lists also names each file the plan command put back because the planner may
not change it. The sentence on the push says the push leaves those files out, and pushes nothing when
one can't be left out (FR-406-32). Its top comment adds FR-516-1 and FR-516-2.

The planner's prompt restates FR-406-32 too, and says the workflow pushes the planner's changes.
That still holds for the changes FR-406-3 lets it make, which are the only ones its prompt asks
for, so the prompt stays as it is.

### The plan reviewer's check of the files the planner changed

The plan reviewer's prompt has a check that reports a change the planner made to a file other than
the blueprint and the specs. Since each such file is put back before every review, that check can
never find one. Phase 1 drops it from the prompt. When nothing else in the prompt then restates
FR-406-3, it also drops FR-406-3 from the prompt's top comment.

## Phase 1. The check

Add the check, the guard before the push, the comment's list, the change to `github.md` and the
change to the plan reviewer's prompt. Add these tests, against the fake GitHub, with fake roles:

1. **Only the allowed files.** The planner changes the blueprint and a spec. Both are pushed, and
   the comment has no list of files put back.
2. **Other files.** In one result, the planner changes a code file, adds a new file and deletes a
   third. In the pushed commit, each is as the head branch had it. Neither the plan reviewer's diff
   nor the doc reviewer's review diff holds them. The comment lists all three. The blueprint is
   still ready, since the reviews found nothing.
3. **A rename.** The planner renames a file it may not change. Both paths are as the head branch
   had them, and the comment lists both.
4. **Only files the planner may not change.** The planner's only change is to a code file. The head
   branch's commit stays as it was, and the comment lists the file.
5. **Questions.** The planner changes a code file and hands back questions. The file is put back
   before the push, and the comment lists it.
6. **A later answer.** The planner changes a code file while it answers the first review's
   findings. It's put back before the second review, and the comment lists it with any file put
   back after the first result.
7. **No result.** The planner hands back a result, then changes a code file in an answer that
   hands back nothing. The file is put back before the push, and the comment lists it.
8. **An ignored file.** The planner writes a file the head branch ignores. Nothing is pushed for
   it, and the comment doesn't list it.
9. **A changed ignore rule.** The planner adds a code file, and a line to `.gitignore` that ignores
   it. Neither is in the pushed commit, and the comment lists both.
10. **The guard.** The planner writes a pre-commit hook in its copy's `.git` folder that stages a
    code file when the workflow commits. Nothing is pushed, the plan ends as aborted, and the
    reason names the code file.

Done when the tests pass, `github.md` and the plan reviewer's prompt have the change, and
`bash tools/check-code.sh` passes.

## Retiring

Once the phase is built, follow "Retiring" in the blueprint standard. Before that, move these
facts into code comments where the check is made, since no spec item holds them:

- Each path is checked on its own, with no rename detection.
- The check lists and puts back again until nothing is left, since putting back an ignore file can
  make a file count that the planner's ignore rules hid.
- The check runs again right before the push, for changes the planner made after its last result.
- The guard before the push lists the commit in the workflow's own clone, since the planner can
  write to its copy's `.git` folder, such as a hook that stages a file when the workflow commits.

The code that puts a file back cites FR-516-1, and the code that lists the files cites FR-516-2.
The code that pushes nothing, when putting a file back right before the push fails or the guard
finds a path, cites FR-406-32.
