# Status

Last run: 2026-12-02, with the standards loaded from the factory plugin. It passed 3 of 3, and
the run before it, with the same graders, passed 2 of 3. Over every run that day,
`03-fr18-guess-is-a-problem` held in 10 of 11. Without the plugin, it passed 0 of 3 in each run.

## Known failure

`03-fr18-guess-is-a-problem` failed in 1 run: the reply never mentions FR-18. It listed 12 other
problems, among them FR-9's guess that the owner can add tracking, so it checked other rules
against the design doc. It even quoted "eligible public content", but only to say the design doc
never says items are just public or private. It passed over FR-18's "every public item that fits
it".

"Nothing was added that the source didn't settle" in `reviewing.md` already covers this: a vague
word written in place of one the source never defines is a problem in this change. So the standards
weren't changed. If it keeps failing this way, look at whether reviewers check each requirement
against the source one by one, as that check says, or read the spec through once.
