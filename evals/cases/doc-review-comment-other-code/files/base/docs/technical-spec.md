# Technical spec

How the booking app is built.

## T-SEC-1. Architecture decisions

**AD-1.** The app runs one agent: a chat assistant, a model that books rooms for members by calling
the tools in `tools.py`. The assistant reads each tool's docstring as its description, and the
text each tool returns.

**AD-2.** The app runs on the office's own network, and every user is a member the office trusts.
Its threat model has no attacker.

## T-SEC-2. Design decisions

**TD-1.** The app keeps the bookings in one list, in the order they were made, and a booking's ID
is its place in that list. This meets FR-1.

*Why:* the office makes a few bookings a day, so a list is enough, and an ID that's a place in the
list needs no counter of its own.
