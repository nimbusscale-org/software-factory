---
name: design-ui
description: Design how a project's UI looks with the owner, by showing mockups for the owner to choose from, then write the agreed look into a blueprint. Use when the owner asks to design a UI, a screen or a new look, or asks for a mockup, or when work needs a mockup before it goes to the factory.
#
# Which parts of the skill meet which items:
# - "This session can show a page" meets FR-772-7.
# - "The kind of design is clear" and "The owner has agreed to a look" meet FR-772-1 and FR-772-2, and
#   FR-772-3 for a mockup the owner asks for.
# - "The mockups are on a page" meets FR-772-6 and TD-772-1.
# - "The look holds on the hard cases" meets FR-772-4, and restates its list of cases.
# - "The look is in a blueprint" meets FR-772-5.
#
# Notes for whoever edits this skill:
# - Designing is a skill and not a role in a run, for the reason FR-772-1 gives.
# - The skill holds the steps only. Advice on taste is left to Anthropic's `frontend-design` skill,
#   so it isn't written twice.
# - Claude Code gave the claude.ai page tools only to sessions in a repo's main checkout, and never to
#   one in a worktree, in every session checked on 2026-12-26.
# - The screenshots use `run-in-image` because the owner's machine may lack the libraries a browser
#   needs.
---

# Designing a UI with the owner

This skill settles how a project's UI looks, in a session with the owner. The owner chooses from
mockups, and the look they agree to goes into a blueprint that the factory builds from.

`github.md`, `blueprints.md`, `project-docs.md` and `tests.md` are files of the factory standards,
which this session gets from the path the repo's CLAUDE.md gives, else from the standards plugin's
skill.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] This session can show a page
- [ ] The kind of design is clear
- [ ] The mockups are drawn
- [ ] The mockups are on a page
- [ ] The owner has agreed to a look
- [ ] The look holds on the hard cases
- [ ] The look is in a blueprint
```

## This session can show a page

Look for the tools that publish a page on claude.ai, such as the `claude-artifacts` server's
`publish_files`. They can be deferred, so search for them with ToolSearch.

When this session doesn't have them, stop before you draw anything, and tell the owner how to get a
session that does:

- **This session is in a worktree,** so `git rev-parse --git-dir` and `git rev-parse
  --git-common-dir` give different folders. Tell the owner to start the design in a session that runs
  in the project's main checkout, since a session in a worktree doesn't get the tools. Remote Control
  keeps one such session for each repo it serves, next to the ones it starts in worktrees.
- **It isn't in a worktree.** The cause is something else, such as the login or the version of Claude
  Code. Tell the owner that the tools are missing though the session is in the right place, with what
  `claude mcp list` and `claude --version` show.

A session in the main checkout still never switches its branch or commits there. Make each commit
in a worktree of your own.

## The kind of design is clear

"When a UI change needs a mockup" in `github.md` says which kind the work is:

- **A new look for the whole UI:** three mockups of the app's busiest screen, each in a style of its
  own.
- **A new screen, or a main area of a screen added, moved or removed:** one mockup of that screen, in
  the look the project already has.
- **Anything else the owner asks to see:** one mockup of it, in place on its screen.

Find out what the app is for, who uses it and on which devices, from the project's docs and the
issue. Ask the owner only what those don't say, such as an app whose look they like.

For a project that already has a look, read the code that holds its colors, fonts and sizes, and
the comments that give the reasons. The mockup keeps to them.

## The mockups are drawn

Before you draw, load Anthropic's `frontend-design` skill, for its advice on color, type and layout.
Follow this skill where the two differ, such as on how many designs to make. When this session
doesn't have it, go on without it, and tell the owner that
`claude plugin install frontend-design@claude-plugins-official` adds it.

Draw each mockup as a web page, in the session's scratchpad:

- Fill it with realistic content, at the amount a busy day would have, never placeholder text.
- Draw it for the size of each screen the app is used on, such as an iPad or a phone.
- Keep to the project's UI requirements, such as a button's smallest size.
- Make the three styles differ in more than color, such as in layout, type and how much detail they
  show.

Then look at each one yourself before the owner does. This command takes a screenshot of the whole
page, past the first screenful too, in the factory's image. Run it in the folder that holds the page,
once for each screen size, with that size in pixels, such as `1180,820` for an iPad on its side:

```bash
run-in-image playwright screenshot --full-page --viewport-size=<width>,<height> "file://$PWD/<page>.html" <page>.png
```

Fix what's cut off, overlapping or hard to read.

## The mockups are on a page

Publish the mockups together on one claude.ai page that only the owner can open. Ask the server's
`guide` tool how to publish a design, and follow it. Never share the page with anyone else.

Give each mockup a short name, and give the owner the link. Say in a sentence or two for each one
what sets it apart, then which one you'd pick and why.

## The owner has agreed to a look

Wait for the owner to pick a style or approve the mockup. When they want something different, change
the mockups, update the same page, and ask again. They can also mix parts of several.

## The look holds on the hard cases

After the owner picks a style for the whole UI, draw it in each of these cases the app can have, and
add them to the page: the longest text, the most items on a screen, an empty screen, an error, the
smallest window the app supports, and each color an item on the screen can have. For example, a board
game's pieces have to stand out on its tiles in every player's color.

Fix what's hard to read or to tell apart, and show the owner what you changed. Go on once they've
agreed to the result.

For a single screen, check its hard cases yourself, and bring the owner only a change to what they
approved.

## The look is in a blueprint

Add each of the owner's choices to the issue's body, as "The owner's decisions" in `github.md` says.

Write the agreed look into a blueprint, as `blueprints.md` says:

- The exact values: each color, font, size and space, and what each one is for.
- The reasons a later change could break, such as why the background is pale.
- Where the values go in the code, so later work finds them there once the blueprint is retired.
- What in the picture isn't meant to be copied exactly, such as sample names.

Put a picture of the agreed mockup in the blueprints' folder, next to the blueprint, and name it in
the blueprint. A run can't open the claude.ai page, so what isn't in the repo never reaches it.

A rule that new code anywhere could break goes in the project's specs instead, as "Which doc a fact
goes in" in `project-docs.md` says. That includes a UI requirement the design brought up, which
"UI requirements" in `tests.md` covers.

Open the PR as `github.md` says. Each issue that builds the look follows the blueprint.
