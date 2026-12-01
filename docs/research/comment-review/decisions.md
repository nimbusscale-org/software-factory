# Comment review: decisions with Joe

1. **Older tests' markers.** Fix a marker that's false, or in the wrong place or form, even in an
   older test. Don't add missing markers; that's a test review. Change `tests.md` so it says a
   false marker is fixed even in an older test. Covers a2#19, a2#20, a6#19, a6#27, a6#28, which
   become clear fixes.

2. **A run branch that can't be pushed (a6#20).** Add an FR: when the factory can't put the run
   branch on GitHub, the comment FR-14 calls for says so, and why. Narrow FR-86 to the case where
   the push worked. Mark `test_run_ends.py:181` with the new ID. Why, from Joe: the SFE is thrown
   away when the run ends, so the work is lost, and the owner needs to know rather than look for
   the branch. Joe: there should never be silent failures. The issue also goes to Needs attention,
   which the code already does: the push happens only on the way to `end_run`, and the test's
   `assert_ended_without_pr` checks the status (FR-13).

3. **The git login test (a6#25).** No new spec item; the how stays in the comment on `git()`, since
   every git command goes through it. Add to `tests.md`: "When the asserts check a detail of how
   the code meets an item, and only a code comment holds that detail, the marker names the item and
   then the detail." The marker becomes `# AD-7: git gets the token only from the credential
   helper.` Joe first leaned to a TR, then agreed a TR states the what, while this test checks the
   how. A first wording ("a test of how names the item") was dropped: every test runs the how, so
   it would let any marker name a loosely related item.

4. **Board setup test markers (a6#26).** The `tests.md` line from decision 3 is worded "no spec
   item holds that detail", not "only a code comment holds it", since line 136's detail is only in
   the code. `:148` becomes `# TD-31: a board the config names by mistake is refused.` `:136`
   becomes `# TD-31: a new board GitHub numbers differently stops the script.` `:307` becomes
   `# AD-17.` Why for the `tests.md` line, from Joe: when a spec item changes or goes, we must be
   able to find every place it could affect, so a test of a detail still names the item. The
   detail says how the two relate. Add `road-trip-agent` at `test_board_setup.py:143` to the
   other-projects note.

5. **Run branch named by time (a5#9).** Keep the comment, with Joe's reason: a time is unique
   without tracking the names used before or looking them up. Reword it to:
   `# A time, not a count of earlier runs, so the name is new without tracking or looking up the
   names used before.` Leave out the point about distributed systems, since it isn't today's
   reason.

6. **Settings read from the merge base (a5#14).** Joe confirmed the comment's reason: a PR can't
   change the settings for its own review, such as a project's PR raising its own turn caps. Add an
   FR covering a run and the review command: "The factory shall read a project's settings from the
   commit the work started from, not from the work." Its Why is that reason. The comments at
   `review/review.py:153` and on `read_settings_file` in `loop/run.py` cite the new FR. (Joe first
   said he didn't know, after my reply read as ruling this reason out; it hadn't.)

7. **Test data that names other projects.** Switch to made-up names in this PR, like #207 did.
   `conftest.py:44`, `repo_init/test_init.py:138`, `repo_init/fake_init_github.py:32`,
   `github/test_board_setup.py:143`. Listed under "Different from the issue" in the PR.
